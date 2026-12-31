#!/bin/sh
# Thin POSIX launcher for calc.wren. wren-cli 0.4 has no script-level stderr
# or exit-status API, so this wrapper translates calc.wren's internal error
# marker into stderr plus exit code 1, and terminates stdin with a blank line.

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TMPOUT="${TMPDIR:-/tmp}/polycalc_wren_$$.out"
TMPIN="${TMPDIR:-/tmp}/polycalc_wren_$$.in"

has_expr=0
expect_ans_value=0
for arg in "$@"; do
  if [ "$expect_ans_value" -eq 1 ]; then
    expect_ans_value=0
    continue
  fi
  case "$arg" in
    --deg|--rad|--help|-h|--__wrapped) ;;
    --ans) expect_ans_value=1 ;;
    *)
      if [ "$expect_ans_value" -eq 1 ]; then
        expect_ans_value=0
      fi
      has_expr=1
      ;;
  esac
done

if [ "$has_expr" -eq 0 ] && [ "$expect_ans_value" -eq 0 ]; then
  cat > "$TMPIN"
  printf '\n\n' >> "$TMPIN"
  wren_cli "$DIR/calc.wren" --__wrapped < "$TMPIN"
  status=$?
  rm -f "$TMPIN"
  exit $status
fi

wren_cli "$DIR/calc.wren" --__wrapped "$@" > "$TMPOUT"
status=$?
if [ "$status" -ne 0 ]; then
  cat "$TMPOUT"
  rm -f "$TMPOUT"
  exit $status
fi

first=$(sed -n '1p' "$TMPOUT")
case "$first" in
  '#ERR#'*)
    printf '%s\n' "${first#'#ERR#'}" >&2
    rm -f "$TMPOUT"
    exit 1
    ;;
esac

cat "$TMPOUT"
rm -f "$TMPOUT"
exit 0
