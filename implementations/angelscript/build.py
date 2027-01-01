"""Portable build wrapper for the AngelScript calculator host (no semantic logic).

Compiles host.cpp + calc.as environment with the exact original g++ flags, resolving
the pre-existing AngelScript SDK and static library from the repository root located
via script ancestors or project-local entries already on PATH. Works from an isolated
temporary sandbox directory outside the checkout; never downloads or installs anything.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

LIB_REL = pathlib.Path(".tools/v35/angelscript/build/libangelscript.a")
INC_MAIN_REL = pathlib.Path(".tools/v35/angelscript/sdk/angelscript/include/angelscript.h")
INC_STDSTR_REL = pathlib.Path(".tools/v35/angelscript/sdk/add_on/scriptstdstring/scriptstdstring.h")
INC_MATH_REL = pathlib.Path(".tools/v35/angelscript/sdk/add_on/scriptmath/scriptmath.h")
WINLIBS_BIN_REL = pathlib.Path(".tools/portable/winlibs/mingw64/bin")


def _has_sdk(d: pathlib.Path) -> bool:
    try:
        return all((d / rel).is_file() for rel in (LIB_REL, INC_MAIN_REL, INC_STDSTR_REL, INC_MATH_REL))
    except OSError:
        return False


def select_matching_compiler(root: pathlib.Path, env=None) -> pathlib.Path | None:
    """Explicit env.ps1 compiler gate: accept only g++ from root's winlibs compiler bin.

    Prevents picking an unrelated compiler (e.g. Strawberry g++ on a raw shell PATH)
    for libangelscript.a, and prevents cross-root compiler/SDK mixing.
    """
    path_val = (env if env is not None else os.environ).get("PATH", "")
    found = shutil.which("g++", path=path_val)
    if not found:
        return None
    try:
        found_p = pathlib.Path(found).resolve()
        winlibs_bin = (pathlib.Path(root) / WINLIBS_BIN_REL).resolve()
    except OSError:
        return None
    root_w = os.path.normcase(str(winlibs_bin))
    found_w = os.path.normcase(str(found_p))
    try:
        if os.path.commonpath([root_w, found_w]) != root_w:
            return None
    except ValueError:
        return None
    return found_p if found_p.is_file() else None


def _ancestors_of(start: pathlib.Path):
    p = start
    while True:
        yield p
        parent = p.parent
        if parent == p:
            break
        p = parent


def find_angelscript_root(script_dir=None):
    """Find checkout root containing AngelScript SDK, or None if not discoverable.

    Checks script location ancestors (in-place builds) and then PATH entries' ancestors
    (isolated temp sandboxes launched from an env.ps1-activated shell). PATH is already
    permitted by runtimes/policy.json for both build and run subprocess environments.
    """
    if script_dir is None:
        first = pathlib.Path(__file__).resolve().parent
    else:
        first = pathlib.Path(script_dir).resolve()
    starts = [first]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry.strip():
            try:
                starts.append(pathlib.Path(entry).resolve())
            except OSError:
                continue
    seen = set()
    for s in starts:
        for anc in _ancestors_of(s):
            key = str(anc)
            if key in seen:
                continue
            seen.add(key)
            if _has_sdk(anc):
                return anc
    return None


def main() -> int:
    here = pathlib.Path(__file__).resolve().parent
    root = find_angelscript_root(script_dir=here)
    if root is None:
        sys.stderr.write("Error: AngelScript SDK/lib not found via script path or PATH (activate env.ps1)\n")
        return 1
    env = os.environ.copy()
    gxx = select_matching_compiler(root, env=env)
    if gxx is None:
        sys.stderr.write("Error: matching project winlibs g++ not active on PATH; activate env.ps1 (explicit compiler gate)\n")
        return 1

    sdk_base = root / ".tools/v35/angelscript/sdk"
    inc_main = sdk_base / "angelscript/include"
    inc_stdstring = sdk_base / "add_on/scriptstdstring"
    inc_math = sdk_base / "add_on/scriptmath"
    lib_a = root / LIB_REL

    # Exact original compiler flags from implementations/angelscript/meta.json, with
    # SDK include and archive paths made absolute so they do not depend on cwd.
    cmd = [
        str(gxx), "-O2", "-std=c++17",
        "-I", str(inc_main),
        "-I", str(inc_stdstring),
        "-I", str(inc_math),
        str(here / "host.cpp"),
        str(lib_a),
        "-o", str(here / "calc_host.exe"),
        "-static-libgcc", "-static-libstdc++", "-lws2_32",
    ]
    sys.stderr.write(f"[build] g++={gxx}\n[build] angelscript_root={root}\n")
    sys.stderr.flush()
    with tempfile.TemporaryDirectory(prefix="angelscript-gxx-tmp-") as tmp_dir:
        child_env = dict(env, TEMP=tmp_dir, TMP=tmp_dir)
        proc = subprocess.run(cmd, cwd=str(here), env=child_env)
        return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
