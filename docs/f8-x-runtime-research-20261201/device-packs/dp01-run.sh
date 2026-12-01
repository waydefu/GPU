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
ROUNDS=${ROUNDS:-2}
REPS=${REPS:-5}
log() { printf '%s %s\n' "$(date +%T)" "$*" | tee -a "$J/dp01.log"; }

memavail_mb() { awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
gate() {
  local m; m=$(memavail_mb)
  if [ "$m" -lt 1500 ]; then log "ABORT MemAvailable=${m}MB <1500"; exit 10; fi
}

[ -s FREEZE.md ] || { echo "FREEZE.md missing: freeze thresholds first"; exit 3; }
sha256sum FREEZE.md f8x-pin.py f8x-mechbench.c f8x-probe.c bench.py run-copy.sh out8/bin/proot-fast8 > inputs.sha256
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
./f8x-mechbench -n 3000 selftest > mech-selftest.txt 2>&1 || log "WARN mechbench selftest FAIL (cells using failing modes are INVALID)"

# Placements: tracer_cpu,tracee_cpu. 2/3 = M cores (cpu0-5), 6/7 = prime cores.
PLACE_MECH="-1,-1 2,2 2,3 2,6 6,6"
# Workload placements: name:tracer_mask:tracee_mask ("-" = no pin)
PLACE_WL="U:-:- S2:2:- S6:6:- C23:2-3:- X26:2:6"

for r in $(seq 1 "$ROUNDS"); do
  for p in $PLACE_MECH; do
    gate
    log "mech round=$r place=$p"
    TMPDIR=$J ./f8x-mechbench -n 20000 -c "$p" all > "mech-r$r-${p/,/_}.txt" 2>&1
  done
  # ABAB order: reverse the placement list on even rounds
  list=$PLACE_WL
  [ $((r % 2)) -eq 0 ] && list=$(echo $PLACE_WL | tr ' ' '\n' | tac | tr '\n' ' ')
  for cell in $list; do
    gate
    IFS=: read -r name tm gm <<<"$cell"
    pre=(); [ "$tm" != "-" ] && pre=($PIN "$tm")
    gpre=(); [ "$gm" != "-" ] && gpre=(/usr/bin/python3 "$J/f8x-pin.py" "$gm")
    log "workload round=$r place=$name tracer=$tm tracee=$gm"
    "${pre[@]}" ./run-copy.sh "${gpre[@]}" /usr/bin/python3 "$J/bench.py" proot "$REPS" "$J/wl-r$r-$name.json" \
      > "wl-r$r-$name.log" 2>&1
    log "  rc=$?"
  done
done
# Should-not-change control: native git status pinned vs unpinned (no tracer at all).
G=/data/data/com.termux/files/usr/bin/git
REPO=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs/root/projects/waydefu-GPU
for p in - 2 6; do
  pre=(); [ "$p" != "-" ] && pre=($PIN "$p")
  for i in 1 2 3 4 5 6; do
    s=$(date +%s%N); "${pre[@]}" "$G" -C "$REPO" -c safe.directory='*' -c core.checkStat=minimal status --porcelain >/dev/null; e=$(date +%s%N)
    echo "native place=$p ms=$(( (e - s) / 1000000 ))" >> native-control.txt
  done
done
sha256sum ./*.json ./*.jsonl ./*.txt ./*.log > sha256sums.txt
log "done"
