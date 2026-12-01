#!/bin/bash
B=$1
mine=$(grep TracerPid /proc/self/status | awk '{print $2}'); sh=0; inpl=0
A='(sleep 301 >/dev/null 2>&1 &); grep TracerPid /proc/self/status'
Bs='setsid sleep 301 >/dev/null 2>&1 & grep TracerPid /proc/self/status'
for i in $(seq 1 100); do
  if [ $((i%2)) = 1 ]; then sc=$A; else sc=$Bs; fi
  out=$(F8C_SOCK=/tmp/r01s2b/cap.sock $B/f8c3 "$sc" | awk '{print $2}')
  if [ "$out" != "$mine" ]; then sh=$((sh+1)); else inpl=$((inpl+1)); fi
done
echo "requests=100 sharded=$sh in-place(fallback)=$inpl"
