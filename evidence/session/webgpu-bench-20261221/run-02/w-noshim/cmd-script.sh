#!/usr/bin/env bash
# WEBGPU-BENCH-01 cell script (see WEBGPU-BENCH-01-FREEZE.md): ONE browser variant per X3 session, chosen by EB_VARIANT.
# Run by run-gl-bench.sh KIND=cmd MODE=C with DISPLAY=:3 (or by hand on a throw-away Xvfb for the smoke test).
# Built from EGL-BENCH-01's eb-cell.sh. The browser is the user's daily Chromium build (Playwright chromium-1228),
# with a throw-away profile and HOME. All variants: f8-gpu, ANGLE on Vulkan, --enable-unsafe-webgpu.
#   w-full     the three WebGPU workarounds of webgpu-shim/README.md (2026-12-20): semaphore shim ICD,
#              no --disable-vulkan-surface / VulkanFromANGLE, V8 sandbox kept low (libvaslog VAS_MODE=low8)
#   w-noshim   the same without the shim ICD (Turnip's own ICD): control, WebGPU must not get the Adreno
#   w-egl      the full set, but ANGLE on EGL (-> Zink) for WebGL and compositing: information
# Two browser sessions, one after the other: `free` (--disable-gpu-vsync --disable-frame-rate-limit: throughput, how
# many frames per second the path can make) and `cap` (Chromium's normal frame pacing: what a user sees, and what it
# costs in CPU). Per workload (webgl, canvas, scroll): navigate, 5 s warm-up, CPU sample, screenshot at +12 s,
# CPU sample at +20.5 s, then the page's own frame count.
set -uo pipefail
OUT=${1:?evidence dir}
V=${EB_VARIANT:?w-full|w-noshim|w-egl}
HERE=$(cd "$(dirname "$0")" && pwd)
STATS=$HERE/xwd_window_stats.py
CDP=$HERE/eb-cdp.js
PAGE=$HERE/bench.html
CDIR=/root/.cache/ms-playwright/chromium-1228/chrome-linux
BIN=$CDIR/chrome
GPU=/usr/local/bin/f8-gpu
NOPCI=/root/build/electron-probe/nopci/libnopci.so
VASLOG=/root/build/electron-probe/webgpu-shim/probe/libvaslog.so
SHIM=/root/build/electron-probe/webgpu-shim/libshim.so
SHIMICD=/root/build/electron-probe/webgpu-shim/icd-shim.json
DIR=/root/build/electron-probe/wb/$V
PORT=9252
COMMON=(--no-sandbox --test-type --disable-dev-shm-usage --no-first-run --disable-default-apps
  --disable-features=OptimizationGuideOnDeviceModel --ozone-platform=x11 --window-size=1200,900 --window-position=0,0)
WG=(--enable-unsafe-webgpu --ignore-gpu-blocklist --disable-gpu-watchdog --use-gl=angle)
case "$V" in
  w-full) PRE=("$GPU" env "VK_ICD_FILENAMES=$SHIMICD" "LD_PRELOAD=$NOPCI:$VASLOG" VAS_MODE=low8)
    FLAGS=("${WG[@]}" --use-angle=vulkan --enable-features=Vulkan,DefaultANGLEVulkan);;
  w-noshim) PRE=("$GPU" env "LD_PRELOAD=$NOPCI:$VASLOG" VAS_MODE=low8)
    FLAGS=("${WG[@]}" --use-angle=vulkan --enable-features=Vulkan,DefaultANGLEVulkan);;
  w-egl) PRE=("$GPU" env "VK_ICD_FILENAMES=$SHIMICD" "LD_PRELOAD=$NOPCI:$VASLOG" VAS_MODE=low8)
    FLAGS=("${WG[@]}" --use-angle=gl-egl);;
  *) echo "bad EB_VARIANT $V"; exit 2;;
esac
sha256sum "$BIN" "$GPU" "$NOPCI" "$VASLOG" "$SHIM" "$SHIMICD" "$STATS" "$CDP" "$PAGE" "$0" /usr/bin/xwd /usr/bin/xdotool /usr/bin/xwininfo > "$OUT/wb-tools.sha256"
TCK=$(getconf CLK_TCK)

app_pids() {   # live pids whose argv[0] is under $CDIR (Chromium rewrites its cmdline with spaces: match the prefix)
  local p a; for p in /proc/[0-9]*; do a=$(tr '\0' '\n' < "$p/cmdline" 2>/dev/null | head -1)
    case "$a" in "$CDIR"/*) echo "${p##*/}";; esac; done
}
x3_pid() { local p; for p in /proc/[0-9]*; do
    case "$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)" in "termux-x11gpu com.waydefu.x11gpu :3"*) echo "${p##*/}"; return;; esac; done; }
tree() {   # pid -> that pid and all its descendants
  local all; all=$(for p in /proc/[0-9]*; do echo "${p##*/} $(awk '{print $4}' "$p/stat" 2>/dev/null)"; done)
  local q="$1" out="$1" n
  while [ -n "$q" ]; do
    n=""; for x in $q; do n="$n $(awk -v x="$x" '$2==x{print $1}' <<<"$all")"; done
    q=$(echo $n); out="$out $q"
  done
  echo $out
}
ticks() {   # summed utime+stime (fields 14,15; comm may hold spaces, so count from the last ')') of the given pids
  local s=0 p f; for p in "$@"; do f=$(sed 's/.*) //' "/proc/$p/stat" 2>/dev/null) || continue
    [ -n "$f" ] && s=$((s + $(awk '{print $12 + $13}' <<<"$f"))); done; echo $s
}
BEFORE=" $(app_pids | tr '\n' ' ') "
echo "PRE_EXISTING_APP_PIDS${BEFORE}"
X3=$(x3_pid); echo "X3_PID ${X3:-none}"
win() { local w a best=0 id=""; for w in $(xdotool search --onlyvisible --pid "$MAIN" 2>/dev/null); do
    a=$(xwininfo -id "$w" 2>/dev/null | awk '/^ *Width:/{w=$NF} /^ *Height:/{h=$NF} END{print w*h+0}')
    [ "$a" -gt "$best" ] && { best=$a; id=$w; }; done; echo "$id"; }
session() {   # $1 = free|cap
local M=$1 RATE=(); [ "$M" = free ] && RATE=(--disable-gpu-vsync --disable-frame-rate-limit)
rm -rf "$DIR"; mkdir -p "$DIR/profile" "$DIR/home"
mkdir -p "$OUT/$V.$M.shimlog"
setsid "${PRE[@]}" SHIM_LOG="$OUT/$V.$M.shimlog" HOME="$DIR/home" "$BIN" "${COMMON[@]}" --user-data-dir="$DIR/profile" \
  --remote-debugging-port="$PORT" "${FLAGS[@]}" "${RATE[@]}" about:blank > "$OUT/$V.$M.stderr" 2>&1 < /dev/null &
WRAP=$!
echo "VARIANT $V.$M wrapper=$WRAP pre=${PRE[*]} flags=${FLAGS[*]} ${RATE[*]}"
MAIN=""
for _ in $(seq 1 40); do
  for p in $(app_pids); do
    case "$BEFORE" in *" $p "*) continue;; esac
    c=$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null)
    case "$c" in *"--type="*) ;; *"--user-data-dir=$DIR/profile"*) MAIN=$p; break;; esac
  done
  [ -n "$MAIN" ] && break; sleep 1
done
echo "MAIN $V.$M pid=${MAIN:-none}"
sleep 12
echo "INFO $V.$M $(timeout 40 node "$CDP" "$PORT" info "$OUT/$V.$M.gpuinfo.json")"
GP=""; [ -n "$MAIN" ] && for p in $(tree "$MAIN"); do
  tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | grep -q -- '--type=gpu-process' && { GP=$p; break; }; done
echo "GPU_PROC $V.$M pid=${GP:-none}"
for W in webgl webgpu; do
  [ -n "$MAIN" ] && [ -d "/proc/$MAIN" ] || { echo "WORK $V.$M $W skipped=no_browser"; continue; }
  NAV=$(timeout 40 node "$CDP" "$PORT" nav "file://$PAGE?w=$W")
  sleep 5
  T=$(tree "$MAIN"); a0=$(ticks $T $X3); b0=$(ticks $X3); s0=$(date +%s.%N)
  sleep 7
  WID=$(win); ST=null; CT=null
  if [ -n "$WID" ]; then
    xwininfo -id "$WID" > "$OUT/$V.$M.$W.xwininfo.txt" 2>&1
    g() { awk -v k="$1" 'index($0,k){print $NF}' "$OUT/$V.$M.$W.xwininfo.txt" | head -1; }
    xwd -root -silent > "$OUT/$V.$M.$W.root.xwd" 2>/dev/null
    ST=$(python3 -I "$STATS" "$OUT/$V.$M.$W.root.xwd" "$(g 'Absolute upper-left X')" "$(g 'Absolute upper-left Y')" \
      "$(g 'Width:')" "$(g 'Height:')" "$OUT/$V.$M.$W.window.png" 2>&1 | tail -1)
    CT=$(python3 -I "$STATS" "$OUT/$V.$M.$W.root.xwd" "$(g 'Absolute upper-left X')" "$(( $(g 'Absolute upper-left Y') + 100 ))" \
      "$(g 'Width:')" "$(( $(g 'Height:') - 100 ))" "$OUT/$V.$M.$W.content.png" 2>&1 | tail -1)
    rm -f "$OUT/$V.$M.$W.root.xwd"
  fi
  s1=$(date +%s.%N); sleep "$(awk -v a="$s0" -v b="$s1" 'BEGIN{d=15.5-(b-a); print (d>0?d:0)}')"
  T=$(tree "$MAIN"); a1=$(ticks $T $X3); b1=$(ticks $X3); s2=$(date +%s.%N)
  RES=$(timeout 40 node "$CDP" "$PORT" res)
  CPU=$(awk -v a="$a0" -v b="$a1" -v x="$b0" -v y="$b1" -v s="$s0" -v e="$s2" -v k="$TCK" \
    'BEGIN{d=e-s; printf "{\"wall_s\":%.2f,\"cores_all\":%.3f,\"cores_x3\":%.3f}", d, (b-a)/k/d, (y-x)/k/d}')
  echo "WORK $V.$M $W nav=$NAV cpu=$CPU window=$ST content=$CT result=$RES"
done
# CONSTRUCTION: end exactly the processes this script started (wrapper, browser and the browser's whole tree)
KILL=""; [ -n "$MAIN" ] && KILL=$(tree "$MAIN")
{ echo "end $V.$M wrapper=$WRAP main=${MAIN:-none}"
  for p in $WRAP $KILL; do echo "  target pid=$p $(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | cut -c1-160)"; done; } >> "$OUT/wb-kills.txt"
kill -TERM "$WRAP" ${MAIN:+"$MAIN"} 2>/dev/null || true
for _ in $(seq 1 30); do [ -n "$MAIN" ] && [ -d "/proc/$MAIN" ] || break; sleep 0.5; done
sleep 2
left=0
for p in $KILL; do
  [ -d "/proc/$p" ] || continue
  case "$(tr '\0' '\n' < "/proc/$p/cmdline" 2>/dev/null | head -1)" in "$CDIR"/*) ;; *) continue;; esac
  kill -KILL "$p" 2>/dev/null && { left=$((left + 1)); echo "  survivor_killed pid=$p" >> "$OUT/wb-kills.txt"; }
done
sleep 1
REMAIN=""
for p in $(app_pids); do case "$BEFORE" in *" $p "*) ;; *) REMAIN="$REMAIN $p";; esac; done
echo "END $V.$M survivors_killed=$left remaining_app_pids=${REMAIN:- none}"
}
session free
sleep 3
session cap
echo "WB_CELL_DONE $V"
