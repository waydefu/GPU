#!/bin/bash
cd /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R03
for r in 1 2 3 4 5 6; do for m in unpinned distinct allone; do ./par.sh $m; done; done
echo "--- with hog on cpu0 (nice0 busy loop, explicit pid), single status: pinned-to-0 vs pinned-to-2 vs unpinned"
sh -c 'while :; do :; done' & H=$!; taskset -cp 0 $H >/dev/null
cd repo; P=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot
export GIT_OPTIONAL_LOCKS=0
hyperfine -w1 -r 10 -n pin0-hog "taskset -c 0 $P -r / git status --short" -n pin2-hog "taskset -c 2 $P -r / git status --short" -n unpinned-hog "$P -r / git status --short" 2>&1 | grep -E "Benchmark|Time|Range"
kill $H; wait $H 2>/dev/null
