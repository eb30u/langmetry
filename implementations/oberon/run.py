"""Run the compiled Oberon calculator, supplying the OBNC DLL directory on PATH."""
from __future__ import annotations

import os
import subprocess
import sys

REL_OBNC = os.path.join(".tools", "v35", "obnc", "obnc-0.17.2")


def find_obnc(here=None):
    """Locate pre-existing OBNC home via script ancestors or PATH entries' ancestors."""
    if here is None:
        start = os.path.dirname(os.path.abspath(__file__))
    else:
        start = os.path.abspath(str(here))
    starts = [start]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry:
            starts.append(os.path.abspath(entry))
    seen = set()
    for s in starts:
        cur = s
        while cur not in seen:
            seen.add(cur)
            cand = os.path.join(cur, REL_OBNC)
            if os.path.isfile(os.path.join(cand, "obnc.bat")):
                return cand
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    return None


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    obnc = find_obnc(here=here)
    if not obnc:
        sys.stderr.write("Error: OBNC toolchain directory not found via script path or PATH\n")
        return 1
    os.environ["PATH"] = obnc + os.pathsep + os.path.join(obnc, "bin") + os.pathsep + os.environ.get("PATH", "")
    exe = os.path.join(here, "calc.exe")
    result = subprocess.run([exe, *sys.argv[1:]])
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
