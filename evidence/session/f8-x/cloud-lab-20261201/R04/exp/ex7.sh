#!/bin/bash
cd /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R04/exp
export PAGE=page4.html
i=0
for spec in "1 150" "0 151" "0 152" "1 153" "1 154" "0 155"; do
 set -- $spec; i=$((i+1))
 flock /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/.bench.lock ./run2.sh small_${i}_shm$1 $2 $1 0
done
echo done > out/ex7.done
