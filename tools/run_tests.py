#!/usr/bin/env python3
"""Thin wrapper that forwards to the centralized correctness engine.

Keeps ``py tools/run_tests.py ...`` working; all logic lives in tests/engine.py.
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    engine = ROOT / "tests" / "engine.py"
    sys.argv[0] = str(engine)
    try:
        runpy.run_path(str(engine), run_name="__main__")
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        print(code, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
