#!/usr/bin/env python3
"""Launcher for the Squirrel Polycalc implementation.

Only bridges process I/O and arguments: Squirrel's ``sq`` CLI passes script
arguments as positional closure parameters and treats ``^``/``%`` through
cmd.exe wrappers, so we write a tiny temporary bootstrap ``.nut`` file that
assigns ``POLY_CLI_ARGS`` (exact string literals) and ``dofile``s ``calc.nut``,
then returns ``calc.nut``'s integer exit code to ``sq``. All calculator logic
lives in ``calc.nut``.

Uses the bundled ``sq-double.exe`` (official Squirrel 3.1 compiled with its
``SQUSEDOUBLE`` option for IEEE double-precision floats) when present, falling
back to ``sq`` on PATH otherwise. Stdin/stdout/stderr handles are inherited
directly by the Squirrel process so piped stdin batches stream natively.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def squirrel_literal(text: str) -> str:
    parts: list[str] = ['"']
    for ch in text:
        code = ord(ch)
        if ch == "\\":
            parts.append("\\\\")
        elif ch == '"':
            parts.append('\\"')
        elif 32 <= code <= 126:
            parts.append(ch)
        else:
            for b in ch.encode("utf-8"):
                parts.append(f"\\x{b:02X}")
    parts.append('"')
    return "".join(parts)


def find_interpreter(here: Path) -> str | None:
    local_double = here / "sq-double.exe"
    if local_double.is_file():
        return str(local_double)
    found = shutil.which("sq")
    if found:
        return found
    if os.name == "nt":
        portable = here.parent.parent / ".tools" / "portable" / "squirrel" / "sq.exe"
        if portable.is_file():
            return str(portable)
    return None


def main() -> int:
    here = Path(__file__).resolve().parent
    script = here / "calc.nut"
    exe = find_interpreter(here)
    if exe is None:
        sys.stderr.write("Error: syntax\n")
        return 1

    calc_path = str(script).replace("\\", "/")
    args_lit = ", ".join(squirrel_literal(a) for a in sys.argv[1:])
    bootstrap = (
        f"POLY_CLI_ARGS <- [{args_lit}];\n"
        f"return dofile({squirrel_literal(calc_path)}, false);\n"
    )

    fd, tmp_name = tempfile.mkstemp(prefix="polycalc_sq_", suffix=".nut")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="ascii", newline="\n") as fh:
            fh.write(bootstrap)
        return subprocess.call([exe, str(tmp_path)])
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
