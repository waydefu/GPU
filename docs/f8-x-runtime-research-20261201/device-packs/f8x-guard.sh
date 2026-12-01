# f8x-guard.sh — shared guard for F8-X device-pack runners. Source it from bash:
#   J=<job dir>; F8X_PACK=<pack name>; . "$J/f8x-guard.sh"; guard_init <runner and helper files...>
# Written after Haiku H2 review of S4 (H2S4-10, -11, -13): runtime (not only between-cell)
# thermal/memory watch, EXIT trap, per-cell timeout, FREEZE values read by the runner, and
# the runner's own files pinned by hash inside the externally hashed FREEZE.md.
# It only reads /proc and sysfs, writes under $J, and signals ONLY pids it registered itself
# (pid + start time + cmdline recorded, so a reused pid is never signalled).

F8X_PACK=${F8X_PACK:-f8x}
F8X_MEMINFO=${F8X_MEMINFO:-/proc/meminfo}
F8X_THERMAL_ROOT=${F8X_THERMAL_ROOT:-/sys/class/thermal}
F8X_BATTERY_TEMP=${F8X_BATTERY_TEMP:-/sys/class/power_supply/battery/temp}
F8X_WATCH_S=${F8X_WATCH_S:-2}
F8X_MEM_MIN_MB=1500      # AGENTS.md / f8-workstation memory floor
F8X_CPU_MAX_MC=85000     # CPU >= 85 C stops
F8X_BAT_MAX_DC=420       # battery >= 42 C stops
F8X_START=$(date +%s)
F8X_OWN="$J/.own-pids"   # pid<TAB>starttime<TAB>signal<TAB>description

log() { printf '%s %s\n' "$(date +%T)" "$*" | tee -a "$J/$F8X_PACK.log"; }
cell() { printf '%s\t%s\t%s\n' "$1" "$2" "$3" >> "$J/cells.tsv"; }   # name, ok|INVALID|null, note
die() { local rc=$1; shift; log "ABORT $*"; exit "$rc"; }

memavail_mb() { awk '/MemAvailable/ {print int($2/1024)}' "$F8X_MEMINFO"; }
cpu_temp_mc() {
  local best=-1 z t n
  for z in "$F8X_THERMAL_ROOT"/thermal_zone*; do
    { read -r n < "$z/type"; } 2>/dev/null || continue
    case "$n" in
      *trip*) continue ;;   # v2 (device 2026-12-01): cpu-hw-trip-* report a constant 95000 trip point, not a temperature
      cpu*|*cpuss*|*cpu-*) ;;
      *) continue ;;
    esac
    { read -r t < "$z/temp"; } 2>/dev/null || continue
    [ "$t" -gt "$best" ] 2>/dev/null && best=$t
  done
  echo "$best"
}
# Battery in deci-degC. v2 (device 2026-12-01): power_supply/battery/temp is Permission denied for the app UID,
# so fall back to the thermal zone whose type is "battery" (milli-degC / 100). Same 42 C threshold either way.
bat_temp_dc() {
  local t z n
  if { read -r t < "$F8X_BATTERY_TEMP"; } 2>/dev/null && [ -n "$t" ]; then echo "$t"; return; fi
  for z in "$F8X_THERMAL_ROOT"/thermal_zone*; do
    { read -r n < "$z/type"; } 2>/dev/null || continue
    [ "$n" = battery ] || continue
    { read -r t < "$z/temp"; } 2>/dev/null && [ -n "$t" ] && { echo $(( t / 100 )); return; }
  done
  echo -1
}

# check_env: prints "" when fine, otherwise the reason. Used by gate (before cells) and the watcher (during).
check_env() {
  local m c b
  [ -e "$J/STOP" ] && { echo "stop file: $(head -c 200 "$J/STOP")"; return; }
  [ $(( $(date +%s) - F8X_START )) -lt "${F8X_MAX_SECONDS:-3600}" ] || { echo "time limit ${F8X_MAX_SECONDS:-3600}s"; return; }
  m=$(memavail_mb); [ "${m:-0}" -ge "$F8X_MEM_MIN_MB" ] || { echo "MemAvailable=${m}MB <$F8X_MEM_MIN_MB"; return; }
  c=$(cpu_temp_mc); b=$(bat_temp_dc)
  if [ "$c" -lt 0 ] || [ "$b" -lt 0 ]; then
    [ "${F8X_ALLOW_NO_THERMAL:-0}" = 1 ] || { echo "thermal sensor unreadable cpu=$c bat=$b"; return; }
  fi
  [ "$c" -lt "$F8X_CPU_MAX_MC" ] || { echo "cpu ${c}mC >= $F8X_CPU_MAX_MC"; return; }
  [ "$b" -lt "$F8X_BAT_MAX_DC" ] || { echo "battery ${b}dC >= $F8X_BAT_MAX_DC"; return; }
  echo "$(date +%T) mem=${m}MB cpu_mC=${c} bat_dC=${b}" >> "$J/thermal.log"
}

gate() { local why; why=$(check_env); [ -z "$why" ] || die 10 "$why"; }

# ---- ownership: only pids registered here are ever signalled ----
proc_start() { local s; { read -r s < "/proc/$1/stat"; } 2>/dev/null || return 1; s=${s##*) }; set -- $s; echo "${20}"; }
own() {   # own PID SIGNAL DESCRIPTION
  local st; st=$(proc_start "$1") || { log "WARN own: pid $1 already gone"; return 0; }
  printf '%s\t%s\t%s\t%s\n' "$1" "$st" "$2" "$3" >> "$F8X_OWN"
  log "own pid=$1 start=$st sig=$2 desc=$3 cmdline=$(tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null | head -c 300)"
}
disown_pid() { [ -f "$F8X_OWN" ] && { grep -v "^$1	" "$F8X_OWN" > "$F8X_OWN.tmp"; mv "$F8X_OWN.tmp" "$F8X_OWN"; }; return 0; }
signal_own() {   # signal every registered pid that still is the same process (start time matches)
  [ -f "$F8X_OWN" ] || return 0
  local pid st sig desc
  while IFS=$'\t' read -r pid st sig desc; do
    [ "$(proc_start "$pid" 2>/dev/null)" = "$st" ] || continue
    kill "-$sig" "$pid" 2>/dev/null && log "signalled $sig pid=$pid ($desc)"
  done < "$F8X_OWN"
}

# ---- runtime watcher (H2S4-10): checks every F8X_WATCH_S s while cells run ----
watch_start() {
  (
    [ -n "${F8X_HOUSEKEEPING_CPU:-}" ] && command -v taskset >/dev/null && taskset -pc "$F8X_HOUSEKEEPING_CPU" "$BASHPID" >/dev/null 2>&1
    while :; do
      why=$(check_env)
      if [ -n "$why" ]; then
        [ -e "$J/STOP" ] || echo "watcher: $why" > "$J/STOP"
        log "WATCH $why: signalling own pids"
        signal_own
        exit 0
      fi
      sleep "$F8X_WATCH_S"
    done
  ) &
  F8X_WATCH_PID=$!
}
watch_stop() { [ -n "${F8X_WATCH_PID:-}" ] && { kill "$F8X_WATCH_PID" 2>/dev/null; wait "$F8X_WATCH_PID" 2>/dev/null; F8X_WATCH_PID=; }; return 0; }

on_exit() { local rc=$?; watch_stop; signal_own; log "exit rc=$rc"; }

# ---- per-cell timeout (H2S4-11). SIGQUIT first: PRoot's handler kills its tracees (Opus O10). ----
run_cell() {   # run_cell SECONDS CMD... ; returns CMD's rc (124 = timed out)
  local secs=$1 pid rc; shift
  timeout -s QUIT -k 10 "$secs" "$@" &
  pid=$!; own "$pid" QUIT "cell: $*"
  wait "$pid"; rc=$?
  disown_pid "$pid"
  [ "$rc" -eq 124 ] && log "TIMEOUT ${secs}s: $*"
  return "$rc"
}

# ---- FREEZE (H2S4-13) ----
freeze_num() {   # freeze_num KEY -> numeric value from FREEZE.md, or abort
  local v; v=$(sed -n "s/^$1=\([0-9][0-9.]*\).*/\1/p" "$J/FREEZE.md" | head -n 1)
  [ -n "$v" ] || die 3 "FREEZE.md lacks a numeric $1="
  echo "$v"
}
guard_init() {   # guard_init FILE... : every FILE must be pinned in FREEZE.md as INPUT_SHA256=<hash>  <file>
  cd "$J" || exit 2
  [ -s FREEZE.md ] || { echo "FREEZE.md missing: freeze thresholds first"; exit 3; }
  [ -n "${F8X_FREEZE_SHA256:-}" ] || { echo "set F8X_FREEZE_SHA256 to the hash recorded OUTSIDE the job dir before the run"; exit 3; }
  [ "$(sha256sum FREEZE.md | cut -d' ' -f1)" = "$F8X_FREEZE_SHA256" ] || { echo "FREEZE.md changed since it was frozen"; exit 3; }
  local f want have
  for f in "$@"; do
    want=$(sed -n "s/^INPUT_SHA256=\([0-9a-f]\{64\}\)[[:space:]]\+$(printf '%s' "$f" | sed 's/[.[\*^$/]/\\&/g')[[:space:]]*$/\1/p" FREEZE.md | head -n 1)
    [ -n "$want" ] || { echo "FREEZE.md does not pin $f (INPUT_SHA256=<hash>  $f)"; exit 3; }
    have=$(sha256sum "$f" 2>/dev/null | cut -d' ' -f1)
    [ "$have" = "$want" ] || { echo "hash mismatch for $f"; exit 4; }
  done
  : > "$F8X_OWN"
  trap on_exit EXIT
  trap 'exit 130' INT TERM HUP
  log "guard ok: FREEZE $F8X_FREEZE_SHA256, pinned $#"
}
