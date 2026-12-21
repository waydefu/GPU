#!/usr/bin/env bash
# EGL-KOPPER-03 cell script (see EGL-KOPPER-03-FREEZE.md): ONE variant per X3 session, chosen by K3_VARIANT.
# Run by run-gl-bench.sh KIND=cmd MODE=C with DISPLAY=:3 (or by hand on a throw-away Xvfb for the smoke test).
#   c0-sw          --disable-gpu, no f8-gpu                         (control: must show content)
#   v1-egl         f8-gpu + libnopci, ANGLE on EGL (-> Zink)        (the black-screen case)
#   v1k-egl-kopper same as v1-egl + LIBGL_KOPPER_DRI2=1              (candidate fix)
#   c2-vk          f8-gpu + libnopci, ANGLE on Vulkan               (GPU control, information)
# Fixes against EGL-KOPPER-02 (its RESULT, "tool errors"): the program is found by its own pid (f8-shard
# auto-shards Electron into a new session, so `$!` is only the wrapper); its whole process tree is ended;
# HOME points at a throw-away dir so the app never touches the user's own ~/.gemini or ~/.config.
set -uo pipefail
OUT=${1:?evidence dir}
V=${K3_VARIANT:?c0-sw|v1-egl|v1k-egl-kopper|c2-vk}
STATS=${K3_STATS:?path of xwd_window_stats.py}
HUB=/opt/antigravity-hub
BIN=$HUB/antigravity-app
GPU=/usr/local/bin/f8-gpu
NOPCI=/root/build/electron-probe/nopci/libnopci.so
DIR=/root/build/electron-probe/k3/$V
PORT=9250
COMMON=(--no-sandbox --disable-gpu-sandbox --disable-dev-shm-usage --ozone-platform=x11
  --disable-updates --skip-welcome --disable-workspace-trust --new-window)
case "$V" in
  c0-sw) PRE=(env); FLAGS=(--disable-gpu);;
  v1-egl) PRE=("$GPU" env "LD_PRELOAD=$NOPCI"); FLAGS=(--ignore-gpu-blocklist --use-gl=angle --use-angle=gl-egl);;
  v1k-egl-kopper) PRE=("$GPU" env "LD_PRELOAD=$NOPCI" LIBGL_KOPPER_DRI2=1)
    FLAGS=(--ignore-gpu-blocklist --use-gl=angle --use-angle=gl-egl);;
  c2-vk) PRE=("$GPU" env "LD_PRELOAD=$NOPCI")
    FLAGS=(--ignore-gpu-blocklist --use-gl=angle --use-angle=vulkan --enable-features=Vulkan,VulkanFromANGLE,DefaultANGLEVulkan);;
  *) echo "bad K3_VARIANT $V"; exit 2;;
esac
sha256sum "$BIN" "$GPU" "$NOPCI" "$STATS" "$0" /usr/bin/xwd /usr/bin/xdotool /usr/bin/xwininfo > "$OUT/k3-tools.sha256"

app_pids() {   # every live pid whose argv[0] is under $HUB (the app and its language_server); Chromium rewrites its cmdline with spaces, so match the prefix
  # (/proc/<pid>/exe does not resolve across proot tracers)
  local p a; for p in /proc/[0-9]*; do a=$(tr '\0' '\n' < "$p/cmdline" 2>/dev/null | head -1)
    case "$a" in "$HUB"/*) echo "${p##*/}";; esac; done
}
BEFORE=" $(app_pids | tr '\n' ' ') "
echo "PRE_EXISTING_APP_PIDS${BEFORE}"
rm -rf "$DIR"; mkdir -p "$DIR/profile" "$DIR/home"
setsid "${PRE[@]}" HOME="$DIR/home" EGL_LOG_LEVEL=debug "$BIN" "${COMMON[@]}" --user-data-dir="$DIR/profile" \
  --remote-debugging-port="$PORT" --enable-logging=stderr "${FLAGS[@]}" > "$OUT/$V.stderr" 2>&1 < /dev/null &
WRAP=$!
echo "VARIANT $V wrapper=$WRAP pre=${PRE[*]} flags=${FLAGS[*]}"

MAIN=""
for _ in $(seq 1 40); do
  for p in $(app_pids); do
    case "$BEFORE" in *" $p "*) continue;; esac
    c=$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null)
    case "$c" in *"--type="*) ;; *"--user-data-dir=$DIR/profile"*) MAIN=$p; break;; esac
  done
  [ -n "$MAIN" ] && break; sleep 1
done
echo "MAIN $V pid=${MAIN:-none}"
sleep 30
tree() {   # pid -> that pid and all its descendants
  local all; all=$(for p in /proc/[0-9]*; do echo "${p##*/} $(awk '{print $4}' "$p/stat" 2>/dev/null)"; done)
  local q="$1" out="$1" n
  while [ -n "$q" ]; do
    n=""; for x in $q; do n="$n $(awk -v x="$x" '$2==x{print $1}' <<<"$all")"; done
    q=$(echo $n); out="$out $q"
  done
  echo $out
}
INFO=$(node - "$PORT" "$OUT/$V.gpuinfo.json" <<'JS'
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
)
echo "INFO $V $INFO"
GP=""
if [ -n "$MAIN" ]; then
  for p in $(tree "$MAIN"); do
    tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | grep -q -- '--type=gpu-process' && { GP=$p; break; }
  done
fi
echo "GPU_PROC $V pid=${GP:-none}"
WID=""; BEST=0
if [ -n "$MAIN" ]; then
  for w in $(xdotool search --onlyvisible --pid "$MAIN" 2>/dev/null); do
    a=$(xwininfo -id "$w" 2>/dev/null | awk '/^ *Width:/{w=$NF} /^ *Height:/{h=$NF} END{print w*h+0}')
    [ "$a" -gt "$BEST" ] && { BEST=$a; WID=$w; }
  done
fi
STATS_OUT=null
if [ -n "$WID" ]; then
  xwininfo -id "$WID" > "$OUT/$V.xwininfo.txt" 2>&1
  ax=$(awk '/Absolute upper-left X/{print $NF}' "$OUT/$V.xwininfo.txt")
  ay=$(awk '/Absolute upper-left Y/{print $NF}' "$OUT/$V.xwininfo.txt")
  ww=$(awk '/^ *Width:/{print $NF}' "$OUT/$V.xwininfo.txt")
  wh=$(awk '/^ *Height:/{print $NF}' "$OUT/$V.xwininfo.txt")
  xwd -root -silent > "$OUT/$V.root.xwd" 2>/dev/null
  STATS_OUT=$(python3 -I "$STATS" "$OUT/$V.root.xwd" "$ax" "$ay" "$ww" "$wh" "$OUT/$V.window.png" 2>&1 | tail -1)
  rm -f "$OUT/$V.root.xwd"
fi
echo "WINDOW $V wid=${WID:-none} stats=$STATS_OUT"

# CONSTRUCTION: end exactly the processes this script started (wrapper, program and the program's whole tree)
KILL=""; [ -n "$MAIN" ] && KILL=$(tree "$MAIN")
{ echo "end $V wrapper=$WRAP main=${MAIN:-none}"
  for p in $WRAP $KILL; do echo "  target pid=$p $(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | cut -c1-160)"; done; } >> "$OUT/k3-kills.txt"
kill -TERM "$WRAP" ${MAIN:+"$MAIN"} 2>/dev/null || true
for _ in $(seq 1 30); do [ -n "$MAIN" ] && [ -d "/proc/$MAIN" ] || break; sleep 0.5; done
sleep 2
left=0
for p in $KILL; do
  [ -d "/proc/$p" ] || continue
  case "$(tr '\0' '\n' < "/proc/$p/cmdline" 2>/dev/null | head -1)" in "$HUB"/*) ;; *) continue;; esac
  kill -KILL "$p" 2>/dev/null && { left=$((left + 1)); echo "  survivor_killed pid=$p" >> "$OUT/k3-kills.txt"; }
done
sleep 1
REMAIN=""
for p in $(app_pids); do case "$BEFORE" in *" $p "*) ;; *) REMAIN="$REMAIN $p";; esac; done
echo "END $V survivors_killed=$left remaining_app_pids=${REMAIN:- none}"
echo "K3_CELL_DONE $V"
