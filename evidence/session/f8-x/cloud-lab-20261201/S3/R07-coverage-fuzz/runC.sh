#!/bin/bash
cd "$(dirname "$0")"
for s in 1 2 3; do
  d=artifacts/redC-s$s; mkdir -p $d/corpus; cp corpus_clean/* $d/corpus/
  unset FZ_ONLY_SMALL
  start=$(date +%s.%N)
  ./fz_red -fork=1 -ignore_crashes=1 -seed=$s -max_len=2048 -max_total_time=120 -use_value_profile=1 -detect_leaks=0 -print_final_stats=1 -dict=f8d.dict -artifact_prefix=$d/ $d/corpus > logs/redC-s$s.log 2>&1
  echo "rc=$? elapsed=$(python3 -c "print(round($(date +%s.%N)-$start,1))")" >> logs/redC-s$s.log
done
for s in 1 2 3; do
  d=artifacts/fixedC-s$s; mkdir -p $d/corpus; cp corpus_clean/* $d/corpus/
  start=$(date +%s.%N)
  ./fz_fixed -seed=$s -max_len=2048 -max_total_time=120 -use_value_profile=1 -detect_leaks=0 -print_final_stats=1 -dict=f8d.dict -artifact_prefix=$d/ $d/corpus > logs/fixedC-s$s.log 2>&1
  echo "rc=$? elapsed=$(python3 -c "print(round($(date +%s.%N)-$start,1))")" >> logs/fixedC-s$s.log
done
echo done > logs/CDONE
