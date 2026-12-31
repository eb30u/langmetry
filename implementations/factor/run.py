#!/usr/bin/env python3
"""Thin process bridge for the Factor implementation of Polycalc.

All calculator logic lives in calc.factor. This launcher only locates the
bundled Factor 0.102 interpreter and forwards argv, stdin, stdout, stderr and
the process exit code.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
BUNDLED_FACTOR = REPO_ROOT / ".tools" / "v35" / "factor" / "factor" / "factor.exe"


def main() -> int:
    factor = str(BUNDLED_FACTOR) if BUNDLED_FACTOR.is_file() else (shutil.which("factor") or shutil.which("factor.exe"))
    if not factor:
        sys.stderr.write("Error: factor interpreter not found\n")
        return 1
    proc = subprocess.run(
        [factor, "-q", str(HERE / "calc.factor"), *sys.argv[1:]],
        cwd=str(HERE),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    sys.stdout.buffer.write(proc.stdout)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(proc.stderr)
    sys.stderr.buffer.flush()
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
