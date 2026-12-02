#!/data/data/com.termux/files/usr/bin/bash
# dp-ca1b-run.sh <job dir> — F8-X V3 / ET-08 P-CA1(b)：v1／v1.5／v2（relay daemon）同場 ABBA，A/A 對照，語意差異清單。
# v3（2026-12-02，B2）：FREEZE 的 V2_DAEMON 選 v2 臂的實作。
#   f8d4（預設，與首輪／第二輪相同）：job 內以 clang 建 f8d4.c，client 由 f8c3.c 在 guest 內建置。
#   f8d7（Rust，ADR D1 B2）：daemon 為 build-f8d7.sh 預先建好的 ca1/v2/f8d7（雜湊釘在 FREEZE；其 hardening 報告須 7 PASS），
#         允許清單必須是本 job 的 out8/bin/proot-fast8（readlink -f），client 由 f8c4.c 建置。
# 從 TERMUX NATIVE 執行。v2 只裝在 <job>/ca1/v2；現役 f8-offload／f8-shard／shard-daemon／shard-run／out8/ 都不碰。
# resident_ttl：2026-12-01 使用者裁決「不限時間」（RESIDENT_TTL_S=0）；`nohup server &` 在 rc 後持續存活是必須通過的語意項。
# 前置同 dp-ca1a-run.sh（README-ca1-packs.md）。
set -u
J=${1:?job dir}
F8X_PACK=dp-ca1b
. "$J/f8x-guard.sh"
V2=$(sed -n 's/^V2_DAEMON=\([a-z0-9]*\).*/\1/p' "$J/FREEZE.md" | head -n 1); V2=${V2:-f8d4}
case "$V2" in f8d4) V2FILES="f8d4.c f8c3.c"; CSRC=f8c3.c ;; f8d7) V2FILES="ca1/v2/f8d7 ca1/v2/f8d7.hardening.txt f8c4.c"; CSRC=f8c4.c ;;
  *) echo "FREEZE V2_DAEMON must be f8d4 or f8d7"; exit 3 ;; esac
guard_init dp-ca1b-run.sh f8x-guard.sh ca1-gen.py ca1b-semantic.sh ca1b-abba-guest.sh ca1b-stops-guest.sh ca1b-daemon-guest.sh \
  ca1b-judge.py count-stops.py monots.c $V2FILES src/f8-offload src/f8-shard src/shard-run.sh src/shard-daemon.sh run-copy-l2s.sh out8/bin/proot-fast8
log "v2 arm: $V2 (client source $CSRC)"
ROUNDS=$(freeze_num CA1B_ROUNDS); RPC=$(freeze_num CA1B_ROUNDS_PER_CELL); TIMEOUT=$(freeze_num CELL_TIMEOUT_S); STOPS_N=$(freeze_num CA1B_STOPS_N)
SN=$(freeze_num SETSID_N); NB=$(freeze_num NB_MS_MAX); TTL=$(freeze_num RESIDENT_TTL_S); MAXA=$(freeze_num MAX_ACTIVE)
NWAIT=$(freeze_num NOHUP_WAIT_S); DREQ=$(freeze_num DAEMON_REQS); DRY=$(freeze_num CLOUD_DRYRUN)
CC=clang; GCCG=gcc; TBASH=/data/data/com.termux/files/usr/bin/bash; TENV=/data/data/com.termux/files/usr/bin/env; TAM=/data/data/com.termux/files/usr/bin/am
ROOTFS=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs; SOCKDIR=${TMPDIR:-/data/data/com.termux/files/usr/tmp}
if [ "$DRY" = 1 ]; then . "$J/cloud.env"; log "CLOUD_DRYRUN=1 (cloud.env sourced; results are CLOUD, not device)"; fi
[ -x "$ROOTFS/usr/bin/bash" ] || die 2 "rootfs not found: $ROOTFS"
mkdir -p ca1b ca1/v2 l2s
SOCK="$SOCKDIR/f8x-ca1b-$$.sock"
[ ${#SOCK} -lt 100 ] || die 5 "socket path too long (<100 required): $SOCK"
echo "$SOCK" > ca1/sock.path
$CC -O2 -o monots monots.c || die 6 "monots build failed"
if [ "$V2" = f8d4 ]; then $CC -O2 -DF8D_HOST_ENV="\"$TENV\"" -o ca1/v2/f8d4 f8d4.c || die 6 "f8d4 build failed"
else
  [ -x ca1/v2/f8d7 ] || die 6 "prebuilt ca1/v2/f8d7 missing"
  [ "$(grep -c '^PASS' ca1/v2/f8d7.hardening.txt)" = 7 ] && ! grep -q '^FAIL' ca1/v2/f8d7.hardening.txt || die 6 "f8d7 build check is not 7/7 PASS"
  grep -q "^allowlist: $(readlink -f out8/bin/proot-fast8)\$" ca1/v2/f8d7.hardening.txt || die 6 "f8d7 allowlist is not this job's out8/bin/proot-fast8"
fi
# 客戶端是 guest 內的靜態 glibc/aarch64 程式：在 guest 內建置（沒有編譯器 → 先決條件失敗，INVALID，不改用別的客戶端）
run_cell "$TIMEOUT" ./run-copy-l2s.sh /usr/bin/env "$GCCG" -O2 -static -o "$J/ca1/v2/f8c3" "$J/$CSRC" > ca1b/build-f8c3.log 2>&1 || die 7 "PREREQ: guest cannot build f8c3 (need gcc in the rootfs)"
run_cell "$TIMEOUT" ./run-copy-l2s.sh /usr/bin/env "$GCCG" -O2 -static -DF8C_TEST_BREAK_RC -o "$J/ca1/v2/f8c3x" "$J/$CSRC" > ca1b/build-f8c3x.log 2>&1 || die 7 "PREREQ: f8c3x build failed"
gen() { local arm=$1 kind=$2; python3 ca1-gen.py --src src --out "ca1/$arm/bin" --arm "$kind" --base "$J/ca1/$arm/base" --bin "$J/ca1/$arm/bin" \
    --rootfs-env --strip-verbose --termux-bash "$TBASH" --termux-env "$TENV" --am "$TAM" || die 6 "gen $arm"; mkdir -p "ca1/$arm/base"; diff -ru src "ca1/$arm/bin" > "ca1/$arm.diff" 2>&1; true; }
gen v1 v1; gen v1b v1; gen v15 v15
start_shard_daemon() { setsid "$TBASH" "$J/ca1/$1/bin/shard-daemon.sh" > "ca1/$1.daemon.log" 2>&1 < /dev/null & local p=$!; own "$p" TERM "shard-daemon $1"
  for _ in $(seq 1 50); do [ -p "ca1/$1/base/ctl.fifo" ] && return 0; sleep 0.1; done; die 7 "daemon $1 did not create ctl.fifo"; }
for a in v1 v1b v15; do start_shard_daemon $a; done
start_f8d3() {   # start_f8d3 <sock> <ttl> <pidfile>
  setsid ./ca1/v2/$V2 "$1" relay "$MAXA" "$2" "$ROOTFS" > "ca1/$V2-$(basename "$3").log" 2>&1 < /dev/null & local p=$!; echo "$p" > "$3"; own "$p" TERM "$V2 $1"
  for _ in $(seq 1 50); do [ -S "$1" ] && return 0; sleep 0.1; done; die 7 "f8d3 did not bind $1"; }
start_f8d3 "$SOCK" "$TTL" ca1/f8d3.pid
clock_cell() { local tag=$1; shift; local m0 r0 m1 r1 rc; read -r m0 r0 < <(./monots); "$@"; rc=$?; read -r m1 r1 < <(./monots)
  echo "$tag $(( ( (r1 - r0) - (m1 - m0) ) / 1000 ))" | awk '{printf "%s %.3f\n",$1,$2/1000}' >> ca1b/clock.tsv; return $rc; }
RUNC="./run-copy-l2s.sh /usr/bin/env F8X_ROOTFS=$ROOTFS"
: > ca1b/abba.csv; : > ca1b/clock.tsv; : > ca1b/semantic.tsv
watch_start
CELLS=$(( (ROUNDS + RPC - 1) / RPC )); log "ET-08 start: rounds=$ROUNDS cells=$CELLS"
for k in $(seq 1 "$CELLS"); do gate; clock_cell "c$k" run_cell "$TIMEOUT" $RUNC /bin/bash "$J/ca1b-abba-guest.sh" "$J" "$J/ca1b/abba.csv" "$RPC" "c$k" > "ca1b/c$k.out" 2>&1; rc=$?
  [ $rc -eq 0 ] && cell "c$k" ok "" || cell "c$k" INVALID "rc=$rc"; done
for a in v1 v1b v15 v2 v2x; do gate; run_cell "$TIMEOUT" $RUNC /bin/bash "$J/ca1b-semantic.sh" "$J" "$a" "$J/ca1b/semantic.tsv" "$SN" "$NB" "$NWAIT" "$TTL" > "ca1b/sem-$a.out" 2>&1; rc=$?; [ $rc -eq 0 ] && cell "sem-$a" ok "" || cell "sem-$a" INVALID "rc=$rc"; done
# 介面 tracer 每條指令 stop 數
sed "s#\(${J}/out8/bin/proot-fast8\) #\1 --verbose=5 #" run-copy-l2s.sh > run-copy-v.sh; chmod +x run-copy-v.sh; grep -q -e "--verbose=5" run-copy-v.sh || die 5 "verbose insert failed"
gate; run_cell "$TIMEOUT" ./run-copy-v.sh /usr/bin/env F8X_ROOTFS="$ROOTFS" /bin/bash "$J/ca1b-stops-guest.sh" "$J" "$STOPS_N" > ca1b/stops.out 2> ca1b/stops-raw.log
python3 count-stops.py ca1b/stops-raw.log ca1b/stops.json > ca1b/stops-summary.txt 2>&1
# daemon 存活：DREQ 個請求，死掉就重啟並累計次數
deaths=0; done_n=0
while [ "$done_n" -lt "$DREQ" ]; do gate
  run_cell "$TIMEOUT" $RUNC /bin/bash "$J/ca1b-daemon-guest.sh" "$J" "$((DREQ - done_n))" "$J/ca1/f8d3.pid" "$J/ca1b/daemon-res.txt" > ca1b/daemon-cell.out 2>&1
  read -r st n < ca1b/daemon-res.txt; if [ "$st" = OK ]; then done_n=$DREQ; else deaths=$((deaths+1)); done_n=$((done_n + n)); log "DAEMON DIED at request $n; restarting"; start_f8d3 "$SOCK" "$TTL" ca1/f8d3.pid; fi
  [ "$deaths" -le 5 ] || { log "too many deaths, stop"; break; }
done
echo "$deaths per $DREQ" > ca1b/daemon-deaths.txt
watch_stop
# 孤兒檢查（失去 tracer 的 tracee 會空轉）：收尾中的程序給 ORPHAN_GRACE_S 秒
GRACE=$(freeze_num ORPHAN_GRACE_S)
count_orphans() { local n=0 c a; : > orphans.txt; for c in /proc/[0-9]*; do mapfile -d '' -t a < "$c/cmdline" 2>/dev/null || continue; case "${a[*]:-}" in *"$J/ca1/"*) case "${a[*]:-}" in *shard-daemon.sh*|*f8d4\ *|*f8d7\ *) continue;; esac; [ "${c#/proc/}" = "$$" ] && continue; echo "${c#/proc/} ${a[*]:0:6}" >> orphans.txt; n=$((n+1));; esac; done; echo "$n"; }
orphans=$(count_orphans); t=0; while [ "$orphans" != 0 ] && [ "$t" -lt "$GRACE" ]; do sleep 1; t=$((t+1)); orphans=$(count_orphans); done
log "orphans left by this job: $orphans"; [ "$orphans" = 0 ] || { cat orphans.txt | tee -a "$F8X_PACK.log"; cell orphan-check INVALID "$orphans left"; }
python3 ca1b-judge.py "$J" > ca1b-summary.txt 2>&1; log "judge rc=$?  $(tail -1 ca1b-summary.txt)"
sha256sum ./*.tsv ca1b/* ./*.txt ./*.log ca1/*.diff ca1b-judge.json > sha256sums.txt 2>/dev/null
log "done"
