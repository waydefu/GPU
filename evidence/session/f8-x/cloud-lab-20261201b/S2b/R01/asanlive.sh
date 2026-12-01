export F8C_SOCK=/tmp/r01s2b/asan.sock
/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3 'seq 1 300000; echo e >&2; exit 3' 2>&1 | md5sum; echo rc=${PIPESTATUS[0]}
/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3 '(sleep 1 >/dev/null 2>&1 &) ; echo bg-ok'
( exec /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3 'sleep 30' ) & p=$!; sleep 1; kill -9 $p; sleep 1.5
/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3 'setsid sleep 301 >/dev/null 2>&1 & echo x' ; ( exec /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3 'setsid sleep 301 >/dev/null 2>&1 & sleep 30' ) & p=$!; sleep 1.2; kill -9 $p; sleep 1.5; echo asanlive-done
