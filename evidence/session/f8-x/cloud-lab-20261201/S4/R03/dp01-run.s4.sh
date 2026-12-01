#!/data/data/com.termux/files/usr/bin/bash
# dp01-run.sh <job dir> — F8-X DP-01: tracer/tracee CPU co-location on the real device.
# Run from TERMUX NATIVE (termux-bg-run or a Termux shell), never from inside PRoot,
# so the tracer itself can be pinned. Prerequisites (see DP-01 README):
#   <job>/out8/            hash-verified copy of the frozen fast9+09c baseline (5 files)
#   <job>/run-copy.sh      generated inside the guest by dp01-gen-runner.py
#   <job>/bench.py         copy of evidence/session/proot/ptrace-step0-20261201/bench.py
#   <job>/f8x-pin.py, f8x-mechbench.c, f8x-probe.c
#   <job>/FREEZE.md        thresholds written and hashed BEFORE this script runs
# It creates files only under <job>. It never kills, installs or touches Stable :1.
set -u
J=${1:?job dir}
cd "$J" || exit 2
PY=/data/data/com.termux/files/usr/bin/python3
PIN="$PY $J/f8x-pin.py"
ROUNDS=${ROUNDS:-4}
REPS=${REPS:-5}
# Thermal gate (Haiku H2-03 / H3 F-6): stop above 85 C CPU or 42 C battery. If no
# zone is readable the run stops unless the operator explicitly accepts it with
# F8X_ALLOW_NO_THERMAL=1 and watches temperature another way (recorded in dp01.log).
. "$J/dp01-freq.sh"   # R03 S4: per-cell scaling_cur_freq recording (read-only)
CPU_MAX_MC=85000
BAT_MAX_DC=420
log() { printf '%s %s\n' "$(date +%T)" "$*" | tee -a "$J/dp01.log"; }

memavail_mb() { awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
cpu_temp_mc() {
  local best=-1 z t n
  for z in /sys/class/thermal/thermal_zone*; do
    n=$(cat "$z/type" 2>/dev/null) || continue
    case "$n" in cpu*|*cpuss*|*cpu-*) ;; *) continue ;; esac
    t=$(cat "$z/temp" 2>/dev/null) || continue
    [ "$t" -gt "$best" ] 2>/dev/null && best=$t
  done
  echo "$best"
}
bat_temp_dc() { cat /sys/class/power_supply/battery/temp 2>/dev/null || echo -1; }
START=$(date +%s); MAX_S=${F8X_MAX_SECONDS:-3600}
gate() {
  local m c b; m=$(memavail_mb)
  [ -e "$J/STOP" ] && { log "ABORT stop file present"; exit 14; }
  [ $(( $(date +%s) - START )) -lt "$MAX_S" ] || { log "ABORT time limit ${MAX_S}s"; exit 15; }
  if [ "$m" -lt 1500 ]; then log "ABORT MemAvailable=${m}MB <1500"; exit 10; fi
  c=$(cpu_temp_mc); b=$(bat_temp_dc)
  if [ "$c" -lt 0 ] || [ "$b" -lt 0 ]; then   # either sensor unreadable (Haiku H2 N3)
    [ "${F8X_ALLOW_NO_THERMAL:-0}" = 1 ] || { log "ABORT thermal sensor unreadable cpu=$c bat=$b (set F8X_ALLOW_NO_THERMAL=1 only if watched another way)"; exit 11; }
    log "WARN thermal sensor unreadable cpu=$c bat=$b (operator accepted)"
  fi
  if [ "$c" -ge "$CPU_MAX_MC" ]; then log "ABORT cpu ${c}mC >= ${CPU_MAX_MC}"; exit 12; fi
  if [ "$b" -ge "$BAT_MAX_DC" ]; then log "ABORT battery ${b}dC >= ${BAT_MAX_DC}"; exit 13; fi
  echo "$(date +%T) mem=${m}MB cpu_mC=${c} bat_dC=${b}" >> "$J/thermal.log"
}
cell() { printf '%s\t%s\t%s\n' "$1" "$2" "$3" >> "$J/cells.tsv"; }   # name, status, note

[ -s FREEZE.md ] || { echo "FREEZE.md missing: freeze thresholds first"; exit 3; }
# The FREEZE hash must have been recorded OUTSIDE the job dir before this run (e.g. in a
# git commit or the governance record) and passed in; a hash taken here proves nothing
# (Haiku H2 N1).
[ -n "${F8X_FREEZE_SHA256:-}" ] || { echo "set F8X_FREEZE_SHA256 to the hash you recorded before the run"; exit 3; }
[ "$(sha256sum FREEZE.md | cut -d' ' -f1)" = "$F8X_FREEZE_SHA256" ] || { echo "FREEZE.md changed since it was frozen"; exit 3; }
# FREEZE.md must state every threshold before any data exists (Haiku H2-03).
for k in E2E_GAIN_MIN E2E_GAIN_ROUNDS_MIN POS_BURN_SLOWDOWN_MIN CROSS_CLUSTER_RED_MIN NATIVE_CONTROL_TOLERANCE SPIN_EFFECTIVE_MAX SPIN_INEFFECTIVE_MIN FREQ_RATIO_MIN BURN_RECOVER_MAX BURN_NORECOVER_MIN; do
  grep -q "^$k=" FREEZE.md || { echo "FREEZE.md lacks $k=: freeze it first"; exit 3; }
done
sha256sum FREEZE.md f8x-pin.py f8x-mechbench.c f8x-probe.c dp01-freq.sh bench.py run-copy.sh out8/bin/proot-fast8 > inputs.sha256
grep -q 4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660 inputs.sha256 \
  || { log "ABORT proot copy hash is not fast9+09c"; exit 4; }

gate
log "build"
clang -O2 -Wall -Wno-unused-result -pthread -o f8x-mechbench f8x-mechbench.c || exit 5
clang -O2 -Wall -Wno-unused-result -o f8x-probe f8x-probe.c || exit 5

log "DP-00 capability probe (native + guest)"
F8X_CTX=termux-native ./f8x-probe > probe-native.jsonl
./f8x-probe --red > probe-red.jsonl
grep -q '"status":"killed"' probe-red.jsonl || { log "ABORT red control not killed: harness INVALID"; exit 6; }
./run-copy.sh /usr/bin/env F8X_CTX=proot-guest "$J/f8x-probe" > probe-guest.jsonl

log "mechbench selftest (red: must PASS interception counts)"
./f8x-mechbench -n 3000 selftest > mech-selftest.txt 2>&1 || { log "ABORT mechbench selftest FAIL: harness INVALID"; exit 7; }

# Placements: tracer_cpu,tracee_cpu. 2/3 = M cores (cpu0-5), 6/7 = prime cores.
PLACE_MECH="-1,-1 2,2 2,3 2,6 6,6"
# Workload placements: name:tracer_mask:tracee_mask ("-" = no pin)
PLACE_WL="U:-:- S2:2:- S6:6:- C23:2-3:- X23:2:3 X26:2:6"   # X23 = cross-core same-cluster, pinned both (H-FREQ baseline)

for r in $(seq 1 "$ROUNDS"); do
  mlist=$PLACE_MECH
  [ $((r % 2)) -eq 0 ] && mlist=$(echo $PLACE_MECH | tr ' ' '\n' | tac | tr '\n' ' ')
  for p in $mlist; do
    gate
    log "mech round=$r place=$p"
    # R03 S4: `all` now includes the cross-core tracer-spin arms (ptrace-*-spin); they report
    # UNAVAILABLE by design on same-CPU/unpinned placements. Frequencies of the placement's CPUs are logged.
    case "$p" in -1,-1) fcpus=$(cpu_expand all) ;; *) fcpus="${p/,/ }" ;; esac
    freq_start "mech-r$r-$p" $fcpus
    if TMPDIR=$J ./f8x-mechbench -n 20000 -c "$p" all > "mech-r$r-${p/,/_}.txt" 2>&1; then
      cell "mech-r$r-$p" ok ""
    else
      cell "mech-r$r-$p" INVALID "mechbench rc=$?"
    fi
    freq_stop
  done
  # ABAB order: reverse the placement list on even rounds
  list=$PLACE_WL
  [ $((r % 2)) -eq 0 ] && list=$(echo $PLACE_WL | tr ' ' '\n' | tac | tr '\n' ' ')
  for wcell in $list; do
    gate
    IFS=: read -r name tm gm <<<"$wcell"
    pre=(); [ "$tm" != "-" ] && pre=($PIN "$tm")
    gpre=(); [ "$gm" != "-" ] && gpre=(/usr/bin/python3 "$J/f8x-pin.py" "$gm")
    log "workload round=$r place=$name tracer=$tm tracee=$gm"
    fcpus=$( { cpu_expand "$tm"; cpu_expand "$gm"; } | tr ' ' '\n' | sort -nu | tr '\n' ' ')
    freq_start "wl-r$r-$name" $fcpus
    "${pre[@]}" ./run-copy.sh "${gpre[@]}" /usr/bin/python3 "$J/bench.py" proot "$REPS" "$J/wl-r$r-$name.json" \
      > "wl-r$r-$name.log" 2>&1
    rc=$?
    log "  rc=$rc"
    freq_stop
    # f8x-pin exits 64/65 when the mask is refused: the cell carries no information.
    if [ "$rc" -eq 64 ] || [ "$rc" -eq 65 ] || [ ! -s "$J/wl-r$r-$name.json" ]; then
      cell "wl-r$r-$name" INVALID "rc=$rc"
    else
      cell "wl-r$r-$name" ok ""
    fi
  done
done
# Positive control (Haiku H2 N5): tracer and tracee on cpu2 while our own nice-19 burner
# also runs there. Cloud R03 measured ~1.38x slower; if this cell is not >= 1.2x slower
# than S2 the harness cannot see a regression and the pack is INVALID (judged offline).
gate
$PY -c 'import os; os.sched_setaffinity(0, {2}); os.nice(19)
while True: pass' &
BURN=$!
log "positive control: burner pid=$BURN on cpu2 (killed by explicit pid below)"
$PIN 2 ./run-copy.sh /usr/bin/python3 "$J/bench.py" proot "$REPS" "$J/wl-pos-burn.json" > wl-pos-burn.log 2>&1
rc=$?
kill "$BURN"; wait "$BURN" 2>/dev/null
if [ "$rc" -eq 0 ] && [ -s "$J/wl-pos-burn.json" ]; then cell wl-pos-burn ok "burner"; else cell wl-pos-burn INVALID "rc=$rc"; fi

# H-FREQ discriminator (R03 S4, verdict 2.5): cross-core X23 with our own nice-19 burners on BOTH cores holds
# the governor at high frequency without changing the tracer/tracee wake path. Judged offline against X23.
gate
for bc in 2 3; do
  $PY -c 'import os,sys; os.sched_setaffinity(0, {int(sys.argv[1])}); os.nice(19)
while True: pass' "$bc" &
  eval "BURN$bc=\$!"
done
log "H-FREQ burners pid=$BURN2,$BURN3 on cpu2,cpu3"
freq_start "wl-x23-burn" 2 3
$PIN 2 ./run-copy.sh /usr/bin/python3 "$J/f8x-pin.py" 3 /usr/bin/python3 "$J/bench.py" proot "$REPS" "$J/wl-x23-burn.json" > wl-x23-burn.log 2>&1
rc=$?
freq_stop
kill "$BURN2" "$BURN3"; wait "$BURN2" "$BURN3" 2>/dev/null
if [ "$rc" -eq 0 ] && [ -s "$J/wl-x23-burn.json" ]; then cell wl-x23-burn ok "burners"; else cell wl-x23-burn INVALID "rc=$rc"; fi

# Should-not-change control: native git status pinned vs unpinned (no tracer at all).
# Runs on a private COPY of the repo (owned by this app uid, so no safe.directory
# override) with GIT_OPTIONAL_LOCKS=0 so the real index is never rewritten (Haiku H3 F-7).
G=/data/data/com.termux/files/usr/bin/git
SRC=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs/root/projects/waydefu-GPU
REPO=$J/native-repo
[ -d "$REPO" ] || cp -a "$SRC" "$REPO"
for i in $(seq 1 18); do            # rotation of the three placements; 18 x 3 runs (Haiku H2 N4)
  case $((i % 3)) in 0) order="- 2 6" ;; 1) order="2 6 -" ;; 2) order="6 - 2" ;; esac
  for p in $order; do
    gate
    pre=(); [ "$p" != "-" ] && pre=($PIN "$p")
    s=$(date +%s%N); GIT_OPTIONAL_LOCKS=0 "${pre[@]}" "$G" -C "$REPO" -c core.checkStat=minimal status --porcelain >/dev/null; e=$(date +%s%N)
    echo "native place=$p ms=$(( (e - s) / 1000000 ))" >> native-control.txt
  done
done
# run-copy.sh holds the live tracer's (filtered) environment: never publish it.
freq_summary "$J"
sha256sum ./*.json ./*.jsonl ./*.txt ./*.log ./*.tsv > sha256sums.txt
log "done"
