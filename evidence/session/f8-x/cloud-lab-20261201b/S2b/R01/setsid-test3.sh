#!/bin/bash
# setsid 離群子行程在「client 被 SIGKILL」後是否存活（zombie 視為已死）。usage: setsid-test.sh <arm> [n]
S=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s1s2; B=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b; arm=$1; n=${2:-8}; M=$B/tmp-$arm; mkdir -p $M
cmd(){ case $arm in v1) exec "$S/bin1/f8-offload" "$@";; v15) exec "$S/bin15/f8-offload" "$@";; v2d) F8C_SOCK=/tmp/r01s2b/d3.sock exec "$B/f8c3" "$@";; v2r) F8C_SOCK=/tmp/r01s2b/r3.sock exec "$B/f8c3" "$@";; nq) F8C_SOCK=/tmp/r01s2b/nq.sock exec "$B/f8c3" "$@";; esac; }
alive_p(){ [ -r /proc/$1/stat ] || return 1; s=$(sed -E 's/^[0-9]+ \(.*\) (.) .*/\1/' /proc/$1/stat); [ "$s" != Z ] && [ "$s" != X ]; }
alive=0; reg=0
for i in $(seq $n); do rm -f $M/s$i $M/g$i
  ( cmd "setsid bash -c 'echo \$\$ > $M/s$i; exec sleep 300' & echo \$\$ > $M/g$i; sleep 300" ) & cp=$!; sleep 1.3; kill -9 $cp 2>/dev/null; sleep 1.5
  p=$(cat $M/s$i 2>/dev/null); g=$(cat $M/g$i 2>/dev/null)
  if [ -z "$p" ]; then echo "INVALID iter $i: setsid child never started"; continue; fi
  if alive_p $p; then alive=$((alive+1)); kill -9 $p 2>/dev/null; echo "iter $i setsid-child $p ALIVE"; fi
  if alive_p $g; then reg=$((reg+1)); kill -9 $g 2>/dev/null; echo "iter $i 一般子行程 $g ALIVE"; fi
done
echo "RESULT $arm setsid-alive=$alive/$n ordinary-alive=$reg/$n"
