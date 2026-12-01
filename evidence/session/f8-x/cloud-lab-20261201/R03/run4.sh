#!/bin/bash
M=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/mech/f8x-mechbench
$M selftest 2>&1 | tail -12
for c in "0,0" "0,1" "-1,-1"; do echo "=== -c $c"; $M -n 20000 -c $c all 2>&1; done
