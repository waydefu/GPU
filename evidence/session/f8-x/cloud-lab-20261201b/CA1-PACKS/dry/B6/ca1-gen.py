#!/usr/bin/env python3
"""ca1-gen.py — 由倉庫的現役 shard 腳本（src/ 內的原樣副本，FREEZE 以雜湊釘住）產生任務包專用的『副本』arm。
絕不寫入現役路徑；輸出全在 --out。每個替換都有 assert：錨點不存在就失敗（不靜默略過）。
arm：v1＝現行鏈（只換路徑；可選插入時間戳）；v15＝v1.5（shell 瘦身；與雲端 S1 相同的改法）。
用法：ca1-gen.py --src src --out DIR --arm v1|v15 --base BASEDIR --bin BINDIR [--instrument] [--drop S3] [--rootfs-env]
      [--termux-bash P] [--termux-env P] [--am P] [--strip-verbose]
"""
import argparse, os, re, stat, sys
ap = argparse.ArgumentParser()
ap.add_argument("--src", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--arm", choices=("v1", "v15"), required=True)
ap.add_argument("--base", required=True); ap.add_argument("--bin", required=True)
ap.add_argument("--instrument", action="store_true"); ap.add_argument("--drop", default="")
ap.add_argument("--rootfs-env", action="store_true"); ap.add_argument("--strip-verbose", action="store_true")
ap.add_argument("--termux-bash", default="/data/data/com.termux/files/usr/bin/bash")
ap.add_argument("--termux-env", default="/data/data/com.termux/files/usr/bin/env")
ap.add_argument("--am", default="/data/data/com.termux/files/usr/bin/am")
a = ap.parse_args()
OLD_BASE = "/data/data/com.termux/files/usr/tmp/f8-shard"
OLD_SHARD2 = "/data/data/com.termux/files/home/build/proot-fast/shard2"
def rd(n): return open(os.path.join(a.src, n)).read()
def rep(s, old, new, what):
    assert old in s, f"anchor missing: {what}: {old[:60]!r}"
    return s.replace(old, new, 1)
def stamp(name):
    if name in a.drop.split(","): return ""
    return f'[ -n "${{F8X_TS:-}}" ] && printf "{name} %s\\n" "$EPOCHREALTIME" >> "$F8X_TS"\n'
T = {n: rd(n) for n in ("f8-offload", "f8-shard", "shard-run.sh", "shard-daemon.sh")}
# ---- 路徑（預設值＝裝置值，等於不改；雲端乾跑才會不同）----
for n in T:
    s = T[n]
    s = s.replace(OLD_BASE, a.base).replace(OLD_SHARD2, a.bin)
    s = s.replace("/data/data/com.termux/files/usr/bin/bash", a.termux_bash)
    s = s.replace("/data/data/com.termux/files/usr/bin/env", a.termux_env)
    s = s.replace("/data/data/com.termux/files/usr/bin/am", a.am)
    T[n] = s
T["f8-shard"] = re.sub(r"^TERMUX_HOME=.*$", f"TERMUX_HOME={os.path.dirname(a.base)}", T["f8-shard"], count=1, flags=re.M)
T["f8-shard"] = re.sub(r"^RUN=.*$", f"RUN={a.bin}/shard-run.sh", T["f8-shard"], count=1, flags=re.M)
T["f8-shard"] = re.sub(r"^DAEMON=.*$", f"DAEMON={a.bin}/shard-daemon.sh", T["f8-shard"], count=1, flags=re.M)
T["f8-shard"] = re.sub(r"^BASE=.*$", f"BASE={a.base}", T["f8-shard"], count=1, flags=re.M)
T["shard-daemon.sh"] = re.sub(r"^BASE=\$\{F8_SHARD_BASE:-[^}]*\}", f"BASE={a.base}", T["shard-daemon.sh"], count=1, flags=re.M)
T["f8-offload"] = rep(T["f8-offload"], "SHARD=${F8_OFFLOAD_SHARD:-/usr/local/bin/f8-shard}", f"SHARD=${{F8_OFFLOAD_SHARD:-{a.bin}/f8-shard}}", "SHARD path")
# ---- 允許以 job 私有 L2S 啟動 caller tracer：rootfs 由 F8X_ROOTFS 提供（只改副本）----
if a.rootfs_env:
    T["f8-shard"] = rep(T["f8-shard"], 'ROOTFS=${L2S%/.l2s}\n[ -n "$L2S" ] && [ "$ROOTFS" != "$L2S" ] && [ -x "$ROOTFS/usr/bin/bash" ] || refuse "rootfs \'$ROOTFS\'"',
                        'ROOTFS=${F8X_ROOTFS:?F8X_ROOTFS (job copy patch)}\n[ -n "$L2S" ] && [ -x "$ROOTFS/usr/bin/bash" ] || refuse "rootfs \'$ROOTFS\'"', "rootfs check")
if a.strip_verbose:   # 量 stop 數用：新 tracer 不繼承 --verbose，兩個 arm 一致
    T["f8-shard"] = rep(T["f8-shard"], 'TA=("${A[@]:0:g}")', 'TA=(); for a in "${A[@]:0:g}"; do case $a in --verbose*) ;; *) TA+=("$a");; esac; done', "TA")
# ---- v1.5：shell 瘦身（與 R01 S1 相同）----
if a.arm == "v15":
    s = T["f8-shard"]
    s = rep(s, "T=$(awk '/^TracerPid/{print $2}' /proc/self/status)", "T=; while read -r k v _; do [ \"$k\" = TracerPid: ] && { T=$v; break; }; done < /proc/self/status", "awk")
    s = rep(s, "L2S=$(tr '\\0' '\\n' < \"/proc/$T/environ\" | sed -n 's/^PROOT_L2S_DIR=//p')", "L2S=; while IFS= read -r -d '' kv; do case $kv in PROOT_L2S_DIR=*) L2S=${kv#PROOT_L2S_DIR=};; esac; done < \"/proc/$T/environ\"", "tr|sed")
    s = rep(s, "J=$BASE/$(date +%Y%m%d-%H%M%S)-$$", "printf -v TS '%(%Y%m%d-%H%M%S)T' -1; J=$BASE/$TS-$$", "date")
    s = rep(s, 'cat "/proc/$T/environ" > "$J/tracer.env"', "while IFS= read -r -d '' kv; do printf '%s\\0' \"$kv\"; done < \"/proc/$T/environ\" > \"$J/tracer.env\"", "cat environ")
    s = rep(s, '( unset F8_SHARD_PROOT F8_SHARD_TRACER_ENV; env -0 ) > "$J/guest.env"',
            "if [ -z \"$AUTO\" ]; then while IFS= read -r -d '' kv; do case $kv in F8_SHARD_PROOT=*|F8_SHARD_TRACER_ENV=*) ;; *) printf '%s\\0' \"$kv\";; esac; done < /proc/self/environ > \"$J/guest.env\"; else ( unset F8_SHARD_PROOT F8_SHARD_TRACER_ENV; env -0 ) > \"$J/guest.env\"; fi", "env -0")
    s = rep(s, "printf '%s\\0' \"${TA[@]}\" > \"$J/tracer.argv\"", "mkfifo \"$J/wait.fifo\" && exec 3<> \"$J/wait.fifo\" || refuse \"wait fifo $J\"\nprintf '%s\\0' \"${TA[@]}\" > \"$J/tracer.argv\"", "early wait.fifo")
    s = rep(s, 'mkfifo "$J/wait.fifo" && exec 3<> "$J/wait.fifo" || refuse "wait fifo $J"\nTP=""; APP=""', 'TP=""; APP=""', "late wait.fifo")
    s = rep(s, '  read -r -t 0.02 -u 3 || true\ndone\nif [ -z "$APP" ]', '  read -r -t 1 -u 3 || true\ndone\nif [ -z "$APP" ]', "poll")
    T["f8-shard"] = s
    r = T["shard-run.sh"]
    r = rep(r, 'GC=$(cat "$J/guest.cwd")\nROOTFS=$(cat "$J/rootfs")', 'read -r GC < "$J/guest.cwd"\nread -r ROOTFS < "$J/rootfs"', "cat")
    r = rep(r, "'echo $$ > \"$1/app.pid\"; cd", "'echo $$ > \"$1/app.pid\"; echo go 1<> \"$1/wait.fifo\" 2>/dev/null; cd", "app.pid wake")
    T["shard-run.sh"] = r
    o = T["f8-offload"]
    o = rep(o, "while kill -0 $$; do read -r -t 1 -u 9 _; done", "while kill -0 $$; do read -r -t 1 -u 9 _ && break; done", "holder")
    o = o.replace("-s 0.05", "-s 0.005")
    # hold FIFO 先以讀寫開在 fd 7：之後 `echo go >&7` 永不阻塞（寫端開檔會在沒有讀端時阻塞——TERM 打死 holder 後曾讓 v1.5 卡住，雲端 ET-08 乾跑的語意清單 group-term-timeout 發現）
    o = rep(o, 'exec 8<> "$D/ev" ||', 'exec 8<> "$D/ev" && exec 7<> "$D/hold" ||', "hold fd7")
    o = rep(o, 'kill "$hold" 2>/dev/null; wait "$t1" $t2 2>/dev/null', 'echo go >&7; wait "$t1" $t2 2>/dev/null', "hold wake")
    T["f8-offload"] = o
# ---- 時間戳（ET-07 五段：S1 client 進入、S2 請求寫出、S3 shard 端開始、S4 指令結束、S5 輸出轉送完成；另 SD／SE、VIA）----
if a.instrument:
    o = T["f8-offload"]
    o = rep(o, "S=$1\n", "S=$1\n" + stamp("S1"), "S1")
    o = rep(o, 'mkdir "$D/started" || exit 0\n', 'mkdir "$D/started" || exit 0\n' + stamp("S3").replace("\\n", "\\n"), "S3")
    o = rep(o, 'kill "$w"\n', 'kill "$w"\n' + stamp("S4"), "S4")
    # S5：drain 完成（v1：kill hold 後 wait；v15：echo go 後 wait）
    m = re.search(r'^(?:kill "\$hold" 2>/dev/null|echo go >&7); wait "\$t1" \$t2 2>/dev/null\n', o, re.M)
    assert m, "anchor missing: S5"
    o = o[:m.end()] + stamp("S5") + o[m.end():]
    T["f8-offload"] = o
    s = T["f8-shard"]
    s = rep(s, 'echo "$T" > "$J/parent-tracer.pid"\n', 'echo "$T" > "$J/parent-tracer.pid"\n[ -n "${F8X_TS:-}" ] && printf "%s\\n" "$F8X_TS" > "$J/ts.path"\n', "ts.path")
    s = rep(s, "# wait for the new tracer and the program pid", '[ -n "${F8X_TS:-}" ] && printf "S2 %s\\nVIA %s\\n" "$EPOCHREALTIME" "$VIA" >> "$F8X_TS"\n# wait for the new tracer and the program pid', "S2")
    if "S2" in a.drop.split(","): s = s.replace('printf "S2 %s\\nVIA %s\\n"', 'printf "XX %s\\nVIA %s\\n"')
    T["f8-shard"] = s
    r = T["shard-run.sh"]
    r = rep(r, 'mkdir "$J/claim" 2>/dev/null || { echo "SHARD_RUN_SKIP already claimed" >> "$J/log"; exit 0; }\n',
            'mkdir "$J/claim" 2>/dev/null || { echo "SHARD_RUN_SKIP already claimed" >> "$J/log"; exit 0; }\n[ -s "$J/ts.path" ] && { read -r TSF < "$J/ts.path"; printf "SD %s\\n" "$EPOCHREALTIME" >> "$TSF"; }\n', "SD")
    r = rep(r, 'echo "$$" > "$J/tracer.pid"\n', 'echo "$$" > "$J/tracer.pid"\n[ -n "${TSF:-}" ] && printf "SE %s\\n" "$EPOCHREALTIME" >> "$TSF"\n', "SE")
    T["shard-run.sh"] = r
os.makedirs(a.out, exist_ok=True)
for n, s in T.items():
    p = os.path.join(a.out, n); open(p, "w").write(s); os.chmod(p, 0o755)
print("generated", a.arm, "instrument" if a.instrument else "plain", "drop=" + a.drop if a.drop else "", "->", a.out)
