#!/usr/bin/env python3
"""Build-time helper: lay out gm2 definition modules by runtime library.

The bundled GNU Modula-2 overlay ships a flat directory of .def files.
With -flibs= the gm2 driver searches per-library subdirectories
(m2pim/, m2iso/, ...) below that directory and prefixes symbols from
each library (e.g. m2pim_InOut_WriteString).  This script recreates
that layout with symlinks, assigning each definition module to the
library whose shared object exports its symbols, and collects the
remaining C-interface definitions (libm, libc, wrapc, ...) under
.m2defs/unpref for use via -I.
"""
import os
import subprocess
import sys

V = sys.argv[1] if len(sys.argv) > 1 else "/mnt/d/Polycalc/.tools/v35/linux/usr"
HERE = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(__file__))
M2 = os.path.join(V, "lib/gcc/x86_64-linux-gnu/13/m2")
LIBD = os.path.join(V, "lib/x86_64-linux-gnu")
LIBS = ["m2cor", "m2iso", "m2pim", "m2log", "m2min"]


def defined_syms(path):
    out = subprocess.check_output(["nm", "-D", path], text=True, errors="replace")
    syms = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] in ("T", "W", "D", "B", "R"):
            syms.add(parts[2].split("@")[0])
    return syms


lib_syms = {}
for lib in LIBS:
    lib_syms[lib] = defined_syms(os.path.join(LIBD, f"lib{lib}.so.18.0.0"))

unpref_dir = os.path.join(HERE, ".m2defs", "unpref")
os.makedirs(unpref_dir, exist_ok=True)
for lib in LIBS:
    os.makedirs(os.path.join(M2, lib), exist_ok=True)

assigned = {}
flat = []
for name in sorted(os.listdir(M2)):
    path = os.path.join(M2, name)
    if name.endswith(".def") and os.path.isfile(path) and not os.path.islink(path):
        flat.append(name[:-4])

for mod in flat:
    found = None
    for lib in LIBS:
        syms = lib_syms[lib]
        if f"{lib}_M2_{mod}_ctor" in syms:
            found = lib
            break
        prefix = f"{lib}_{mod}_"
        if any(s.startswith(prefix) for s in syms):
            found = lib
            break
    assigned[mod] = found

for mod, lib in assigned.items():
    if lib is not None:
        link = os.path.join(M2, lib, mod + ".def")
        if os.path.islink(link) or os.path.exists(link):
            os.remove(link)
        os.symlink(f"../{mod}.def", link)
    else:
        link = os.path.join(unpref_dir, mod + ".def")
        if os.path.islink(link) or os.path.exists(link):
            os.remove(link)
        os.symlink(os.path.join(M2, mod + ".def"), link)

counts = {}
for lib in assigned.values():
    counts[lib or "unpref"] = counts.get(lib or "unpref", 0) + 1
print("mapmods:", counts)
