"""Verify a v0.2-beta dataset bundle offline (integrity, formats, schemas, privacy).

Usage: py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta

Unlike the legacy beta35 checker, this tool has NO website-overwrite mode and
does not fail when live sources on disk evolve after the snapshot commit.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchmarks.v351 import dataset02  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python scripts/check_beta02.py BUNDLE", file=sys.stderr)
        return 2
    base = Path(sys.argv[1])
    if not (base / "metadata" / "manifest.json").is_file():
        print(f"not a dataset bundle: {base}", file=sys.stderr)
        return 2
    info = dataset02.verify_bundle(base)
    print(f"{info['files']} checksums, {info['tables']} tables, {info['rows']} total rows: bundle consistency checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
