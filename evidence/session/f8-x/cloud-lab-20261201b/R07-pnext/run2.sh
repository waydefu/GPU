#!/bin/bash
cd "$(dirname "$0")"; export F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
PN=$PWD/src-pn/target/release/proot; UP=$PWD/proot-up; UP2=$PWD/proot-up2; W=$F8X/work/R07
L="flock $F8X/lab/.bench.lock"
echo "run2 start $(date -u +%T)" >> run.log
$L python3 bench.py git4p git4p.csv 12 UP=$UP PN=$PN >> run.log 2>&1; echo "git4p done $(date -u +%T)" >> run.log
for p in b c d; do $L python3 bench.py stat4 stat4$p.csv 2 UP=$UP PN=$PN >> run.log 2>&1; echo "stat4$p done $(date -u +%T)" >> run.log; done
$L python3 bench.py git1 aa.csv 8 UP=$UP UP2=$UP2 >> run.log 2>&1; echo "aa done $(date -u +%T)" >> run.log
./hygiene.sh $W > hygiene-after.txt
echo ALLDONE >> run.log
