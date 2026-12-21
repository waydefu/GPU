#!/usr/bin/env bash
# WEBGPU-SOAK-01 chain (see WEBGPU-SOAK-01-FREEZE.md), derived from webgpu-diag-20261221/d-chain.sh. Changes: the cell is
# s-cell.sh, the variant list is "s-shim-game", the cell limit is 3300 s (runner) / 3600 s (outer) instead of 300 / 480.
# Amendment 1: GAME_S is passed to the cell (default 2700; the :3 pipeline trial uses 180).
# Before each: MemAvailable >= 4700 MB for 20 s (max 600 s) and no X3 left.
#   SERIAL=<live 5038 serial> LOCAL=<phone-local evidence dir> bash s-chain.sh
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
RUN=${EB_RUN:-run-01}
for V in ${EB_ONLY:-s-shim-game}; do
  E=$LOCAL/$RUN/$V
  [ -e "$E" ] && { echo "CHAIN_STOP exists $E"; exit 3; }
  ok=0; t=0; a=0
  while [ $ok -lt 20 ] && [ $t -lt 600 ]; do
    a=$(awk '/^MemAvailable:/{print int($2/1024)}' /proc/meminfo)
    if [ "$a" -ge 4700 ]; then ok=$((ok + 1)); else ok=0; fi; sleep 1; t=$((t + 1))
  done
  [ $ok -lt 20 ] && { echo "CELL_SKIP $V mem_wait_timeout avail=$a"; continue; }
  for _ in $(seq 1 30); do x3_alive >/dev/null || break; sleep 1; done
  x3_alive >/dev/null && { echo "CHAIN_STOP x3_present_before_$V pid=$(x3_alive)"; exit 2; }
  mkdir -p "$LOCAL/$RUN"
  echo "CELL_START $V $(date +%T) avail=$a waited=${t}s"
  env EB_VARIANT=$V GAME_S=${GAME_S:-2700} REP=01 SERIAL=$SERIAL MODE=C KIND=cmd \
    CMD_SCRIPT=$HERE/s-cell.sh CMD_TIMEOUT=3300 EXPECT_ROOT=1200x2239 EXPECT_VERSION=1.03.01-f592241-24.09.26 \
    EXPECT_APK_SHA256=f9e35b6907df36fc4f4d5a0440147c3e9b746356776beb3217431b48fa01075c \
    EVIDENCE=$E timeout 3600 bash gl/run-gl-bench.sh > "$E.runner.log" 2>&1 < /dev/null
  echo "CELL_END $V rc=$? $(date +%T) $(tail -1 "$E.runner.log" | cut -c1-160)"
done
echo CHAIN_DONE
