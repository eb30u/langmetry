#!/usr/bin/env python3
"""Cross-platform launcher for the Groovy Polycalc implementation.

On Windows the ``groovy`` command is a batch wrapper; launching it through
cmd.exe strips ``^`` and expands ``%`` in arguments, which corrupts
expressions such as ``2^3^2`` and ``50%``. Starting the Groovy runtime through
the JVM directly preserves every argument exactly on all platforms.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def find_groovy_lib() -> Path | None:
    candidates: list[Path] = []
    groovy_home = os.environ.get("GROOVY_HOME")
    if groovy_home:
        candidates.append(Path(groovy_home) / "lib")
    for name in ("groovy", "groovy.bat", "groovy.cmd"):
        exe = shutil.which(name)
        if not exe:
            continue
        bin_dir = Path(exe).resolve().parent
        candidates.append(bin_dir.parent / "lib")
        candidates.append(bin_dir.parent / "lib" / "groovy")
    candidates.append(Path("/usr/share/groovy/lib"))
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.glob("groovy-*.jar")):
            return candidate
    return None


def find_java() -> str | None:
    java = shutil.which("java")
    if java:
        return java
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        name = "java.exe" if os.name == "nt" else "java"
        candidate = Path(java_home) / "bin" / name
        if candidate.is_file():
            return str(candidate)
    return None


def find_groovy() -> str | None:
    for name in ("groovy", "groovy.bat", "groovy.cmd"):
        exe = shutil.which(name)
        if exe:
            return exe
    return None


def main() -> int:
    script = Path(__file__).resolve().with_name("calc.groovy")
    if os.name != "nt":
        groovy = find_groovy()
        if groovy is not None:
            return subprocess.call([groovy, str(script), *sys.argv[1:]])
    lib = find_groovy_lib()
    java = find_java()
    if lib is not None and java is not None:
        cmd = [java, "-cp", str(lib / "*"), "groovy.ui.GroovyMain", str(script)]
        cmd.extend(sys.argv[1:])
        return subprocess.call(cmd)
    groovy = find_groovy()
    if groovy is not None:
        return subprocess.call([groovy, str(script), *sys.argv[1:]])
    sys.stderr.write("Error: syntax\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
