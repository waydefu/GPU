#!/bin/bash
cd /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/fsm/repo; export GIT_OPTIONAL_LOCKS=0 F8X_FSM_SOCK=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/fsm/fsmd.sock
P=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot
hyperfine -N -w 2 -r 15 --export-json ../fsm2.json \
 -n proot-nofsm "$P -r / -l -w /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/fsm/repo /usr/bin/git -c core.fsmonitor= -c core.untrackedCache=false status --porcelain" \
 -n proot-fsm+uc "$P -r / -l -w /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/fsm/repo /usr/bin/git status --porcelain" \
 -n native-nofsm "/usr/bin/git -c core.fsmonitor= -c core.untrackedCache=false status --porcelain" \
 -n native-fsm+uc "/usr/bin/git status --porcelain"
