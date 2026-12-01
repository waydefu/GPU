#!/bin/bash
# H3S2-11：rc 之後背景工作的 stdout：in-place／v1／v1.5／direct／relay 各自的行為。讀端是檔案（不阻塞）。
M=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/tmp-late; mkdir -p $M
run(){ name=$1; shift; rm -f $M/$name.out; "$@" '(sleep 1; echo late) & echo started' > $M/$name.out 2>&1; sleep 2.5; echo "$name: [$(tr '\n' ' ' < $M/$name.out)]"; }
run inplace bash -c
run v1 /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s1s2/bin1/f8-offload
run v15 /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s1s2/bin15/f8-offload
F8C_SOCK=/tmp/r01s2b/d3.sock run direct /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3
F8C_SOCK=/tmp/r01s2b/r3.sock run relay /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3
