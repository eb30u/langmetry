"""Strict version normalization and non-timing toolchain version probing."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from .model import (
    ToolResolution,
    VersionObservation,
    clean_probe_env,
)

VERSION_TOKEN_RE = re.compile(r"(?<![\d._])\d+(?:\.\d+){1,3}(?:_\d+)?(?![\d._])")
JAVA_4PART_RE = re.compile(r'^(?:javac|(?:openjdk|java)\s+version)\s+"?(\d+(?:\.\d+){3}(?:_\d+)?)"?')
DEFAULT_PROBE = [["{exe}", "--version"], ["{exe}", "-version"], ["{exe}", "version"]]
DEFAULT_JAVA_PREFIXES = {
    "", "v", "python", "pypy", "node", "bun", "deno", "javac", "openjdk version",
    "java version", "clang version", "rustc", "gcc", "g++", "go version go",
    "version", "openjdk",
}


def _canonical_tool(tool_id: str | None, catalog) -> str | None:
    if not tool_id:
        return None
    if catalog is not None and hasattr(catalog, "canonical"):
        return catalog.canonical(tool_id) or tool_id
    return tool_id


def _normalize_line_generic(line: str) -> str | None:
    s = line.strip().strip('"')
    if not s or len(s) > 256 or any(c in s for c in ("/", "\\", "@", ":")):
        return None
    j4 = JAVA_4PART_RE.match(s)
    if j4:
        return j4.group(1)
    m = re.fullmatch(r"v?(\d+(?:\.\d+){1,3})", s)
    if m:
        return m.group(1)
    hits = list(VERSION_TOKEN_RE.finditer(s))
    if len(hits) != 1:
        return None
    hit = hits[0].group(0)
    prefix = s[: hits[0].start()].strip(' "').lower()
    if prefix in DEFAULT_JAVA_PREFIXES or re.fullmatch(r"(?:gcc|g\+\+) \([\w .-]+\)", prefix):
        return hit
    # Allow a short alphabetic product label (e.g. "Widget 4.5.6", "Lua 5.4.7").
    if re.fullmatch(r"[a-z][a-z0-9 ._-]{0,30}", prefix):
        return hit
    return None


PURE_VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+){1,3}(?:_\d+)?)$")


def normalize_version(text: str, tool_id: str | None = None, catalog=None) -> str | None:
    if not isinstance(text, str) or not text or len(text) > 4096:
        return None
    stripped = text.strip()
    # Exact pin/clean version strings (no banner noise, no path separators) always normalize.
    if len(stripped) <= 256 and not any(c in stripped for c in ("/", "\\", "@", ":")):
        pm = PURE_VERSION_RE.fullmatch(stripped)
        if pm:
            return pm.group(1)

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return None

    canonical = _canonical_tool(tool_id, catalog)
    spec = catalog.spec(canonical) if (catalog is not None and canonical) else {}
    pattern = spec.get("version_pattern") if isinstance(spec, dict) else None
    compiled = None
    if pattern:
        if hasattr(catalog, "compiled_pattern") and catalog.compiled_pattern(canonical) is not None:
            compiled = catalog.compiled_pattern(canonical)
        else:
            try:
                compiled = re.compile(pattern, flags=re.I)
            except re.error:
                return None

    if compiled is not None:
        matches = []
        for line in lines:
            for m in compiled.finditer(line):
                val = m.group(1) if m.groups() else m.group(0)
                if val:
                    matches.append(str(val).strip().strip('"'))
        uniq = sorted(set(matches))
        if len(uniq) == 1:
            return uniq[0]
        # Patterned tools never fall back to another tool's generic banner shape
        # unless explicitly opted into generic_fallback in the catalog spec.
        if len(uniq) > 1 or not spec.get("generic_fallback", False):
            return None

    found = set()
    for line in lines[:40]:
        v = _normalize_line_generic(line)
        if v:
            found.add(v)
    if len(found) == 1:
        return next(iter(found))
    return None


def _probe_commands(exe: Path, tool_id: str, spec: dict) -> list[list[str]]:
    if spec.get("probe_args") is not None:
        return [[str(exe), *[str(a) for a in args]] for args in spec["probe_args"]]
    templates = spec.get("probe") or (
        DEFAULT_PROBE if tool_id != "cl" else [["{exe}"]]
    )
    out = []
    seen = set()
    for tmpl in templates:
        cmd = [str(exe) if tok == "{exe}" else str(tok).replace("{exe}", str(exe)) for tok in tmpl]
        # Shorthand ["--version"] support: prepend executable if needed.
        if cmd and cmd[0] != str(exe) and Path(cmd[0]).name.lower() in ("--version", "-version", "version"):
            cmd = [str(exe)] + cmd
        key = tuple(cmd)
        if key not in seen:
            seen.add(key)
            out.append(cmd)
    return out


def _decode(out) -> str:
    if out is None:
        return ""
    if isinstance(out, bytes):
        return out.decode("utf-8", errors="replace")
    return str(out)


REBOL_WINDOWS_PROBE_SUPPRESSED_REASON = (
    "REBOL_PROBE_SUPPRESSED_WINDOWS: direct Windows REBOL version probe suppressed "
    "by incident quarantine (REBOL stdio host dialog risk on version probes); version unavailable"
)


def _is_rebol_probe_token(value) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    name = text.replace("\\", "/").rsplit("/", 1)[-1].lower()
    stem = name
    for ext in (".exe", ".com", ".bat", ".cmd"):
        if stem.endswith(ext):
            stem = stem[:-len(ext)]
            break
    return stem.startswith("rebol") or stem == "r3"


def probe_version(resolution, target, env: dict, catalog, timeout: float = 5.0,
                  runner=None) -> VersionObservation:
    """Probe exact normalized version using non-interactive probe flags only."""
    if isinstance(resolution, ToolResolution):
        exe = resolution.executable
        tool_id = _canonical_tool(resolution.tool_id, catalog) or resolution.tool_id
    elif resolution is not None and hasattr(resolution, "executable"):
        exe = resolution.executable
        tool_id = _canonical_tool(getattr(resolution, "tool_id", None), catalog) or getattr(resolution, "tool_id", None)
    else:
        exe = Path(resolution) if resolution is not None else None
        tool_id = _canonical_tool(Path(exe).stem if exe is not None else None, catalog)

    if exe is not None:
        exe = Path(exe)
    if sys.platform.startswith("win"):
        extra_tool_id = getattr(resolution, "tool_id", None)
        raw_direct = resolution if isinstance(resolution, (str, Path)) else None
        if any(_is_rebol_probe_token(v) for v in (exe, tool_id, extra_tool_id, raw_direct)):
            return VersionObservation(
                tool_id=tool_id or "rebol",
                resolved_executable=exe if isinstance(exe, Path) else None,
                version=None,
                status="unavailable",
                command=None,
                reason=REBOL_WINDOWS_PROBE_SUPPRESSED_REASON,
            )
    if exe is None or (runner is None and not exe.is_file()):
        return VersionObservation(tool_id or "unknown", exe, None, "unavailable", None, "executable not found")

    canonical = tool_id or exe.stem
    spec = catalog.spec(canonical) if catalog is not None else {}
    allow_nonzero = bool(spec.get("allow_nonzero_probe")) or canonical == "cl"
    proc_env = clean_probe_env(env if env is not None else {})
    commands = _probe_commands(exe, canonical, spec)
    last_reason = "version probe produced no recognizable exact version"

    for cmd in commands:
        try:
            if runner is not None:
                proc = runner(cmd, cwd=str(Path.cwd()), env=proc_env, timeout=timeout)
            else:
                proc = subprocess.run(
                    cmd, cwd=str(Path.cwd()), env=proc_env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=timeout, shell=False,
                )
        except subprocess.TimeoutExpired:
            last_reason = f"timed out after {timeout:g}s"
            continue
        except OSError as exc:
            last_reason = f"OSError: {exc}"
            continue
        except Exception as exc:  # pragma: no cover - defensive for custom runners
            last_reason = f"{type(exc).__name__}: {exc}"
            continue

        rc = getattr(proc, "returncode", 1)
        text = _decode(getattr(proc, "stdout", b"")) + "\n" + _decode(getattr(proc, "stderr", b""))
        version = normalize_version(text, canonical, catalog)
        ok_rc = (rc == 0) or (allow_nonzero and version is not None)
        if version is not None and ok_rc:
            return VersionObservation(canonical, exe, version, "passed", tuple(cmd), None)
        if version is None:
            last_reason = f"exit {rc}: unrecognized or ambiguous version output"
        else:
            last_reason = f"exit {rc}: unexpected probe exit status"

    return VersionObservation(canonical, exe, None, "probe_failed", tuple(commands[0]) if commands else None, last_reason)
