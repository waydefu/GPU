# dp01-freq.s4b.sh — source AFTER f8x-guard.sh (needs $J, own, disown_pid, log). Read-only sysfs sampling; writes only under $J.
# S4b (H2S4-9, -12): bash builtins only in the sample loop ($EPOCHREALTIME, read < file, printf), sampler pinned to the
# housekeeping CPU, registered with own(); records related_cpus / scaling_governor / cpuinfo_max_freq and cpuidle usage+time.
# Unreadable value => literal "null" (null != 0). F8X_SYSFS_CPU overrides the sysfs root for offline tests.
F8X_SYSFS_CPU=${F8X_SYSFS_CPU:-/sys/devices/system/cpu}
FREQ_INTERVAL_S=${FREQ_INTERVAL_S:-0.05}

cpu_expand() {   # "2" | "2-3" | "2,6" | "all"/"-" -> space separated cpu numbers
  local d; case "$1" in
    ''|-|all) for d in "$F8X_SYSFS_CPU"/cpu[0-9]*; do [ -d "$d" ] && echo -n "${d##*cpu} "; done | tr ' ' '\n' | sort -n | tr '\n' ' ' ;;
    *-*) seq "${1%-*}" "${1#*-}" | tr '\n' ' ' ;;
    *,*) echo "${1//,/ }" ;;
    *) echo "$1" ;;
  esac
}
# No command substitution anywhere in the sampling path (it forks): helpers return through the variable $REPLY.
_rd() { REPLY=null; [ -r "$1" ] && { read -r REPLY < "$1" 2>/dev/null || REPLY=null; }; [ -n "$REPLY" ] || REPLY=null; }
_now_us() { local t=${EPOCHREALTIME:-0}; REPLY=${t/./}; }

# freq_snap CELL PHASE CPU...   -> freq.tsv: epoch_us cell phase cpu cur_khz
freq_snap() {
  local cell=$1 phase=$2 c ts; shift 2
  for c in "$@"; do
    _now_us; ts=$REPLY; _rd "$F8X_SYSFS_CPU/cpu$c/cpufreq/scaling_cur_freq"
    printf '%s\t%s\t%s\t%s\t%s\n' "$ts" "$cell" "$phase" "$c" "$REPLY" >> "$J/freq.tsv"
  done
}
# idle_snap CELL PHASE CPU...   -> idle.tsv: epoch_us cell phase cpu state name usage time_us  (pre/post only; judge takes deltas)
idle_snap() {
  local cell=$1 phase=$2 c s st ts nm us tm; shift 2
  for c in "$@"; do
    for s in "$F8X_SYSFS_CPU/cpu$c"/cpuidle/state[0-9]*; do
      _now_us; ts=$REPLY
      [ -d "$s" ] || { printf '%s\t%s\t%s\t%s\tnull\tnull\tnull\tnull\n' "$ts" "$cell" "$phase" "$c" >> "$J/idle.tsv"; break; }
      st=${s##*state}; _rd "$s/name"; nm=$REPLY; _rd "$s/usage"; us=$REPLY; _rd "$s/time"; tm=$REPLY
      printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$ts" "$cell" "$phase" "$c" "$st" "$nm" "$us" "$tm" >> "$J/idle.tsv"
    done
  done
}
# topo_snap CELL CPU...   -> topo.tsv: cell cpu related_cpus governor scaling_max cpuinfo_max   (H2S4-12; once per cell, not in the sample loop)
topo_snap() {
  local cell=$1 c p rc gv sm cm; shift
  for c in "$@"; do
    p="$F8X_SYSFS_CPU/cpu$c/cpufreq"
    _rd "$p/related_cpus"; rc=${REPLY// /,}; _rd "$p/scaling_governor"; gv=$REPLY; _rd "$p/scaling_max_freq"; sm=$REPLY; _rd "$p/cpuinfo_max_freq"; cm=$REPLY
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$cell" "$c" "$rc" "$gv" "$sm" "$cm" >> "$J/topo.tsv"
  done
}
# freq_start CELL CPU... : pre snapshots, then a sampler (pinned to $F8X_HOUSEKEEPING_CPU, registered with own) until freq_stop.
freq_start() {
  local cell=$1; shift
  FREQ_CELL=$cell; FREQ_CPUS="$*"
  topo_snap "$cell" "$@"; freq_snap "$cell" pre "$@"; idle_snap "$cell" pre "$@"
  (
    [ -n "${F8X_HOUSEKEEPING_CPU:-}" ] && command -v taskset >/dev/null && taskset -pc "$F8X_HOUSEKEEPING_CPU" "$BASHPID" >/dev/null 2>&1
    exec {fd}<> <(:) 2>/dev/null || fd=      # a pipe we also hold open for writing: read -t is a pure timed wait (no fork)
    while :; do
      freq_snap "$cell" run "$@"
      if [ -n "$fd" ]; then read -r -t "$FREQ_INTERVAL_S" -u "$fd" _ 2>/dev/null; else sleep "$FREQ_INTERVAL_S"; fi
    done
  ) &
  FREQ_PID=$!
  own "$FREQ_PID" TERM "freq sampler $cell"
}
freq_stop() {
  if [ -n "${FREQ_PID:-}" ]; then
    kill "$FREQ_PID" 2>/dev/null; wait "$FREQ_PID" 2>/dev/null
    disown_pid "$FREQ_PID"; FREQ_PID=
  fi
  freq_snap "$FREQ_CELL" post $FREQ_CPUS; idle_snap "$FREQ_CELL" post $FREQ_CPUS
}
