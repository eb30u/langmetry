#!/usr/bin/env bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$DIR/../.." && pwd)"
V="${POLYCALC_OBJC_OVERLAY:-$ROOT/.tools/v35/linux/usr}"

export LD_LIBRARY_PATH="$V/lib/x86_64-linux-gnu:$V/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$DIR/calc" "$@"
