#!/bin/bash
# H2S4-16: the lock is taken INSIDE the script (verifiable from the file). 3 rounds x placements (0,1),(1,0),(2,3), secc vs secc-spin.
F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
exec 9>"$F8X/lab/.bench.lock"; flock 9 || exit 1
cd "$(dirname "$0")"
echo "# lock held by pid $$ at $(date +%T)"
for r in 1 2 3; do for c in 0,1 1,0 2,3; do echo "# round $r placement $c"; ./f8x-mechbench -n 20000 -c $c ptrace-secc ptrace-secc-spin; done; done
