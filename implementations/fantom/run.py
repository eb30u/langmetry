"""Portable Fantom launcher resolving FAN_HOME from existing local installation."""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

FAN_HOME_REL = pathlib.Path(".tools/v35/fantom/fantom-1.0.84")


def find_fan_home(script_dir=None) -> pathlib.Path | None:
    env_home = os.environ.get("FAN_HOME")
    if env_home:
        p = pathlib.Path(env_home)
        try:
            if (p / "lib/java/sys.jar").is_file():
                return p.resolve()
        except OSError:
            pass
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
            cand = cur / FAN_HOME_REL
            try:
                if (cand / "lib/java/sys.jar").is_file():
                    return cand.resolve()
            except OSError:
                pass
            parent = cur.parent
            if parent == cur:
                break
            cur = parent
    return None


def main() -> int:
    here = pathlib.Path(__file__).resolve().parent
    home = find_fan_home(script_dir=here)
    if home is None:
        sys.stderr.write("Fantom runtime FAN_HOME not found (.tools/v35/fantom/fantom-1.0.84); activate env.ps1\n")
        return 2
    java = shutil.which("java") or "java"
    env = dict(os.environ, FAN_HOME=str(home))
    cmd = [java, "-Dfan.home=" + str(home), "-cp", str(home / "lib/java/sys.jar"), "fanx.tools.Fan", "calc.fan", *sys.argv[1:]]
    return subprocess.call(cmd, cwd=str(here), env=env)


if __name__ == "__main__":
    sys.exit(main())
