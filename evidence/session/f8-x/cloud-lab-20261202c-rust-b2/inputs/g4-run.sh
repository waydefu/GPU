#!/bin/bash
# run.sh — G4 fuzz batch for f8d7, exactly as FREEZE.md. Three lanes in parallel.
cd "$(dirname "$0")"; mkdir -p logs artifacts
cell() { local tag=$1 bin=$2 s=$3 t=$4 corp=$5; shift 5; local d=artifacts/$tag-s$s; mkdir -p $d/corpus; [ "$corp" = clean ] && cp corpus_clean/* $d/corpus/
  local st=$(date +%s.%N); nice -n 10 ./$bin "$@" -seed=$s -max_len=2048 -max_total_time=$t -use_value_profile=1 -print_final_stats=1 -artifact_prefix=$d/ $d/corpus > logs/$tag-s$s.log 2>&1
  echo "rc=$? elapsed=$(python3 -c "print(round($(date +%s.%N)-$st,1))")" >> logs/$tag-s$s.log; }
date -u +%T > logs/START
( for s in 1 2 3; do cell pipeline pipeline $s 120 clean -dict=f8d.dict; done; for s in 1 2 3; do cell options options $s 60 empty; done ) &
( for s in 1 2 3; do cell red_unanchored pipeline-red_unanchored $s 120 clean -dict=f8d.dict -fork=1 -ignore_crashes=1; done; for s in 1 2 3; do cell rcacc rcacc $s 60 empty; done ) &
( for s in 1 2 3; do cell red_naive pipeline-red_naive $s 60 clean -dict=f8d.dict -fork=1 -ignore_crashes=1; done; cell wrongexe pipeline-wrongexe 1 60 clean -dict=f8d.dict ) &
wait; date -u +%T > logs/DONE
