#!/bin/bash
# drive.sh <H> <proot-fast8> <loader>: f8d6 cloud functional tests (CLOUD-x86_64-VM). Each daemon runs only for its block.
H=$1; P=$2; LD=$3; J=$H/job; S=/tmp/f8x6; mkdir -p $S; cd $J
tracer() { env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD -u F8C_SOCK PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD timeout 300 "$P" --rootfs=/ --cwd=$J --link2symlink /bin/bash -c "$1" 2>&1 | grep -v '^proot warning'; }
start() { "$H/$1" $S/s.sock relay 32 0 / > "$H/d-$2.log" 2>&1 < /dev/null & DP=$!; sleep 0.5; echo "$S/s.sock" > $J/ca1/sock.path; }
stop() { kill $DP; wait $DP 2>/dev/null; echo "daemon $1 stopped (pid $DP)"; }
probe='echo caller=$(sed -n "s/^TracerPid:\s*//p" /proc/self/status) guest=$(F8C_SOCK='$S'/s.sock ./ca1/v2/f8c3 "sed -n \"s/^TracerPid:\\s*//p\" /proc/self/status"; echo " rc=$?")'
for d in f8d4 f8d6-gcc; do
  echo "== semantic list (ca1b-semantic.sh, arm v2) daemon=$d"; start $d $d; rm -f $H/sem-$d.tsv
  tracer "bash ./ca1b-semantic.sh $J v2 $H/sem-$d.tsv 5 1200 30 0"; stop $d
  awk -F'\t' '{print $3, $4, $2}' $H/sem-$d.tsv | sort | uniq -c | sort -rn | head -40
done
echo "== red control: allowlist does not contain the caller's tracer (f8d6 built with /usr/bin/env)"
start f8d6-wrongexe wrongexe; tracer "$probe"; stop wrongexe
for k in high low missing; do echo "== memory gate: fake MemAvailable=$k"; start f8d6-mem-$k mem-$k; tracer "$probe"; stop mem-$k; grep -h "reject" $H/d-mem-$k.log || echo "(no reject logged)"; done
rm -rf $S
for c in /proc/[0-9]*; do e=$(readlink $c/exe 2>/dev/null); st=$(sed -n 's/^State:\s*//p' $c/status 2>/dev/null); case "$e$(tr '\0' ' ' < $c/cmdline 2>/dev/null)" in *harden*|*ek-dryrun4*) case "$st" in Z*) ;; *) echo "LEFTOVER ${c#/proc/} $st $e";; esac;; esac; done; echo leftover-check-done
