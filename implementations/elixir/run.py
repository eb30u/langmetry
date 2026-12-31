#!/usr/bin/env python3
"""Cross-platform launcher for the Elixir Polycalc implementation.

On Windows the ``elixir`` command is a batch wrapper; launching it through
cmd.exe strips ``^`` and expands ``%`` in arguments, which corrupts
expressions such as ``2^3^2`` and ``50%``. Starting the Elixir CLI through
``erl.exe`` directly preserves every argument exactly on all platforms.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def find_elixir() -> str | None:
    for name in ("elixir", "elixir.bat", "elixir.cmd"):
        exe = shutil.which(name)
        if exe:
            return exe
    return None


def find_elixir_root() -> Path | None:
    candidates: list[Path] = []
    elixir_home = os.environ.get("ELIXIR_HOME")
    if elixir_home:
        candidates.append(Path(elixir_home))
    for name in ("elixir", "elixir.bat", "elixir.cmd"):
        exe = shutil.which(name)
        if exe:
            candidates.append(Path(exe).resolve().parent.parent)
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry:
            candidates.append(Path(entry) / "..")
    for candidate in candidates:
        if (candidate / "lib" / "elixir" / "ebin").is_dir():
            return candidate.resolve()
    return None


def find_erl() -> str | None:
    erl = shutil.which("erl") or shutil.which("erl.exe")
    if erl:
        return erl
    erlang_home = os.environ.get("ERLANG_HOME")
    if erlang_home:
        candidate = Path(erlang_home) / "bin" / ("erl.exe" if os.name == "nt" else "erl")
        if candidate.is_file():
            return str(candidate)
    return None


def main() -> int:
    script = Path(__file__).resolve().with_name("calc.exs")
    args = sys.argv[1:]

    if os.name == "nt":
        root = find_elixir_root()
        erl = find_erl()
        if root is not None and erl is not None:
            cmd = [
                erl,
                "-noshell",
                "-elixir_root",
                str(root / "lib"),
                "-pa",
                str(root / "lib" / "elixir" / "ebin"),
                "-s",
                "elixir",
                "start_cli",
                "-extra",
                str(script),
                *args,
            ]
            return subprocess.call(cmd)

    elixir = find_elixir()
    if elixir is not None:
        return subprocess.call([elixir, str(script), *args])

    sys.stderr.write("Error: syntax\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
