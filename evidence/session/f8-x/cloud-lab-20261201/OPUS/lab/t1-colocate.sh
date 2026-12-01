#!/bin/bash
# T1: does co-locating PRoot tracer and tracees on one CPU change git status cost? (cloud x86_64 VM)
set -u
LAB=$(cd "$(dirname "$0")" && pwd)
P=$LAB/termux-proot/src/proot
R=$LAB/repo
G=/usr/bin/git
export GIT_OPTIONAL_LOCKS=0
cd "$R"
hyperfine -N -w 2 -r ${RUNS:-15} --export-json "$LAB/t1.json" \
  -n native            "$G -C $R status --porcelain" \
  -n proot-unpinned    "$P -r / -l -w $R $G status --porcelain" \
  -n proot-cpu0        "taskset -c 0 $P -r / -l -w $R $G status --porcelain" \
  -n proot-cpu0-1      "taskset -c 0,1 $P -r / -l -w $R $G status --porcelain" \
  -n native-cpu0       "taskset -c 0 $G -C $R status --porcelain"
