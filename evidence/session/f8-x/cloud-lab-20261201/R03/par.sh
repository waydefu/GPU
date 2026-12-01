#!/bin/bash
# usage: par.sh mode ; runs 4 concurrent PRoot git status, prints wall ms of whole batch
P=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot
export GIT_OPTIONAL_LOCKS=0
cd /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R03/repo
s=$(date +%s%N); pids=""
for i in 0 1 2 3; do
 case $1 in
  unpinned) $P -r / git status --short >/dev/null & ;;
  distinct) taskset -c $i $P -r / git status --short >/dev/null & ;;
  allone)   taskset -c 0 $P -r / git status --short >/dev/null & ;;
 esac; pids="$pids $!"; done
wait $pids; e=$(date +%s%N); echo "$1 batch_ms=$(( (e-s)/1000000 ))"
