#!/bin/bash
# 在 guest（呼叫者 tracer）內：用 f8c3 對指定 socket 跑一個會記錄執行次數的命令
sock=$1; ctr=$2; : > $ctr
F8C_SOCK=$sock /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b/f8c3 "echo run >> $ctr; echo OUT-$$-x"; echo "client-rc=$? runs=$(wc -l < $ctr)"
