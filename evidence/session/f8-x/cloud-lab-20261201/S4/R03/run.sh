#!/bin/bash
for r in 1 2 3; do for c in 0,1 1,0 0,1; do ./f8x-mechbench -n 20000 -c $c ptrace-secc ptrace-secc-spin ptrace-secc2 ptrace-secc2-spin; done; done
