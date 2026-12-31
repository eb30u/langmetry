#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$DIR/../.." && pwd)"
V="${POLYCALC_OBJC_OVERLAY:-$ROOT/.tools/v35/linux/usr}"

gcc -x objective-c -O2 \
    -B "$V/libexec/gcc/x86_64-linux-gnu/13/" \
    -I"$V/lib/gcc/x86_64-linux-gnu/13/include" \
    -I"$V/include" \
    -L"$V/lib/gcc/x86_64-linux-gnu/13" \
    -o "$DIR/calc" "$DIR/calc.m" -lobjc -lm
