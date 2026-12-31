#!/bin/bash
# Compile calc.sv into calc.vvp using bundled Icarus Verilog 12.0 (-g2012).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
IVROOT="$REPO/.tools/v35/iverilog/xt"
export LD_LIBRARY_PATH="$IVROOT/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
IV="$IVROOT/usr/bin/iverilog"
IBASE="$IVROOT/usr/lib/x86_64-linux-gnu/ivl"
cd "$HERE"
"$IV" -g2012 -B "$IBASE" -o calc.vvp calc.sv
