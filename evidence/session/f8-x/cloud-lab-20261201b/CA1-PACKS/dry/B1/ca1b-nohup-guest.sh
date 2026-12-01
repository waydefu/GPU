#!/bin/bash
# 記錄項（不判 FAIL；由使用者裁決 resident_ttl 政策）：nohup server & 在 rc 後存活多久。
# usage: ca1b-nohup-guest.sh <J> <sock-path-file> <wait_s> <out.tsv>
J=$1; read -r SOCKP < "$2"; W=$3; OUT=$4; M=$J/ca1b/tmp-nohup; mkdir -p "$M"; rm -f "$M/pid"
alive_p() { [ -r /proc/$1/stat ] || return 1; local st; st=$(sed -E 's/^[0-9]+ \(.*\) (.) .*/\1/' /proc/$1/stat); [ "$st" != Z ] && [ "$st" != X ]; }
s=$EPOCHREALTIME; F8C_SOCK=$SOCKP "$J/ca1/v2/f8c3" "nohup bash -c 'echo \$\$ > $M/pid; exec sleep 600' >/dev/null 2>&1 & echo started"; rc=$?; e=$EPOCHREALTIME
sleep 1; p=$(cat "$M/pid" 2>/dev/null); [ -n "$p" ] || { printf 'v2\tnohup-survival\tR\tINVALID\tserver never started\n' >> "$OUT"; exit 0; }
t0=$EPOCHREALTIME; dead=-1
for ((t=0;t<W*2;t++)); do alive_p "$p" || { dead=$t; break; }; sleep 0.5; done
if [ "$dead" -ge 0 ]; then d=$(python3 -c "print(round($dead*0.5+1,1))"); printf 'v2\tnohup-survival\tR\tRECORD\tdied %ss after rc (client rc=%s)\n' "$d" "$rc" >> "$OUT"
else kill -9 "$p" 2>/dev/null; printf 'v2\tnohup-survival\tR\tRECORD\talive >= %ss after rc (client rc=%s)\n' "$W" "$rc" >> "$OUT"; fi
