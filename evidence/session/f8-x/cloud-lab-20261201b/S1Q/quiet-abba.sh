#!/bin/bash
# 持鎖（等待＋量測全程）→ 等 loadavg1<1.5（最多 1200 s）→ 三臂 ABBA n=30 → 釋放。等不到記 NOT_RUN。
F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x; B=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b; OUT=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s1q; exec 9>$F8X/lab/.bench.lock; flock 9
t0=$(date +%s); echo "lock acquired $(date -u +%FT%TZ)" > $OUT/status.txt
while :; do read -r la _ < /proc/loadavg; awk -v l=$la 'BEGIN{exit !(l<1.5)}' && break; [ $(($(date +%s)-t0)) -ge 1200 ] && { echo "NOT_RUN: loadavg1 never <1.5 in 1200s (last=$la)" >> $OUT/status.txt; ps -eo pcpu,pid,args --no-headers --sort=-pcpu | head -5 | cut -c1-110 >> $OUT/status.txt; exit 0; }; sleep 5; done
echo "gate open: loadavg1=$la after $(($(date +%s)-t0)) s" >> $OUT/status.txt
$B/gp.sh bash $B/abba3.sh 30 $OUT/abba3-quiet.csv; echo "done $(date -u +%FT%TZ) rc=$?" >> $OUT/status.txt
