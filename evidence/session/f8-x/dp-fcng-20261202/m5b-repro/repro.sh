#!/data/data/com.termux/files/usr/bin/bash
# Bounded single reproduction of upstream chroot-ng M5b (user 2026-12-02: 「單獨重跑 M5b 一次」「要能留證據」) after the
# spontaneous reboot at ~16:04:18 during the full `make test`. Evidence is fsync'd line by line so it survives another reboot.
# Kills are construction on own pids only (logged).
set -u
J=/data/data/com.termux/files/home/f8x-dp-fcng-20261202-A1; R=$J/m5b-repro; cd "$R" || exit 9
export HOME=/data/data/com.termux/files/home; PY=/data/data/com.termux/files/usr/bin/python3
L() { echo "$*" | $PY fsynclog.py run.log; }
L "start; uptime=$(cut -d' ' -f1 /proc/uptime) boot_id=$(cat /proc/sys/kernel/random/boot_id)"
$PY heartbeat.py heartbeat.log & HB=$!; L "heartbeat pid=$HB"
TADB=/data/data/com.termux/files/usr/bin/adb; A="$TADB -H 127.0.0.1 -P 5038"
env -u ADB_SERVER_SOCKET -u ANDROID_ADB_SERVER_ADDRESS -u ANDROID_ADB_SERVER_PORT "$TADB" -L tcp:5038 server nodaemon > adb-server.log 2>&1 & SP=$!
for _ in $(seq 1 30); do $A server-status >/dev/null 2>&1 && break; sleep 0.2; done
P=$(/data/data/com.termux/files/usr/bin/f8-adb-port) || { L "no adb port: refusing to start without the logcat stream"; kill $HB; $A kill-server; exit 5; }
IP=$($PY -c 'import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect(("192.0.2.1",9));print(s.getsockname()[0])'); S=$IP:$P
$A connect "$S" > adb-local.log 2>&1; st=$($A -s "$S" get-state 2>&1); L "adb state=$st"
[ "$st" = device ] || { L "adb not authorized: refusing"; kill $HB; $A kill-server; exit 6; }
$A -s "$S" logcat -c 2>/dev/null; L "logcat buffers cleared (adb logcat -c)"
( $A -s "$S" logcat -v threadtime -b main,system,crash,events,kernel 2>&1 | $PY fsynclog.py logcat-live.txt ) & LC=$!; L "logcat stream pid=$LC"
sleep 2
L "== m5b begin"
cd "$J/fcng" && PS4='+ ' bash -x tests/run-m5b-only.sh 2>&1 | $PY "$R/fsynclog.py" "$R/m5b.log"; rc=${PIPESTATUS[0]}; cd "$R"
L "== m5b end rc=$rc; $(grep -a '== summary' m5b.log | tail -1)"
sleep 3
kill $LC $HB 2>/dev/null; L "construction: TERM logcat stream pid=$LC, heartbeat pid=$HB (own pids)"
$A kill-server; L "adb kill-server rc=$?"; wait $SP 2>/dev/null
L "done"
