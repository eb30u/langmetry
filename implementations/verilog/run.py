#!/usr/bin/env python3
"""Thin process bridge for the Verilog implementation of Polycalc.

All calculator logic lives in calc.sv (compiled to calc.vvp). This
launcher only locates the bundled Icarus Verilog runtime (vvp), passes
single-shot CLI arguments through a temporary text file referenced by
the +ARGFILE= plusarg, and routes nonzero-exit output to stderr (the
Verilog module prints "Error: <kind>" via $display on stdout before
calling $finish_and_return(1)).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
IVROOT = REPO_ROOT / ".tools" / "v35" / "iverilog" / "xt"
VVP = IVROOT / "usr" / "bin" / "vvp"
VPI_DIR = IVROOT / "usr" / "lib" / "x86_64-linux-gnu" / "ivl"


def main() -> int:
    if not VVP.is_file() or not (HERE / "calc.vvp").is_file():
        sys.stderr.write("Error: syntax\n")
        return 1
    env = dict(os.environ)
    libdir = str(IVROOT / "usr" / "lib" / "x86_64-linux-gnu")
    parts = [libdir, str(IVROOT / "usr" / "lib")]
    if env.get("LD_LIBRARY_PATH"):
        parts.append(env["LD_LIBRARY_PATH"])
    env["LD_LIBRARY_PATH"] = os.pathsep.join(parts)

    tmp_path = None
    cmd = [str(VVP), "-M", str(VPI_DIR), str(HERE / "calc.vvp")]
    try:
        if len(sys.argv) > 1:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", delete=False
            ) as fh:
                for a in sys.argv[1:]:
                    fh.write(a + "\n")
                tmp_path = fh.name
            cmd.append("+ARGFILE=" + tmp_path)
            proc = subprocess.run(
                cmd, stdin=subprocess.DEVNULL, capture_output=True, env=env, timeout=60
            )
        else:
            proc = subprocess.run(cmd, capture_output=True, env=env, timeout=100)

        if proc.stderr:
            sys.stderr.buffer.write(proc.stderr)
            sys.stderr.buffer.flush()
        if proc.returncode != 0:
            sys.stderr.buffer.write(proc.stdout)
            sys.stderr.buffer.flush()
        else:
            sys.stdout.buffer.write(proc.stdout)
            sys.stdout.buffer.flush()
        return proc.returncode
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())
