#!/data/data/com.termux/files/usr/bin/bash
# dp01-run.sh <job dir> — F8-X DP-01 (S4b): tracer/tracee CPU co-location on the real device.
# Run from TERMUX NATIVE (termux-bg-run or a Termux shell), never from inside PRoot. Creates files only under <job>.
# Needs in <job>: out8/ (hash-verified fast9+09c copy), run-copy.sh, bench.py, f8x-pin.py, f8x-mechbench.c, f8x-probe.c,
#   f8x-guard.sh, dp01-freq.sh, this script, FREEZE.md (hashed OUTSIDE the job dir; F8X_FREEZE_SHA256 passed in).
# Never kills/installs/touches Stable :1. Signals only pids it registered with own() (f8x-guard.sh).
set -u
J=${1:?job dir}
F8X_PACK=dp01
F8X_HOUSEKEEPING_CPU=
. "$J/f8x-guard.sh"                       # defines log/cell/gate/own/run_cell/freeze_num/guard_init, uses $J, $F8X_PACK
guard_init dp01-run.sh dp01-freq.sh f8x-guard.sh f8x-pin.py f8x-mechbench.c f8x-probe.c bench.py run-copy.sh out8/bin/proot-fast8
# ---- every parameter comes from FREEZE.md (H2S4-13); environment overrides are NOT honoured ----
ROUNDS=$(freeze_num ROUNDS); REPS=$(freeze_num REPS); NATIVE_RUNS=$(freeze_num NATIVE_RUNS)
MECH_N=$(freeze_num MECH_N); CELL_TIMEOUT_S=$(freeze_num CELL_TIMEOUT_S)
F8X_MAX_SECONDS=$(freeze_num MAX_SECONDS)
# ---- S4c: pilot attempt. PILOT=1 runs ONLY U, U0, U2 and the native control (sigma / n_needed); it never runs S2, S6, C23,
# X23, X23B, X23F, POSB, X26 or any mech/pipepp cell, so it cannot see the decision quantity. PILOT=0 (formal) must
# record the pilot job id + sha256 of its sha256sums.txt and a ROUNDS not below the pilot's recommendation. ----
PILOT=$(freeze_num PILOT); ROUNDS_CAP=$(freeze_num ROUNDS_CAP)
PILOT_WL="U U0 U2"
pilot_check() {   # formal attempt only: pilot recorded in FREEZE, ROUNDS >= recommendation, recommendation within the cap
  local job sha rec
  job=$(sed -n 's/^PILOT_JOB=\([A-Za-z0-9._-][A-Za-z0-9._-]*\).*/\1/p' "$J/FREEZE.md" | head -n 1)
  sha=$(sed -n 's/^PILOT_SHA256=\([0-9a-f]\{64\}\).*/\1/p' "$J/FREEZE.md" | head -n 1)
  [ -n "$job" ] || die 3 "formal attempt: FREEZE.md lacks PILOT_JOB=<pilot job id>"
  [ -n "$sha" ] || die 3 "formal attempt: FREEZE.md lacks PILOT_SHA256=<sha256 of the pilot's sha256sums.txt>"
  rec=$(freeze_num PILOT_ROUNDS_REC)
  awk -v r="$ROUNDS" -v c="$rec" -v cap="$ROUNDS_CAP" 'BEGIN{exit !(c<=cap && r>=c)}' \
    || die 3 "ROUNDS=$ROUNDS < PILOT_ROUNDS_REC=$rec, or recommendation exceeds ROUNDS_CAP=$ROUNDS_CAP (DP-01 underpowered: D3 stays default-closed)"
}
case "$PILOT" in 0) pilot_check ;; 1) : > pilot.marker; log "PILOT attempt: only $PILOT_WL + native control; no D3 verdict" ;; *) die 3 "PILOT must be 0 or 1" ;; esac
F8X_HOUSEKEEPING_CPU=$(freeze_num HOUSEKEEPING_CPU)
FREQ_INTERVAL_S=$(awk -v ms="$(freeze_num FREQ_INTERVAL_MS)" 'BEGIN{printf "%.3f", ms/1000}')
case "$F8X_HOUSEKEEPING_CPU" in 2|3|6|7) die 3 "HOUSEKEEPING_CPU=$F8X_HOUSEKEEPING_CPU is a test core" ;; esac
. "$J/dp01-freq.sh"
PY=/data/data/com.termux/files/usr/bin/python3
PIN="$PY $J/f8x-pin.py"
G=/data/data/com.termux/files/usr/bin/git
grep -q 4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660 <(sha256sum out8/bin/proot-fast8) \
  || die 4 "proot copy hash is not fast9+09c"
: > cells.tsv; : > freq.tsv; : > idle.tsv; : > topo.tsv
watch_start
gate
ALLCPU=""
if [ "$PILOT" = 0 ]; then
log "build"
clang -O2 -Wall -Wno-unused-result -pthread -o f8x-mechbench f8x-mechbench.c || die 5 "build mechbench"
clang -O2 -Wall -Wno-unused-result -o f8x-probe f8x-probe.c || die 5 "build probe"

log "DP-00 capability probe (native + guest) + topology"
F8X_CTX=termux-native ./f8x-probe > probe-native.jsonl
./f8x-probe --red > probe-red.jsonl
grep -q '"status":"killed"' probe-red.jsonl || die 6 "red control not killed: harness INVALID"
./run-copy.sh /usr/bin/env F8X_CTX=proot-guest "$J/f8x-probe" > probe-guest.jsonl
ALLCPU=$(cpu_expand all); topo_snap topology $ALLCPU
log "mechbench selftest"
./f8x-mechbench -n 3000 selftest > mech-selftest.txt 2>&1 || die 7 "mechbench selftest FAIL: harness INVALID"
fi

FONLY=""
if [ "$PILOT" = 0 ]; then
# freq-only burn CPUs (H2S4-1): same cpufreq policy as the test cores, but not test cores / housekeeping. Else NOT_RUN.
_rd "$F8X_SYSFS_CPU/cpu2/cpufreq/related_cpus"; rel=$REPLY
if [ "$rel" != null ]; then
  for c in $rel; do case "$c" in 2|3|"$F8X_HOUSEKEEPING_CPU") ;; *) FONLY="$FONLY $c" ;; esac; done
  FONLY=$(echo $FONLY | tr ' ' '\n' | sort -n | tail -n 2 | tr '\n' ' ')
fi
_rd "$F8X_SYSFS_CPU/cpu3/cpufreq/related_cpus"; if [ "$REPLY" != "$rel" ] || [ -z "$FONLY" ]; then FONLY=""; fi
if [ -z "$FONLY" ]; then log "freq-only control: NOT_RUN (cpu2/cpu3 policy topology does not offer a non-test core: related_cpus='$rel')"; cell wl-x23f NOT_RUN "topology"; cell mech-pw-F NOT_RUN "topology"
else log "freq-only burn cpus: $FONLY"; fi
fi

# ---- burners: registered with own(); stopped by explicit pid ----
BURN_PIDS=""
start_burn() {   # start_burn CPU...
  local c pid
  for c in "$@"; do
    $PY -c 'import os,sys; os.sched_setaffinity(0, {int(sys.argv[1])}); os.nice(19)
while True: pass' "$c" &
    pid=$!; own "$pid" TERM "burner cpu$c"; BURN_PIDS="$BURN_PIDS $pid"
  done
}
stop_burn() { local p; for p in $BURN_PIDS; do kill "$p" 2>/dev/null; wait "$p" 2>/dev/null; disown_pid "$p"; done; BURN_PIDS=""; }

# ---- native control FIRST: it feeds sigma_NAT (decision data that is not S2/U) ----
G_SRC=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs/root/projects/waydefu-GPU
REPO=$J/native-repo
[ -d "$REPO" ] || cp -a "$G_SRC" "$REPO"
: > native-control.txt
for i in $(seq 1 "$NATIVE_RUNS"); do
  case $((i % 3)) in 0) order="- 2 6" ;; 1) order="2 6 -" ;; 2) order="6 - 2" ;; esac
  for p in $order; do
    gate
    pre=(); [ "$p" != "-" ] && pre=($PIN "$p")
    s=$EPOCHREALTIME
    run_cell "$CELL_TIMEOUT_S" env GIT_OPTIONAL_LOCKS=0 "${pre[@]}" "$G" -C "$REPO" -c core.checkStat=minimal status --porcelain >/dev/null
    e=$EPOCHREALTIME
    echo "native place=$p us=$(( (${e/./} - ${s/./}) ))" >> native-control.txt
  done
done

# ---- mech cell: err=0 / mism=0 required (the `all` mode's rc ignores them, H2S4-8); UNAVAILABLE => null ----
mech_cell() {   # mech_cell NAME OUTFILE MODES... with placement in $MP
  local name=$1 out=$2; shift 2
  TMPDIR=$J ./f8x-mechbench -n "$MECH_N" -c "$MP" "$@" > "$out" 2>&1; local rc=$?
  if [ "$rc" -ne 0 ] || grep -Eq 'err=[1-9]|mism=[1-9]' "$out"; then cell "$name" INVALID "rc=$rc err/mism"; return; fi
  local un; un=$(grep -c UNAVAILABLE "$out"); cell "$name" ok "unavailable=$un (null)"
}
wl_cell() {   # wl_cell ROUND NAME TRACER_MASK TRACEE_MASK
  local r=$1 name=$2 tm=$3 gm=$4 pre=() gpre=() fc rc
  if [ "$PILOT" = 1 ]; then case " $PILOT_WL " in *" $name "*) ;; *) die 3 "pilot must not run cell $name" ;; esac; fi
  [ "$tm" != "-" ] && pre=($PIN "$tm")
  [ "$gm" != "-" ] && gpre=(/usr/bin/python3 "$J/f8x-pin.py" "$gm")
  fc=$( { cpu_expand "$tm"; cpu_expand "$gm"; } | tr ' ' '\n' | sort -nu | tr '\n' ' ')
  gate; log "workload round=$r cell=$name tracer=$tm tracee=$gm"
  [ "$name" = U0 ] || freq_start "wl-r$r-$name" $fc   # U0 = sampler-off A/B twin of U (H2S4-9)
  run_cell "$CELL_TIMEOUT_S" "${pre[@]}" ./run-copy.sh "${gpre[@]}" /usr/bin/python3 "$J/bench.py" proot "$REPS" "$J/wl-r$r-$name.json" > "wl-r$r-$name.log" 2>&1
  rc=$?
  [ "$name" = U0 ] || freq_stop
  if [ "$rc" -eq 0 ] && [ -s "$J/wl-r$r-$name.json" ]; then cell "wl-r$r-$name" ok ""; else cell "wl-r$r-$name" INVALID "rc=$rc"; fi   # pin refused (64/65), timeout (124) etc.
}

# order within a round alternates (ABAB): forward on odd rounds, reversed on even rounds
WL="U U0 U2 S2 S6 C23 X23 X23B POSB X26"; [ -n "$FONLY" ] && WL="$WL X23F"
[ "$PILOT" = 1 ] && WL="$PILOT_WL"
for r in $(seq 1 "$ROUNDS"); do
  if [ "$PILOT" = 0 ]; then
  # ---- mech ----
  mlist="-1,-1 2,2 2,3 2,6 6,6"; [ $((r % 2)) -eq 0 ] && mlist=$(echo $mlist | tr ' ' '\n' | tac | tr '\n' ' ')
  for MP in $mlist; do
    gate; case "$MP" in -1,-1) fc=$ALLCPU ;; *) fc=${MP/,/ } ;; esac
    freq_start "mech-r$r-$MP" $fc; mech_cell "mech-r$r-$MP" "mech-r$r-${MP/,/_}.txt" all; freq_stop
  done
  # W under burners (H-IDLE vs H-FREQ at the wake layer): pipepp at (2,3) without / with test-core burners / with freq-only burners, in one ABAB-ish triple
  MP=2,3
  gate; freq_start "pw-r$r-0" 2 3; mech_cell "pw-r$r-0" "pw-r$r-0.txt" pipepp; freq_stop
  gate; start_burn 2 3; freq_start "pw-r$r-B" 2 3; mech_cell "pw-r$r-B" "pw-r$r-B.txt" pipepp; freq_stop; stop_burn
  if [ -n "$FONLY" ]; then gate; start_burn $FONLY; freq_start "pw-r$r-F" 2 3; mech_cell "pw-r$r-F" "pw-r$r-F.txt" pipepp; freq_stop; stop_burn; fi
  fi
  # ---- workloads ----
  list=$WL; [ $((r % 2)) -eq 0 ] && list=$(echo $WL | tr ' ' '\n' | tac | tr '\n' ' ')
  for name in $list; do
    case $name in
      U)    wl_cell "$r" U - - ;;     U0)  wl_cell "$r" U0 - - ;;   U2)  wl_cell "$r" U2 - - ;;   S2) wl_cell "$r" S2 2 - ;;
      S6)   wl_cell "$r" S6 6 - ;;    C23) wl_cell "$r" C23 2-3 - ;;
      X23)  wl_cell "$r" X23 2 3 ;;   X26) wl_cell "$r" X26 2 6 ;;
      X23B) start_burn 2 3;           wl_cell "$r" X23B 2 3; stop_burn ;;           # H-FREQ/H-IDLE burn cell (burners on both test cores)
      X23F) start_burn $FONLY;        wl_cell "$r" X23F 2 3; stop_burn ;;           # freq-only control (same policy, non-test cores)
      POSB) start_burn 2;             wl_cell "$r" POSB 2 -; stop_burn ;;           # positive control: S2 placement + burner on cpu2
    esac
  done
done
watch_stop
# run-copy.sh holds the live tracer's (filtered) environment: never publish it.
sha256sum ./*.json ./*.jsonl ./*.txt ./*.log ./*.tsv > sha256sums.txt
log "done (judge offline: python3 -I dp01-judge.py <job>)"
