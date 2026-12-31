"""Process-IO launcher for the GNU Octave Polycalc implementation.

All calculator logic lives in calc.m. This script only resolves the bundled
Octave 11.3.0 CLI relative to the repository root and passes arguments,
stdin, stdout, stderr and the exit code through unchanged.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def find_octave(root: Path) -> str | None:
    bundled = (
        root
        / ".tools"
        / "v35"
        / "octave"
        / "octave-11.3.0-w64"
        / "mingw64"
        / "bin"
        / "octave-cli.exe"
    )
    if bundled.is_file():
        return str(bundled)
    for name in ("octave-cli.exe", "octave-cli"):
        found = shutil.which(name)
        if found:
            return found
    return None


def main() -> int:
    here = Path(__file__).resolve().parent
    root = here.parent.parent
    exe = find_octave(root)
    if exe is None:
        sys.stderr.write("Error: syntax\n")
        return 1
    script = str(here / "calc.m")
    cmd = [exe, "--quiet", "--no-init-file", script, *sys.argv[1:]]
    result = subprocess.run(cmd)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
