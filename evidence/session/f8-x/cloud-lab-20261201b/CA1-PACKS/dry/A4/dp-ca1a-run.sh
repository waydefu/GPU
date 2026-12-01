#!/data/data/com.termux/files/usr/bin/bash
# dp-ca1a-run.sh <job dir> — F8-X V2 / ET-07 P-CA1(a)：f8-offload 派送分解（五段時間戳＋介面 tracer stop 數）。
# 從 TERMUX NATIVE 執行。只量、只在 job 內寫；現役 f8-offload／f8-shard／shard-daemon／shard-run、out8/、shard2/、Stable :1 都不碰。
# 前置（README-ca1-packs.md）：<job>/src/（倉庫 core-src/f8-proot-fast/shard/ 四檔原樣副本）、<job>/out8/bin/proot-fast8（雜湊核對的 fast9+09c 副本）、
#   <job>/run-copy-l2s.sh（dp01-gen-runner.py＋PROOT_L2S_DIR 改成 <job>/l2s，同 DP-CA3）、本包檔案、FREEZE.md（先在 job 目錄外記下雜湊）。
set -u
J=${1:?job dir}
F8X_PACK=dp-ca1a
. "$J/f8x-guard.sh"
guard_init dp-ca1a-run.sh f8x-guard.sh ca1-gen.py ca1a-guest.sh ca1a-stops-guest.sh ca1a-judge.py count-stops.py monots.c \
  src/f8-offload src/f8-shard src/shard-run.sh src/shard-daemon.sh run-copy-l2s.sh out8/bin/proot-fast8
N=$(freeze_num CA1A_N); RPC=$(freeze_num CA1A_ROUNDS_PER_CELL); TIMEOUT=$(freeze_num CELL_TIMEOUT_S)
STOPS_N=$(freeze_num CA1A_STOPS_N); REDN=$(freeze_num CA1A_RED_N); DRY=$(freeze_num CLOUD_DRYRUN)
# 路徑：裝置值為預設；只有 FREEZE 的 CLOUD_DRYRUN=1 才讀（同樣被雜湊釘住的）cloud.env
CC=clang; TBASH=/data/data/com.termux/files/usr/bin/bash; TENV=/data/data/com.termux/files/usr/bin/env; TAM=/data/data/com.termux/files/usr/bin/am
ROOTFS=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs
if [ "$DRY" = 1 ]; then . "$J/cloud.env"; log "CLOUD_DRYRUN=1 (cloud.env sourced; results are CLOUD, not device)"; fi
[ -x "$ROOTFS/usr/bin/bash" ] || die 2 "rootfs not found: $ROOTFS"
mkdir -p ca1a ca1 l2s
SHA_OUT8=$(sha256sum out8/bin/proot-fast8 | cut -d' ' -f1); log "proot copy sha256=$SHA_OUT8 (pinned in FREEZE)"
$CC -O2 -o monots monots.c || die 6 "monots build failed"
gen() {   # gen <arm> <extra gen flags...>
  local arm=$1; shift
  python3 ca1-gen.py --src src --out "ca1/$arm/bin" --arm v1 --base "$J/ca1/$arm/base" --bin "$J/ca1/$arm/bin" \
    --rootfs-env --strip-verbose --termux-bash "$TBASH" --termux-env "$TENV" --am "$TAM" "$@" || die 6 "gen $arm"
  mkdir -p "ca1/$arm/base"; diff -ru src "ca1/$arm/bin" > "ca1/$arm.diff" 2>&1; true
}
gen v1i --instrument; gen v1p; gen v1x --instrument --drop S3
start_daemon() {
  local arm=$1
  setsid "$TBASH" "$J/ca1/$arm/bin/shard-daemon.sh" > "ca1/$arm.daemon.log" 2>&1 < /dev/null &
  local p=$!; own "$p" TERM "shard-daemon $arm"
  for _ in $(seq 1 50); do [ -p "ca1/$arm/base/ctl.fifo" ] && return 0; sleep 0.1; done
  die 7 "daemon $arm did not create ctl.fifo"
}
for a in v1i v1p v1x; do start_daemon $a; done
orphan_check() {   # 失去 tracer 的孤兒 tracee 會空轉（O10）：cmdline 含本 job 路徑且不是本 runner 的 pid
  local c a own_pid=$$ n=0; : > orphans.txt
  for c in /proc/[0-9]*; do
    [ "${c#/proc/}" = "$own_pid" ] && continue
    mapfile -d '' -t a < "$c/cmdline" 2>/dev/null || continue
    case "${a[*]:-}" in *"$J/ca1/"*"base"*|*"$J/ca1/"*"/bin/"*) ;; *) continue ;; esac
    case "${a[*]:-}" in *shard-daemon.sh*) continue ;; esac
    echo "${c#/proc/} ${a[*]:0:6}" >> orphans.txt; n=$((n+1))
  done
  echo "$n"
}
clock_cell() {   # clock_cell <tag> <cmd...>: 牆鐘跳動檢查（EPOCHREALTIME 與 CLOCK_MONOTONIC 的差）
  local tag=$1; shift; local m0 r0 m1 r1 rc
  read -r m0 r0 < <(./monots); "$@"; rc=$?; read -r m1 r1 < <(./monots)
  echo "$tag $(( ( (r1 - r0) - (m1 - m0) ) / 1000 ))" | awk '{printf "%s %.3f\n",$1,$2/1000}' >> ca1a/clock.tsv   # ms
  return $rc
}
: > ca1a/walls.csv; : > ca1a/clock.tsv
watch_start
CELLS=$(( (N + RPC - 1) / RPC )); log "ET-07 start: rounds=$N per-cell=$RPC cells=$CELLS"
for k in $(seq 1 "$CELLS"); do
  gate; tag=c$k
  clock_cell "$tag" run_cell "$TIMEOUT" ./run-copy-l2s.sh /usr/bin/env F8X_ROOTFS="$ROOTFS" /bin/bash "$J/ca1a-guest.sh" "$J/ca1" "$J/ca1a" "$RPC" "$tag" v1i v1p > "ca1a/$tag.out" 2>&1
  rc=$?; if [ $rc -eq 0 ]; then cell "$tag" ok ""; else cell "$tag" INVALID "rc=$rc"; fi
done
# 應紅對照：S3 被移除的 arm，judge 必須看到 0 個有效樣本（五段缺一即 INVALID）
gate; clock_cell red run_cell "$TIMEOUT" ./run-copy-l2s.sh /usr/bin/env F8X_ROOTFS="$ROOTFS" /bin/bash "$J/ca1a-guest.sh" "$J/ca1" "$J/ca1a" "$REDN" red v1x > ca1a/red.out 2>&1
python3 - "$J" <<'PY'
import json, os, sys
J = sys.argv[1]; n = 0; ok = 0
for f in os.listdir(f"{J}/ca1a"):
    if f.startswith("red-v1x-") and f.endswith(".ts"):
        n += 1; k = {l.split()[0] for l in open(f"{J}/ca1a/{f}") if l.strip()}
        if {"S1", "S2", "S3", "S4", "S5"} <= k: ok += 1
json.dump({"n_red": n, "valid_of_red": ok}, open(f"{J}/ca1a/redcontrol.json", "w"))
PY
# 介面 tracer 每條指令 stop 數：--verbose=5 的 caller tracer，標記法（count-stops.py）
sed "s#\(${J}/out8/bin/proot-fast8\) #\1 --verbose=5 #" run-copy-l2s.sh > run-copy-v.sh; chmod +x run-copy-v.sh
grep -q -e "--verbose=5" run-copy-v.sh || die 5 "could not insert --verbose=5 into the copy runner"
gate; run_cell "$TIMEOUT" ./run-copy-v.sh /usr/bin/env F8X_ROOTFS="$ROOTFS" /bin/bash "$J/ca1a-stops-guest.sh" "$J/ca1" "$STOPS_N" > ca1a/stops.out 2> ca1a/stops-raw.log
python3 count-stops.py ca1a/stops-raw.log ca1a/stops.json > ca1a/stops-summary.txt 2>&1
watch_stop
GRACE=$(freeze_num ORPHAN_GRACE_S); O=$(orphan_check); t=0; while [ "$O" != 0 ] && [ "$t" -lt "$GRACE" ]; do sleep 1; t=$((t+1)); O=$(orphan_check); done   # 收尾中的 tracer 給 GRACE 秒
log "orphans left by this job after ${t}s grace: $O"
[ "$O" = 0 ] || { log "ORPHAN LIST:"; cat orphans.txt | tee -a "$F8X_PACK.log"; cell orphan-check INVALID "$O processes left"; }
python3 ca1a-judge.py "$J" > ca1a-summary.txt 2>&1; log "judge rc=$?  $(tail -1 ca1a-summary.txt)"
sha256sum ./*.tsv ca1a/* ./*.txt ./*.log ca1/*.diff ca1a-judge.json > sha256sums.txt 2>/dev/null
log "done"
