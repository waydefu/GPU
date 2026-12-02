#!/bin/bash
# race.sh <H> <proot-fast8> <loader>: client behaviour when the daemon rejects before reading (memory gate, cap).
H=$1; P=$2; LD=$3; J=$H/job; S=/tmp/f8x8; mkdir -p $S; cd $J
tracer() { env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD -u F8C_SOCK PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD timeout 300 "$P" --rootfs=/ --cwd=$J --link2symlink /bin/bash -c "$1" 2>&1 | grep -v '^proot warning'; }
loop() { echo "-- client=$1 x40 (rc counts; script runs counted in a file)"; rm -f $H/ctr; tracer "for i in \$(seq 1 40); do F8C_SOCK=$S/s.sock $H/$1 'echo ok; echo x >> $H/ctr' >/dev/null 2>&1; echo \$?; done | sort | uniq -c"; echo "   runs=$(wc -l < $H/ctr 2>/dev/null || echo 0)"; }
echo "== daemon rejects at accept: memory gate (fake MemAvailable 1 GB)"
"$H/f8d6-mem-low" $S/s.sock relay 32 0 / > $H/d-race2.log 2>&1 < /dev/null & DP=$!; sleep 0.5
for c in c-f8c3 c-f8c4 c-red-delay c-f8c4-delay; do loop $c; done
kill $DP; wait $DP 2>/dev/null; echo "daemon stopped; rejects logged=$(grep -c reject $H/d-race2.log)"
echo "== daemon rejects at accept: concurrency cap (max_active=1, slot held by a 6 s command)"
"$H/f8d6-fixed" $S/s.sock relay 1 0 / > $H/d-cap.log 2>&1 < /dev/null & DP=$!; sleep 0.5
tracer "F8C_SOCK=$S/s.sock $H/c-f8c4 'sleep 6' & sleep 1; for c in c-f8c3 c-f8c4; do rm -f $H/ctr2; for i in \$(seq 1 20); do F8C_SOCK=$S/s.sock $H/\$c 'echo x >> $H/ctr2' >/dev/null 2>&1; echo \"\$c \$?\"; done | sort | uniq -c; echo \"   runs=\$(wc -l < $H/ctr2)\"; done; wait"
kill $DP; wait $DP 2>/dev/null; echo "daemon stopped; cap rejects logged=$(grep -c 'reject (cap)' $H/d-cap.log)"
rm -rf $S
