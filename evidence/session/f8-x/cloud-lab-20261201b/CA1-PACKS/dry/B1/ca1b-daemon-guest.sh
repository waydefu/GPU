#!/bin/bash
# 守護程序存活率：送 N 個請求，每個之後檢查 daemon pid 是否仍存活；死亡就回報發生在第幾個並結束（runner 重啟後續跑）。
# usage: ca1b-daemon-guest.sh <J> <N> <daemon pid file> <out>
J=$1; N=$2; read -r DP < "$3"; OUT=$4; read -r SOCKP < "$J/ca1/sock.path"
for ((i=1;i<=N;i++)); do
  F8C_SOCK=$SOCKP "$J/ca1/v2/f8c3" true > /dev/null 2>&1
  kill -0 "$DP" 2>/dev/null || { echo "DEAD $i" > "$OUT"; exit 0; }
done
echo "OK $N" > "$OUT"
