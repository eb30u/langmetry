#!/usr/bin/env python3
"""CLI-argument transport bridge for the Pharo 14 Polycalc implementation.

All tokenizing, parsing, evaluation, math, error handling and formatting live
in ``calc.st``. This wrapper only transports ``sys.argv[1:]`` safely to the
Pharo ``st`` command-line handler:

* ``st`` rejects any positional argument beginning with ``-`` (for example an
  expression like ``-2+3`` or ``--deg``), reporting "Unrecognized arguments".
* To preserve arguments byte-for-byte we hex-encode a JSON array of the exact
  CLI arguments into a single non-dash positional token and append it after
  ``calc.st``. ``calc.st`` hex-decodes and JSON-decodes it via STONJSON.

Standard input, output, and error streams are inherited directly by the Pharo
VM process, so stdin-mode streaming works without any wrapper involvement.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def find_pharo_vm(repo_root: Path) -> str | None:
    env_vm = os.environ.get("PHARO_VM")
    if env_vm and Path(env_vm).is_file():
        return env_vm
    exe_name = "PharoConsole.exe" if os.name == "nt" else "pharo"
    candidate = repo_root / ".tools" / "pharo" / "pharo-vm" / exe_name
    if candidate.is_file():
        return str(candidate)
    for name in (("PharoConsole.exe", "PharoConsole") if os.name == "nt" else ("pharo",)):
        found = shutil.which(name)
        if found:
            return found
    return None


def find_pharo_image(repo_root: Path) -> str | None:
    env_image = os.environ.get("PHARO_IMAGE")
    if env_image and Path(env_image).is_file():
        return env_image
    candidate = repo_root / ".tools" / "pharo" / "Pharo.image"
    if candidate.is_file():
        return str(candidate)
    return None


def main() -> int:
    here = Path(__file__).resolve().parent
    # Path(file).parents: [0]=language dir, [1]=implementations dir, [2]=repo root.
    repo_root = Path(__file__).resolve().parents[2]
    vm = find_pharo_vm(repo_root)
    image = find_pharo_image(repo_root)
    if vm is None or image is None:
        sys.stderr.write("Error: syntax\n")
        return 1

    script = here / "calc.st"
    payload = json.dumps(sys.argv[1:], ensure_ascii=True).encode("ascii").hex()
    cmd = [
        vm,
        "--headless",
        image,
        "st",
        "--no-source",
        "--quit",
        str(script),
        payload,
    ]
    proc = subprocess.run(cmd)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
