"""Route Rebol CLI errors to stderr without changing the calculator output."""
from __future__ import annotations

import os
import pathlib
import queue
import shutil
import subprocess
import sys
import threading

REBOL_REL = pathlib.Path(".tools/v35/rebol3-bulk-windows-x64.exe")
STDIN_READ_TIMEOUT_SECONDS = 15.0


class _UnsafeStdinError(Exception):
    pass


def find_rebol(script_dir=None) -> str | None:
    w = shutil.which("rebol3-bulk-windows-x64.exe")
    if w and pathlib.Path(w).is_file():
        return str(pathlib.Path(w).resolve())
    if script_dir is None:
        first = pathlib.Path(__file__).resolve().parent
    else:
        first = pathlib.Path(script_dir).resolve()
    starts = [first]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry.strip():
            try:
                starts.append(pathlib.Path(entry).resolve())
            except OSError:
                continue
    seen = set()
    for s in starts:
        cur = s
        while True:
            key = str(cur)
            if key in seen:
                break
            seen.add(key)
            cand = cur / REBOL_REL
            try:
                if cand.is_file():
                    return str(cand.resolve())
            except OSError:
                pass
            parent = cur.parent
            if parent == cur:
                break
            cur = parent
    return None


def _has_expression_arg(args: list[str]) -> bool:
    """Mirror calc.r3 calc-parse-cli flags (--deg, --rad, --ans N) vs expression position."""
    i = 0
    n = len(args)
    while i < n:
        a = args[i]
        if a in ("--deg", "--rad"):
            i += 1
        elif a == "--ans":
            i += 2
        else:
            return True
    return False


def _read_stdin_bytes() -> bytes:
    if sys.stdin is None:
        raise _UnsafeStdinError("REBOL_STDIN_UNSUPPORTED: wrapper stdin is unavailable")
    if sys.stdin.isatty():
        raise _UnsafeStdinError(
            "REBOL_STDIN_UNSUPPORTED: interactive stdin without an expression is unsupported; "
            "pass an expression argument or pipe a finite batch"
        )
    try:
        fd = os.dup(sys.stdin.fileno())
    except (OSError, ValueError, AttributeError) as exc:
        raise _UnsafeStdinError(f"REBOL_STDIN_UNSUPPORTED: cannot duplicate stdin handle ({exc})") from exc

    q: queue.Queue = queue.Queue(maxsize=1)

    def _worker():
        try:
            parts = []
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                parts.append(chunk)
            q.put((True, b"".join(parts)))
        except Exception as exc:  # noqa: BLE001
            q.put((False, exc))
        finally:
            try:
                os.close(fd)
            except OSError:
                pass

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    try:
        ok, val = q.get(timeout=STDIN_READ_TIMEOUT_SECONDS)
    except queue.Empty as exc:
        raise _UnsafeStdinError("REBOL_STDIN_TIMEOUT: stdin did not reach EOF within bounded time") from exc
    if not ok:
        raise _UnsafeStdinError(f"REBOL_STDIN_UNSUPPORTED: cannot read stdin safely ({val})")
    return bytes(val)


def main() -> int:
    here = pathlib.Path(__file__).resolve().parent
    args = list(sys.argv[1:])

    # Never pass an inherited stdin handle to Rebol's Windows stdio host. Single-expression
    # runs get a fresh closed pipe via input=b""; batch (or flags-only such as --deg) runs
    # forward exact stdin bytes via a fresh input= pipe. Fail closed before spawning on
    # interactive or unresponsive stdin.
    if _has_expression_arg(args):
        data = b""
    else:
        try:
            data = _read_stdin_bytes()
        except _UnsafeStdinError as exc:
            sys.stderr.buffer.write((str(exc) + "\n").encode("utf-8", "replace"))
            sys.stderr.buffer.flush()
            return 2

    exe = find_rebol(script_dir=here)
    if not exe:
        sys.stderr.buffer.write(b"rebol3-bulk-windows-x64.exe not found via PATH or project .tools marker\n")
        sys.stderr.buffer.flush()
        return 2

    try:
        result = subprocess.run(
            [exe, "-q", "calc.r3", *args],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
            cwd=str(here),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        sys.stderr.buffer.write(b"REBOL_HOST_TIMEOUT: rebol host exceeded timeout; terminated without retry\n")
        sys.stderr.buffer.flush()
        return 3
    except OSError as exc:
        sys.stderr.buffer.write(f"REBOL_LAUNCH_ERROR: could not start rebol host ({exc})\n".encode("utf-8", "replace"))
        sys.stderr.buffer.flush()
        return 2

    out = result.stdout or b""
    err = result.stderr or b""
    if result.returncode == 0:
        sys.stdout.buffer.write(out)
        sys.stdout.buffer.flush()
        if err:
            sys.stderr.buffer.write(err)
            sys.stderr.buffer.flush()
    else:
        sys.stderr.buffer.write(out + err)
        sys.stderr.buffer.flush()
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
