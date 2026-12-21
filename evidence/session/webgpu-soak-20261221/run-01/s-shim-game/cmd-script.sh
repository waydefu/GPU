#!/usr/bin/env bash
# WEBGPU-SOAK-01 cell script (see WEBGPU-SOAK-01-FREEZE.md), derived from webgpu-diag-20261221/d-cell.sh (variant
# d-shim-webgpu: semaphore shim ICD + ANGLE on Vulkan, normal frame pacing, no --disable-gpu-vsync/--disable-frame-rate-limit).
# Run by run-gl-bench.sh KIND=cmd MODE=C with DISPLAY=:3. One browser session:
#   blank  about:blank, 20 s
#   game   https://waydefu.github.io/webgpu-anime-game/ (title screen, no input), GAME_S seconds (frozen: 2700)
# The sampler (s-sample.py) writes one line per second. Every 60 s the page's own #fps text is read (s-cdp.js probe) into
# <v>.probe.tsv; at +60 s the WebGPU adapter is read (ADAPTER line); content-area pictures at +120 s, +300 s and +2670 s
# (CONTENT lines, rule of WEBGPU-BENCH-01: largest visible window, top 100 px cut). Self-stop as in WEBGPU-DIAG-01.
set -uo pipefail
OUT=${1:?evidence dir}
V=${EB_VARIANT:?s-shim-game}
GAME_S=${GAME_S:-2700}
HERE=$(cd "$(dirname "$0")" && pwd)
CDP=$HERE/s-cdp.js
URL=https://waydefu.github.io/webgpu-anime-game/
CDIR=/root/.cache/ms-playwright/chromium-1228/chrome-linux
BIN=$CDIR/chrome
GPU=/usr/local/bin/f8-gpu
NOPCI=/root/build/electron-probe/nopci/libnopci.so
VASLOG=/root/build/electron-probe/webgpu-shim/probe/libvaslog.so
SHIM=/root/build/electron-probe/webgpu-shim/libshim.so
SHIMICD=/root/build/electron-probe/webgpu-shim/icd-shim.json
DIR=/root/build/electron-probe/wd/$V
PORT=9253
COMMON=(--no-sandbox --test-type --disable-dev-shm-usage --no-first-run --disable-default-apps
  --disable-features=OptimizationGuideOnDeviceModel --ozone-platform=x11 --window-size=1200,900 --window-position=0,0)
WG=(--enable-unsafe-webgpu --ignore-gpu-blocklist --disable-gpu-watchdog --use-gl=angle)
case "$V" in
  s-shim-game) PRE=("$GPU" env "VK_ICD_FILENAMES=$SHIMICD" "LD_PRELOAD=$NOPCI:$VASLOG" VAS_MODE=low8);;
  *) echo "bad EB_VARIANT $V"; exit 2;;
esac
FLAGS=("${WG[@]}" --use-angle=vulkan --enable-features=Vulkan,DefaultANGLEVulkan)
sha256sum "$BIN" "$GPU" "$NOPCI" "$VASLOG" "$SHIM" "$SHIMICD" "$CDP" "$HERE/s-sample.py" "$HERE/xwd_window_stats.py" "$0" /usr/bin/xwd /usr/bin/xdotool /usr/bin/xwininfo > "$OUT/wd-tools.sha256"
{ echo "url=$URL fetched=$(date +%FT%T%z)"; curl -sS --max-time 20 "$URL" | sha256sum; } > "$OUT/game-page.sha256" 2>&1

app_pids() { local p a; for p in /proc/[0-9]*; do a=$(tr '\0' '\n' < "$p/cmdline" 2>/dev/null | head -1)
    case "$a" in "$CDIR"/*) echo "${p##*/}";; esac; done; }
x3_pid() { local p; for p in /proc/[0-9]*; do
    case "$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)" in "termux-x11gpu com.waydefu.x11gpu :3"*) echo "${p##*/}"; return;; esac; done; }
tree() { local all; all=$(for p in /proc/[0-9]*; do echo "${p##*/} $(awk '{print $4}' "$p/stat" 2>/dev/null)"; done)
  local q="$1" out="$1" n
  while [ -n "$q" ]; do n=""; for x in $q; do n="$n $(awk -v x="$x" '$2==x{print $1}' <<<"$all")"; done; q=$(echo $n); out="$out $q"; done
  echo $out; }
memavail() { awk '/^MemAvailable:/{print int($2/1024)}' /proc/meminfo; }
swapused() { awk '/^SwapTotal:/{t=$2} /^SwapFree:/{f=$2} END{print int((t-f)/1024)}' /proc/meminfo; }
BEFORE=" $(app_pids | tr '\n' ' ') "
X3=$(x3_pid); echo "X3_PID ${X3:-none}"
rm -rf "$DIR"; mkdir -p "$DIR/profile" "$DIR/home" "$OUT/$V.shimlog"
setsid "${PRE[@]}" SHIM_LOG="$OUT/$V.shimlog" HOME="$DIR/home" "$BIN" "${COMMON[@]}" --user-data-dir="$DIR/profile" \
  --remote-debugging-port="$PORT" "${FLAGS[@]}" about:blank > "$OUT/$V.stderr" 2>&1 < /dev/null &
WRAP=$!
echo "VARIANT $V wrapper=$WRAP pre=${PRE[*]} flags=${FLAGS[*]} game_s=$GAME_S"
MAIN=""
for _ in $(seq 1 40); do
  for p in $(app_pids); do case "$BEFORE" in *" $p "*) continue;; esac
    c=$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null)
    case "$c" in *"--type="*) ;; *"--user-data-dir=$DIR/profile"*) MAIN=$p; break;; esac; done
  [ -n "$MAIN" ] && break; sleep 1
done
echo "MAIN $V pid=${MAIN:-none}"
SW0=$(swapused); MA0=$(memavail); echo "BASE swap_used_mb=$SW0 mem_available_mb=$MA0"
PHF=$OUT/$V.phase; STOPF=$OUT/$V.SELF-STOP.txt; rm -f "$STOPF"; echo start > "$PHF"
SAMPLER=""
[ -n "$MAIN" ] && { python3 -I "$HERE/s-sample.py" "$MAIN" "${X3:--}" "$OUT/$V.mem.tsv" "$OUT/$V.shimlog" "$PHF" "$STOPF" & SAMPLER=$!; }
shot() {   # $1 = tag: content-area picture of the largest visible window of the browser (as d-cell.sh / wb-cell.sh)
  local tag=$1 CT=null WID best=0 id="" w a
  for w in $(xdotool search --onlyvisible --pid "$MAIN" 2>/dev/null); do
    a=$(xwininfo -id "$w" 2>/dev/null | awk '/^ *Width:/{w=$NF} /^ *Height:/{h=$NF} END{print w*h+0}')
    [ "$a" -gt "$best" ] && { best=$a; id=$w; }; done; WID=$id
  if [ -n "$WID" ]; then xwininfo -id "$WID" > "$OUT/$V.$1.xwininfo.txt" 2>&1
    g() { awk -v k="$1" 'index($0,k){print $NF}' "$OUT/$V.$tag.xwininfo.txt" | head -1; }
    xwd -root -silent > "$OUT/$V.root.xwd" 2>/dev/null
    CT=$(python3 -I "$HERE/xwd_window_stats.py" "$OUT/$V.root.xwd" "$(g 'Absolute upper-left X')" "$(( $(g 'Absolute upper-left Y') + 100 ))" "$(g 'Width:')" "$(( $(g 'Height:') - 100 ))" "$OUT/$V.$1.content.png" 2>&1 | tail -1)
    rm -f "$OUT/$V.root.xwd"; fi
  echo "CONTENT $V $1 $CT"; }
blank() {
  echo blank > "$PHF"; local i
  for i in $(seq 1 20); do
    [ -f "$STOPF" ] && { echo "SELF_STOP phase=blank after_s=$i $(cat "$STOPF")"; return 1; }
    [ -d "/proc/$MAIN" ] || { echo "PHASE blank browser_gone after_s=$i"; return 1; }
    sleep 1; done
  echo "PHASE blank done s=20"; }
game() {
  echo game > "$PHF"; local G0 now el next adp="" s120="" s300="" send=""
  G0=$(date +%s); next=$G0; echo "GAME_START $V epoch=$G0"
  while :; do
    now=$(date +%s); el=$((now - G0))
    [ -f "$STOPF" ] && { echo "SELF_STOP phase=game after_s=$el $(cat "$STOPF")"; return 1; }
    [ -d "/proc/$MAIN" ] || { echo "PHASE game browser_gone after_s=$el"; return 1; }
    [ "$el" -ge "$GAME_S" ] && { echo "PHASE game done s=$el"; return 0; }
    if [ "$now" -ge "$next" ]; then echo "$now $(timeout 30 node "$CDP" "$PORT" probe)" >> "$OUT/$V.probe.tsv"; next=$((next + 60)); fi
    [ -z "$adp" ] && [ "$el" -ge 60 ] && { adp=1; echo "ADAPTER $V $(timeout 30 node "$CDP" "$PORT" adapter)"; }
    [ -z "$s120" ] && [ "$el" -ge 120 ] && { s120=1; shot t120; }
    [ -z "$s300" ] && [ "$el" -ge 300 ] && { s300=1; shot t300; }
    [ -z "$send" ] && [ "$el" -ge $((GAME_S - 30)) ] && { send=1; shot end; }
    sleep 1
  done; }
if [ -n "$MAIN" ]; then
  echo "INFO $V $(timeout 40 node "$CDP" "$PORT" info "$OUT/$V.gpuinfo.json")"
  if blank; then
    echo "NAV $V $(timeout 40 node "$CDP" "$PORT" nav "$URL")"
    game
  fi
fi
echo end > "$PHF"; [ -n "$SAMPLER" ] && { touch "$STOPF.end"; kill -TERM "$SAMPLER" 2>/dev/null; wait "$SAMPLER" 2>/dev/null; }
echo "SAMPLES $V $(wc -l < "$OUT/$V.mem.tsv" 2>/dev/null || echo 0)"
# CONSTRUCTION: end exactly the processes this script started (wrapper, browser and the browser's whole tree)
KILL=""; [ -n "$MAIN" ] && KILL=$(tree "$MAIN")
{ echo "end $V wrapper=$WRAP main=${MAIN:-none}"
  for p in $WRAP $KILL; do echo "  target pid=$p $(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | cut -c1-160)"; done; } >> "$OUT/wd-kills.txt"
kill -TERM "$WRAP" ${MAIN:+"$MAIN"} 2>/dev/null || true
for _ in $(seq 1 30); do [ -n "$MAIN" ] && [ -d "/proc/$MAIN" ] || break; sleep 0.5; done
sleep 2; left=0
for p in $KILL; do [ -d "/proc/$p" ] || continue
  case "$(tr '\0' '\n' < "/proc/$p/cmdline" 2>/dev/null | head -1)" in "$CDIR"/*) ;; *) continue;; esac
  kill -KILL "$p" 2>/dev/null && { left=$((left + 1)); echo "  survivor_killed pid=$p" >> "$OUT/wd-kills.txt"; }; done
sleep 1; REMAIN=""
for p in $(app_pids); do case "$BEFORE" in *" $p "*) ;; *) REMAIN="$REMAIN $p";; esac; done
echo "END $V survivors_killed=$left remaining_app_pids=${REMAIN:- none} swap_used_mb=$(swapused) mem_available_mb=$(memavail)"
echo "WD_CELL_DONE $V"
