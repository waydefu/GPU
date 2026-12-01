#!/bin/bash
cd /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R04/exp
export PAGE=page3.html BUSY=13
i=0
for arm in free pin1 pin2 pin1 free pin2; do
 i=$((i+1)); D=$((130+i))
 case $arm in free) T="";; pin1) T="taskset -c 2";; pin2) T="taskset -c 2,3";; esac
 flock /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/.bench.lock $T ./run2.sh pinB_${i}_$arm $D 1 0
done
echo done > out/ex6.done
