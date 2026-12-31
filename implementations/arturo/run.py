#!/usr/bin/env python3
"""Thin process bridge for the Arturo implementation of Polycalc.

All calculator logic lives in calc.art. This launcher only locates the bundled
Arturo 0.11.1 interpreter, forwards argv/stdin, and routes stdout to stderr on
a nonzero exit code (Arturo's panic.unstyled exits 1 while printing its
message to stdout).
"""
from __future__ import annotations

import subprocess
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
BUNDLED_ARTURO = REPO_ROOT / ".tools" / "v35" / "arturo" / "arturo.exe"


def main() -> int:
    arturo = str(BUNDLED_ARTURO) if BUNDLED_ARTURO.is_file() else (shutil.which("arturo") or shutil.which("arturo.exe"))
    if not arturo:
        sys.stderr.write("Error: syntax\n")
        return 1
    proc = subprocess.run(
        [arturo, str(HERE / "calc.art"), *sys.argv[1:]],
        cwd=str(HERE),
        stdout=subprocess.PIPE,
        timeout=100,
    )
    if proc.returncode:
        sys.stderr.buffer.write(proc.stdout)
        sys.stderr.buffer.flush()
    else:
        sys.stdout.buffer.write(proc.stdout)
        sys.stdout.buffer.flush()
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
