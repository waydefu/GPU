#!/bin/bash
# 依 FREEZE.md 執行；非計時實驗（不主張牆鐘），單核。
cd "$(dirname "$0")"
run(){ # name bin seed T onlysmall tag
  d=artifacts/$6-s$3; mkdir -p $d/corpus; cp corpus/* $d/corpus/
  start=$(date +%s.%N)
  if [ "$5" = 1 ]; then export FZ_ONLY_SMALL=1; else unset FZ_ONLY_SMALL; fi
  ./$2 -seed=$3 -max_len=2048 -max_total_time=$4 -use_value_profile=1 -detect_leaks=0 -print_final_stats=1 -dict=f8d.dict -artifact_prefix=$d/ $d/corpus > logs/$6-s$3.log 2>&1
  echo "rc=$? elapsed=$(python3 -c "print(round($(date +%s.%N)-$start,1))")" >> logs/$6-s$3.log
}
for s in 1 2 3; do run x fz_red $s 120 0 redA; run x fz_red $s 120 1 redB; done
for s in 1 2 3; do run x fz_fixed $s 120 0 fixedA; done
for s in 1 2 3; do run x fz_gate $s 120 0 gateB; done
echo ALLDONE > logs/ALLDONE
