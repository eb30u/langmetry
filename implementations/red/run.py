"""Thin process bridge for the Red implementation of Polycalc.

All calculator logic lives in calc.red. This launcher only locates the
bundled Red 0.6.6 CLI, forwards argv/stdin, and routes single-shot error
lines to stderr (the Red CLI has no stderr port and reports script
errors on stdout despite quit/return exit codes).
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
BUNDLED_RED = REPO_ROOT / ".tools" / "v35" / "red" / "red-cli.exe"


def main() -> int:
    red = str(BUNDLED_RED) if BUNDLED_RED.is_file() else shutil.which("red-cli")
    if not red:
        sys.stderr.write("Error: syntax\n")
        return 1
    RED = red
    single_shot = len(sys.argv) > 1
    kwargs = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    if single_shot:
        kwargs["input"] = b""
    result = subprocess.run([str(RED), str(HERE / "calc.red"), *sys.argv[1:]], **kwargs)
    if result.stderr:
        sys.stderr.buffer.write(result.stderr)
    if single_shot and result.returncode:
        sys.stderr.buffer.write(result.stdout)
    else:
        sys.stdout.buffer.write(result.stdout)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.flush()
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
