#!/usr/bin/env bash
# Runs the reference test runners (../f8-redline.test.sh, ../f8-redline.client-test.sh) against HOOK
# (default: the Rust release binary). Exit 1 on any mismatch. They never touch the real decision log or passes.
#   HOOK="python3 -I -S ../f8-redline.py" ./test.sh   runs the same cases against Python.
d=$(cd "$(dirname "$0")" && pwd)
HOOK=${HOOK:-$d/target/release/f8-redline}
# the binary's drift guard compares against this file: the reference in this tree, never an installed copy
export F8_REDLINE_PY=${F8_REDLINE_PY:-$d/../f8-redline.py}
# pyclass.rs tables and MAX_DEPTH (src/pyjson.rs) were taken from one CPython; another one may differ.
pyv=$(python3 -c 'import sys;print(sys.version.split()[0])')
genv=$(sed -n '1s/.* from Python \([^ ]*\) .*/\1/p' "$d/src/pyclass.rs")
[ "$pyv" = "$genv" ] || { echo "python3 is $pyv but src/pyclass.rs was generated from ${genv:-?}: regenerate with" \
  "'python3 -I tools/gen_pyclass.py > src/pyclass.rs', re-measure MAX_DEPTH in src/pyjson.rs, rebuild."; exit 1; }
ulimit -v 1500000  # a runaway hook must not push the phone into lmkd
fail=0
HOOK=$HOOK bash "$d/../f8-redline.test.sh" || fail=1
# --client codex|hermes|agy: the reference runner, pointed at the same hook (it appends --client X)
HOOK=$HOOK bash "$d/../f8-redline.client-test.sh" || fail=1
exit $fail
