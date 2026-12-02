#!/bin/bash
# drive3.sh <H> <proot-fast8> <loader> — f8d7 (Rust, B2) cloud behaviour tests, CLOUD-x86_64-VM. Every daemon runs
# only for its block; every kill below is construction on a pid this script started or identified (logged).
H=$1; P=$2; LD=$3; J=$H/job; S=/tmp/f8x7r; mkdir -p $S; cd $J
tracer() { env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD -u F8C_SOCK PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD timeout 300 "$P" --rootfs=/ --cwd=$J --link2symlink /bin/bash -c "$1" 2>&1 | grep -v '^proot warning'; }
start() { "$1" $S/s.sock relay ${3:-32} 0 / > "$H/d-$2.log" 2>&1 < /dev/null & DP=$!; sleep 0.5; echo "$S/s.sock" > $J/ca1/sock.path; }
stop() { kill $DP; wait $DP 2>/dev/null; echo "   daemon $1 stopped (pid $DP)"; }
kids() { local n=0 c; for c in /proc/[0-9]*/stat; do [ "$(cut -d' ' -f4 $c 2>/dev/null)" = "$1" ] && n=$((n+1)); done; echo $n; }
probe='echo caller=$(sed -n "s/^TracerPid:\s*//p" /proc/self/status) guest=$(F8C_SOCK='$S'/s.sock ./ca1/v2/f8c3 "sed -n \"s/^TracerPid:\\s*//p\" /proc/self/status"; echo " rc=$?")'
echo "== B1 end-to-end comm spoof (untraced client named TracerPid:<T of a live allowlisted tracer>)"
env -u CLAUDE_PROJECT_DIR PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD "$P" --rootfs=/ --cwd=$J --link2symlink /bin/sleep 120 > /dev/null 2>&1 & TP=$!; sleep 1
echo "   construction: decoy tracer pid=$TP"
for v in c-old-2a288b9:$H/c-f8d6-old-2a288b9 rust-f8d7:$H/f8d7; do n=${v%%:*}; rm -f $H/spoofed-$n; start "${v#*:}" spoof-$n
  echo "-- daemon=$n replies: $("$H/spoof" $S/s.sock $TP "echo ran > $H/spoofed-$n" 2>&1 | tr '\n' ' ')"; sleep 1
  [ -e $H/spoofed-$n ] && echo "   script RAN (identity gate bypassed)" || echo "   script did not run"; stop $n; done
echo "   construction: kill decoy tracer pid=$TP"; kill $TP; wait $TP 2>/dev/null
echo "== B2 semantic list (ca1b-semantic.sh, arm v2, client f8c4) daemon=f8d7"; start "$H/f8d7" sem; rm -f $H/sem-f8d7.tsv
tracer "bash ./ca1b-semantic.sh $J v2 $H/sem-f8d7.tsv 5 1200 30 0" > /dev/null; stop sem
awk -F'\t' '{print $3, $4}' $H/sem-f8d7.tsv | sort | uniq -c
echo "== B3 red: allowlist does not contain the caller's tracer"; start "$H/f8d7-wrongexe" wrongexe; tracer "$probe"; stop wrongexe; grep -h "reject" $H/d-wrongexe.log | sort | uniq -c
for k in high low missing; do echo "== B4 memory gate: fake MemAvailable=$k"; start "$H/f8d7-mem-$k" mem-$k; tracer "$probe"; stop mem-$k; grep -h "reject" $H/d-mem-$k.log || echo "   (no reject logged)"; done
loop() { rm -f $H/ctr; tracer "for i in \$(seq 1 $2); do F8C_SOCK=$S/s.sock $H/$1 'echo x >> $H/ctr' >/dev/null 2>&1; echo \$?; done | sort | uniq -c"; echo "   runs=$(wc -l < $H/ctr 2>/dev/null || echo 0)"; }
echo "== B5 reject-path race: memory gate, client f8c4 x40"; start "$H/f8d7-mem-low" race; loop c-f8c4 40; stop race
echo "== B5 reject-path race: cap (max_active=1, slot held by a 6 s command), client f8c4 x20"; start "$H/f8d7" cap 1
tracer "F8C_SOCK=$S/s.sock $H/c-f8c4 'sleep 6' & sleep 1; rm -f $H/ctr2; for i in \$(seq 1 20); do F8C_SOCK=$S/s.sock $H/c-f8c4 'echo x >> $H/ctr2' >/dev/null 2>&1; echo \$?; done | sort | uniq -c; echo \"   runs=\$(wc -l < $H/ctr2)\"; wait"; stop cap; echo "   cap rejects logged=$(grep -c 'reject (cap)' $H/d-cap.log)"
gp='T=$(F8C_SOCK='$S'/s.sock ./ca1/v2/f8c3 "sed -n \"s/^TracerPid:\\s*//p\" /proc/self/status"); I=$(sed -n "s/^SigIgn:\s*//p" /proc/$T/status); echo "   new tracer pid=$T SigIgn=$I SIGPIPE-ignored=$(( (0x$I >> 12) & 1 ))"'
for v in f8d7 f8d7-redpipe; do echo "== B6 (G5) SIGPIPE disposition of the tracer the daemon starts: $v"; start "$H/$v" g5-$v; tracer "$gp"; stop g5-$v; done
echo "== F1 caller tracer started with separate-value options (-r / -w <dir>)"
for v in c-f8d6-fixed f8d7; do start "$H/$v" f1-$v; env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD timeout 60 "$P" -r / -w $J --link2symlink /bin/bash -c "$probe; echo marker; F8C_SOCK=$S/s.sock ./ca1/v2/f8c3 'echo hello-from-guest'; echo \"   cmd rc=\$?\"" 2>&1 | grep -v '^proot warning' | sed "s/^/   $v: /"; stop f1-$v; grep -h "reject" $H/d-f1-$v.log | sort | uniq -c; done
echo "== F2 idle connections (3 connect, send nothing): handlers left after 4 s"
for v in c-f8d6-fixed f8d7-timeout2; do start "$H/$v" f2-$v
  python3 -c "
import socket,time
cs=[]
for i in range(3):
  s=socket.socket(socket.AF_UNIX); s.connect('$S/s.sock'); cs.append(s)
time.sleep(4.5); print(open('/dev/stdin').read() if False else '', end='')
" & PY=$!; sleep 4; echo "   $v: handler processes alive=$(kids $DP)"; wait $PY; stop f2-$v; done
echo "== F3 a handler killed by SIGSEGV: does the daemon record it?"
for v in c-f8d6-fixed f8d7; do start "$H/$v" f3-$v
  python3 -c "
import socket,time
s=socket.socket(socket.AF_UNIX); s.connect('$S/s.sock'); time.sleep(3)
" & PY=$!; sleep 1; HP=$(for c in /proc/[0-9]*/stat; do [ "$(cut -d' ' -f4 $c)" = "$DP" ] && cut -d' ' -f1 $c; done | head -1)
  echo "   construction: SIGSEGV handler pid=$HP (child of daemon $DP)"; kill -SEGV $HP; sleep 0.5
  python3 -c "import socket; s=socket.socket(socket.AF_UNIX); s.connect('$S/s.sock'); s.close()"; sleep 0.5; wait $PY
  stop f3-$v; echo "   $v log: $(grep -h 'signal' $H/d-f3-$v.log || echo '(nothing about the killed handler)')"; done
echo "== F4 caller tracer argv[0] is a bare name and the tracer's PATH starts with a dir holding a fake proot-fast8"
for v in c-f8d6-fixed f8d7; do rm -f $H/evil-ran-$v; start "$H/$v" f4-$v
  env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD PATH=$H/evil:$PATH EVIL_MARK=$H/evil-ran-$v PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD bash -c "exec -a proot-fast8 '$P' --rootfs=/ --cwd=$J --link2symlink /bin/bash -c '$probe'" 2>&1 | grep -v '^proot warning' | sed "s/^/   $v: /"
  stop f4-$v; [ -e $H/evil-ran-$v ] && echo "   $v: FAKE proot-fast8 WAS EXECUTED" || echo "   $v: fake not executed"; done
rm -rf $S
for c in /proc/[0-9]*; do [ "${c#/proc/}" = "$$" ] && continue; e=$(readlink $c/exe 2>/dev/null); st=$(sed -n 's/^State:\s*//p' $c/status 2>/dev/null); case "$e" in *scratchpad/b2*|*ek-dryrun4*) case "$st" in Z*) ;; *) echo "LEFTOVER ${c#/proc/} $st $e";; esac;; esac; done; echo leftover-check-done
