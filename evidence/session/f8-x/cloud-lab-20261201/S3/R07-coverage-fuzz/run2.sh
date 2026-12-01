#!/bin/bash
# v2：依 FREEZE.md（含增補 A、B）。非計時實驗。stream: red | fixed | gate
cd "$(dirname "$0")"
one(){ # tag bin seed T onlysmall corpus extra
  d=artifacts/$1-s$3; mkdir -p $d/corpus; cp $6/* $d/corpus/
  if [ "$5" = 1 ]; then export FZ_ONLY_SMALL=1; else unset FZ_ONLY_SMALL; fi
  start=$(date +%s.%N)
  ./$2 $7 -seed=$3 -max_len=2048 -max_total_time=$4 -use_value_profile=1 -detect_leaks=0 -print_final_stats=1 -dict=f8d.dict -artifact_prefix=$d/ $d/corpus > logs/$1-s$3.log 2>&1
  echo "rc=$? elapsed=$(python3 -c "print(round($(date +%s.%N)-$start,1))")" >> logs/$1-s$3.log
}
case $1 in
 red) for s in 1 2 3; do one redA fz_red $s 120 0 corpus ""; one redB fz_red $s 120 1 corpus ""; done
      for s in 1 2 3; do one redC fz_red $s 120 0 corpus_clean "-fork=1 -ignore_crashes=1"; done;;
 fixed) for s in 1 2 3; do one fixedA fz_fixed $s 120 0 corpus ""; done; for s in 1 2 3; do one fixedC fz_fixed $s 120 0 corpus_clean ""; done;;
 gate) for s in 1 2 3; do one gateB fz_gate $s 120 0 corpus ""; done;;
esac
touch logs/DONE-$1
