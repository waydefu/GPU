#!/data/data/com.termux/files/usr/bin/bash
# DP-00 ADB part: read-only getprop via isolated lane 5038 (Termux side). Endpoint stays in adb-local.log (not published).
J=/data/data/com.termux/files/home/f8x-dp00-20261201-A1; cd $J || exit 9
export HOME=/data/data/com.termux/files/home; unset ANDROID_ADB_SERVER_PORT ANDROID_ADB_SERVER_ADDRESS ADB_SERVER_SOCKET
A="/data/data/com.termux/files/usr/bin/adb -H 127.0.0.1 -P 5038"
P=$(/data/data/com.termux/files/usr/bin/f8-adb-port) || { echo "no adb port"; exit 5; }
S=127.0.0.1:$P
$A connect "$S" > adb-local.log 2>&1
$A devices -l >> adb-local.log 2>&1
st=$($A -s "$S" get-state 2>&1); dev=$($A -s "$S" shell getprop ro.product.device 2>&1)
echo "state=$st device=$dev"
if [ "$st" = device ] && [ "$dev" = myron ]; then
  $A -s "$S" shell 'getprop | grep -i -E "hypervisor|gunyah|virt"' > getprop-hv.txt 2>&1; echo "getprop_rc=$? lines=$(wc -l < getprop-hv.txt)"
else echo "lane not authorized; getprop NOT_RUN"; fi
$A kill-server; echo "kill_server_rc=$?"
