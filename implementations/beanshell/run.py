"""Portable launcher for BeanShell bsh.Interpreter with locally cached jar."""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

JAR_REL = pathlib.Path(".tools/v35/bsh-2.0b6.jar")


def find_bsh_jar(script_dir=None) -> pathlib.Path | None:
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
        cur = s
        while True:
            key = str(cur)
            if key in seen:
                break
            seen.add(key)
            cand = cur / JAR_REL
            try:
                if cand.is_file():
                    return cand
            except OSError:
                pass
            parent = cur.parent
            if parent == cur:
                break
            cur = parent
    return None


def main() -> int:
    here = pathlib.Path(__file__).resolve().parent
    jar = find_bsh_jar(script_dir=here)
    if jar is None:
        sys.stderr.write("BeanShell jar not found (.tools/v35/bsh-2.0b6.jar); activate env.ps1\n")
        return 2
    java = shutil.which("java")
    if not java:
        sys.stderr.write("java not found on PATH\n")
        return 2
    cmd = [java, "-cp", str(jar), "bsh.Interpreter", "calc.bsh", *sys.argv[1:]]
    return subprocess.call(cmd, cwd=str(here))


if __name__ == "__main__":
    sys.exit(main())
