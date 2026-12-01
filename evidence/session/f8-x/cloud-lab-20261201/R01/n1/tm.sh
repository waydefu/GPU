#!/bin/bash
N=/tmp/r01-n1; cd $N
r(){ setpriv --reuid=1000 --regid=1000 --clear-groups env HOME=$N/h GIT_OPTIONAL_LOCKS=0 "$@"; }
t(){ label=$1; idx=$2; shift 2; for i in 1 2 3 4 5 6 7 8; do cp $idx repo/.git/index; s=$EPOCHREALTIME; r git "$@" -C repo status --short >/dev/null; e=$EPOCHREALTIME; echo "$s $e"; done | python3 -c "
import sys,statistics as st
v=sorted((float(b)-float(a))*1000 for a,b in (l.split() for l in sys.stdin)); print('$label n=%d min %.1f p50 %.1f max %.1f ms'%(len(v),v[0],st.median(v),v[-1]))"; }
t "原生寫入 index → 原生讀" index.native1000
t "PRoot-0 寫入 index → 原生讀 (checkStat=default)" index.proot0
t "PRoot-0 寫入 index → 原生讀 (checkStat=minimal)" index.proot0 -c core.checkStat=minimal
