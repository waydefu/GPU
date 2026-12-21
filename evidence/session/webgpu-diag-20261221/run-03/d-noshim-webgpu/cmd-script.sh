#!/usr/bin/env bash
# WEBGPU-DIAG-01 cell script (see WEBGPU-DIAG-01-FREEZE.md): ONE browser variant per X3 session, chosen by EB_VARIANT.
# Run by run-gl-bench.sh KIND=cmd MODE=C with DISPLAY=:3. Question: in WEBGPU-BENCH-01, w-full (semaphore shim ICD +
# ANGLE on Vulkan) grew swap by 1.6 GB in ~7 s and tripped the mem-guard; w-egl (same shim, ANGLE on EGL) and
# w-noshim (ANGLE on Vulkan, no shim) did not. Which process grows, and does it follow the number of Vulkan submits?
#   d-shim     WEBGPU-BENCH-01 w-full, unchanged
#   d-noshim   WEBGPU-BENCH-01 w-noshim, unchanged (reference)
#   *-free     amendment 1: the same plus --disable-gpu-vsync --disable-frame-rate-limit (WEBGPU-BENCH-01 `free` session)
# One browser session at normal frame pacing. Phases: `blank` (about:blank, 20 s) then `webgl` (bench.html?w=webgl,
# 30 s). A sampler (d-sample.py) writes every 0.5 s: MemAvailable, swap used, and per process of the browser tree and X3: VmRSS,
# VmSwap, open fds; plus the shim's last submit counter. Self-stop (before the runner's mem-guard at 1536 MB swap
# growth / 3000 MB floor): swap growth >= 900 MB or MemAvailable < 3400 MB ends the browser and records SELF_STOP.
set -uo pipefail
OUT=${1:?evidence dir}
V=${EB_VARIANT:?d-shim|d-noshim|d-shim-free|d-noshim-free|d-shim-webgpu|d-noshim-webgpu}
HERE=$(cd "$(dirname "$0")" && pwd)
CDP=$HERE/eb-cdp.js
PAGE=$HERE/bench.html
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
RATE=(); case "$V" in *-free) RATE=(--disable-gpu-vsync --disable-frame-rate-limit);; esac   # amendment 1
W=webgl; case "$V" in *-webgpu) W=webgpu;; esac   # amendment 2: the second phase loads bench.html?w=webgpu
BASEV=${V%-free}; BASEV=${BASEV%-webgpu}
case "$BASEV" in
  d-shim) PRE=("$GPU" env "VK_ICD_FILENAMES=$SHIMICD" "LD_PRELOAD=$NOPCI:$VASLOG" VAS_MODE=low8);;
  d-noshim) PRE=("$GPU" env "LD_PRELOAD=$NOPCI:$VASLOG" VAS_MODE=low8);;
  *) echo "bad EB_VARIANT $V"; exit 2;;
esac
FLAGS=("${WG[@]}" --use-angle=vulkan --enable-features=Vulkan,DefaultANGLEVulkan)
sha256sum "$BIN" "$GPU" "$NOPCI" "$VASLOG" "$SHIM" "$SHIMICD" "$CDP" "$PAGE" "$HERE/d-sample.py" "$HERE/xwd_window_stats.py" "$0" /usr/bin/xwd /usr/bin/xdotool /usr/bin/xwininfo > "$OUT/wd-tools.sha256"

app_pids() { local p a; for p in /proc/[0-9]*; do a=$(tr '\0' '\n' < "$p/cmdline" 2>/dev/null | head -1)
    case "$a" in "$CDIR"/*) echo "${p##*/}";; esac; done; }
x3_pid() { local p; for p in /proc/[0-9]*; do
    case "$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)" in "termux-x11gpu com.waydefu.x11gpu :3"*) echo "${p##*/}"; return;; esac; done; }
tree() { local all; all=$(for p in /proc/[0-9]*; do echo "${p##*/} $(awk '{print $4}' "$p/stat" 2>/dev/null)"; done)
  local q="$1" out="$1" n
  while [ -n "$q" ]; do n=""; for x in $q; do n="$n $(awk -v x="$x" '$2==x{print $1}' <<<"$all")"; done; q=$(echo $n); out="$out $q"; done
  echo $out; }
kind() { local c; c=$(tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null)
  case "$c" in *--type=gpu-process*) echo gpu;; *--type=renderer*) echo renderer;; *--type=zygote*) echo zygote;;
    *--type=utility*) echo utility;; *--type=*) echo other;; termux-x11gpu*) echo x3;; *) echo browser;; esac; }
memavail() { awk '/^MemAvailable:/{print int($2/1024)}' /proc/meminfo; }
swapused() { awk '/^SwapTotal:/{t=$2} /^SwapFree:/{f=$2} END{print int((t-f)/1024)}' /proc/meminfo; }
BEFORE=" $(app_pids | tr '\n' ' ') "
X3=$(x3_pid); echo "X3_PID ${X3:-none}"
rm -rf "$DIR"; mkdir -p "$DIR/profile" "$DIR/home" "$OUT/$V.shimlog"
setsid "${PRE[@]}" SHIM_LOG="$OUT/$V.shimlog" HOME="$DIR/home" "$BIN" "${COMMON[@]}" --user-data-dir="$DIR/profile" \
  --remote-debugging-port="$PORT" "${FLAGS[@]}" "${RATE[@]}" about:blank > "$OUT/$V.stderr" 2>&1 < /dev/null &
WRAP=$!
echo "VARIANT $V wrapper=$WRAP pre=${PRE[*]} flags=${FLAGS[*]} ${RATE[*]}"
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
[ -n "$MAIN" ] && { python3 -I "$HERE/d-sample.py" "$MAIN" "${X3:--}" "$OUT/$V.mem.tsv" "$OUT/$V.shimlog" "$PHF" "$STOPF" & SAMPLER=$!; }
run_phase() {   # $1 = name, $2 = seconds; the sampler (d-sample.py) writes the lines and the self-stop file
  echo "$1" > "$PHF"; local i
  for i in $(seq 1 "$2"); do
    [ -f "$STOPF" ] && { echo "SELF_STOP phase=$1 after_s=$i $(cat "$STOPF")"; return 1; }
    [ -n "$MAIN" ] && [ -d "/proc/$MAIN" ] || { echo "PHASE $1 browser_gone after_s=$i"; return 1; }
    sleep 1; done
  [ -f "$STOPF" ] && { echo "SELF_STOP phase=$1 after_s=$2 $(cat "$STOPF")"; return 1; }
  echo "PHASE $1 done s=$2"; }
if [ -n "$MAIN" ]; then
  echo "INFO $V $(timeout 40 node "$CDP" "$PORT" info "$OUT/$V.gpuinfo.json")"
  if run_phase blank 20; then
    echo "NAV $V $(timeout 40 node "$CDP" "$PORT" nav "file://$PAGE?w=$W")"
    if [ "$W" = webgpu ]; then   # amendment 2: content-area picture at +12 s, as in WEBGPU-BENCH-01
      run_phase webgpu 12 && { CT=null; WID=$(best=0; id=""; for w in $(xdotool search --onlyvisible --pid "$MAIN" 2>/dev/null); do
          a=$(xwininfo -id "$w" 2>/dev/null | awk '/^ *Width:/{w=$NF} /^ *Height:/{h=$NF} END{print w*h+0}')
          [ "$a" -gt "$best" ] && { best=$a; id=$w; }; done; echo "$id")   # largest visible window, as wb-cell.sh win()
        if [ -n "$WID" ]; then xwininfo -id "$WID" > "$OUT/$V.xwininfo.txt" 2>&1
          g() { awk -v k="$1" 'index($0,k){print $NF}' "$OUT/$V.xwininfo.txt" | head -1; }
          xwd -root -silent > "$OUT/$V.root.xwd" 2>/dev/null
          CT=$(python3 -I "$HERE/xwd_window_stats.py" "$OUT/$V.root.xwd" "$(g 'Absolute upper-left X')" "$(( $(g 'Absolute upper-left Y') + 100 ))" "$(g 'Width:')" "$(( $(g 'Height:') - 100 ))" "$OUT/$V.content.png" 2>&1 | tail -1)
          rm -f "$OUT/$V.root.xwd"; fi
        echo "CONTENT $V $CT"; run_phase webgpu2 18 && echo "RES $V $(timeout 40 node "$CDP" "$PORT" res)"; }
    else
      run_phase webgl 30 && echo "RES $V $(timeout 40 node "$CDP" "$PORT" res)"
    fi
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
