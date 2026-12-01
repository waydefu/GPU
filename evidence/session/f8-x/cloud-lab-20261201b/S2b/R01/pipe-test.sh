#!/bin/bash
# H3S2-3：SIGPIPE 語意；比較原生 bash -c 與經 f8c3 的 rc／stderr／stdout
sock=$1
for s in 'seq 1 1000000 | head -1' 'yes | head -1' '(seq 1 1000000; echo rc=$? >&2) | head -1'; do
  a=$(bash -c "$s" 2>&1; echo "rc=$?"); b=$(F8C_SOCK=$sock /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3 "$s" 2>&1; echo "rc=$?")
  [ "$a" = "$b" ] && echo "PASS 管線語意相同: $s -> $(echo $a | tr '\n' ' ')" || echo "FAIL $s native='$a' sharded='$b'"
done
