#!/bin/bash
# P1 0c: hand-back reason codes recorded by the F8C_FALLBACK stand-in; each command runs exactly once.
J=/data/data/com.termux/files/home/f8x-d1-p1-20261202-A2; C=/root/.local/bin/f8c5; cd $J
: > fb.log; : > cap.ctr; F8C_SOCK=$J/test-run-cap/f8d7.sock $C 'sleep 4' & h=$!; sleep 1
F8C_SOCK=$J/test-run-cap/f8d7.sock F8C_FALLBACK=$J/fbstub $C "echo RAN >> $J/cap.ctr"; wait $h
echo "cap: $(cat fb.log | tr '\n' ' ') runs=$(wc -l < cap.ctr)"
: > fb.log; : > big.ctr; pad=$(head -c 20000 /dev/zero | tr '\0' x)
F8C_SOCK=$J/test-run/f8d7.sock F8C_FALLBACK=$J/fbstub $C ": $pad$pad; echo RAN >> $J/big.ctr"
echo "big40KB: $(cat fb.log | tr '\n' ' ') runs=$(wc -l < big.ctr)"
: > fb.log; : > conn.ctr; F8C_SOCK=$J/no-such.sock F8C_FALLBACK=$J/fbstub $C "echo RAN >> $J/conn.ctr"
echo "conn: $(cat fb.log | tr '\n' ' ') runs=$(wc -l < conn.ctr)"
: > fb.log; : > ok.ctr; F8C_SOCK=$J/test-run/f8d7.sock F8C_FALLBACK=$J/fbstub $C "echo RAN >> $J/ok.ctr"
echo "control (normal): fallback_calls=$(wc -l < fb.log) runs=$(wc -l < ok.ctr)"
