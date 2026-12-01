# dp01-freq.sh — source from dp01-run.sh (R03 S4). Records scaling_cur_freq per cell. Pure read; creates files only under $J.
# F8X_SYSFS_CPU overrides the sysfs root for offline tests (default /sys/devices/system/cpu).
# Unreadable value => the literal string "null" (null != 0).
F8X_SYSFS_CPU=${F8X_SYSFS_CPU:-/sys/devices/system/cpu}
FREQ_INTERVAL=${FREQ_INTERVAL:-0.05}
# cpu_expand "2" | "2-3" | "all" | "-"  -> space separated cpu numbers ("-" and "all" = every cpu present)
cpu_expand() {
  case "$1" in
    ''|-|all) ls -d "$F8X_SYSFS_CPU"/cpu[0-9]* 2>/dev/null | sed 's/.*cpu//' | sort -n | tr '\n' ' ' ;;
    *-*) seq "${1%-*}" "${1#*-}" | tr '\n' ' ' ;;
    *,*) echo "${1//,/ }" ;;
    *) echo "$1" ;;
  esac
}
# freq_snap <cell> <phase> <cpus...>  -> one TSV row per cpu: epoch_ms cell phase cpu cur_khz|null
freq_snap() {
  local cell=$1 phase=$2 c v; shift 2
  for c in "$@"; do
    v=$(cat "$F8X_SYSFS_CPU/cpu$c/cpufreq/scaling_cur_freq" 2>/dev/null) || v=null
    [ -n "$v" ] || v=null
    printf '%s\t%s\t%s\t%s\t%s\n' "$(( $(date +%s%N) / 1000000 ))" "$cell" "$phase" "$c" "$v" >> "$J/freq.tsv"
  done
}
# freq_start <cell> <cpus...>: snapshot "pre", then sample every $FREQ_INTERVAL s until freq_stop. Sets FREQ_PID.
freq_start() {
  local cell=$1; shift
  FREQ_CELL=$cell; FREQ_CPUS="$*"
  freq_snap "$cell" pre "$@"
  ( while :; do freq_snap "$cell" run "$@"; sleep "$FREQ_INTERVAL"; done ) &
  FREQ_PID=$!
}
# freq_stop: kill ONLY the sampler we started (explicit pid), snapshot "post".
freq_stop() {
  [ -n "${FREQ_PID:-}" ] && { kill "$FREQ_PID" 2>/dev/null; wait "$FREQ_PID" 2>/dev/null; FREQ_PID=; }
  freq_snap "$FREQ_CELL" post $FREQ_CPUS
}
# freq_summary <job>: mean cur_khz per (cell,cpu) over phase=run rows, nulls counted not averaged -> freq-summary.tsv
freq_summary() {
  awk -F'\t' '$3=="run"{k=$2"\t"$4; if($5=="null"){nn[k]++} else {s[k]+=$5; n[k]++}} END{print "cell\tcpu\tmean_khz\tsamples\tnull_samples"; for(k in n) printf "%s\t%.0f\t%d\t%d\n",k,s[k]/n[k],n[k],nn[k]+0; for(k in nn) if(!(k in n)) printf "%s\tnull\t0\t%d\n",k,nn[k]}' "$1/freq.tsv" | sort > "$1/freq-summary.tsv"
}
