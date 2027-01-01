#!/usr/bin/env python3
"""CLI-argument transport bridge for the Pharo 14 Polycalc implementation.

All tokenizing, parsing, evaluation, math, error handling and formatting live
in ``calc.st``. This wrapper only locates the headless PharoConsole VM and base
image and transports ``sys.argv[1:]`` safely to the Pharo ``st`` command-line
handler via hex-encoded JSON.

Isolation and safe-launch guarantees (work under unmodified production policy env):
* Never writes to the shared ``Pharo.image``/``Pharo.changes``. Every invocation
  copies base image + changes into a private per-invocation temp directory and
  runs the VM with ``cwd`` inside that directory; cleanup runs in ``finally``
  on normal exit, nonzero exit, timeout, or inner exception.
* Runs ONLY headless ``PharoConsole`` with ``--headless`` (never GUI ``Pharo.exe``).
* Inner VM call uses private stdout/stderr pipes (forwarded byte-exactly after
  completion), inner timeout (60s, below verify_v35's 100s outer per-call bound),
  CREATE_NO_WINDOW on Windows, and shell=False. Requires no PHARO_IMAGE env var
  and performs no policy/allowlist modification.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IMAGE_REL = Path(".tools/pharo/Pharo.image")
CHANGES_REL = Path(".tools/pharo/Pharo.changes")
VM_CONSOLE_REL = Path(".tools/pharo/pharo-vm") / ("PharoConsole.exe" if os.name == "nt" else "PharoConsole")
INNER_TIMEOUT_S = 60


def _is_headless_console_name(p: Path) -> bool:
    name = Path(p).name.lower()
    allowed = ("pharoconsole.exe",) if os.name == "nt" else ("pharoconsole",)
    return name in allowed


def _is_pe_mz(p: Path) -> bool:
    if os.name != "nt":
        return True
    try:
        with open(p, "rb") as fh:
            return fh.read(2) == b"MZ"
    except OSError:
        return False


def _valid_vm(p) -> str | None:
    try:
        cand = Path(p)
        if not cand.is_file() or not _is_headless_console_name(cand) or not _is_pe_mz(cand):
            return None
        return str(cand.resolve())
    except OSError:
        return None


def _candidate_roots(here: Path | None = None, path_env: str | None = None) -> list[Path]:
    first = Path(here).resolve() if here is not None else Path(__file__).resolve().parent
    path_str = os.environ.get("PATH", "") if path_env is None else path_env
    starts = [first]
    for entry in path_str.split(os.pathsep):
        if entry.strip():
            try:
                starts.append(Path(entry).resolve())
            except OSError:
                continue
    roots: list[Path] = []
    seen = set()
    for s in starts:
        cur = s
        while True:
            key = os.path.normcase(str(cur))
            if key not in seen:
                seen.add(key)
                roots.append(cur)
            parent = cur.parent
            if parent == cur:
                break
            cur = parent
    return roots


def find_pharo_vm(here: Path | None = None, path_env: str | None = None) -> str | None:
    env_vm = os.environ.get("PHARO_VM")
    if env_vm:
        ok = _valid_vm(env_vm)
        if ok:
            return ok
    for root in _candidate_roots(here, path_env=path_env):
        ok = _valid_vm(root / VM_CONSOLE_REL)
        if ok:
            return ok
    path_str = os.environ.get("PATH", "") if path_env is None else path_env
    for name in (("PharoConsole.exe",) if os.name == "nt" else ("PharoConsole",)):
        found = shutil.which(name, path=path_str)
        if found:
            ok = _valid_vm(found)
            if ok:
                return ok
    return None


def find_pharo_image(here: Path | None = None, path_env: str | None = None) -> str | None:
    pair = find_pharo_image_and_changes(here=here, path_env=path_env)
    return pair[0] if pair else None


def find_pharo_image_and_changes(here: Path | None = None, path_env: str | None = None) -> tuple[str, str] | None:
    env_image = os.environ.get("PHARO_IMAGE")
    candidates: list[tuple[Path, Path]] = []
    if env_image:
        img = Path(env_image)
        candidates.append((img, img.with_suffix(".changes")))
    for root in _candidate_roots(here, path_env=path_env):
        candidates.append((root / IMAGE_REL, root / CHANGES_REL))
        img_alt = root / IMAGE_REL
        candidates.append((img_alt, img_alt.with_suffix(".changes")))
    seen = set()
    for img, chg in candidates:
        key = (str(img), str(chg))
        if key in seen:
            continue
        seen.add(key)
        try:
            if img.is_file() and chg.is_file():
                return str(img.resolve()), str(chg.resolve())
        except OSError:
            continue
    return None


def find_pharo_assets(here=None):
    base = Path(here).resolve() if here is not None else Path(__file__).resolve().parent
    vm = find_pharo_vm(base)
    pair = find_pharo_image_and_changes(base)
    if vm is None or pair is None:
        return None
    return vm, pair[0], pair[1]


def main() -> int:
    here = Path(__file__).resolve().parent
    script = here / "calc.st"
    vm = find_pharo_vm(here)
    pair = find_pharo_image_and_changes(here)
    if vm is None or pair is None:
        sys.stderr.write("Error: headless PharoConsole VM or Pharo base image/changes not found\n")
        sys.stderr.flush()
        return 1
    img_src, chg_src = pair

    temp_base = os.environ.get("TEMP") or os.environ.get("TMP")
    mkdtemp_kwargs = {"prefix": "c04j_pharo_"}
    if temp_base and os.path.isdir(temp_base):
        mkdtemp_kwargs["dir"] = temp_base
    priv_dir = Path(tempfile.mkdtemp(**mkdtemp_kwargs)).resolve()
    try:
        priv_img = priv_dir / Path(img_src).name
        priv_chg = priv_dir / Path(chg_src).name
        if not priv_img.resolve().is_relative_to(priv_dir) or not priv_chg.resolve().is_relative_to(priv_dir):
            sys.stderr.write("Error: private image path containment failure\n")
            return 1
        shutil.copyfile(img_src, priv_img)
        shutil.copyfile(chg_src, priv_chg)

        payload = json.dumps(sys.argv[1:], ensure_ascii=True).encode("ascii").hex()
        cmd = [
            str(vm),
            "--headless",
            str(priv_img),
            "st",
            "--no-source",
            "--quit",
            str(script),
            payload,
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(priv_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=INNER_TIMEOUT_S,
                creationflags=creationflags,
                shell=False,
            )
        except subprocess.TimeoutExpired:
            sys.stderr.buffer.write(b"Error: PharoConsole headless invocation timed out\n")
            sys.stderr.buffer.flush()
            return 1
        except Exception as exc:
            sys.stderr.buffer.write(f"Error: PharoConsole launch failure: {type(exc).__name__}\n".encode("utf-8", "replace"))
            sys.stderr.buffer.flush()
            return 1

        if proc.stdout:
            sys.stdout.buffer.write(proc.stdout)
            sys.stdout.buffer.flush()
        if proc.stderr:
            sys.stderr.buffer.write(proc.stderr)
            sys.stderr.buffer.flush()
        return proc.returncode
    finally:
        shutil.rmtree(priv_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
