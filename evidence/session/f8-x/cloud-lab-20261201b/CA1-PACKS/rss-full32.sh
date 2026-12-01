#!/bin/bash
# rss-full32.sh <job dir with built ca1/v2/f8d4 + f8c3 and run-copy-l2s.sh> <rootfs> <out dir>：f8d4（預設不限時）上限 32 全滿、每個常駐都不結束時的總 RSS／PSS。
J=$1; RT=$2; O=$3; mkdir -p "$O"; SOCK=/tmp/r01s2b/rss32.sock
setsid "$J/ca1/v2/f8d4" "$SOCK" relay 32 0 "$RT" > "$O/daemon.log" 2>&1 < /dev/null & DP=$!
sleep 0.5
cat > "$O/drive.sh" <<EOT
mine=\$(awk '/^TracerPid/{print \$2}' /proc/self/status); sh=0; rej=0
for i in \$(seq 1 36); do
  if [ \$((i%2)) = 1 ]; then sc='(sleep 301 >/dev/null 2>&1 &); awk "/^TracerPid/{print \\\$2}" /proc/self/status'; else sc='setsid sleep 301 >/dev/null 2>&1 & awk "/^TracerPid/{print \\\$2}" /proc/self/status'; fi
  out=\$(F8C_SOCK=$SOCK $J/ca1/v2/f8c3 "\$sc"); if [ "\$out" = "\$mine" ]; then rej=\$((rej+1)); else sh=\$((sh+1)); fi
done
echo "requests=36 sharded=\$sh rejected_to_inplace=\$rej" > $O/drive.result
EOT
(timeout 100 "$J/run-copy-l2s.sh" /usr/bin/env F8X_ROOTFS="$RT" /bin/bash "$O/drive.sh" > "$O/drive.out" 2>&1 &)
for i in $(seq 60); do [ -s "$O/drive.result" ] && break; sleep 1; done; sleep 1
cat "$O/drive.result"
H=$(ps -o pid= --ppid "$DP"); T=""; for h in $H; do T="$T $(ps -o pid= --ppid "$h")"; done; S=$(pgrep -f "sleep 301")
n() { echo $* | wc -w; }
sumrss() { local t=0 p r; for p in "$@"; do r=$(awk '/^VmRSS/{print $2}' /proc/$p/status 2>/dev/null); t=$((t+${r:-0})); done; echo $t; }
sumpss() { local t=0 p r; for p in "$@"; do r=$(awk '/^Pss:/{print $2}' /proc/$p/smaps_rollup 2>/dev/null); t=$((t+${r:-0})); done; echo $t; }
{ echo "handles=$(n $H) tracers=$(n $T) sleeps=$(n $S) daemon_pid=$DP"
  echo "RSS_KB daemon=$(sumrss $DP) handles=$(sumrss $H) tracers=$(sumrss $T) sleeps=$(sumrss $S)"
  echo "PSS_KB daemon=$(sumpss $DP) handles=$(sumpss $H) tracers=$(sumpss $T) sleeps=$(sumpss $S)"
  echo "TOTAL_RSS_KB(daemon+handles+tracers+sleeps)=$(( $(sumrss $DP) + $(sumrss $H) + $(sumrss $T) + $(sumrss $S) ))   TOTAL_PSS_KB=$(( $(sumpss $DP) + $(sumpss $H) + $(sumpss $T) + $(sumpss $S) ))"
  echo "TOTAL_RSS_KB(daemon+handles+tracers only)=$(( $(sumrss $DP) + $(sumrss $H) + $(sumrss $T) ))"; } | tee "$O/rss.txt"
# 結束：只對本腳本啟動／量到的 pid 發訊號
echo "$S $T $H $DP" > "$O/pids.txt"; kill $S $T $H $DP 2>/dev/null
ps -eo pid,args --no-headers | grep -E "$O/drive.sh|run-copy-l2s" | grep -v grep | awk '{print $1}' | xargs -r kill 2>/dev/null
sleep 1; echo "after cleanup: sleep301=$(pgrep -fc 'sleep 301') daemon_alive=$(kill -0 $DP 2>/dev/null && echo yes || echo no)" | tee -a "$O/rss.txt"
