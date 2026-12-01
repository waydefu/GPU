#!/bin/bash
# usage: run.sh TAG DISP SHM(1/0) STRACE(0/1) [extra chrome flags]
TAG=$1;D=$2;SHM=$3;ST=$4;shift 4
cd $(dirname $0)
mkdir -p out
EXT="$XOPTS"; [ "$SHM" = 0 ] && EXT="$EXT -extension MIT-SHM"
Xvfb :$D -screen 0 1200x1000x24 $EXT -nolisten tcp >out/$TAG.xvfb.log 2>&1 & XP=$!
sleep 1
PORT=$((8100+D)) python3 srv2.py out/$TAG $ST & SP=$!
sleep 1
DISPLAY=:$D timeout 100 google-chrome --no-sandbox --disable-gpu --user-data-dir=/tmp/r04-prof-$TAG --window-position=0,0 --window-size=1200,1000 --no-first-run --disable-features=Translate "$@" "http://127.0.0.1:$((8100+D))/?seq=${SEQ:-none,noop,none,noop,caret,none}&d=${DUR:-9000}&busy=${BUSY:-0}" >out/$TAG.chrome.log 2>&1 &
CP=$!
wait $SP 2>/dev/null
kill $CP $XP 2>/dev/null
sleep 1; pkill -P $CP 2>/dev/null; true
