#!/bin/bash
# 程序衛生檢查（只讀）：列出「cmdline 或 cwd 屬於 R07 工作目錄」或「TracerPid=0 且 Seccomp=2」的程序。
# 用 mapfile -d '' -t 讀完整 argv（read -d '' 只讀第一個 NUL）。不殺任何東西；殺只用明確 pid。
W=$1; me=$$
n=0
for d in /proc/[0-9]*; do
  pid=${d#/proc/}; [ "$pid" = "$me" ] && continue
  [ -r $d/status ] || continue
  tp=$(awk '/^TracerPid:/{print $2}' $d/status 2>/dev/null); sc=$(awk '/^Seccomp:/{print $2}' $d/status 2>/dev/null)
  st=$(awk '/^State:/{print $2}' $d/status 2>/dev/null)
  mapfile -d '' -t A < $d/cmdline 2>/dev/null; cmd="${A[*]}"
  cwd=$(readlink $d/cwd 2>/dev/null)
  mine=0; case "$cmd $cwd" in *"$W"*) mine=1;; esac
  orphan=0; if [ "$tp" = 0 ] && [ "$sc" = 2 ]; then orphan=1; fi
  if [ $mine = 1 ] || [ $orphan = 1 ]; then n=$((n+1)); echo "pid=$pid state=$st tracer=$tp seccomp=$sc mine=$mine seccomp_untraced=$orphan cwd=$cwd argv0..=${cmd:0:140}"; fi
done
echo "hygiene_total_listed=$n"
