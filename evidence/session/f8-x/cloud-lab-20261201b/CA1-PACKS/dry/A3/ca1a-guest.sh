#!/bin/bash
# ET-07 guest 端（在 caller tracer 之內）：ca1a-guest.sh <armsdir> <outdir> <rounds> <tag> <arm1> [arm2]
# 每輪 ABBA（arm1 arm2 arm2 arm1，偶數輪反序）；只有 arm1 時每輪跑兩次。每次 `true` 一個樣本檔，牆鐘寫 walls.csv。
A=$1; O=$2; R=$3; TAG=$4; A1=$5; A2=${6:-}
mkdir -p "$O"
one() {   # one <arm> <sample id>
  local arm=$1 i=$2 s e ts
  ts="$O/$TAG-$arm-$i.ts"
  : > "$ts"; export F8X_TS="$ts"
  s=$EPOCHREALTIME; "$A/$arm/bin/f8-offload" true > /dev/null 2>&1; e=$EPOCHREALTIME
  printf '%s,%s,%s,%s,%s\n' "$TAG" "$arm" "$i" "$s" "$e" >> "$O/walls.csv"
}
for ((i=1;i<=R;i++)); do
  if [ -z "$A2" ]; then one "$A1" "$i"; one "$A1" "$((i+1000))"; continue; fi
  if (( i % 2 )); then one "$A1" "$i"; one "$A2" "$i"; one "$A2" "$((i+1000))"; one "$A1" "$((i+1000))"
  else one "$A2" "$i"; one "$A1" "$i"; one "$A1" "$((i+1000))"; one "$A2" "$((i+1000))"; fi
done
