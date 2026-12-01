#!/bin/bash
# runs INSIDE the caller tracer (fast9+09c x86 build). $1 = IGN|DFL caller disposition for SIGPIPE.
[ "$1" = IGN ] && trap '' PIPE
echo "caller SigIgn bit13=$(( (0x$(awk '/^SigIgn/{print $2}' /proc/self/status) >> 12) & 1 ))"
echo "guest-via-v2 SigIgn bit13=$(F8C_SOCK=$SOCK ./f8c3 'echo $(( (0x$(awk "/^SigIgn/{print \$2}" /proc/self/status) >> 12) & 1 ))' 2>&1)"
for s in 'seq 1 1000000 | head -1' 'yes | head -1'; do
  a=$(F8C_SOCK=$SOCK ./f8c3 "$s" 2>&1; echo "rc=$?"); b=$(bash -c "$s" 2>&1; echo "rc=$?")
  [ "$a" = "$b" ] && echo "PASS  $s" || echo "FAIL  $s  native=[$(echo $b)] v2=[$(echo $a)]"
done
