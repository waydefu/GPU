#!/bin/bash
# 量測批次（依 FREEZE.md；每案例各自持 .bench.lock；stat4 拆兩次持鎖以守「單次 ≤5 分鐘」，區塊總數仍為 12）
cd "$(dirname "$0")"; export F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
PN=$PWD/src-pn/target/release/proot; UP=$PWD/proot-up; UP2=$PWD/proot-up2; W=$F8X/work/R07
L="flock $F8X/lab/.bench.lock"
./hygiene.sh $W > hygiene-before.txt
echo "start $(date -u +%T)" > run.log
$L python3 bench.py git1 git1.csv 12 UP=$UP PN=$PN >> run.log 2>&1; echo "git1 done $(date -u +%T)" >> run.log
$L python3 bench.py git4s git4s.csv 12 UP=$UP PN=$PN >> run.log 2>&1; echo "git4s done $(date -u +%T)" >> run.log
$L python3 bench.py git4p git4p.csv 12 UP=$UP PN=$PN >> run.log 2>&1; echo "git4p done $(date -u +%T)" >> run.log
$L python3 bench.py stat1 stat1.csv 12 UP=$UP PN=$PN >> run.log 2>&1; echo "stat1 done $(date -u +%T)" >> run.log
$L python3 bench.py stat4 stat4a.csv 6 UP=$UP PN=$PN >> run.log 2>&1; echo "stat4a done $(date -u +%T)" >> run.log
$L python3 bench.py stat4 stat4b.csv 6 UP=$UP PN=$PN >> run.log 2>&1; echo "stat4b done $(date -u +%T)" >> run.log
$L python3 bench.py git1 aa.csv 8 UP=$UP UP2=$UP2 >> run.log 2>&1; echo "aa done $(date -u +%T)" >> run.log
./hygiene.sh $W > hygiene-after.txt
echo ALLDONE >> run.log
