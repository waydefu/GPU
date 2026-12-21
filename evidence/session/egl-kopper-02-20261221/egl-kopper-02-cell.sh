#!/usr/bin/env bash
# EGL-KOPPER-02 cell script (see EGL-KOPPER-02-FREEZE.md), run by run-gl-bench.sh KIND=cmd MODE=C with DISPLAY=:3.
# A real Electron application (Antigravity Hub, Electron 44.9.1) instead of the gl_present test client.
# Variants, one at a time, fresh throw-away --user-data-dir each:
#   c0-sw          --disable-gpu, no f8-gpu                         (control: must show content)
#   c2-vk          f8-gpu + libnopci, ANGLE on Vulkan               (GPU control, known to present)
#   v1-egl         f8-gpu + libnopci, ANGLE on EGL (-> Zink)        (the black-screen case)
#   v1k-egl-kopper same as v1-egl + LIBGL_KOPPER_DRI2=1              (candidate fix)
# Per variant: wait 30 s; Chromium's own GPU report over the DevTools protocol; find the app's top-level
# window (xdotool --pid) and its root rectangle (xwininfo); xwd -root; colour stats of that rectangle; then end
# the variant's process group (exact pgid, CONSTRUCTION) and kill any survivor with its profile dir.
set -uo pipefail
OUT=${1:?evidence dir}
STATS=${EGL_KOPPER_02_STATS:?path of xwd_window_stats.py}
BIN=/opt/antigravity-hub/antigravity-app
GPU=/usr/local/bin/f8-gpu
NOPCI=/root/build/electron-probe/nopci/libnopci.so
PROF=/root/build/electron-probe/k2
COMMON=(--no-sandbox --disable-gpu-sandbox --disable-dev-shm-usage --ozone-platform=x11
  --disable-updates --skip-welcome --disable-workspace-trust --new-window --window-size=1100,1500 --window-position=40,200)
sha256sum "$BIN" "$GPU" "$NOPCI" "$STATS" "$0" /usr/bin/xwd /usr/bin/xdotool /usr/bin/xwininfo > "$OUT/k2-tools.sha256"

cdp_info() {   # port outfile
  node - "$1" "$2" <<'JS'
const [port, out] = process.argv.slice(2);
const fs = require('fs');
(async () => {
  const v = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json();
  const ws = new WebSocket(v.webSocketDebuggerUrl);
  const res = await new Promise((ok, bad) => {
    const t = setTimeout(() => bad(new Error('timeout')), 15000);
    ws.onopen = () => ws.send(JSON.stringify({ id: 1, method: 'SystemInfo.getInfo' }));
    ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id === 1) { clearTimeout(t); ok(d); } };
    ws.onerror = (e) => bad(e);
  });
  ws.close();
  fs.writeFileSync(out, JSON.stringify(res, null, 1));
  const g = (res.result || {}).gpu || {};
  const aux = g.auxAttributes || {};
  console.log(JSON.stringify({ browser: v.Browser, glRenderer: aux.glRenderer || null,
    glImplementationParts: aux.glImplementationParts || null, displayType: aux.displayType || null,
    gpu_compositing: (g.featureStatus || {}).gpu_compositing || null }));
})().catch(e => { console.log(JSON.stringify({ error: String(e) })); process.exit(0); });
JS
}
gpu_pid() {   # pgid -> pid of the --type=gpu-process in that group
  local p
  for p in /proc/[0-9]*; do
    [ "$(awk '{print $5}' "$p/stat" 2>/dev/null)" = "$1" ] || continue
    tr '\0' ' ' < "$p/cmdline" 2>/dev/null | grep -q -- '--type=gpu-process' && { echo "${p##*/}"; return; }
  done
}

run_variant() {   # name port gpu(0/1) kopper(0/1) flags...
  local name=$1 port=$2 gpu=$3 kop=$4; shift 4
  local dir=$PROF/$name; rm -rf "$dir"; mkdir -p "$dir"
  local pre=(); [ "$gpu" = 1 ] && pre=("$GPU" env "LD_PRELOAD=$NOPCI")
  [ "$kop" = 1 ] && pre+=(LIBGL_KOPPER_DRI2=1)
  [ "$gpu" = 1 ] || pre=(env)
  setsid "${pre[@]}" EGL_LOG_LEVEL=debug "$BIN" "${COMMON[@]}" --user-data-dir="$dir" --remote-debugging-port="$port" \
    --enable-logging=stderr "$@" > "$OUT/$name.stderr" 2>&1 < /dev/null &
  local pg=$!
  echo "VARIANT $name pgid=$pg gpu=$gpu kopper=$kop flags=$*"
  sleep 30
  echo "INFO $name $(cdp_info "$port" "$OUT/$name.gpuinfo.json")"
  local gp; gp=$(gpu_pid "$pg"); echo "GPU_PROC $name pid=${gp:-none}"
  local wid; wid=$(xdotool search --onlyvisible --pid "$pg" 2>/dev/null | head -1)
  local geo="null"
  if [ -n "$wid" ]; then
    xwininfo -id "$wid" > "$OUT/$name.xwininfo.txt" 2>&1
    local ax ay ww wh
    ax=$(awk '/Absolute upper-left X/{print $NF}' "$OUT/$name.xwininfo.txt")
    ay=$(awk '/Absolute upper-left Y/{print $NF}' "$OUT/$name.xwininfo.txt")
    ww=$(awk '/^ *Width:/{print $NF}' "$OUT/$name.xwininfo.txt")
    wh=$(awk '/^ *Height:/{print $NF}' "$OUT/$name.xwininfo.txt")
    xwd -root -silent > "$OUT/$name.root.xwd" 2>/dev/null
    geo=$(python3 -I "$STATS" "$OUT/$name.root.xwd" "$ax" "$ay" "$ww" "$wh" "$OUT/$name.window.png" 2>&1 | tail -1)
    rm -f "$OUT/$name.root.xwd"
  fi
  echo "WINDOW $name wid=${wid:-none} stats=$geo"
  # CONSTRUCTION: end exactly the process group this script started
  echo "end_variant $name pgid=$pg" >> "$OUT/k2-kills.txt"
  kill -TERM -- "-$pg" 2>/dev/null || true
  for _ in $(seq 1 20); do kill -0 -- "-$pg" 2>/dev/null || break; sleep 0.5; done
  kill -KILL -- "-$pg" 2>/dev/null || true
  sleep 3
  local q c left=0
  for q in /proc/[0-9]*; do
    [ "${q##*/}" = "$$" ] && continue
    c=$(tr '\0' ' ' < "$q/cmdline" 2>/dev/null) || continue
    case "$c" in *"--user-data-dir=$dir "*|*"--user-data-dir=$dir") kill -KILL "${q##*/}" 2>/dev/null && left=$((left + 1))
      echo "survivor_killed $name pid=${q##*/}" >> "$OUT/k2-kills.txt";; esac
  done
  echo "END $name survivors_killed=$left"
}

run_variant c0-sw 9240 0 0 --disable-gpu
run_variant c2-vk 9241 1 0 --ignore-gpu-blocklist --use-gl=angle --use-angle=vulkan \
  --enable-features=Vulkan,VulkanFromANGLE,DefaultANGLEVulkan
run_variant v1-egl 9242 1 0 --ignore-gpu-blocklist --use-gl=angle --use-angle=gl-egl
run_variant v1k-egl-kopper 9243 1 1 --ignore-gpu-blocklist --use-gl=angle --use-angle=gl-egl
echo EGL_KOPPER_02_CELL_DONE
