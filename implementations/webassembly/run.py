"""Run the WebAssembly calculator under Node.js (thin process bridge)."""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
NODE = REPO_ROOT / ".tools" / "portable" / "nodejs" / "node.exe"


def main() -> int:
    node = str(NODE) if NODE.is_file() else shutil.which("node")
    if not node:
        sys.stderr.write("Error: syntax\n")
        return 1
    proc = subprocess.run([node, str(HERE / "run.js"), *sys.argv[1:]])
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
