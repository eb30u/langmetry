"""Target detection, portable command/tool resolution, pins and requirements.

Security & provenance invariants:
- Bare and placeholder lookup use supplied ``env`` PATH (never parent ``os.environ`` implicitly).
- ``source == "cache"`` commands/tools come ONLY from verified cache entries whose receipt
  inventory and declared executables are hash-verified and contained inside the cache.
- ``version`` on resolution objects is never populated with an unprobed lock pin; pins live
  in ``expected_version``. Use ``probe_version`` / ``check(..., probe=True)`` to observe versions.
"""
from __future__ import annotations

import os
import platform
import re
import stat
from pathlib import Path

from .catalog import validate_manifest_extensions
from .model import (
    Diagnostic,
    ResolvedCommand,
    Target,
    ToolResolution,
    ToolchainError,
    build_policy_env,
    clean_probe_env,
    env_get,
)
from .version import normalize_version, probe_version

WIN_EXEC_EXTS = (".exe", ".com", ".bat", ".cmd")
SHELL_WRAPPERS = {"cmd", "cmd.exe", "sh", "sh.exe", "bash", "bash.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe"}
TOOL_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def detect_target(system=None, machine=None, release=None, env=None,
                  execution_environment=None) -> Target:
    system = system or platform.system()
    machine = (machine or platform.machine()).lower()
    release = (release if release is not None else platform.release()) or ""
    env = env if env is not None else os.environ

    s_low = system.lower()
    if s_low.startswith("win") or s_low in ("mingw", "msys", "cygwin"):
        os_name = "windows"
    elif "linux" in s_low:
        os_name = "linux"
    elif s_low in ("darwin", "macos", "macosx"):
        os_name = "macos"
    else:
        raise ToolchainError(Diagnostic("TARGET_UNSUPPORTED", "error", f"unsupported operating system {system!r}"))

    arch_map = {
        "amd64": "x86_64", "x86_64": "x86_64", "x64": "x86_64",
        "arm64": "arm64", "aarch64": "arm64",
    }
    arch = arch_map.get(machine)
    if arch is None:
        raise ToolchainError(Diagnostic("TARGET_UNSUPPORTED", "error", f"unsupported machine architecture {machine!r}"))

    if execution_environment:
        environment = str(execution_environment).lower()
    elif env_get(env, "POLYCALC_EXEC_ENV"):
        environment = env_get(env, "POLYCALC_EXEC_ENV").lower()
    else:
        rel_low = release.lower()
        is_wsl = bool(env_get(env, "WSL_DISTRO_NAME") or env_get(env, "WSL_INTEROP")) or (
            os_name == "linux" and ("microsoft" in rel_low or "wsl" in rel_low)
        )
        environment = "wsl2" if is_wsl else "native"
    return Target(os_name, arch, environment)


def _path_dirs(env: dict, target: Target) -> list[str]:
    """Split PATH by target OS separator (';' on Windows, ':' on POSIX) regardless of host OS.

    When cross-simulating POSIX targets from Windows temp paths like ``C:\\...``, keep
    drive-letter colons attached to a following slash/backslash segment instead of splitting.
    """
    raw = env_get(env, "PATH") or ""
    sep = ";" if target.os == "windows" else ":"
    raw_parts = [p for p in raw.split(sep) if p]
    if target.os == "windows":
        return raw_parts
    merged: list[str] = []
    i = 0
    while i < len(raw_parts):
        part = raw_parts[i]
        if re.fullmatch(r"[A-Za-z]", part) and i + 1 < len(raw_parts) and raw_parts[i + 1].startswith(("\\", "/")):
            merged.append(f"{part}:{raw_parts[i + 1]}")
            i += 2
        else:
            merged.append(part)
            i += 1
    return merged


def _pathext_variants(env: dict, target: Target) -> list[str]:
    if target.os != "windows":
        return []
    raw = env_get(env, "PATHEXT") or ".COM;.EXE;.BAT;.CMD"
    out = []
    for ext in raw.split(";"):
        ext = ext.strip().lower()
        if ext and ext not in out:
            out.append(ext)
    return out


def _has_shebang(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(2) == b"#!"
    except OSError:
        return False


def _has_elf_magic(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(4) == b"\x7fELF"
    except OSError:
        return False


def _is_posix_executable(path: Path, st=None) -> bool:
    if st is None:
        st = os.stat(path)
    if os.name == "posix":
        return bool(st.st_mode & 0o111) and os.access(path, os.X_OK)
    # Cross-target simulation on non-POSIX hosts cannot read NTFS POSIX mode bits;
    # accept executable header formats (ELF or shebang) or explicit x bits.
    return bool(st.st_mode & 0o111) or _has_shebang(path) or _has_elf_magic(path)


def _check_candidate(path: Path, target: Target) -> tuple[bool, str | None, str | None]:
    """Return (ok, diagnostic_code, reason). Never raises OSError."""
    try:
        st_l = os.lstat(path)
        if stat.S_ISDIR(st_l.st_mode):
            return False, "NOT_EXECUTABLE", "path is a directory"
        reparse = bool(getattr(st_l, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)
        # Following stat: broken symlinks/reparse points raise OSError here and are caught below.
        st = os.stat(path)
        if not stat.S_ISREG(st.st_mode):
            return False, "NOT_EXECUTABLE", "path is not a regular file"
        if target.os == "windows":
            ext = path.suffix.lower()
            if ext not in WIN_EXEC_EXTS:
                return False, "NOT_EXECUTABLE", f"not a Windows executable ({path.suffix or 'no extension'})"
            # App Execution Alias stubs (0-byte reparse points or 0-byte .exe) fail with rc=9009.
            if st.st_size == 0 and (reparse or ext in (".exe", ".com")):
                return False, "BROKEN_LAUNCHER_STUB", f"zero-length launcher/reparse stub: {path}"
            return True, None, None
        if _is_posix_executable(path, st):
            return True, None, None
        return False, "NOT_EXECUTABLE", "POSIX execute permission missing"
    except OSError as exc:
        return False, "NOT_EXECUTABLE", f"cannot stat or access path: {type(exc).__name__}: {exc}"


def _safe_abspath(p: Path) -> Path:
    try:
        return p.resolve()
    except OSError:
        return Path(os.path.abspath(str(p)))


def _lock_entry_for_tool(lock, catalog, *keys) -> tuple[str | None, dict]:
    lock_tools = lock.tools if hasattr(lock, "tools") else (lock.get("tools", {}) if isinstance(lock, dict) else {})
    candidates = []
    for k in keys:
        if not k or not isinstance(k, str):
            continue
        c = catalog.canonical(k) if catalog is not None else None
        for cand in (k, c):
            if cand and cand not in candidates:
                candidates.append(cand)
    for cand in candidates:
        if cand in lock_tools and isinstance(lock_tools[cand], dict):
            return cand, lock_tools[cand]
    lowered = {k.lower(): k for k in lock_tools}
    for cand in candidates:
        real = lowered.get(cand.lower())
        if real is not None and isinstance(lock_tools[real], dict):
            return real, lock_tools[real]
    return None, {}


def _pick_executable_rel(tool_id: str, token: str | None, exe_map: dict) -> str | None:
    if not isinstance(exe_map, dict) or not exe_map:
        return None
    # Exact key matches first.
    for key in (tool_id, token):
        if key and key in exe_map:
            return str(exe_map[key])
    low_map = {str(k).lower(): str(v) for k, v in exe_map.items()}
    for key in (tool_id, token):
        if key and str(key).lower() in low_map:
            return low_map[str(key).lower()]
    # Stem match against mapped path stems (e.g. token "gxx" -> "bin/gxx.exe").
    stems = []
    for k in (tool_id, token):
        if k:
            base = Path(str(k).replace("\\", "/")).name.lower()
            stem = base[:-4] if base.endswith(".exe") else base
            if stem and stem not in stems:
                stems.append(stem)
    for st in stems:
        for _k, v in exe_map.items():
            v_base = Path(str(v).replace("\\", "/")).name.lower()
            v_stem = v_base[:-4] if v_base.endswith(".exe") else v_base
            if v_stem == st:
                return str(v)
    if len(exe_map) == 1:
        return str(next(iter(exe_map.values())))
    return None


def _expand_placeholders(argv: list[str], target: Target, lock, catalog, env, tool_paths, cache_dir) -> tuple[list[str] | None, Diagnostic | None]:
    from .cache import find_cached_install

    tool_paths = tool_paths or {}
    ref_roots: dict[str, Path] = {}
    for tok in argv:
        if "{tool:" not in tok and "tool:" not in tok:
            continue
        cleaned = re.sub(r"\{tool:[^}]*\}", "", tok)
        if "{tool:" in cleaned:
            return None, Diagnostic("PLACEHOLDER_INVALID", "error", f"malformed or unclosed tool placeholder in argument {tok!r}")
        refs = re.findall(r"\{tool:([^}]*)\}", tok)
        for ref in refs:
            if ref in ref_roots:
                continue
            if not TOOL_REF_RE.fullmatch(ref) or ref in (".", ".."):
                return None, Diagnostic("PLACEHOLDER_INVALID", "error", f"invalid tool placeholder reference {ref!r}")
            mapped_root: Path | None = None
            if ref in tool_paths:
                mapped_root = Path(tool_paths[ref])
            else:
                for k, v in tool_paths.items():
                    if k.lower() == ref.lower():
                        mapped_root = Path(v)
                        break
            if mapped_root is None and lock is not None:
                _key, entry = _lock_entry_for_tool(lock, catalog, ref)
                pin = entry.get("version")
                sha = entry.get("sha256")
                if pin and sha:
                    lk = catalog.canonical(ref) if catalog is not None else None
                    cache_tool = lk or ref
                    # Match the key actually present in lock if keys differ by case/alias.
                    lock_tools = lock.tools if hasattr(lock, "tools") else {}
                    actual_key = next((k for k in (lk, ref, _key) if k in lock_tools), cache_tool)
                    found = find_cached_install(
                        cache_dir, actual_key, target.target_id, pin, entry,
                        verify_files=True, environment=target.environment, token=ref,
                    )
                    if found is not None:
                        mapped_root = Path(found[0])
            if mapped_root is None:
                return None, Diagnostic(
                    "TOOL_PLACEHOLDER_UNRESOLVED", "error",
                    f"tool placeholder {{tool:{ref}}} has no verified cache root or explicit tool_paths entry", tool=ref,
                )
            ref_roots[ref] = mapped_root

    expanded = list(argv)
    for i, tok in enumerate(expanded):
        if "{tool:" not in tok:
            continue
        new_tok = tok
        for ref, root in ref_roots.items():
            new_tok = new_tok.replace(f"{{tool:{ref}}}", str(root))
        expanded[i] = new_tok
        # Containment and existence of the referenced target path (file or directory).
        try:
            root_resolved = next(r.resolve() for r in ref_roots.values() if new_tok.startswith(str(r)))
            p_resolved = Path(new_tok).resolve()
            if not p_resolved.is_relative_to(root_resolved):
                return None, Diagnostic("TOOL_PLACEHOLDER_ESCAPE", "error", f"placeholder path escapes tool root: {new_tok!r}")
        except StopIteration:
            pass
        except OSError:
            return None, Diagnostic("TOOL_PLACEHOLDER_UNRESOLVED", "error", f"cannot resolve placeholder path: {new_tok!r}")
        try:
            exists = Path(new_tok).exists()
        except OSError:
            exists = False
        if not exists:
            return None, Diagnostic(
                "TOOL_PLACEHOLDER_TARGET_MISSING", "error",
                f"placeholder target path does not exist: {new_tok}", searched=(new_tok,),
            )
    return expanded, None


def resolve_command(argv, cwd, target: Target, env=None, lock=None, catalog=None,
                    search_roots=(), tool_paths=None, cache_dir=None) -> ResolvedCommand:
    cwd = Path(cwd)
    env = env if env is not None else os.environ

    if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(a, str) and a != "" for a in argv):
        return ResolvedCommand([], None, "invalid", rejections=[Diagnostic(
            "COMMAND_SHAPE_INVALID", "error", "command must be a non-empty list of non-empty strings"
        )])

    expanded, ph_err = _expand_placeholders(list(argv), target, lock, catalog, env, tool_paths, cache_dir)
    if ph_err is not None or expanded is None:
        return ResolvedCommand([], None, "unresolved", rejections=[ph_err] if ph_err else [])

    first = expanded[0]
    rejections: list[Diagnostic] = []
    searched: list[str] = []

    is_path_token = ("/" in first or "\\" in first or first.startswith(".") or re.match(r"^[A-Za-z]:", first))
    if is_path_token:
        base = Path(first)
        if not base.is_absolute():
            base = cwd / base
        names = [base]
        if target.os == "windows" and base.suffix == "":
            names.extend(Path(str(base) + ext) for ext in _pathext_variants(env, target))
        for cand in names:
            ok, code, reason = _check_candidate(cand, target)
            if ok:
                resolved = _safe_abspath(cand)
                tool_id = catalog.canonical(cand.stem) if catalog is not None else None
                return ResolvedCommand([str(resolved)] + expanded[1:], resolved, "local", tool_id, rejections=rejections)
            if code:
                rejections.append(Diagnostic(code, "error", f"{cand}: {reason}"))
            searched.append(str(cand))
        rejections.append(Diagnostic(
            "EXECUTABLE_NOT_FOUND", "error", f"command executable not found: {first}",
            searched=tuple(searched[-20:]),
        ))
        return ResolvedCommand([], None, "missing", rejections=rejections)

    # Bare command token.
    lock_key, lock_entry = _lock_entry_for_tool(lock, catalog, first) if lock is not None else (None, {})
    lock_pin = lock_entry.get("version") if lock_entry else None

    # 1. Verified lock/cache install (full receipt verification inside find_cached_install).
    if lock_entry and lock_entry.get("version") and lock_entry.get("sha256") and lock_key:
        from .cache import find_cached_install
        found = find_cached_install(
            cache_dir, lock_key, target.target_id, lock_entry["version"], lock_entry,
            verify_files=True, environment=target.environment, token=first,
        )
        if found is not None:
            dest, exe_rel = found
            exe_path = (dest / exe_rel)
            try:
                resolved = _safe_abspath(exe_path)
            except OSError as exc:
                rejections.append(Diagnostic("CHECKSUM_MISMATCH", "error", f"cannot hash cached executable: {exc}"))
            else:
                res = ResolvedCommand(
                    [str(resolved)] + expanded[1:], resolved, "cache",
                    tool_id=lock_key, version=None, rejections=rejections, expected_version=lock_pin,
                )
                return res

    # 2. Explicit search_roots, local cwd binary-ext artifacts, then supplied PATH.
    dirs: list[tuple[Path, str]] = []
    for sr in search_roots:
        p = Path(sr)
        dirs.append((p, "search_root"))
        dirs.append((p / "bin", "search_root"))
    if Path(first).suffix.lower() in WIN_EXEC_EXTS:
        dirs.append((cwd, "local"))
    for d in _path_dirs(env, target):
        dirs.append((Path(d), "path"))

    names = _token_names(first, target, env)
    exe_map = lock_entry.get("executables") or {} if lock_entry else {}
    mapped_rel = _pick_executable_rel(lock_key or first, first, exe_map) if exe_map else None
    if mapped_rel:
        mname = Path(mapped_rel.replace("\\", "/")).name
        if mname not in names:
            names.append(mname)
    for rel_val in list(exe_map.values()) if isinstance(exe_map, dict) else []:
        vname = Path(str(rel_val).replace("\\", "/")).name
        if vname and vname not in names and vname.lower().startswith(first.lower()[:3]):
            names.append(vname)

    for directory, label in dirs:
        for name in names:
            cand = directory / name
            ok, code, reason = _check_candidate(cand, target)
            if ok:
                resolved = _safe_abspath(cand)
                tool_id = (catalog.canonical(first) if catalog is not None else None) or lock_key
                return ResolvedCommand(
                    [str(resolved)] + expanded[1:], resolved, label, tool_id,
                    version=None, rejections=rejections, expected_version=lock_pin,
                )
            if code:
                rejections.append(Diagnostic(code, "error", f"{cand}: {reason}"))
            if len(searched) < 40:
                searched.append(str(cand))

    rejections.append(Diagnostic(
        "EXECUTABLE_NOT_FOUND", "error", f"tool executable not found on supplied PATH/roots: {first}",
        searched=tuple(searched[-20:]),
    ))
    return ResolvedCommand([], None, "missing", rejections=rejections)


def _token_names(name: str, target: Target, env: dict) -> list[str]:
    p = Path(name)
    has_exec_ext = p.suffix.lower() in WIN_EXEC_EXTS
    names = [name]
    if target.os == "windows" and not has_exec_ext:
        for ext in _pathext_variants(env, target):
            names.append(name + ext)
    return names


def _alts(value) -> list[list[str]]:
    if not value or not isinstance(value, list):
        return []
    if value and isinstance(value[0], str):
        return [list(value)]
    return [list(a) for a in value if isinstance(a, list) and a]


def select_alternative(meta: dict, field: str, cwd, target: Target, env=None, lock=None,
                       catalog=None, search_roots=(), tool_paths=None, cache_dir=None) -> ResolvedCommand:
    if field not in ("run", "build"):
        raise ValueError("field must be 'run' or 'build'")
    plats = meta.get("platforms") if isinstance(meta.get("platforms"), dict) else {}
    groups = []
    exact = plats.get(target.target_id)
    if isinstance(exact, dict):
        groups.append(exact.get(field))
    any_plat = plats.get("any")
    if isinstance(any_plat, dict):
        groups.append(any_plat.get(field))
    groups.append(meta.get(field))

    alternatives: list[list[str]] = []
    for group in groups:
        alternatives.extend(_alts(group))

    rejections: list[Diagnostic] = []
    for alt in alternatives:
        tok = alt[0]
        if target.os != "windows" and tok.lower() in ("cmd", "cmd.exe"):
            rejections.append(Diagnostic(
                "PLATFORM_MISMATCH", "error", f"{tok} is Windows-only, target is {target.os}", tool=tok,
            ))
            continue
        res = resolve_command(
            alt, cwd, target, env=env, lock=lock, catalog=catalog,
            search_roots=search_roots, tool_paths=tool_paths, cache_dir=cache_dir,
        )
        if res.ok:
            res.rejections = rejections + list(res.rejections)
            return res
        rejections.extend(res.rejections)
        if not res.rejections:
            rejections.append(Diagnostic("EXECUTABLE_NOT_FOUND", "error", f"alternative unavailable: {tok}"))
    return ResolvedCommand([], None, "none", rejections=rejections)


def pick_command(alternatives, cwd, target: Target, field: str = "run", env=None, **kw) -> list[str] | None:
    meta = alternatives if isinstance(alternatives, dict) else {field: alternatives}
    res = select_alternative(meta, field, cwd, target, env=env, **kw)
    return list(res.argv) if res.ok else None


def resolve_tool(token, target: Target, lock, catalog, env=None, search_roots=(),
                 cache_dir=None) -> ToolResolution:
    from .cache import find_cached_install, sha256_file

    env = env if env is not None else os.environ
    canonical = catalog.canonical(token) if catalog is not None else None
    tool_id = canonical or str(token)
    diags: list[Diagnostic] = []
    if canonical is None and catalog is not None:
        diags.append(Diagnostic(
            "TOOL_UNMAPPED", "warning", f"tool token {token!r} not mapped in catalog", tool=str(token),
        ))
    lock_key, entry = _lock_entry_for_tool(lock, catalog, tool_id, token)
    pin = entry.get("version")

    if entry.get("version") and entry.get("sha256"):
        found = find_cached_install(
            cache_dir, lock_key, target.target_id, entry["version"], entry,
            verify_files=True, environment=target.environment, token=tool_id,
        )
        if found is not None:
            dest, exe_rel = found
            exe_path = dest / exe_rel
            try:
                exe_sha = sha256_file(exe_path)
            except OSError:
                exe_sha = None
            return ToolResolution(
                tool_id, None, exe_path, "cache", exe_sha, diags,
                expected_version=pin, archive_sha256=entry.get("sha256"),
            )

    res = resolve_command([str(token)], Path.cwd(), target, env=env, lock=None, catalog=catalog, search_roots=search_roots)
    if not res.ok:
        exe_map = entry.get("executables") or {}
        if isinstance(exe_map, dict):
            # Try EVERY mapped executable basename (no premature break).
            for rel in exe_map.values():
                base_name = Path(str(rel).replace("\\", "/")).name
                if not base_name or base_name.lower() == str(token).lower():
                    continue
                r2 = resolve_command([base_name], Path.cwd(), target, env=env, lock=None, catalog=catalog, search_roots=search_roots)
                if r2.ok:
                    res = r2
                    break

    if res.ok:
        return ToolResolution(tool_id, None, res.executable, res.source, None, diags, expected_version=pin)

    diags.append(Diagnostic(
        "TOOL_NOT_FOUND", "error", f"tool {tool_id!r} not found in verified cache, search roots or PATH",
        tool=tool_id, expected=pin, searched=tuple(res.rejections[-1].searched) if res.rejections else (),
    ))
    return ToolResolution(tool_id, None, None, "missing", None, diags, expected_version=pin)


def verify_pins(pins_or_meta: dict, observed_versions: dict, catalog=None, lock=None,
                stage: str = "check", include_lock_for=None) -> list[Diagnostic]:
    """Verify exact normalized version pins.

    When ``lock`` is supplied, lock pins are merged ONLY for tools explicitly named in
    ``pins_or_meta`` or listed in ``include_lock_for`` (never unrelated lock tools).
    """
    if not isinstance(pins_or_meta, dict):
        return [Diagnostic("INVALID_PIN", "error", "pins must be a mapping")]
    if "toolchain_pins" in pins_or_meta or "run" in pins_or_meta or "build" in pins_or_meta:
        raw_pins = dict(pins_or_meta.get("toolchain_pins") or {})
    else:
        raw_pins = dict(pins_or_meta)

    def canon(k):
        return (catalog.canonical(k) or k) if catalog is not None else k

    merged: dict[str, object] = {}
    for k, v in raw_pins.items():
        merged[canon(k)] = v

    if lock is not None and hasattr(lock, "pins"):
        wanted = {canon(k) for k in merged}
        for k in (include_lock_for or []):
            wanted.add(canon(k))
        for lk, lv in lock.pins.items():
            cl = canon(lk)
            if cl in wanted and cl not in merged:
                merged[cl] = lv

    obs_norm_keys = {}
    for k, v in (observed_versions or {}).items():
        obs_norm_keys[canon(k)] = v

    diags: list[Diagnostic] = []
    for tool, expected in merged.items():
        exp_norm = normalize_version(str(expected), tool, catalog) if expected is not None else None
        obs_raw = obs_norm_keys.get(tool)
        obs_norm = normalize_version(str(obs_raw), tool, catalog) if obs_raw is not None else None
        if exp_norm is not None and obs_norm is not None and exp_norm == obs_norm:
            continue
        diags.append(Diagnostic(
            "PIN_MISMATCH", "error",
            f"tool pin mismatch for {tool} at {stage}: expected {exp_norm or expected!r}, observed {obs_norm if obs_norm is not None else obs_raw!r}",
            tool=tool, expected=str(exp_norm or expected) if expected is not None else None,
            observed=str(obs_norm if obs_norm is not None else obs_raw) if (obs_norm is not None or obs_raw is not None) else None,
            hint=f"stage={stage}; exact version pin required (no substring matching)",
        ))
    return diags


def _dedupe_diags(diags: list[Diagnostic]) -> list[Diagnostic]:
    out = []
    seen = set()
    for d in diags:
        key = (d.code, d.message, d.tool, d.expected, d.observed, d.severity)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def effective_platform_view(meta: dict, target: Target) -> dict:
    plats = meta.get("platforms") if isinstance(meta.get("platforms"), dict) else {}
    exact = plats.get(target.target_id) if isinstance(plats.get(target.target_id), dict) else {}
    any_p = plats.get("any") if isinstance(plats.get("any"), dict) else {}

    tc = meta.get("toolchain") or []
    for entry in (exact, any_p):
        if entry.get("toolchain") is not None:
            tc = entry.get("toolchain")
            break

    pins = {}
    for src in (meta.get("toolchain_pins"), any_p.get("toolchain_pins"), exact.get("toolchain_pins")):
        if isinstance(src, dict):
            pins.update(src)

    req_env = []
    for src in (meta.get("required_env"), any_p.get("required_env"), exact.get("required_env")):
        if isinstance(src, list):
            for item in src:
                if isinstance(item, str) and item not in req_env:
                    req_env.append(item)

    return {"toolchain": tc if isinstance(tc, list) else [], "toolchain_pins": pins, "required_env": req_env}


def check_requirements(meta: dict, target: Target, lock, catalog, env=None, cwd=None,
                       cache_dir=None, probe: bool = False, runner=None) -> list[Diagnostic]:
    env = dict(env) if env is not None else os.environ.copy()
    cwd = Path(cwd) if cwd is not None else Path.cwd()
    diags: list[Diagnostic] = []

    diags.extend(d for d in validate_manifest_extensions(meta) if d.severity == "error")

    view = effective_platform_view(meta, target)
    tc_tokens = [str(t) for t in view["toolchain"] if isinstance(t, str)]
    canonical_tc: list[str] = []
    for t in tc_tokens:
        cid = (catalog.canonical(t) or t) if catalog is not None else t
        if cid not in canonical_tc:
            canonical_tc.append(cid)

    for t in tc_tokens:
        if catalog is not None and catalog.canonical(t) is None:
            diags.append(Diagnostic("TOOL_UNMAPPED", "warning", f"toolchain token {t!r} not in catalog", tool=t))

    declared_ids = set(canonical_tc)
    all_alt_cmds: list[list[str]] = []
    for field in ("run", "build"):
        all_alt_cmds.extend(_alts(meta.get(field)))
        plats = meta.get("platforms") if isinstance(meta.get("platforms"), dict) else {}
        for pentry in plats.values():
            if isinstance(pentry, dict):
                all_alt_cmds.extend(_alts(pentry.get(field)))
    for cmd in all_alt_cmds:
        tok = cmd[0]
        if "/" not in tok and "\\" not in tok:
            cid = (catalog.canonical(tok) or tok) if catalog is not None else tok
            declared_ids.add(cid)

    pins = view["toolchain_pins"]
    manifest_pin_ids: list[str] = []
    if isinstance(pins, dict):
        for k, pin in pins.items():
            cid = (catalog.canonical(k) or k) if catalog is not None else k
            if cid not in manifest_pin_ids:
                manifest_pin_ids.append(cid)
            if cid not in declared_ids and k not in declared_ids:
                diags.append(Diagnostic(
                    "PIN_TOOL_UNDECLARED", "error",
                    f"pin declared for tool {k!r} not present in toolchain/run/build declarations", tool=k,
                ))
            else:
                comp = meta.get("compiler") or {}
                comp_name = comp.get("name")
                comp_ver = comp.get("version")
                comp_cid = (catalog.canonical(comp_name) or comp_name) if catalog is not None and comp_name else comp_name
                if comp_ver and comp_cid and comp_cid == cid:
                    nv_comp = normalize_version(str(comp_ver), cid, catalog)
                    nv_pin = normalize_version(str(pin), cid, catalog)
                    if nv_comp and nv_pin and nv_comp != nv_pin:
                        diags.append(Diagnostic(
                            "PIN_MISMATCH", "error",
                            f"compiler.version ({nv_comp}) conflicts with toolchain_pins ({nv_pin})",
                            tool=cid, expected=nv_pin, observed=nv_comp,
                        ))

    # Catalog tool required_env over effective (platform-aware) toolchain.
    env_checks: list[tuple[str | None, str]] = []
    for t in canonical_tc:
        spec = catalog.spec(t) if catalog is not None else {}
        for var in spec.get("required_env", []) or []:
            env_checks.append((t, var))
    # Manifest/platform/catalog manifest-level required_env (e.g. wrapper run.py os.environ['FAN_HOME']).
    manifest_reqs = catalog.requirements_for_manifest(meta.get("slug")) if catalog is not None and hasattr(catalog, "requirements_for_manifest") else {}
    extra_env_vars = list(view["required_env"]) + list(manifest_reqs.get("required_env", []) or [])
    for var in extra_env_vars:
        env_checks.append((None, var))
    for tool_label, var in env_checks:
        if not ENV_NAME_RE.fullmatch(str(var)):
            continue
        if not env_get(env, var):
            diags.append(Diagnostic(
                "ENV_REQUIRED_MISSING", "error",
                f"required environment variable {var} is not set" + (f" for {tool_label}" if tool_label else ""),
                tool=tool_label, expected=var,
            ))

    for dep in meta.get("dependencies", []) or []:
        if isinstance(dep, str):
            diags.append(Diagnostic(
                "DEP_UNPINNED", "warning", f"package dependency {dep!r} has no version lock",
                hint="record pinned version/checksum in a lock file; package scripts are never auto-executed",
            ))
        elif isinstance(dep, dict) and not dep.get("version"):
            diags.append(Diagnostic("DEP_UNPINNED", "warning", f"dependency {dep.get('name', '?')!r} unpinned"))

    used_ids = set()
    for cmd in all_alt_cmds:
        tok = cmd[0]
        if "/" not in tok and "\\" not in tok:
            used_ids.add((catalog.canonical(tok) or tok) if catalog is not None else tok)
    for t in canonical_tc:
        if t not in used_ids and t not in SHELL_WRAPPERS:
            diags.append(Diagnostic("TOOLCHAIN_UNUSED", "info", f"toolchain entry {t!r} is not a run/build command", tool=t))

    # Availability of run/build commands on this target (with cache_dir forwarded).
    for field in ("run", "build"):
        if field == "build" and not meta.get("build"):
            # Also honor platform-specific build override when top-level build is None.
            plats = meta.get("platforms") if isinstance(meta.get("platforms"), dict) else {}
            has_plat_build = any(isinstance(v, dict) and v.get("build") for v in plats.values())
            if not has_plat_build:
                continue
        sel = select_alternative(meta, field, cwd, target, env=env, lock=lock, catalog=catalog, cache_dir=cache_dir)
        if not sel.ok:
            diags.append(Diagnostic(
                "TOOL_NOT_FOUND", "error",
                f"{field} command unavailable for target {target.target_id}: no alternative resolved",
                tool=(tc_tokens[0] if tc_tokens else None),
                searched=tuple(s for r in sel.rejections[-1:] for s in r.searched)[:10],
                hint="; ".join(sorted({d.code for d in sel.rejections})) or "no alternatives declared",
            ))

    # Build subject-scoped expected pins: lock pins for subject tools + manifest/platform pins.
    lock_tools = lock.tools if hasattr(lock, "tools") else (lock.get("tools", {}) if isinstance(lock, dict) else {})
    subject_ids: list[str] = []
    for cid in canonical_tc:
        if cid not in subject_ids:
            subject_ids.append(cid)
    for cid in manifest_pin_ids:
        if cid not in subject_ids:
            subject_ids.append(cid)
    # Include lock-keyed tools explicitly referenced by bare run/build command tokens.
    for cmd in all_alt_cmds:
        tok = cmd[0]
        if "/" not in tok and "\\" not in tok:
            lk, _entry = _lock_entry_for_tool(lock, catalog, tok)
            if lk and lk not in subject_ids:
                subject_ids.append(lk)

    expected_pins: dict[str, object] = {}
    for sid in subject_ids:
        _lk, entry = _lock_entry_for_tool(lock, catalog, sid)
        if entry.get("version"):
            expected_pins[sid] = entry["version"]
    for k, v in (pins.items() if isinstance(pins, dict) else []):
        cid = (catalog.canonical(k) or k) if catalog is not None else k
        expected_pins[cid] = v

    if probe:
        observed: dict[str, object] = {}
        probed_ids: list[str] = []
        for cid in subject_ids:
            # Probe canonical toolchain tools and any tool carrying a pin (skip shell wrappers without pins).
            if cid not in canonical_tc and cid not in expected_pins:
                continue
            if cid in probed_ids:
                continue
            probed_ids.append(cid)
            rt = resolve_tool(cid, target, lock, catalog, env=env, cache_dir=cache_dir)
            if rt.executable is None:
                observed[cid] = None
                if not any(d.code == "TOOL_NOT_FOUND" and d.tool == cid for d in diags):
                    diags.append(Diagnostic("TOOL_NOT_FOUND", "error", f"tool {cid} not found for version probe", tool=cid))
                continue
            obs = probe_version(rt, target, env, catalog, runner=runner)
            if obs.status == "passed":
                observed[cid] = obs.version
            else:
                observed[cid] = None
                diags.append(Diagnostic("PROBE_FAILED", "error", f"version probe failed for {cid}: {obs.reason}", tool=cid))
        diags.extend(verify_pins(expected_pins, observed, catalog=catalog, stage="check"))
    elif expected_pins:
        diags.append(Diagnostic(
            "PIN_UNVERIFIED", "warning",
            f"{len(expected_pins)} toolchain/lock pin(s) apply to this target; run check with probe to verify exact versions",
        ))

    return _dedupe_diags(diags)
