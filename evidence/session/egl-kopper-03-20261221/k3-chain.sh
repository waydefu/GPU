#!/usr/bin/env bash
# EGL-KOPPER-03 chain (see EGL-KOPPER-03-FREEZE.md): one run-gl-bench.sh call (own X3 session, own mem-guard
# baseline) per variant, in the frozen order. Before each: MemAvailable >= 4700 MB for 20 s (max 600 s) and no
# X3 left. A variant that does not end CMD_CAPTURED is recorded and the chain goes on (variants are independent).
#   SERIAL=<live 5038 serial> LOCAL=<phone-local evidence dir> bash k3-chain.sh
set -uo pipefail
SERIAL=${SERIAL:?SERIAL}
LOCAL=${LOCAL:?phone-local evidence dir}
HERE=$(cd "$(dirname "$0")" && pwd)
cd /root/projects/GPU加速/evidence/session
x3_alive() {
  local p; for p in /proc/[0-9]*; do
    case "$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)" in "termux-x11gpu com.waydefu.x11gpu :3"*) echo "${p##*/}"; return 0;; esac
  done; return 1
}
for V in c0-sw v1-egl v1k-egl-kopper c2-vk; do
  E=$LOCAL/run-01/$V
  [ -e "$E" ] && { echo "CHAIN_STOP exists $E"; exit 3; }
  ok=0; t=0; a=0
  while [ $ok -lt 20 ] && [ $t -lt 600 ]; do
    a=$(awk '/^MemAvailable:/{print int($2/1024)}' /proc/meminfo)
    if [ "$a" -ge 4700 ]; then ok=$((ok + 1)); else ok=0; fi; sleep 1; t=$((t + 1))
  done
  [ $ok -lt 20 ] && { echo "CELL_SKIP $V mem_wait_timeout avail=$a"; continue; }
  for _ in $(seq 1 30); do x3_alive >/dev/null || break; sleep 1; done
  x3_alive >/dev/null && { echo "CHAIN_STOP x3_present_before_$V pid=$(x3_alive)"; exit 2; }
  mkdir -p "$LOCAL/run-01"
  echo "CELL_START $V $(date +%T) avail=$a waited=${t}s"
  env K3_VARIANT=$V K3_STATS=$HERE/xwd_window_stats.py REP=01 SERIAL=$SERIAL MODE=C KIND=cmd \
    CMD_SCRIPT=$HERE/k3-cell.sh CMD_TIMEOUT=240 EXPECT_ROOT=1200x2239 EXPECT_VERSION=1.03.01-f592241-24.09.26 \
    EXPECT_APK_SHA256=f9e35b6907df36fc4f4d5a0440147c3e9b746356776beb3217431b48fa01075c \
    EVIDENCE=$E timeout 420 bash gl/run-gl-bench.sh > "$E.runner.log" 2>&1 < /dev/null
  echo "CELL_END $V rc=$? $(date +%T) $(tail -1 "$E.runner.log" | cut -c1-160)"
done
echo CHAIN_DONE
