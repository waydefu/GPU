#!/bin/bash
# cloud-dryrun.sh <ca1a|ca1b> <job dir> — 雲端乾跑（CLOUD-x86_64-VM）。以上游 PRoot 代替 fast9+09c；乾跑與裝置的差異全在 cloud.env、run-copy-l2s.sh（雲端版）、
# FREEZE 的數值覆寫（N 縮小）與 F8X_ALLOW_NO_THERMAL；其餘檔案與裝置包位元相同（雜湊釘住）。
set -eu
PK=$1; J=$2; HERE=$(cd "$(dirname "$0")" && pwd); F8X=${F8X:?}; RT=$F8X/work/R01/ca1/rt
mkdir -p "$J/src" "$J/out8/bin" "$J/l2s"; cp "$HERE"/src/* "$J/src/"
for f in f8x-guard.sh ca1-gen.py count-stops.py monots.c ca1-freeze-fill.sh; do cp "$HERE/$f" "$J/"; done
if [ "$PK" = ca1a ]; then for f in dp-ca1a-run.sh ca1a-guest.sh ca1a-stops-guest.sh ca1a-judge.py; do cp "$HERE/$f" "$J/"; done
else for f in dp-ca1b-run.sh ca1b-semantic.sh ca1b-abba-guest.sh ca1b-stops-guest.sh ca1b-daemon-guest.sh ca1b-judge.py f8d4.c f8c3.c; do cp "$HERE/$f" "$J/"; done; fi
cp "$F8X/lab/termux-proot/src/proot" "$J/out8/bin/proot-fast8"
cat > "$J/cloud.env" <<EOT
CC=gcc; GCCG=gcc; TBASH=/bin/bash; TENV=/usr/bin/env; TAM=/bin/false; ROOTFS=$RT; SOCKDIR=/tmp/r01s2b
EOT
cat > "$J/run-copy-l2s.sh" <<EOT
#!/bin/bash
# 雲端替身（裝置上由 dp01-gen-runner.py 產生）：job 私有 PROOT_L2S_DIR、job 內的 proot 副本、選項皆為 --x=y 形式
exec /usr/bin/env -i PATH=\$PATH HOME=/root PROOT_L2S_DIR=$J/l2s $J/out8/bin/proot-fast8 --rootfs=$RT --bind=/usr --bind=/bin --bind=/lib --bind=/lib64 --bind=/etc --bind=/proc --bind=/dev --bind=/tmp --bind=/root --bind=/opt --bind=/home --bind=/sbin --bind=/var /usr/bin/env -i HOME=/root LANG=C.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin TERM=dumb "\$@"
EOT
chmod +x "$J/run-copy-l2s.sh"
mkdir -p "$J/fake/thermal_zone0"; echo cpu-0 > "$J/fake/thermal_zone0/type"; echo 40000 > "$J/fake/thermal_zone0/temp"; echo 300 > "$J/fake/battery_temp"
T=$HERE/dp-$PK-FREEZE.template.md; cp "$T" "$J/FREEZE.template.md"
ov() { sed -i "s/^$1=[0-9.]*/$1=$2/" "$J/FREEZE.template.md"; }   # 乾跑覆寫（只縮小 N／放寬雲端噪音；差異記在 dry-overrides.txt）
if [ "$PK" = ca1a ]; then for kv in CA1A_N=6 CA1A_ROUNDS_PER_CELL=3 CA1A_STOPS_N=4 CA1A_RED_N=2 CA1A_MIN_VALID=8 STAMP_OVERHEAD_MAX_MS=40 CELL_TIMEOUT_S=120 CLOUD_DRYRUN=1; do ov ${kv%%=*} ${kv#*=}; done
else for kv in CA1B_ROUNDS=6 CA1B_ROUNDS_PER_CELL=3 CA1B_MIN_SAMPLES=5 CA1B_STOPS_N=4 SETSID_N=2 DAEMON_REQS=20 NOHUP_WAIT_S=8 AA_TOL=0.30 CELL_TIMEOUT_S=240 CLOUD_DRYRUN=1; do ov ${kv%%=*} ${kv#*=}; done; fi
OH=$(sha256sum "$J/out8/bin/proot-fast8" | cut -d" " -f1); sed -i "s#^INPUT_SHA256=[0-9a-f]\{64\}  out8/bin/proot-fast8#INPUT_SHA256=$OH  out8/bin/proot-fast8#" "$J/FREEZE.template.md"   # 雲端的 proot 副本雜湊
diff "$T" "$J/FREEZE.template.md" > "$J/dry-overrides.txt" || true
(cd "$J" && bash ./ca1-freeze-fill.sh "$J" "$J/FREEZE.template.md" > /dev/null)
H=$(sha256sum "$J/FREEZE.md" | cut -d' ' -f1); echo "$H" > "$J.FREEZE.sha256"     # 記在 job 目錄之外
echo "job=$J freeze=$H"
