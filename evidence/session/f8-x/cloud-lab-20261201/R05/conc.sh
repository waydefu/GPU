#!/bin/bash
F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
cd $F8X/work/R05/r; P=$F8X/lab/termux-proot/src/proot; git checkout -q -- .; git clean -fdq
git config --unset core.fsmonitor; git config core.untrackedCache false
# RSS of an idle tracer (warm shard cost)
$P -r / -l -w $PWD sleep 3 & sp=$!; sleep 1; for p in $(pgrep -P $$ -f "proot -r"); do echo "tracer pid=$p RSS_kB=$(awk '/VmRSS/{print $2}' /proc/$p/status) children_RSS_kB=$(for c in $(pgrep -P $p); do awk '/VmRSS/{print $2}' /proc/$c/status; done|tr '\n' ' ')"; done; wait
echo "N,wall_ms,sum_cpu_ms"
for N in 1 2 4 8; do
 for rep in 1 2 3; do
  s=$(date +%s%N); pids=
  for i in $(seq 1 $N); do ( $P -r / -l -w $PWD git status --porcelain >/dev/null ) & pids="$pids $!"; done
  wait $pids; e=$(date +%s%N); echo "$N,$(( (e-s)/1000000 ))"
 done
done
