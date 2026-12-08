#!/bin/bash
# reg-all.sh — whole regression of the fast path under proot-fp. Needs job/run-fp.sh, run-live.sh, binds.txt
# (gen-runners.py, from inside the guest) and the job wrappers (mk-jobs.sh). Each heavy step runs behind its own
# f8-heavy memory gate (one long gated command once let Chromium and Electron exhaust memory and Termux was killed).
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}; cd $W
# red controls are rebuilt from the current source every time: stale mutant binaries once stayed off under a newer
# proot-fp (patch 14 holds the trampoline page) and agreed with proot for the wrong reason
./make-mutants.sh libf8fp.c mut | tail -1 || exit 1
rm -rf mut-open/mut-*; ./make-mutants-open.sh libf8fp.c mut-open | tail -1 || exit 1
gcc -O2 -shared -fPIC -o mut-open/old-pre-review2.so old-pre-review2-p14.c || exit 1
B() { F8_HEAVY_MIN_MB=${2:-1500} f8-heavy timeout 900 /usr/local/bin/termux-bg-run --timeout 800 --tail 80 "$1" 2>&1 | grep -v "^===\|TERMUX_BG\|rm: cannot"; }
echo "### review"; F8_HEAVY_MIN_MB=1500 f8-heavy bash run-review.sh | tail -40
echo "### stat diff"; B job/n-diff.sh | tail -25
./reg-rest.sh
