#!/bin/bash
S=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s1s2; B=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b
for arm in v1 v15 v2r; do for i in 1 2 3 4 5 6; do [ -e /MARK-$arm-$i-begin ]
  case $arm in v1) "$S/bin1/f8-offload" true;; v15) "$S/bin15/f8-offload" true;; v2r) F8C_SOCK=/tmp/r01s2b/r3.sock "$B/f8c3" true;; esac
  [ -e /MARK-$arm-$i-end ]; done; done
