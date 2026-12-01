#!/bin/bash
# 用法: census.sh 名稱 工作目錄 指令...   (strace 輸出放 R02 工作目錄)
W=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02
n=$1; d=$2; shift 2
( cd "$d" && timeout 60 strace -f -o $W/st-$n.txt "$@" </dev/null >/dev/null 2>&1 )
echo "== $n"; python3 $W/census.py $W/st-$n.txt
