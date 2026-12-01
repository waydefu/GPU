#!/data/data/com.termux/files/usr/bin/bash
# DP-00 Termux-native half. Runs under TermuxService via termux-bg-run.
cd /data/data/com.termux/files/home/f8x-dp00-20261201-A1 || exit 9
echo "uname: $(uname -a)"; echo "id: $(id)"
clang --version | head -1
clang -O2 -Wall -o f8x-probe f8x-probe.c > build.log 2>&1; echo "build_rc=$?"; cat build.log
./f8x-probe --red > probe-red.jsonl; echo "red_rc=$?"
F8X_CTX=termux-native ./f8x-probe > probe-native.jsonl; echo "native_rc=$?"
# guard sensor readability check (f8x-guard.sh default paths), native side
echo "bat_ps_temp: $(cat /sys/class/power_supply/battery/temp 2>&1)"
for z in /sys/class/thermal/thermal_zone*; do [ "$(cat $z/type 2>/dev/null)" = battery ] && echo "bat_tz: $z $(cat $z/temp 2>&1)"; done
