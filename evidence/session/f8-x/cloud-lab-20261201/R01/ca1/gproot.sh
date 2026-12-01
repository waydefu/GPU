#!/bin/bash
# 雲端替身：模擬裝置上的「呼叫者 tracer」（選項皆 --x=y 形式，讓 f8-shard 能找到 guest 指令起點）
export PROOT_L2S_DIR=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/rt/.l2s
exec /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot --rootfs=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/rt --bind=/usr --bind=/bin --bind=/lib --bind=/lib64 --bind=/etc --bind=/proc --bind=/dev --bind=/tmp --bind=/root --bind=/opt --bind=/home --bind=/sbin --bind=/var "$@"
