#!/usr/bin/env python3
"""Thin process-plumbing launcher for the Standard ML Polycalc implementation.

All tokenizer, parser, evaluator, math, and error-handling logic lives in
``calc.sml``. Poly/ML 5.7.1 is a shell-style interpreter whose positional file
argument does not execute a file directly, so this wrapper invokes PolyML with
``-q --eval <bindings> --use calc.sml``. ``calc.sml`` calls ``OS.Process.exit``
at the end of ``main`` (both success and error paths), which makes PolyML exit
immediately without entering its REPL or echoing prompts/results. The child is
run with captured stdout/stderr (inherited stdin) and the real child exit code
is returned.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def find_polyml() -> str | None:
    for name in ("PolyML", "PolyML.exe", "polyml"):
        exe = shutil.which(name)
        if exe:
            return exe
    # Fallback relative to the repository root when env.ps1 has not been loaded.
    root = Path(__file__).resolve().parents[2]
    candidate = root / ".tools" / "polyml" / "PFiles" / "Poly ML" / "PolyML.exe"
    if candidate.is_file():
        return str(candidate)
    return None


def sml_string_literal(text: str) -> str:
    """Encode *text* as an ASCII SML string literal (UTF-8 bytes, \\ddd escapes)."""
    out: list[str] = ['"']
    for b in text.encode("utf-8"):
        if b == 0x22:  # "
            out.append('\\"')
        elif b == 0x5C:  # backslash
            out.append("\\\\")
        elif 0x20 <= b < 0x7F:
            out.append(chr(b))
        else:
            out.append(f"\\{b:03d}")
    out.append('"')
    return "".join(out)


def main() -> int:
    polyml = find_polyml()
    if not polyml:
        sys.stderr.write("Error: syntax\n")
        return 1
    here = Path(__file__).resolve().parent
    calc_sml = (here / "calc.sml").as_posix()

    sml_args = "[" + ", ".join(sml_string_literal(a) for a in sys.argv[1:]) + "]"
    eval_decl = f"val polyCliArgs : string list = {sml_args}"

    cmd = [polyml, "-q", "--eval", eval_decl, "--use", calc_sml]
    try:
        # Capture child pipes explicitly: PolyML's --use path buffers output
        # differently when inheriting a Windows console/pipe handle directly.
        # stdin is inherited so TextIO.inputLine reads the caller's stdin
        # directly (no upfront stdin buffering or deadlock).
        proc = subprocess.run(cmd, capture_output=True)
    except OSError:
        return 1
    sys.stdout.buffer.write(proc.stdout)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(proc.stderr)
    sys.stderr.buffer.flush()
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
