#!/bin/bash
# ET-08 計時（guest 內）：ca1b-abba-guest.sh <J> <out.csv> <rounds> <tag>。四臂 v1 v1b v15 v2 的 Latin 輪轉＋偶數輪反序（ABBA 型）。
J=$1; OUT=$2; R=$3; TAG=$4; read -r SOCKP < "$J/ca1/sock.path"
arm() { case $1 in
  v1|v1b|v15) "$J/ca1/$1/bin/f8-offload" true;;
  v2) F8C_SOCK=$SOCKP "$J/ca1/v2/f8c3" true;;
esac; }
ARMS=(v1 v1b v15 v2)
for ((i=1;i<=R;i++)); do
  k=$(( (i-1) % 4 )); order=(); for ((j=0;j<4;j++)); do order+=("${ARMS[$(( (j+k) % 4 ))]}"); done
  if (( i % 2 == 0 )); then order=("${order[3]}" "${order[2]}" "${order[1]}" "${order[0]}"); fi
  pos=0; for a in "${order[@]}"; do pos=$((pos+1)); s=$EPOCHREALTIME; arm "$a" > /dev/null 2>&1; rc=$?; e=$EPOCHREALTIME
    printf '%s,%s,%s,%s,%s,%s,%s\n' "$TAG" "$a" "$i" "$pos" "$s" "$e" "$rc" >> "$OUT"; done
done
