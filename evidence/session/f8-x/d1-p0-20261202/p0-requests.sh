#!/bin/bash
# D1 P0 step 3 (guest, from a Claude Bash call): 100 requests, MAX_ACTIVE refusal, 40 KB request.
J=/data/data/com.termux/files/home/f8x-d1-p0-20261202; RUN=/data/data/com.termux/files/usr/var/run/f8d7
set -u
C=/root/.local/bin/f8c5; cd "$J" || exit 9
read -r d0 _ < "$RUN/f8d7.pid"; bad=0
for i in $(seq 1 100); do F8C_SOCK=$RUN/f8d7.sock "$C" 'true' || bad=$((bad+1)); done
read -r d1 _ < "$RUN/f8d7.pid"; alive=$([ "$(cat /proc/$d1/comm 2>/dev/null)" = f8d7 ] && echo yes || echo no)
echo "requests=100 nonzero=$bad daemon_before=$d0 after=$d1 alive=$alive"
# MAX_ACTIVE=1 test daemon (started natively beforehand at $J/test-run)
T=$J/test-run; : > fb.log; : > cap.ctr
F8C_SOCK=$T/f8d7.sock "$C" 'sleep 4' & hold=$!; sleep 1
F8C_SOCK=$T/f8d7.sock F8C_FALLBACK=$J/fbstub "$C" "echo RAN >> $J/cap.ctr"; rc=$?; wait $hold
echo "cap: rc=$rc fallback_calls=$(wc -l < fb.log) runs=$(wc -l < cap.ctr) $(head -1 fb.log)"; grep -c "reject (cap)" $T/f8d7.log
# 40 KB request on the production daemon
: > fb.log; : > big.ctr; pad=$(head -c 20000 /dev/zero | tr '\0' 'x')
F8C_SOCK=$RUN/f8d7.sock F8C_FALLBACK=$J/fbstub "$C" ": $pad$pad; echo RAN >> $J/big.ctr"; rc=$?
echo "big(40KB): rc=$rc fallback_calls=$(wc -l < fb.log) runs=$(wc -l < big.ctr)"
: > fb.log; : > small.ctr
F8C_SOCK=$RUN/f8d7.sock F8C_FALLBACK=$J/fbstub "$C" "echo RAN >> $J/small.ctr"; rc=$?
echo "control small: rc=$rc fallback_calls=$(wc -l < fb.log) runs=$(wc -l < small.ctr)"
