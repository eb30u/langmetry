from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

EUI_REL = pathlib.Path(".tools/v35/euphoria/euphoria-4.1.0-Windows-x64/bin/eui.exe")


def find_eui(script_dir=None) -> str | None:
    for name in ("eui.exe", "eui"):
        w = shutil.which(name)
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
            cand = cur / EUI_REL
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


def build_euphoria_env(eui_path: str) -> dict:
    env = dict(os.environ)
    # Bundled eu.cfg contains stale absolute paths from the original build location;
    # EUDIR overrides interpreter include lookup to the bundled root.
    eu_root = pathlib.Path(eui_path).resolve().parent.parent
    env["EUDIR"] = str(eu_root)
    return env


def main() -> int:
    here = pathlib.Path(__file__).resolve().parent
    eui = find_eui(script_dir=here)
    if not eui:
        sys.stderr.write("eui executable not found via PATH or project .tools marker\n")
        return 2
    r = subprocess.run([eui, "-batch", "calc.ex", *sys.argv[1:]], stdout=subprocess.PIPE, cwd=str(here), env=build_euphoria_env(eui))
    (sys.stderr if r.returncode else sys.stdout).buffer.write(r.stdout)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
