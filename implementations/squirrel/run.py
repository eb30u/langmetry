#!/usr/bin/env python3
"""Launcher for the Squirrel Polycalc implementation (E04H3 runtime resolution).

Only bridges process I/O and arguments: Squirrel's ``sq`` CLI passes script
arguments as positional closure parameters and treats ``^``/``%`` through
cmd.exe wrappers, so we write a tiny temporary bootstrap ``.nut`` file that
assigns ``POLY_CLI_ARGS`` (exact string literals) and ``dofile``s ``calc.nut``,
then returns ``calc.nut``'s integer exit code to ``sq``. All calculator logic
lives in ``calc.nut``.

Runtime resolution (SHA-256-pinned double-precision Squirrel 3.1 ``sq-double``):
1. Explicit ``sq-double`` found on ``PATH`` (per-process PATH profile for clean
   sandboxes, where ``sq-double.exe`` is not in ``source_files``): hash-verified;
   a wrong-hash explicit selection fails closed and is never bypassed.
2. Only when NO ``sq-double`` is on ``PATH``: adjacent ``sq-double.exe`` beside
   ``run.py`` (direct checkout manual runs in ``implementations/squirrel``):
   also SHA-256-verified; wrong hash fails closed.
No checkout ancestor walks (``here`` itself only), no binary required in
``source_files``, and never any fallback to bare ``sq`` (float32 ``sq.exe``).
Fails closed with rc=1 and clear stderr when no verified binary is available or
launch fails; platform pin is Windows x64 PE. Stdin/stdout/stderr are inherited
by the child Squirrel process so piped stdin batches stream natively.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECTED_SQ_DOUBLE_SHA256 = "deb36195b7204deabf134b5b03f654096d1db9ce89375d761077b3b475c6d011"
RUNTIME_TOKEN = "sq-double"


def squirrel_literal(text: str) -> str:
    parts: list[str] = ['"']
    for ch in text:
        code = ord(ch)
        if ch == "\\":
            parts.append("\\\\")
        elif ch == '"':
            parts.append('\\"')
        elif 32 <= code <= 126:
            parts.append(ch)
        else:
            for b in ch.encode("utf-8"):
                parts.append(f"\\x{b:02X}")
    parts.append('"')
    return "".join(parts)


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _verified_or_none(p: Path) -> tuple[str | None, str]:
    try:
        rp = Path(p).resolve()
        if not rp.is_file():
            return None, f"not a regular file: {rp}"
        digest = _sha256_file(rp)
        if digest != EXPECTED_SQ_DOUBLE_SHA256:
            return None, f"SHA-256 mismatch at {rp} (expected {EXPECTED_SQ_DOUBLE_SHA256}, got {digest})"
        return str(rp), "ok"
    except OSError as exc:
        return None, f"OSError reading {p}: {exc.strerror or exc}"


def resolve_runtime(path_env: str | None = None, here: Path | None = None) -> tuple[str | None, str]:
    """Resolve hash-pinned sq-double: explicit PATH first, else adjacent run.py dir only."""
    path_str = os.environ.get("PATH", "") if path_env is None else path_env
    if path_str.strip():
        on_path = shutil.which(RUNTIME_TOKEN, path=path_str)
        if on_path:
            path, reason = _verified_or_none(Path(on_path))
            if path is not None:
                return path, "explicit-path:" + reason
            return None, f"explicit sq-double on PATH rejected (fail closed, no local bypass): {reason}"

    adjacent = Path(here).resolve() if here is not None else Path(__file__).resolve().parent
    local = adjacent / "sq-double.exe"
    if local.is_file():
        path, reason = _verified_or_none(local)
        if path is not None:
            return path, "adjacent:ok"
        return None, f"adjacent sq-double.exe rejected (fail closed): {reason}"

    return None, "no sq-double on PATH and no adjacent sq-double.exe (float32 sq fallback prohibited)"


def find_interpreter(path_env: str | None = None, here: Path | None = None) -> str | None:
    """Compatibility helper: return verified sq-double path or None (fail closed)."""
    path, _ = resolve_runtime(path_env=path_env, here=here)
    return path


def main() -> int:
    here = Path(__file__).resolve().parent
    script = here / "calc.nut"
    if not sys.platform.startswith("win"):
        sys.stderr.write(
            "Error: runtime pin is Windows x64 sq-double.exe; non-Windows execution is not enabled by this pin (no float32 fallback)\n"
        )
        return 1

    exe, reason = resolve_runtime(here=here)
    if exe is None:
        sys.stderr.write(f"Error: verified sq-double.exe unavailable ({reason})\n")
        return 1

    calc_path = str(script).replace("\\", "/")
    args_lit = ", ".join(squirrel_literal(a) for a in sys.argv[1:])
    bootstrap = (
        f"POLY_CLI_ARGS <- [{args_lit}];\n"
        f"return dofile({squirrel_literal(calc_path)}, false);\n"
    )

    fd, tmp_name = tempfile.mkstemp(prefix="polycalc_sq_", suffix=".nut")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="ascii", newline="\n") as fh:
            fh.write(bootstrap)
        try:
            return subprocess.call([exe, str(tmp_path)])
        except OSError as exc:
            sys.stderr.write(f"Error: failed to launch verified sq-double.exe: {exc.strerror or exc}\n")
            return 1
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
