#!/bin/bash
set -u
LAB=$(cd "$(dirname "$0")" && pwd); P=$LAB/termux-proot/src/proot; G=/usr/bin/git; R=$LAB/repo-fsm
export GIT_OPTIONAL_LOCKS=0
hyperfine -N -w 2 -r ${RUNS:-15} --export-json "$LAB/t2.json" \
  -n native-nofsm   "$G -C $R -c core.fsmonitor= status --porcelain" \
  -n native-fsmnull "$G -C $R status --porcelain" \
  -n proot-nofsm    "$P -r / -l -w $R $G -c core.fsmonitor= status --porcelain" \
  -n proot-fsmnull  "$P -r / -l -w $R $G status --porcelain" \
  -n proot-fsmall   "$P -r / -l -w $R $G -c core.fsmonitor=$LAB/fsmon-all.sh status --porcelain" \
  -n proot-cpu0-fsmnull "taskset -c 0 $P -r / -l -w $R $G status --porcelain"
