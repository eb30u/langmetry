#!/usr/bin/env python3
"""Thin process-I/O wrapper for the ALGOL 68 Polycalc implementation.

All calculator logic lives in calc.a68 (run by Algol 68 Genie via
`a68g -script calc.a68`).  This wrapper only translates process I/O and
exit status, because a68g has no clean in-language exit-status call:

- It forwards the original CLI arguments to calc.a68.
- On piped stdin it appends a final newline if missing, since a68g's
  `readline` extension requires newline-terminated input.
- It forwards stdout live, forwards stderr, and turns a non-empty
  stderr (the single `Error: <kind>` line printed by calc.a68) into
  exit status 1.  Stdout-mode stdin sessions still exit 0.
"""
import subprocess
import sys


def main() -> int:
    cmd = ["a68g", "-script", "calc.a68", *sys.argv[1:]]
    if sys.stdin.isatty():
        proc = subprocess.run(cmd, stdout=None, stderr=subprocess.PIPE)
    else:
        data = sys.stdin.buffer.read()
        if data and not data.endswith(b"\n"):
            data += b"\n"
        proc = subprocess.run(cmd, input=data, stdout=None, stderr=subprocess.PIPE)
    if proc.stderr:
        sys.stderr.buffer.write(proc.stderr)
        sys.stderr.buffer.flush()
    if proc.returncode != 0:
        return proc.returncode
    return 1 if proc.stderr.strip() else 0


if __name__ == "__main__":
    sys.exit(main())
