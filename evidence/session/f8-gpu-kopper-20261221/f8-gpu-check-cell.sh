#!/usr/bin/env bash
# F8-GPU-KOPPER-01 cell script (see F8-GPU-KOPPER-01-FREEZE.md), run by run-gl-bench.sh KIND=cmd MODE=C with DISPLAY=:3.
# Checks the INSTALLED /usr/local/bin/f8-gpu (with LIBGL_KOPPER_DRI2=1) against the previous one kept as
# /usr/local/bin/f8-gpu.bak-20261221. No extra environment beyond the wrapper. Same tools as EGL-KOPPER-01.
#   vk        new f8-gpu, vk_present
#   egl       new f8-gpu, gl_present_egl
#   glx-old   old f8-gpu, gl_present_glx
#   glx-new   new f8-gpu, gl_present_glx
# Each: 1200x1200 window, 6 s, present_count.so + req_count.so, 4 px_probe samples of root (300,300) from 3 s.
set -uo pipefail
OUT=${1:?evidence dir}
TOOLS=/root/projects/GPU加速/src/f8-ahb-exa-async/tests/gl_present/build
NEW=/usr/local/bin/f8-gpu
OLD=/usr/local/bin/f8-gpu.bak-20261221
( cd "$TOOLS" && sha256sum vk_present gl_present_egl gl_present_glx present_count.so req_count.so px_probe ) > "$OUT/check-tools.sha256"
sha256sum "$NEW" "$OLD" "$0" >> "$OUT/check-tools.sha256"
seg() {   # name wrapper tool
  local name=$1 wrap=$2 tool=$3
  "$wrap" env LD_PRELOAD="$TOOLS/present_count.so:$TOOLS/req_count.so" PRESENT_COUNT_OUT="$OUT/$name.present.jsonl" \
    REQ_COUNT_OUT="$OUT/$name.req.jsonl" vblank_mode=0 "$TOOLS/$tool" --size 1200x1200 --seconds 6 \
    > "$OUT/$name.log" 2>&1 &
  local cp=$!
  sleep 3
  "$TOOLS/px_probe" 300 300 4 150 > "$OUT/$name.px.txt" 2>&1
  wait "$cp"; local rc=$?
  echo "SEG $name rc=$rc px=$(awk '{print $3}' "$OUT/$name.px.txt" | tr '\n' ',') last=$(tail -1 "$OUT/$name.log" | cut -c1-120)"
  sleep 3
}
seg vk "$NEW" vk_present
seg egl "$NEW" gl_present_egl
seg glx-old "$OLD" gl_present_glx
seg glx-new "$NEW" gl_present_glx
echo "F8_GPU_CHECK_CELL_DONE"
