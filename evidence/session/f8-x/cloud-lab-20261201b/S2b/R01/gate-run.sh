#!/bin/bash
# 閘門：loadavg1 < 1.5 才執行；最多等 GATE_WAIT 秒，等不到記 NOT_RUN（不放寬）。
B=$1; F8X=$2; WAIT=${3:-100}; OUT=$B/results/abba3-gated.csv
for ((t=0;t<WAIT;t+=2)); do read -r la _ < /proc/loadavg; awk -v l=$la 'BEGIN{exit !(l<1.5)}' && { flock $F8X/lab/.bench.lock $B/gp.sh bash $B/abba3.sh 30 $OUT; echo RUN loadavg_at_start=$la > $B/results/abba3-gate-status.txt; exit 0; }; sleep 2; done
echo "NOT_RUN: loadavg1 never < 1.5 within ${WAIT}s (last=$la)" > $B/results/abba3-gate-status.txt; cat /proc/loadavg >> $B/results/abba3-gate-status.txt; ps -eo pcpu,pid,args --no-headers --sort=-pcpu | head -4 | cut -c1-110 >> $B/results/abba3-gate-status.txt
