#!/bin/bash
# run.sh — ET-04 rerun, exactly as FREEZE.md. Three lanes in parallel.
cd "$(dirname "$0")"
cell() { local tag=$1 bin=$2 s=$3 t=$4; shift 4; local d=artifacts/$tag-s$s; mkdir -p $d/corpus; cp corpus_clean/* $d/corpus/
  local st=$(date +%s.%N); nice -n 10 ./$bin "$@" -seed=$s -max_len=2048 -max_total_time=$t -use_value_profile=1 -detect_leaks=0 -print_final_stats=1 -dict=f8d.dict -artifact_prefix=$d/ $d/corpus > logs/$tag-s$s.log 2>&1
  echo "rc=$? elapsed=$(python3 -c "print(round($(date +%s.%N)-$st,1))")" >> logs/$tag-s$s.log; }
( for s in 1 2 3; do cell redC fz_red $s 120 -fork=1 -ignore_crashes=1; done ) &
( for s in 1 2 3; do cell f8d4 fz_f8d4 $s 120; done ) &
( for s in 1 2 3; do cell f8d6 fz_f8d6 $s 120; done; cell f8d6-wrongexe fz_f8d6_wrongexe 1 60 ) &
wait; echo done > logs/DONE
