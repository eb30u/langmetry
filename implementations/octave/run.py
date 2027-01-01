"""Process-IO launcher for the GNU Octave Polycalc implementation.

All calculator logic lives in calc.m. This script only resolves the bundled
Octave 11.3.0 CLI relative to a script/PATH-discovered checkout root and passes
arguments, stdin, stdout, stderr and the exit code through unchanged.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

OCTAVE_REL = Path(".tools/v35/octave/octave-11.3.0-w64/mingw64/bin/octave-cli.exe")


def find_octave_bundled(script_dir=None) -> str | None:
    if script_dir is None:
        first = Path(__file__).resolve().parent
    else:
        first = Path(script_dir).resolve()
    starts = [first]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry.strip():
            try:
                starts.append(Path(entry).resolve())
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
            cand = cur / OCTAVE_REL
            try:
                if cand.is_file():
                    return str(cand.resolve())
            except OSError:
                pass
            parent = cur.parent
            if parent == cur:
                break
            cur = parent
    return None


def find_octave(root: Path | None = None) -> str | None:
    if root is not None:
        bundled = root / OCTAVE_REL
        if bundled.is_file():
            return str(bundled)
    found = find_octave_bundled()
    if found:
        return found
    for name in ("octave-cli.exe", "octave-cli"):
        found = shutil.which(name)
        if found:
            return found
    return None


def main() -> int:
    here = Path(__file__).resolve().parent
    exe = find_octave()
    if exe is None:
        sys.stderr.write("Error: syntax\n")
        return 1
    script = str(here / "calc.m")
    cmd = [exe, "--quiet", "--no-init-file", script, *sys.argv[1:]]
    result = subprocess.run(cmd)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
