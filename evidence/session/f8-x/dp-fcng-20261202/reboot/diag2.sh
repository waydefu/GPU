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
  $A -s "$S" shell 'dumpsys dropbox --print SYSTEM_FSCK' > fsck.txt 2>&1; sed -n '/^====/,$p' fsck.txt | head -40
  $A -s "$S" shell 'dumpsys dropbox --print SYSTEM_TOMBSTONE_PROTO_WITH_HEADERS' > tomb-proto.bin 2>&1; echo "proto bytes=$(wc -c < tomb-proto.bin)"
  $A -s "$S" shell 'logcat -L -d -b all' > lastboot-logcat.txt 2>&1; echo "last-boot logcat lines=$(wc -l < lastboot-logcat.txt)"; head -3 lastboot-logcat.txt
  $A -s "$S" shell 'logcat -d -b kernel' > kernel-now.txt 2>&1; echo "kernel(now) lines=$(wc -l < kernel-now.txt)"
else echo "lane not authorized; NOT_RUN"; fi
$A kill-server; echo "kill_server_rc=$?"; wait $SP 2>/dev/null; echo "server_exit=$?"
