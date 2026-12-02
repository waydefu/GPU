#!/data/data/com.termux/files/usr/bin/bash
# Read-only reboot-cause query (user 2026-12-02: 「先用 ADB 查重啟原因」). Lane 5038 only; endpoint stays in adb-local.log (not published).
D=/data/data/com.termux/files/home/f8x-dp-fcng-20261202-A1/reboot-diag; cd $D || exit 9
export HOME=/data/data/com.termux/files/home
TADB=/data/data/com.termux/files/usr/bin/adb; A="$TADB -H 127.0.0.1 -P 5038"
env -u ADB_SERVER_SOCKET -u ANDROID_ADB_SERVER_ADDRESS -u ANDROID_ADB_SERVER_PORT "$TADB" -L tcp:5038 server nodaemon > adb-server.log 2>&1 &
SP=$!
for _ in $(seq 1 30); do $A server-status >/dev/null 2>&1 && break; sleep 0.2; done
P=$(/data/data/com.termux/files/usr/bin/f8-adb-port) || { echo "no adb port (wireless debugging off?)"; $A kill-server; exit 5; }
IP=$(/data/data/com.termux/files/usr/bin/python3 -c 'import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect(("192.0.2.1",9));print(s.getsockname()[0])') || { $A kill-server; exit 6; }
S=$IP:$P
$A connect "$S" > adb-local.log 2>&1; st=$($A -s "$S" get-state 2>&1); echo "state=$st"
if [ "$st" = device ]; then
  $A -s "$S" shell 'for p in sys.boot.reason sys.boot.reason.last ro.boot.bootreason persist.sys.boot.reason persist.sys.boot.reason.history sys.system_server.start_count ro.boottime.init; do echo "$p=$(getprop $p)"; done' > props.txt 2>&1; cat props.txt
  $A -s "$S" shell 'dumpsys dropbox' > dropbox-list.txt 2>&1; echo "dropbox entries 12-02 15:50-16:15:"; sed -n '/2026-12-02 1\(5:5\|6:0\|6:1\)/p' dropbox-list.txt | head -40
  for tag in SYSTEM_LAST_KMSG SYSTEM_RESTART SYSTEM_BOOT system_server_watchdog SYSTEM_TOMBSTONE; do $A -s "$S" shell "dumpsys dropbox --print $tag" > "dropbox-$tag.txt" 2>&1; echo "$tag bytes=$(wc -c < dropbox-$tag.txt)"; done
  $A -s "$S" shell 'ls -la /sys/fs/pstore 2>&1; cat /proc/last_kmsg 2>&1 | tail -5' > pstore.txt 2>&1; cat pstore.txt | head -8
else echo "lane not authorized; NOT_RUN"; fi
$A kill-server; echo "kill_server_rc=$?"; wait $SP 2>/dev/null; echo "server_exit=$?"
