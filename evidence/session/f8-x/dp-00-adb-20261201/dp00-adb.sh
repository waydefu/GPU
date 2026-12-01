#!/data/data/com.termux/files/usr/bin/bash
# DP-00 ADB part (round 2): read-only getprop via isolated lane 5038, per ADB-CONNECT.md. Endpoint stays in adb-local.log (not published).
J=/data/data/com.termux/files/home/f8x-dp00-20261201-A2; mkdir -p $J; cd $J || exit 9
export HOME=/data/data/com.termux/files/home
TADB=/data/data/com.termux/files/usr/bin/adb; A="$TADB -H 127.0.0.1 -P 5038"
env -u ADB_SERVER_SOCKET -u ANDROID_ADB_SERVER_ADDRESS -u ANDROID_ADB_SERVER_PORT "$TADB" -L tcp:5038 server nodaemon > adb-server.log 2>&1 &
SP=$!
for _ in $(seq 1 30); do $A server-status >/dev/null 2>&1 && break; sleep 0.2; done
P=$(/data/data/com.termux/files/usr/bin/f8-adb-port) || { echo "no adb port"; $A kill-server; exit 5; }
IP=$(/data/data/com.termux/files/usr/bin/python3 -c 'import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect(("192.0.2.1",9));print(s.getsockname()[0])') || { $A kill-server; exit 6; }
S=$IP:$P
$A connect "$S" > adb-local.log 2>&1; $A devices -l >> adb-local.log 2>&1
st=$($A -s "$S" get-state 2>&1); dev=$($A -s "$S" shell getprop ro.product.device 2>&1)
echo "state=$st device=$dev"
if [ "$st" = device ] && [ "$dev" = myron ]; then
  $A -s "$S" shell 'getprop | grep -i -E "hypervisor|gunyah|virt"' > getprop-hv.txt 2>&1; echo "getprop_rc=$? lines=$(wc -l < getprop-hv.txt)"
else echo "lane not authorized; getprop NOT_RUN"; fi
$A kill-server; echo "kill_server_rc=$?"; wait $SP 2>/dev/null; echo "server_exit=$?"
