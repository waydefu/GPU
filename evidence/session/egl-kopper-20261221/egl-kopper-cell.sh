#!/usr/bin/env bash
# EGL-KOPPER-01 cell script, run by run-gl-bench.sh KIND=cmd MODE=C with DISPLAY=:3 (see EGL-KOPPER-01-FREEZE.md).
# Three segments, one at a time, same tools as GL-PRESENT-03 (hashes in the freeze):
#   vk          vk_present (control: Vulkan WSI must reach :3)
#   egl-base    gl_present_egl, EGL_LOG_LEVEL=debug            (as in GL-PRESENT-03, plus the debug log)
#   egl-kopper  gl_present_egl, EGL_LOG_LEVEL=debug LIBGL_KOPPER_DRI2=1   (candidate fix)
# Each: 1200x1200 window at (0,0), 6 s, present_count.so + req_count.so, px_probe of root pixel (300,300)
# 4 samples 150 ms apart starting 3 s into the run.
set -uo pipefail
OUT=${1:?evidence dir}
TOOLS=/root/projects/GPU加速/src/f8-ahb-exa-async/tests/gl_present/build
GPU=/usr/local/bin/f8-gpu
( cd "$TOOLS" && sha256sum vk_present gl_present_egl present_count.so req_count.so px_probe ) > "$OUT/egl-kopper-tools.sha256"
sha256sum "$GPU" "$0" >> "$OUT/egl-kopper-tools.sha256"
"$TOOLS/px_probe" 300 300 1 0 > "$OUT/px-before.txt" 2>&1
seg() {   # name tool extra-env...
  local name=$1 tool=$2; shift 2
  $GPU env LD_PRELOAD="$TOOLS/present_count.so:$TOOLS/req_count.so" PRESENT_COUNT_OUT="$OUT/$name.present.jsonl" \
    REQ_COUNT_OUT="$OUT/$name.req.jsonl" vblank_mode=0 "$@" "$TOOLS/$tool" --size 1200x1200 --seconds 6 \
    > "$OUT/$name.log" 2>&1 &
  local cp=$!
  sleep 3
  "$TOOLS/px_probe" 300 300 4 150 > "$OUT/$name.px.txt" 2>&1
  wait "$cp"; local rc=$?
  echo "SEG $name rc=$rc px=$(awk '{print $3}' "$OUT/$name.px.txt" | tr '\n' ',') last=$(tail -1 "$OUT/$name.log" | cut -c1-120)"
  sleep 3
}
seg vk vk_present
seg egl-base gl_present_egl EGL_LOG_LEVEL=debug
seg egl-kopper gl_present_egl EGL_LOG_LEVEL=debug LIBGL_KOPPER_DRI2=1
"$TOOLS/px_probe" 300 300 1 0 > "$OUT/px-after.txt" 2>&1
echo "EGL_KOPPER_CELL_DONE"
