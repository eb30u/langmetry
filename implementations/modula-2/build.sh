#!/bin/bash
# Build the Modula-2 calculator with GNU Modula-2 13.3.0 from the bundled
# WSL overlay in .tools/v35/linux.  Idempotent local toolchain fixes are
# applied first (missing plugin/crt files copied from the host GCC 13,
# unversioned libm2*.so links, per-library DEFINITION layout via mapmods.py).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
V="$REPO/.tools/v35/linux/usr"
LIBEXEC="$V/libexec/gcc/x86_64-linux-gnu/13"
export PATH="$V/bin:$PATH"
export LD_LIBRARY_PATH="$V/lib/x86_64-linux-gnu:$V/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export LIBRARY_PATH="$V/lib/x86_64-linux-gnu:$V/lib:/usr/lib/gcc/x86_64-linux-gnu/13:/usr/lib/x86_64-linux-gnu${LIBRARY_PATH:+:$LIBRARY_PATH}"

[ -f "$LIBEXEC/liblto_plugin.so" ] || cp /usr/libexec/gcc/x86_64-linux-gnu/13/liblto_plugin.so "$LIBEXEC/" 2>/dev/null || true
[ -f "$LIBEXEC/crtbeginS.o" ] || cp /usr/lib/gcc/x86_64-linux-gnu/13/crtbeginS.o "$LIBEXEC/" 2>/dev/null || true
[ -f "$LIBEXEC/crtendS.o" ] || cp /usr/lib/gcc/x86_64-linux-gnu/13/crtendS.o "$LIBEXEC/" 2>/dev/null || true
for l in m2cor m2iso m2pim m2log m2min; do
  ln -sf "lib$l.so.18" "$V/lib/x86_64-linux-gnu/lib$l.so"
done

python3 "$HERE/mapmods.py" "$V" "$HERE"

cd "$HERE"
gm2-13 -B "$LIBEXEC/" -flibs=m2pim,m2iso,m2log,m2cor,m2min \
  -I"$HERE" -I"$HERE/.m2defs/unpref" \
  calc.mod -o calc
