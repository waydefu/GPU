#!/bin/bash
# drive3b.sh <H> <proot-fast8> <loader> — corrected re-measurement of two drive3.sh blocks whose tool was wrong
# (criteria unchanged; see FREEZE.md):
#  G5: drive3.sh read the new tracer's /proc status AFTER the command had finished (tracer gone, read failed, both
#      builds showed 0). Here the guest command itself reads its own tracer's SigIgn while the tracer is alive.
#  F3: drive3.sh used `kill -SEGV`. A Rust program installs a SIGSEGV handler (stack-overflow detection) that
#      ignores a SIGSEGV that is not a guard-page fault, so the handler survived. A real crash of f8d7 under
#      panic=abort is SIGABRT; here both daemons get SIGABRT. The SIGSEGV behaviour is recorded too.
H=$1; P=$2; LD=$3; J=$H/job; S=/tmp/f8x7s; mkdir -p $S; cd $J
tracer() { env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD -u F8C_SOCK PROOT_L2S_DIR=$J/l2s PROOT_LOADER=$LD timeout 300 "$P" --rootfs=/ --cwd=$J --link2symlink /bin/bash -c "$1" 2>&1 | grep -v '^proot warning'; }
start() { "$1" $S/s.sock relay 32 0 / > "$H/d-$2.log" 2>&1 < /dev/null & DP=$!; sleep 0.5; }
stop() { kill $DP; wait $DP 2>/dev/null; echo "   daemon $1 stopped (pid $DP)"; }
gp='F8C_SOCK='$S'/s.sock ./ca1/v2/f8c3 "T=\$(sed -n \"s/^TracerPid:\\s*//p\" /proc/self/status); I=\$(sed -n \"s/^SigIgn:\\s*//p\" /proc/\$T/status); echo \"   new tracer pid=\$T SigIgn=\$I SIGPIPE-ignored=\$(( (0x\$I >> 12) & 1 ))\""'
for v in f8d7 f8d7-redpipe; do echo "== G5 (corrected) $v"; start "$H/$v" g5b-$v; tracer "$gp"; stop g5b-$v; done
hp() { for c in /proc/[0-9]*/stat; do [ "$(cut -d' ' -f4 $c 2>/dev/null)" = "$DP" ] && cut -d' ' -f1 $c; done | head -1; }
for sig in ABRT SEGV; do for v in c-f8d6-fixed f8d7; do
  echo "== F3 (corrected) daemon=$v, handler gets SIG$sig"; start "$H/$v" f3b-$v-$sig
  python3 -c "
import socket,time
s=socket.socket(socket.AF_UNIX); s.connect('$S/s.sock'); time.sleep(3)
" & PY=$!; sleep 1; HP=$(hp); echo "   construction: SIG$sig to handler pid=$HP (child of daemon $DP)"; kill -$sig $HP; sleep 0.5
  [ -e /proc/$HP ] && echo "   handler $HP still alive after SIG$sig: $(sed -n 's/^State:\s*//p' /proc/$HP/status)" || echo "   handler $HP gone"
  python3 -c "import socket; s=socket.socket(socket.AF_UNIX); s.connect('$S/s.sock'); s.close()"; sleep 0.5; wait $PY
  stop f3b-$v-$sig; echo "   log: $(grep -h 'ended by signal' $H/d-f3b-$v-$sig.log || echo '(nothing about the killed handler)')"; done; done
rm -rf $S
for c in /proc/[0-9]*; do [ "${c#/proc/}" = "$$" ] && continue; e=$(readlink $c/exe 2>/dev/null); st=$(sed -n 's/^State:\s*//p' $c/status 2>/dev/null); case "$e" in *scratchpad/b2*|*ek-dryrun4*) case "$st" in Z*) ;; *) echo "LEFTOVER ${c#/proc/} $st $e";; esac;; esac; done; echo leftover-check-done
