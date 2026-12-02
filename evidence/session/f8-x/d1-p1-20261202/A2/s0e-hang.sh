#!/bin/bash
# P1 0e: real hang. Long command running, SIGSTOP the daemon's main pid (construction), measure supervisor recovery.
set -u
J=/data/data/com.termux/files/home/f8x-d1-p1-20261202-A2; C=/root/.local/bin/f8c5; TR=$J/test-run; cd $J
read -r P0 S0 < $TR/f8d7.pid; [ "$(cat /proc/$P0/comm)" = f8d7 ] || { echo "no test daemon"; exit 2; }
rm -f hang-probe.ctr long.out long.rc hp.out hp.rc
( F8C_SOCK=$TR/f8d7.sock $C 'for i in $(seq 1 120); do echo $i; sleep 1; done; exit 7' > long.out 2>&1; echo $? > long.rc ) &
sleep 10; t0=$EPOCHREALTIME; kill -STOP $P0; echo "construction: SIGSTOP main pid=$P0 starttime=$S0 at t0"
sleep 2; ( F8C_SOCK=$TR/f8d7.sock $C "echo X >> $J/hang-probe.ctr" > hp.out 2>&1; echo $? > hp.rc ) &
tu= tr= newp=; while :; do now=$EPOCHREALTIME; el=$(python3 -c "print(round($now-$t0,1))")
  [ -z "$tu" ] && [ -e $TR/unhealthy ] && tu=$el
  if [ -z "$tr" ]; then { read -r p _ < $TR/f8d7.pid; } 2>/dev/null; [ -n "${p:-}" ] && [ "$p" != "$P0" ] && [ "$(cat /proc/$p/comm 2>/dev/null)" = f8d7 ] && { tr=$el; newp=$p; }; fi
  python3 -c "import sys; sys.exit(0 if $now-$t0 >= 150 else 1)" && break; sleep 1; done
echo "unhealthy_at=${tu:-never}s (gate <=20) restart_at=${tr:-never}s (gate <=75) new_pid=${newp:-none}"
echo "old pid $P0 alive after: $(cat /proc/$P0/comm 2>/dev/null || echo gone)"
wait
echo "long: lines=$(grep -c '^[0-9]*$' long.out) last=$(tail -1 long.out) rc=$(cat long.rc) (gate 120 lines, rc 7)"
echo "hang-probe request: rc=$(cat hp.rc) msg=$(tr '\n' ' ' < hp.out) ctr_lines_at_150s=$( [ -e hang-probe.ctr ] && wc -l < hang-probe.ctr || echo 0) (gate rc 125, 0 lines)"
me=$(sed -n 's/^TracerPid:\s*//p' /proc/self/status); th=$(F8C_SOCK=$TR/f8d7.sock $C 'sed -n "s/^TracerPid:\s*//p" /proc/self/status'); r=$?
echo "after recovery: rc=$r tracer=$th caller_tracer=$me own=$([ -n "$th" ] && [ "$th" != "$me" ] && echo yes || echo no)"
grep -E "HANG|construction|start script|unhealthy" $TR/health.log | tail -6
