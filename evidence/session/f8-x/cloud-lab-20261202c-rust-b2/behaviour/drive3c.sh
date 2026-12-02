#!/bin/bash
# drive3c.sh <H> — G5, third measurement tool (criteria unchanged). drive3b read the tracer PRoot's own SigIgn, but
# PRoot ignores many signals itself (SigIgn 7ffffffe7fc0d053 in both builds), so it cannot show what the daemon
# passed at exec. strace passes the disposition it was started with to its tracee (checked natively: parent IGN →
# child bit 12 set; DFL → clear), so here the caller's tracer is `strace -f`, f8d7 is built with
# F8D_TRACER_EXE=/usr/bin/strace, and the guest command prints its own SigIgn under the strace the daemon starts.
H=$1; J=$H/job; S=/tmp/f8x7g; mkdir -p $S; cd $J
for v in f8d7-g5 f8d7-g5-redpipe; do echo "== G5 (strace tracer) daemon=$v"
  "$H/$v" $S/s.sock relay 32 0 / > "$H/d-g5c-$v.log" 2>&1 < /dev/null & DP=$!; sleep 0.5
  env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD PROOT_L2S_DIR=$J/l2s timeout 60 strace -f -o/dev/null /bin/bash -c "
    echo \"   caller TracerPid=\$(sed -n 's/^TracerPid:\s*//p' /proc/self/status) caller SigIgn=\$(sed -n 's/^SigIgn:\s*//p' /proc/self/status)\"
    F8C_SOCK=$S/s.sock $H/c-f8c4 'I=\$(sed -n \"s/^SigIgn:\\s*//p\" /proc/self/status); T=\$(sed -n \"s/^TracerPid:\\s*//p\" /proc/self/status); echo \"   guest via daemon: TracerPid=\$T SigIgn=\$I SIGPIPE-ignored=\$(( (0x\$I >> 12) & 1 ))\"'
    echo \"   client rc=\$?\""
  kill $DP; wait $DP 2>/dev/null; echo "   daemon stopped (pid $DP); rejects: $(grep -c reject $H/d-g5c-$v.log)"; done
rm -rf $S
