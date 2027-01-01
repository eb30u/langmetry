"""Content-addressed local cache, checksum verification, safe archives, resume and usage.

Security invariants:
- Dry-run never writes to the filesystem or opens network connections.
- Every archive requires an exact sha256 pin and is verified BEFORE extraction.
- Never execute installers, post-install scripts or downloaded code.
- Zip/tar entries are prevalidated (no traversal, absolute/drive paths, ADS ':', DOS device
  names, trailing dots/spaces, case-collisions, symlinks, hardlinks, devices).
- Extraction happens in an isolated staging dir then atomic directory rename.
- Cache identity includes execution environment (e.g. linux-x86_64--wsl2 vs --native) and
  receipt carries environment_id. Verified cache hits always pass full inventory hashing.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import url2pathname

from .model import (
    ROOT,
    SAFE_COMPONENT_RE,
    SCHEMA_VERSION,
    SHA256_RE,
    Diagnostic,
    InstallPlan,
    PrepareReport,
    ToolchainError,
    path_label,
    read_json_file,
    sanitize_url,
    write_json_atomic,
)

MAX_ARCHIVE_MEMBERS = 20000
MAX_ARCHIVE_UNPACKED_BYTES = 4 * 1024**3
ENV_NAME_TAG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
DOS_RESERVED = (
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


def cache_root(env: dict | None = None) -> Path:
    env = env if env is not None else os.environ
    custom = env.get("POLYCALC_TOOLCHAIN_CACHE")
    return Path(custom) if custom else ROOT / ".tools" / "v36"


def _env_tag(environment: str | None) -> str:
    env_name = environment or "native"
    if not ENV_NAME_TAG_RE.fullmatch(env_name):
        raise ToolchainError(Diagnostic("CONFIG_INVALID", "error", f"invalid cache environment tag {env_name!r}"), exit_code=2)
    return env_name


def install_dir(cache_dir: Path, tool: str, version: str, target_id: str, sha256: str,
                environment: str = "native") -> Path:
    env_name = _env_tag(environment)
    return Path(cache_dir) / tool / version / f"{target_id}--{env_name}" / sha256.lower()[:12]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_archive_sha256(path: Path, expected_sha256: str, expected_size: int | None = None) -> str:
    if not isinstance(expected_sha256, str) or not SHA256_RE.fullmatch(expected_sha256):
        raise ToolchainError(Diagnostic(
            "CHECKSUM_INVALID", "error", f"expected sha256 must be 64 hex chars, got {expected_sha256!r}"
        ))
    path = Path(path)
    if not path.is_file():
        raise ToolchainError(Diagnostic(
            "CHECKSUM_MISMATCH", "error", f"archive not found for checksum verification: {path}"
        ))
    expected_lower = expected_sha256.lower()
    if expected_size is not None:
        if not isinstance(expected_size, int) or isinstance(expected_size, bool) or expected_size < 0:
            raise ToolchainError(Diagnostic("CHECKSUM_INVALID", "error", f"invalid expected size {expected_size!r}"))
        actual_size = path.stat().st_size
        if actual_size != expected_size:
            raise ToolchainError(Diagnostic(
                "CHECKSUM_MISMATCH", "error",
                f"archive size mismatch: expected {expected_size} bytes, observed {actual_size} bytes",
                expected=str(expected_size), observed=str(actual_size),
            ))
    digest = sha256_file(path)
    if digest != expected_lower:
        raise ToolchainError(Diagnostic(
            "CHECKSUM_MISMATCH", "error", f"archive sha256 mismatch: expected {expected_lower}, observed {digest}",
            expected=expected_lower, observed=digest,
        ))
    return digest


def _safe_rel_path(raw_name: str, strip_components: int = 0) -> str | None:
    if not isinstance(raw_name, str) or "\x00" in raw_name or not raw_name:
        raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"invalid archive member name {raw_name!r}"))
    if raw_name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", raw_name):
        raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"absolute/drive archive member rejected: {raw_name!r}"))
    norm = raw_name.replace("\\", "/")
    if ":" in norm:  # Reject NTFS Alternate Data Streams anywhere in member paths.
        raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"colon/ADS not allowed in archive member path: {raw_name!r}"))
    parts = [p for p in norm.split("/") if p != "." and p != ""]
    for p in parts:
        if p == ".." or p.rstrip(" .") != p or any(ord(ch) < 32 for ch in p):
            raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"unsafe dot/space/control path segment in {raw_name!r}"))
        stem = p.split(".")[0].upper()
        if stem in DOS_RESERVED:
            raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"Windows reserved device name in {raw_name!r}"))
    if any(p == ".." for p in parts):
        raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"path traversal member rejected: {raw_name!r}"))
    if strip_components > 0:
        if len(parts) <= strip_components:
            return None
        parts = parts[strip_components:]
    if not parts or any(p in ("", "..") for p in parts):
        return None
    rel = PurePosixPath(*parts).as_posix()
    if rel in ("", "."):
        return None
    return rel


def _contained(root: Path, rel: str) -> Path:
    dest = (root / rel).resolve()
    if not dest.is_relative_to(root.resolve()):
        raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"member escapes extraction root: {rel!r}"))
    return dest


def _detect_archive_kind(path: Path, explicit: str | None) -> str:
    if explicit:
        kind = explicit.lower().lstrip(".")
        mapping = {"zip": "zip", "tar": "tar", "tgz": "tar.gz", "tar.gz": "tar.gz", "tar.xz": "tar.xz", "tar.bz2": "tar.bz2"}
        if kind in mapping:
            return mapping[kind]
        raise ToolchainError(Diagnostic("ARCHIVE_UNSUPPORTED", "error", f"unsupported archive type {explicit!r}"))
    low = path.name.lower()
    for suffix, kind in ((".tar.gz", "tar.gz"), (".tgz", "tar.gz"), (".tar.xz", "tar.xz"), (".tar.bz2", "tar.bz2"), (".zip", "zip"), (".tar", "tar")):
        if low.endswith(suffix):
            return kind
    raise ToolchainError(Diagnostic("ARCHIVE_UNSUPPORTED", "error", f"cannot determine archive type of {path.name}"))


def _check_unique_rel(rel: str, seen_casefold: set[str]) -> None:
    key = rel.lower()
    if key in seen_casefold:
        raise ToolchainError(Diagnostic(
            "ARCHIVE_UNSAFE", "error", f"duplicate or case-colliding archive file path: {rel!r}"
        ))
    seen_casefold.add(key)


def _extract_archive(archive_path: Path, out_dir: Path, archive_type: str | None, strip_components: int = 0) -> None:
    kind = _detect_archive_kind(archive_path, archive_type)
    out_dir.mkdir(parents=True, exist_ok=True)
    strip = int(strip_components or 0)
    if strip < 0 or strip > 16:
        raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"invalid strip_components {strip}"))

    if kind == "zip":
        try:
            zf = zipfile.ZipFile(archive_path, "r")
        except zipfile.BadZipFile as exc:
            raise ToolchainError(Diagnostic("ARCHIVE_INVALID", "error", f"corrupt zip archive: {exc}"))
        with zf:
            infos = zf.infolist()
            if len(infos) > MAX_ARCHIVE_MEMBERS:
                raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", "archive exceeds member count limit"))
            total = 0
            planned = []
            seen_files: set[str] = set()
            for info in infos:
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"symlink rejected in zip: {info.filename!r}"))
                ftype = stat.S_IFMT(mode)
                if ftype not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"special file rejected in zip: {info.filename!r}"))
                rel = _safe_rel_path(info.filename, strip)
                if rel is None:
                    continue
                is_dir = (ftype == stat.S_IFDIR or info.is_dir())
                # Never extract archive-controlled root receipt.json over/into cache metadata.
                if not is_dir and rel.lower() == "receipt.json":
                    continue
                if not is_dir:
                    _check_unique_rel(rel, seen_files)
                total += int(info.file_size)
                if total > MAX_ARCHIVE_UNPACKED_BYTES:
                    raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", "archive exceeds unpacked size limit"))
                planned.append((info, rel, is_dir))
            for info, rel, is_dir in planned:
                dest = _contained(out_dir, rel)
                if is_dir:
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 256)
                try:
                    os.chmod(dest, 0o755)
                except OSError:
                    pass
        return

    try:
        tf = tarfile.open(archive_path, mode="r:*")
    except tarfile.TarError as exc:
        raise ToolchainError(Diagnostic("ARCHIVE_INVALID", "error", f"corrupt tar archive: {exc}"))
    with tf:
        members = tf.getmembers()
        if len(members) > MAX_ARCHIVE_MEMBERS:
            raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", "archive exceeds member count limit"))
        total = 0
        planned = []
        seen_files = set()
        for m in members:
            if m.issym() or m.islnk() or m.isdev() or m.isfifo() or not (m.isfile() or m.isdir()):
                raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", f"link or special tar member rejected: {m.name!r}"))
            rel = _safe_rel_path(m.name, strip)
            if rel is None:
                continue
            if m.isfile() and rel.lower() == "receipt.json":
                continue
            if m.isfile():
                _check_unique_rel(rel, seen_files)
            total += int(m.size)
            if total > MAX_ARCHIVE_UNPACKED_BYTES:
                raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", "archive exceeds unpacked size limit"))
            planned.append((m, rel))
        for m, rel in planned:
            dest = _contained(out_dir, rel)
            if m.isdir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            src = tf.extractfile(m)
            if src is None:
                raise ToolchainError(Diagnostic("ARCHIVE_INVALID", "error", f"cannot read tar member {m.name!r}"))
            dest.parent.mkdir(parents=True, exist_ok=True)
            with src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 256)
            try:
                os.chmod(dest, 0o755)
            except OSError:
                pass


def _validate_executables(dest_root: Path, executables) -> dict[str, str]:
    if not executables:
        return {}
    if isinstance(executables, list):
        mapping = {Path(x).stem: str(x) for x in executables if isinstance(x, str)}
    elif isinstance(executables, dict):
        mapping = {str(k): str(v) for k, v in executables.items()}
    else:
        raise ToolchainError(Diagnostic("ARCHIVE_LAYOUT_INVALID", "error", "executables must be object or list"))
    clean = {}
    for name, rel_raw in mapping.items():
        rel = _safe_rel_path(rel_raw, 0)
        if rel is None or rel.lower() == "receipt.json":
            raise ToolchainError(Diagnostic("ARCHIVE_LAYOUT_INVALID", "error", f"invalid executable path {rel_raw!r}"))
        full = _contained(dest_root, rel)
        if not full.is_file():
            raise ToolchainError(Diagnostic(
                "ARCHIVE_LAYOUT_INVALID", "error", f"declared executable {name!r} missing at {rel!r} in archive",
            ))
        clean[name] = rel
    return clean


def verify_cached_install(dest_dir: Path, expected: dict | None = None,
                          verify_files: bool = True) -> tuple[bool, list[Diagnostic]]:
    dest = Path(dest_dir)
    try:
        receipt = read_json_file(dest / "receipt.json", missing_code="RECEIPT_INVALID", exit_code=1)
    except ToolchainError as exc:
        return False, [Diagnostic("RECEIPT_INVALID", "error", exc.diagnostic.message)]

    if expected:
        for key, expected_val in expected.items():
            rkey = "target" if key == "target_id" else key
            if expected_val is not None and receipt.get(rkey) != expected_val:
                return False, [Diagnostic(
                    "RECEIPT_MISMATCH", "error", f"receipt {rkey} mismatch: expected {expected_val!r}, got {receipt.get(rkey)!r}"
                )]

    files = receipt.get("files")
    if not isinstance(files, dict) or not files:
        return False, [Diagnostic("RECEIPT_INVALID", "error", "receipt has no file inventory")]

    diags: list[Diagnostic] = []
    items = files.items()
    if not verify_files:
        exe_rels = set((receipt.get("executables") or {}).values())
        items = [(k, v) for k, v in files.items() if k in exe_rels] if exe_rels else []

    if verify_files:
        # Ensure no untracked extra files or symlinks exist in the cache install directory.
        try:
            on_disk = set()
            for p in dest.rglob("*"):
                if p.is_symlink():
                    rel_s = p.relative_to(dest).as_posix()
                    diags.append(Diagnostic("CHECKSUM_MISMATCH", "error", f"unexpected symlink in cache install: {rel_s}"))
                    continue
                if p.is_file():
                    rel_s = p.relative_to(dest).as_posix()
                    if rel_s.lower() != "receipt.json":
                        on_disk.add(rel_s)
            inv_keys = set(files.keys())
            if on_disk != inv_keys:
                extra = sorted(on_disk - inv_keys)[:5]
                missing = sorted(inv_keys - on_disk)[:5]
                diags.append(Diagnostic(
                    "RECEIPT_MISMATCH", "error",
                    f"cache inventory mismatch (extra={extra}, missing={missing})",
                ))
        except OSError as exc:
            diags.append(Diagnostic("CHECKSUM_MISMATCH", "error", f"cannot walk cache install: {exc}"))

    for rel, info in items:
        try:
            safe_rel = _safe_rel_path(str(rel), 0)
            if safe_rel is None:
                raise ValueError("empty path")
            full = _contained(dest, safe_rel)
        except (ToolchainError, ValueError):
            diags.append(Diagnostic("RECEIPT_INVALID", "error", f"unsafe path recorded in receipt: {rel!r}"))
            continue
        if not full.is_file():
            diags.append(Diagnostic("CHECKSUM_MISMATCH", "error", f"cached file missing: {rel}"))
            continue
        info = info if isinstance(info, dict) else {}
        try:
            if full.stat().st_size != info.get("size") or sha256_file(full) != str(info.get("sha256", "")).lower():
                diags.append(Diagnostic("CHECKSUM_MISMATCH", "error", f"cached file integrity mismatch: {rel}"))
        except OSError as exc:
            diags.append(Diagnostic("CHECKSUM_MISMATCH", "error", f"cannot stat cached file {rel}: {exc}"))

    receipt_exes = receipt.get("executables")
    if receipt_exes is None:
        receipt_exes = {}
    if not isinstance(receipt_exes, dict):
        diags.append(Diagnostic("RECEIPT_INVALID", "error", "receipt executables must be an object"))
        receipt_exes = {}
    for _name, rel in receipt_exes.items():
        try:
            rel_s = _safe_rel_path(str(rel), 0)
            if rel_s is None:
                raise ToolchainError(Diagnostic("RECEIPT_INVALID", "error", "bad rel"))
            full = _contained(dest, rel_s)
            if not full.is_file():
                diags.append(Diagnostic("CHECKSUM_MISMATCH", "error", f"cached executable missing: {rel}"))
        except (ToolchainError, OSError):
            diags.append(Diagnostic("RECEIPT_INVALID", "error", f"unsafe executable path in receipt: {rel}"))

    return (len(diags) == 0), diags


def _choose_rel_for_tool(tool: str, token: str | None, exe_map: dict) -> str | None:
    if not exe_map:
        return None
    for k in (tool, token):
        if k and k in exe_map:
            return str(exe_map[k])
    low = {str(k).lower(): str(v) for k, v in exe_map.items()}
    for k in (tool, token):
        if k and str(k).lower() in low:
            return low[str(k).lower()]
    stems = []
    for k in (tool, token):
        if k:
            b = Path(str(k).replace("\\", "/")).name.lower()
            st = b[:-4] if b.endswith(".exe") else b
            if st and st not in stems:
                stems.append(st)
    for st in stems:
        for _k, v in exe_map.items():
            vb = Path(str(v).replace("\\", "/")).name.lower()
            vst = vb[:-4] if vb.endswith(".exe") else vb
            if vst == st:
                return str(v)
    if len(exe_map) == 1:
        return str(next(iter(exe_map.values())))
    return None


def find_cached_install(cache_dir: Path | None, tool: str, target_id: str, pin: str | None,
                        entry: dict, verify_files: bool = True, environment: str = "native",
                        token: str | None = None):
    """Return (dest_dir, verified_executable_rel) or None.

    Always verifies the FULL receipt inventory and requires lock executables to agree with
    receipt executables; only returns a declared receipt executable contained in dest.
    """
    try:
        env_name = _env_tag(environment)
    except ToolchainError:
        return None
    if not pin or not entry.get("sha256") or not SHA256_RE.fullmatch(str(entry["sha256"])):
        return None
    if not SAFE_COMPONENT_RE.fullmatch(str(tool)) or not SAFE_COMPONENT_RE.fullmatch(str(pin)) or str(pin) in (".", ".."):
        return None
    cache = Path(cache_dir) if cache_dir is not None else cache_root()
    dest = install_dir(cache, tool, pin, target_id, entry["sha256"], environment=env_name)
    try:
        if not dest.resolve().is_relative_to(cache.resolve()):
            return None
    except OSError:
        return None

    env_id = f"{target_id}/{env_name}"
    expected = {
        "tool": tool, "version": pin, "target": target_id,
        "environment_id": env_id, "environment": env_name,
        "sha256": entry["sha256"].lower(),
    }
    ok, _ = verify_cached_install(dest, expected=expected, verify_files=True)
    if not ok:
        return None
    try:
        receipt = read_json_file(dest / "receipt.json", missing_code="RECEIPT_INVALID", exit_code=1)
    except ToolchainError:
        return None
    receipt_exes = receipt.get("executables") or {}
    if not isinstance(receipt_exes, dict) or not receipt_exes:
        return None

    # Validate lock executables against verified receipt executables (key-by-key subset match).
    lock_exes = entry.get("executables")
    if lock_exes is not None:
        if not isinstance(lock_exes, dict):
            return None
        for k, v in lock_exes.items():
            try:
                clean_v = _safe_rel_path(str(v), 0)
            except ToolchainError:
                return None
            if clean_v is None or receipt_exes.get(str(k)) != clean_v:
                return None

    exe_rel = _choose_rel_for_tool(tool, token or tool, lock_exes if lock_exes else receipt_exes)
    if not exe_rel or exe_rel not in receipt_exes.values():
        return None
    try:
        clean_rel = _safe_rel_path(exe_rel, 0)
        if clean_rel is None:
            return None
        full = _contained(dest, clean_rel)
    except ToolchainError:
        return None
    if not full.is_file():
        return None
    return dest, clean_rel


class _SafeHttpsRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlsplit(newurl)
        if parsed.scheme != "https" or parsed.username or parsed.password:
            raise ToolchainError(Diagnostic("URL_INSECURE", "error", f"unsafe redirect target rejected: {newurl}"))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _default_fetcher(url: str, dest_part: Path, max_bytes: int = MAX_ARCHIVE_UNPACKED_BYTES) -> None:
    opener = urllib.request.build_opener(_SafeHttpsRedirect)
    with opener.open(url, timeout=30) as resp, open(dest_part, "wb") as out:
        total = 0
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", "download exceeds maximum size limit"))
            out.write(chunk)


def _fetch_source(asset: dict, part: Path, offline: bool, fetcher, max_bytes: int) -> None:
    url = asset.get("url")
    local_path = asset.get("local_path")
    if url:
        parsed = urlsplit(url)
        if parsed.username or parsed.password:
            raise ToolchainError(Diagnostic("URL_UNSAFE", "error", "URLs with embedded credentials are refused"))
        if parsed.scheme not in ("https", "file"):
            raise ToolchainError(Diagnostic(
                "URL_INSECURE", "error", f"URL scheme {parsed.scheme!r} refused (only https or file/local allowed)"
            ))
        if parsed.scheme == "https" and offline and not local_path:
            raise ToolchainError(Diagnostic("OFFLINE_MODE", "error", f"network forbidden in offline mode: {sanitize_url(url)}"))
    elif not local_path:
        raise ToolchainError(Diagnostic("CONFIG_INVALID", "error", "archive asset requires url or local_path"), exit_code=2)

    if fetcher is not None and url:
        try:
            fetcher(url, str(part), max_bytes)
        except ToolchainError:
            raise
        except Exception as exc:
            raise ToolchainError(Diagnostic("FETCH_FAILED", "error", f"archive fetch failed: {exc}"))
        return

    if local_path:
        src = Path(local_path)
    else:
        parsed = urlsplit(url)
        if parsed.scheme == "file":
            src = Path(url2pathname(parsed.path))
        else:
            try:
                _default_fetcher(url, part, max_bytes)
                return
            except ToolchainError:
                raise
            except Exception as exc:
                raise ToolchainError(Diagnostic("FETCH_FAILED", "error", f"download failed: {type(exc).__name__}: {exc}"))
    if not src.is_file():
        raise ToolchainError(Diagnostic("ARCHIVE_MISSING", "error", f"local archive not found: {src}"))
    if src.stat().st_size > max_bytes:
        raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", "local archive exceeds maximum size limit"))
    shutil.copyfile(src, part)


def _asset_asset_entry_for_tool(entry: dict, catalog, tool: str) -> dict:
    spec = catalog.spec(tool) if catalog is not None else {}
    merged = dict(entry)
    if "install" in entry and entry["install"] is not None:
        mode = entry["install"]
        if mode not in ("archive", "system-only"):
            raise ToolchainError(Diagnostic(
                "CONFIG_INVALID", "error", f"lock entry for {tool} has invalid install mode {mode!r}"
            ), exit_code=2)
    else:
        has_archive_pin = bool(entry.get("sha256")) and bool(entry.get("url") or entry.get("local_path"))
        mode = "archive" if has_archive_pin else spec.get("install", "system-only")
    merged["install"] = mode
    if mode == "archive":
        if not merged.get("archive"):
            merged["archive"] = spec.get("archive") or _infer_kind_from_url(entry.get("url"))
        merged.setdefault("strip_components", spec.get("strip_components", 0))
        merged.setdefault("executables", spec.get("executables", {}))
    return merged


def _infer_kind_from_url(url: str | None) -> str | None:
    if not url:
        return None
    low = url.lower()
    if low.endswith(".zip"):
        return "zip"
    if low.endswith((".tar.gz", ".tgz")):
        return "tar.gz"
    if low.endswith(".tar.xz"):
        return "tar.xz"
    if low.endswith(".tar"):
        return "tar"
    return None


def plan_install(lock, target, catalog, selected_tools=None, cache_dir=None) -> InstallPlan:
    cache = Path(cache_dir) if cache_dir is not None else cache_root()
    lock_tools = lock.tools if hasattr(lock, "tools") else {}
    tools = []
    for t in (selected_tools if selected_tools is not None else sorted(lock_tools)):
        tid = (catalog.canonical(t) or t) if catalog is not None else t
        if tid not in tools:
            tools.append(tid)

    entries: list[dict] = []
    diagnostics: list[Diagnostic] = []
    for tool in tools:
        raw_entry = lock_tools.get(tool)
        if raw_entry is None:
            diag = Diagnostic("LOCK_ENTRY_MISSING", "error", f"tool {tool!r} has no lock entry", tool=tool)
            diagnostics.append(diag)
            entries.append({"tool": tool, "action": "blocked", "diagnostics": [diag.as_dict()]})
            continue
        try:
            entry = _asset_asset_entry_for_tool(raw_entry, catalog, tool)
        except ToolchainError as exc:
            diagnostics.append(exc.diagnostic)
            entries.append({"tool": tool, "action": "blocked", "diagnostics": [exc.diagnostic.as_dict()]})
            continue
        mode = entry.get("install", "system-only")
        ver = entry.get("version")
        dest_label = None
        if ver and SAFE_COMPONENT_RE.fullmatch(str(ver)):
            sha_disp = entry.get("sha256") if entry.get("sha256") and SHA256_RE.fullmatch(str(entry["sha256"])) else ("0" * 64)
            dest_label = path_label(install_dir(cache, tool, ver, target.target_id, sha_disp, environment=target.environment), cache)

        item = {
            "tool": tool, "version": ver, "target": target.target_id, "environment": target.environment,
            "environment_id": f"{target.target_id}/{target.environment}", "install": mode,
            "url": sanitize_url(entry.get("url")), "sha256": entry.get("sha256"),
            "size": entry.get("size"), "archive": entry.get("archive"), "destination": dest_label,
        }
        if mode != "archive":
            item["action"] = "manual-system-only"
            item["hint"] = f"install {tool} {ver or '(unpinned system version)'} via OS package manager manually; never auto-scripted"
            entries.append(item)
            continue

        entry_diags = []
        sha = entry.get("sha256")
        if not sha or not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
            entry_diags.append(Diagnostic("CHECKSUM_REQUIRED", "error", f"archive tool {tool} lacks a valid sha256 pin", tool=tool))
        url = entry.get("url")
        if url:
            parsed = urlsplit(url)
            if parsed.username or parsed.password or parsed.scheme not in ("https", "file"):
                entry_diags.append(Diagnostic("URL_INSECURE", "error", f"unsafe or non-https archive URL for {tool}", tool=tool))
        elif not entry.get("local_path"):
            entry_diags.append(Diagnostic("CONFIG_INVALID", "error", f"archive tool {tool} lacks url/local_path", tool=tool))

        if entry_diags:
            item["action"] = "blocked"
            item["diagnostics"] = [d.as_dict() for d in entry_diags]
            diagnostics.extend(entry_diags)
        elif ver and find_cached_install(cache, tool, target.target_id, ver, entry, environment=target.environment, token=tool) is not None:
            item["action"] = "already-installed"
        else:
            item["action"] = "download-and-extract"
        entries.append(item)
    return InstallPlan(target_id=target.target_id, dry_run=True, entries=entries, diagnostics=diagnostics)


def install_archive(asset: dict, cache_dir: Path, dry_run: bool = True, offline: bool = False,
                    fetcher=None, target_id: str | None = None) -> dict:
    if not isinstance(asset, dict):
        raise ToolchainError(Diagnostic("CONFIG_INVALID", "error", "asset must be an object"), exit_code=2)
    tool = asset.get("tool")
    version = asset.get("version")
    target_id = target_id or asset.get("target") or asset.get("target_id")
    env_name = _env_tag(asset.get("environment") or "native")
    if not tool or not SAFE_COMPONENT_RE.fullmatch(str(tool)) or tool in (".", ".."):
        raise ToolchainError(Diagnostic("CONFIG_INVALID", "error", f"unsafe tool name {tool!r}"), exit_code=2)
    if not version or not SAFE_COMPONENT_RE.fullmatch(str(version)) or version in (".", ".."):
        raise ToolchainError(Diagnostic("CONFIG_INVALID", "error", f"unsafe version {version!r}"), exit_code=2)
    if not target_id or not SAFE_COMPONENT_RE.fullmatch(str(target_id)):
        raise ToolchainError(Diagnostic("CONFIG_INVALID", "error", f"invalid target id {target_id!r}"), exit_code=2)

    sha = asset.get("sha256")
    if not sha or not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
        raise ToolchainError(Diagnostic("CHECKSUM_REQUIRED", "error", f"archive {tool} requires exact 64-hex sha256"), exit_code=1)
    sha = sha.lower()
    cache = Path(cache_dir)
    dest = install_dir(cache, tool, version, target_id, sha, environment=env_name)
    env_id = f"{target_id}/{env_name}"
    expected = {
        "tool": tool, "version": version, "target": target_id,
        "environment": env_name, "environment_id": env_id, "sha256": sha,
    }
    executables = asset.get("executables") or {}

    url = asset.get("url")
    local_path = asset.get("local_path")
    if url:
        parsed = urlsplit(url)
        if parsed.username or parsed.password or parsed.scheme not in ("https", "file"):
            raise ToolchainError(Diagnostic("URL_INSECURE", "error", f"unsafe URL for {tool}: scheme/credentials rejected"))
    elif not local_path:
        raise ToolchainError(Diagnostic("CONFIG_INVALID", "error", f"asset {tool} requires url or local_path"), exit_code=2)

    if dry_run:
        return {
            "schema_version": SCHEMA_VERSION,
            "tool": tool, "version": version, "target": target_id,
            "environment": env_name, "environment_id": env_id,
            "archive": asset.get("archive"), "sha256": sha, "size": asset.get("size"),
            "url": sanitize_url(url), "executables": executables,
            "dry_run": True, "installed": False, "destination": path_label(dest, cache),
        }

    # Idempotent reuse based on full inventory verification of this exact target+environment entry.
    ok_cached, _ = verify_cached_install(dest, expected=expected, verify_files=True)
    if ok_cached:
        receipt = read_json_file(dest / "receipt.json", missing_code="RECEIPT_INVALID", exit_code=1)
        return dict(receipt, dry_run=False, installed=False, reused=True, path=str(dest))

    max_bytes = max(int(asset.get("size") or 0) * 4 + 64 * 1024 * 1024, 64 * 1024 * 1024)
    staging_root = cache / ".staging"
    staging_root.mkdir(parents=True, exist_ok=True)
    work_dir = Path(tempfile.mkdtemp(prefix=f"{tool}-{version}-", dir=str(staging_root)))
    try:
        part = work_dir / "archive.part"
        tree = work_dir / "tree"
        _fetch_source(asset, part, offline=offline, fetcher=fetcher, max_bytes=max_bytes)
        verify_archive_sha256(part, sha, expected_size=asset.get("size"))
        kind = _detect_archive_kind(part, asset.get("archive"))
        _extract_archive(part, tree, kind, strip_components=int(asset.get("strip_components", 0) or 0))
        clean_exes = _validate_executables(tree, executables)

        files_map = {}
        for p in sorted(tree.rglob("*")):
            if p.is_symlink():
                raise ToolchainError(Diagnostic("ARCHIVE_UNSAFE", "error", "symlink appeared inside extracted tree"))
            if p.is_file():
                rel = p.relative_to(tree).as_posix()
                if rel.lower() == "receipt.json":
                    continue
                files_map[rel] = {"size": p.stat().st_size, "sha256": sha256_file(p)}
        if not files_map:
            raise ToolchainError(Diagnostic("ARCHIVE_INVALID", "error", "archive contained no regular files"))

        receipt = {
            "schema_version": SCHEMA_VERSION,
            "tool": tool, "version": version, "target": target_id,
            "environment": env_name, "environment_id": env_id,
            "archive": kind, "sha256": sha, "size": part.stat().st_size,
            "url": sanitize_url(url), "executables": clean_exes, "files": files_map,
        }
        write_json_atomic(tree / "receipt.json", receipt)

        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        try:
            os.rename(tree, dest)
        except OSError:
            ok2, _ = verify_cached_install(dest, expected=expected, verify_files=False)
            if not ok2:
                raise
        ok, ver_diags = verify_cached_install(dest, expected=expected, verify_files=True)
        if not ok:
            raise ToolchainError(ver_diags[0] if ver_diags else Diagnostic("RECEIPT_INVALID", "error", "post-install verification failed"))
        return dict(receipt, dry_run=False, installed=True, reused=False, path=str(dest))
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        try:
            staging_root.rmdir()
        except OSError:
            pass


def prepare(target, selected_tools, lock, catalog, cache_dir, resume: bool = True,
            state_path=None, offline: bool = False, fetcher=None, env=None,
            probe: bool = False, runner=None) -> PrepareReport:
    from .resolve import resolve_tool
    from .version import normalize_version, probe_version

    cache = Path(cache_dir)
    if state_path is None:
        env_tag = f"{target.target_id}/{target.environment}"
        state_path = cache / ".prepare-state" / f"{env_tag.replace('/', '_')}.json"
    state_path = Path(state_path)

    state_diags: list[Diagnostic] = []
    prior_completed = {}
    if resume and state_path.is_file():
        try:
            prev = read_json_file(state_path, missing_code="STATE_INVALID", exit_code=1)
            if isinstance(prev.get("completed"), dict):
                prior_completed = dict(prev["completed"])
        except ToolchainError as exc:
            state_diags.append(Diagnostic("STATE_INVALID", "warning", f"ignoring unreadable prepare state: {exc.diagnostic.message}"))

    state = {
        "schema_version": SCHEMA_VERSION,
        "target": f"{target.target_id}/{target.environment}",
        "completed": prior_completed if resume else {},
    }
    write_json_atomic(state_path, state)

    raw_tools = list(selected_tools) if selected_tools is not None else sorted(lock.tools)
    tools = []
    for t in raw_tools:
        tid = (catalog.canonical(t) or t) if catalog is not None else t
        if tid not in tools:
            tools.append(tid)

    results: list[dict] = []
    diagnostics: list[Diagnostic] = list(state_diags)
    lock_tools = lock.tools

    for tool in tools:
        raw_entry = lock_tools.get(tool)
        if raw_entry is None:
            d = Diagnostic("LOCK_ENTRY_MISSING", "error", f"tool {tool} missing from lock", tool=tool)
            diagnostics.append(d)
            results.append({"tool": tool, "status": "failed", "error": d.message})
            continue
        try:
            entry = _asset_asset_entry_for_tool(raw_entry, catalog, tool)
        except ToolchainError as exc:
            diagnostics.append(exc.diagnostic)
            results.append({"tool": tool, "status": "failed", "error": exc.diagnostic.message})
            continue
        mode = entry.get("install", "system-only")

        # Archive resume skip requires verified full inventory AND matching state sha256.
        if resume and mode == "archive" and tool in state["completed"]:
            rec = state["completed"][tool]
            found = find_cached_install(
                cache, tool, target.target_id, entry.get("version"), entry,
                verify_files=True, environment=target.environment, token=tool,
            )
            if found is not None and rec.get("sha256") == entry.get("sha256"):
                results.append({"tool": tool, "status": "skipped-verified", "version": entry.get("version")})
                continue
            diagnostics.append(Diagnostic(
                "RECEIPT_MISMATCH", "warning", f"cached state for {tool} failed verification; preparing again", tool=tool,
            ))

        try:
            if mode != "archive":
                # System tools are ALWAYS re-resolved (never skipped by stale state); version
                # is only reported when actually probed, never copied from a lock pin.
                rt = resolve_tool(tool, target, lock, catalog, env=env, cache_dir=cache)
                if rt.executable is None:
                    raise ToolchainError(Diagnostic(
                        "TOOL_NOT_FOUND", "error", f"system-only tool {tool} not found on PATH; manual installation required",
                        tool=tool, hint=entry.get("hint") or f"install {tool} manually via trusted OS package manager",
                    ))
                if probe:
                    obs = probe_version(rt, target, env or os.environ, catalog, runner=runner)
                    if obs.status != "passed":
                        raise ToolchainError(Diagnostic("PROBE_FAILED", "error", f"probe failed for {tool}: {obs.reason}", tool=tool))
                    obs_version = obs.version
                    pin = entry.get("version")
                    if pin:
                        exp_norm = normalize_version(str(pin), tool, catalog) or pin
                        if obs_version != exp_norm:
                            raise ToolchainError(Diagnostic(
                                "PIN_MISMATCH", "error", f"system tool {tool} version mismatch", tool=tool,
                                expected=str(exp_norm), observed=str(obs_version),
                            ))
                    state["completed"][tool] = {
                        "source": "system", "version": obs_version, "observed_version": obs_version,
                        "expected_version": pin, "probe_verified": True,
                    }
                    write_json_atomic(state_path, state)
                    if "failed" in state:
                        state["failed"].pop(tool, None)
                    results.append({"tool": tool, "status": "system", "version": obs_version})
                else:
                    pin = entry.get("version")
                    if pin:
                        diagnostics.append(Diagnostic(
                            "PIN_UNVERIFIED", "warning",
                            f"system tool {tool} has pin {pin} but version probing was disabled; version reported as None",
                            tool=tool, expected=str(pin),
                        ))
                    state["completed"][tool] = {
                        "source": "system", "version": None, "observed_version": None,
                        "expected_version": pin, "probe_verified": False,
                    }
                    write_json_atomic(state_path, state)
                    if "failed" in state:
                        state["failed"].pop(tool, None)
                    results.append({"tool": tool, "status": "system", "version": None, "expected_version": pin})
            else:
                asset = dict(entry)
                asset.update({
                    "tool": tool, "target": target.target_id,
                    "environment": target.environment, "install": "archive",
                })
                out = install_archive(asset, cache, dry_run=False, offline=offline, fetcher=fetcher)
                if probe:
                    rt = resolve_tool(tool, target, lock, catalog, env=env, cache_dir=cache)
                    if rt.executable is None:
                        raise ToolchainError(Diagnostic("EXECUTABLE_NOT_FOUND", "error", f"prepared executable for {tool} not resolvable", tool=tool))
                    obs = probe_version(rt, target, env or os.environ, catalog, runner=runner)
                    if obs.status != "passed":
                        raise ToolchainError(Diagnostic("PROBE_FAILED", "error", f"post-prepare probe failed for {tool}: {obs.reason}", tool=tool))
                    pin = entry.get("version")
                    if pin:
                        exp_norm = normalize_version(str(pin), tool, catalog) or pin
                        if obs.version != exp_norm:
                            raise ToolchainError(Diagnostic(
                                "PIN_MISMATCH", "error", f"prepared tool {tool} version mismatch", tool=tool,
                                expected=str(exp_norm), observed=str(obs.version),
                            ))
                status = "reused" if out.get("reused") else "installed"
                state["completed"][tool] = {
                    "source": "cache", "version": entry.get("version"), "sha256": entry.get("sha256"),
                    "environment_id": f"{target.target_id}/{target.environment}",
                }
                if "failed" in state:
                    state["failed"].pop(tool, None)
                write_json_atomic(state_path, state)
                results.append({"tool": tool, "status": status, "version": entry.get("version")})
        except ToolchainError as exc:
            diagnostics.append(exc.diagnostic)
            state.setdefault("failed", {})[tool] = {"code": exc.diagnostic.code, "message": exc.diagnostic.message}
            write_json_atomic(state_path, state)
            results.append({"tool": tool, "status": "failed", "error": exc.diagnostic.message})
        except Exception as exc:  # fail per-step, checkpoint completed steps for resume
            d = Diagnostic("PREPARE_STEP_FAILED", "error", f"{type(exc).__name__}: {exc}", tool=tool)
            diagnostics.append(d)
            state.setdefault("failed", {})[tool] = {"code": d.code, "message": d.message}
            write_json_atomic(state_path, state)
            results.append({"tool": tool, "status": "failed", "error": d.message})

    write_json_atomic(state_path, state)
    ok = all(r["status"] != "failed" for r in results)
    return PrepareReport(ok=ok, target_id=target.target_id, results=results, diagnostics=diagnostics, state_path=str(state_path))


def disk_usage(cache_dir, target_id: str | None = None) -> dict:
    cache = Path(cache_dir)
    total = 0
    per_tool: dict[str, int] = {}
    if cache.is_dir():
        for root, dirs, files in os.walk(cache, followlinks=False):
            dirs[:] = [d for d in dirs if not Path(root, d).is_symlink()]
            for fname in files:
                fp = Path(root, fname)
                try:
                    if fp.is_symlink():
                        continue
                    size = fp.stat().st_size
                except OSError:
                    continue
                rel = fp.relative_to(cache)
                if target_id and target_id not in rel.parts and not any(part.startswith(f"{target_id}--") for part in rel.parts):
                    continue
                total += size
                bucket = rel.parts[0] if rel.parts and not rel.parts[0].startswith(".") else "_meta"
                per_tool[bucket] = per_tool.get(bucket, 0) + size
    probe_dir = cache
    while not probe_dir.exists() and probe_dir.parent != probe_dir:
        probe_dir = probe_dir.parent
    try:
        free = shutil.disk_usage(probe_dir).free if probe_dir.exists() else 0
    except OSError:
        free = 0
    return {"total_bytes": total, "free_bytes": int(free), "tools": dict(sorted(per_tool.items()))}
