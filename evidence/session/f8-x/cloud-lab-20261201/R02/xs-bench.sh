#!/bin/bash
cd /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/fsm/repo

hyperfine -N -w 2 -r 10 --export-json ../../xs.json \
 -n cold-shard "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -r / -l -w /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/fsm/repo /usr/bin/git -c core.fsmonitor= -c core.untrackedCache=false status --porcelain" \
 -n warm-execd "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/zyg/zc2 /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/zyg/xs.sock /usr/bin/git -c core.fsmonitor= -c core.untrackedCache=false status --porcelain" \
 -n true-cold  "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -r / -l /bin/true" \
 -n true-warm  "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/zyg/zc2 /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/zyg/xs.sock /bin/true"
