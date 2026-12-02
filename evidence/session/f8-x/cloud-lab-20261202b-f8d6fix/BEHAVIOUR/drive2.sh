#!/bin/bash
# drive2.sh <H> <proot-fast8> <loader> <old-f8d6>: cloud checks for the fixed f8d6 (CLOUD-x86_64-VM).
H=$1; P=$2; LD=$3; OLD=$4; J=$H/job; S=/tmp/f8x7; mkdir -p $S; cd $J
tracer() { env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD -u F8C_SOCK PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD timeout 300 "$P" --rootfs=/ --cwd=$J --link2symlink /bin/bash -c "$1" 2>&1 | grep -v '^proot warning'; }
start() { "$1" $S/s.sock relay 32 0 / > "$H/d-$2.log" 2>&1 < /dev/null & DP=$!; sleep 0.5; echo "$S/s.sock" > $J/ca1/sock.path; }
stop() { kill $DP; wait $DP 2>/dev/null; echo "daemon $1 stopped (pid $DP)"; }
probe='echo caller=$(sed -n "s/^TracerPid:\s*//p" /proc/self/status) guest=$(F8C_SOCK='$S'/s.sock ./ca1/v2/f8c3 "sed -n \"s/^TracerPid:\\s*//p\" /proc/self/status"; echo " rc=$?")'
echo "== gate unit test (test-f8d6-gate.c), native and in a guest"; "$H/tgate"; tracer "$H/tgate"
echo "== end-to-end comm spoof: untraced native client named TracerPid:<T of a live allowlisted tracer>"
env -u CLAUDE_PROJECT_DIR PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD "$P" --rootfs=/ --cwd=$J --link2symlink /bin/sleep 120 > /dev/null 2>&1 & TP=$!; sleep 1
echo "construction: decoy tracer pid=$TP exe=$(readlink /proc/$TP/exe)"
for v in old:$OLD fixed:$H/f8d6-fixed; do n=${v%%:*}; b=${v#*:}; rm -f $H/spoofed-$n; start "$b" spoof-$n
  echo "-- daemon=$n: replies: $("$H/spoof" $S/s.sock $TP "echo ran > $H/spoofed-$n" 2>&1 | tr '\n' ' ')"; sleep 1
  [ -e $H/spoofed-$n ] && echo "   script RAN (identity gate bypassed)" || echo "   script did not run"; stop spoof-$n; done
echo "construction: kill decoy tracer pid=$TP"; kill $TP; wait $TP 2>/dev/null
echo "== semantic list (ca1b-semantic.sh, arm v2) daemon=f8d6-fixed"; start "$H/f8d6-fixed" sem; rm -f $H/sem-f8d6-fixed.tsv
tracer "bash ./ca1b-semantic.sh $J v2 $H/sem-f8d6-fixed.tsv 5 1200 30 0" > /dev/null; stop sem
awk -F'\t' '{print $3, $4}' $H/sem-f8d6-fixed.tsv | sort | uniq -c
echo "== red control: allowlist does not contain the caller's tracer"; start "$H/f8d6-wrongexe" wrongexe; tracer "$probe"; stop wrongexe
for k in high low missing; do echo "== memory gate: fake MemAvailable=$k"; start "$H/f8d6-mem-$k" mem-$k; tracer "$probe"; stop mem-$k; grep -h "reject" $H/d-mem-$k.log || echo "(no reject logged)"; done
rm -rf $S
for c in /proc/[0-9]*; do [ "${c#/proc/}" = "$$" ] && continue; e=$(readlink $c/exe 2>/dev/null); st=$(sed -n 's/^State:\s*//p' $c/status 2>/dev/null); case "$e" in *harden2*|*ek-dryrun4*) case "$st" in Z*) ;; *) echo "LEFTOVER ${c#/proc/} $st $e";; esac;; esac; done; echo leftover-check-done
