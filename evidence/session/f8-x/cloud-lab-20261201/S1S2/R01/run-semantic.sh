#!/bin/bash
S=$(cd "$(dirname "$0")" && pwd); cd $S
for a in v2r v2d v1 v15; do ./gp.sh bash semantic.sh $a > results/semantic-$a.txt 2>&1; done
# 紅色對照：relay 但 F8D_NO_QUIT=1（只送 SIGTERM 到群組，不送 SIGQUIT）→ setsid 子行程應存活
./gp.sh bash semantic.sh nq > results/semantic-nq-redcontrol.txt 2>&1
echo ALLDONE > results/semantic-ALLDONE
