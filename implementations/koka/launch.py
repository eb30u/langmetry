"""Transport for MinGW Koka, which emits one initial LF on stderr."""
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    child = subprocess.run(
        [str(Path(__file__).with_name("calc.exe")), *sys.argv[1:]],
        stderr=subprocess.PIPE,
    )
    sys.stderr.buffer.write(child.stderr.removeprefix(b"\n"))
    sys.exit(child.returncode)

