#!/bin/bash
# exitkill-trial.sh <proot-build-dir> <trials>: SIGKILL the PRoot tracer, count surviving (non-zombie) tracees.
# Markers are unique sleep durations, matched on /proc/<pid>/cmdline exactly (never pgrep -f), zombies excluded.
set -u
D=$1; N=$2; tag=$(basename "$D")
for i in $(seq 1 "$N"); do
  m1="30$RANDOM$i"; m2="31$RANDOM$i"
  PROOT_LOADER=$D/src/loader/loader "$D/src/proot" -r / -w / /bin/sh -c "sleep $m1 & sleep $m2 & wait" &
  P=$!; sleep 0.8
  kill -KILL "$P"; wait "$P" 2>/dev/null; sleep 0.7
  alive=""; for c in /proc/[0-9]*; do
    cl=$(tr '\0' ' ' < "$c/cmdline" 2>/dev/null) || continue
    case "$cl" in "sleep $m1 "|"sleep $m2 ") st=$(awk '/^State:/{print $2}' "$c/status" 2>/dev/null); [ "$st" != Z ] && alive="$alive ${c#/proc/}";; esac
  done
  n=$(echo $alive | wc -w); echo "$tag trial=$i tracer_pid=$P survivors=$n pids=[${alive# }]"
  for p in $alive; do kill -KILL "$p" 2>/dev/null; done   # explicit pids we just identified
done
