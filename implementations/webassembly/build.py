"""Build calc.wat -> calc.wasm with bundled WABT wat2wasm."""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
BUNDLED_WAT2WASM = REPO_ROOT / ".tools" / "v35" / "wabt" / "wabt-1.0.42" / "bin" / "wat2wasm.exe"


def main() -> int:
    exe = str(BUNDLED_WAT2WASM) if BUNDLED_WAT2WASM.is_file() else shutil.which("wat2wasm")
    if not exe:
        return 1
    proc = subprocess.run(
        [str(exe), str(HERE / "calc.wat"), "-o", str(HERE / "calc.wasm")]
    )
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
