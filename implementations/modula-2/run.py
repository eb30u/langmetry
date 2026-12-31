#!/usr/bin/env python3
"""Thin process bridge for the Modula-2 implementation of Polycalc.

All calculator logic lives in calc.mod (compiled to ./calc by build.sh).
This launcher only forwards argv/stdin/stdout/stderr/exit code and sets
LD_LIBRARY_PATH so the gm2 runtime libraries from the bundled WSL
overlay (.tools/v35/linux) can be loaded.
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
CALC = HERE / "calc"
OVERLAY_LIB = REPO_ROOT / ".tools" / "v35" / "linux" / "usr" / "lib" / "x86_64-linux-gnu"
OVERLAY_LIB2 = REPO_ROOT / ".tools" / "v35" / "linux" / "usr" / "lib"


def main() -> int:
    if not CALC.is_file():
        sys.stderr.write("Error: syntax\n")
        return 1
    env = dict(os.environ)
    parts = [str(OVERLAY_LIB), str(OVERLAY_LIB2)]
    if env.get("LD_LIBRARY_PATH"):
        parts.append(env["LD_LIBRARY_PATH"])
    env["LD_LIBRARY_PATH"] = os.pathsep.join(parts)
    result = subprocess.run([str(CALC), *sys.argv[1:]], env=env)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
