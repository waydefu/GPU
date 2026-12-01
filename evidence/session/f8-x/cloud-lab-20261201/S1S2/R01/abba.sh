#!/bin/bash
# 在「呼叫者 tracer」之內執行：交錯 ABBA（5 臂：v1 v15 v2d v2r inplace），逐次樣本寫 CSV。
# usage: abba.sh N out.csv
N=$1; OUT=$2; S=$(dirname "$(readlink -f "$0")")
arm(){ case $1 in
  v1) "$S/bin1/f8-offload" true;;
  v15) "$S/bin15/f8-offload" true;;
  v2d) F8C_SOCK=$S/base/direct.sock "$S/f8c" true;;
  v2r) F8C_SOCK=$S/base/relay.sock "$S/f8c" true;;
  inplace) /bin/bash -c true;;
esac; }
ARMS=(v1 v15 v2d v2r inplace); echo "arm,iter,pos,start_s,end_s,ms,loadavg1" > "$OUT"
for ((i=1;i<=N;i++)); do
  k=$(( (i-1) % 5 )); order=(); for ((j=0;j<5;j++)); do order+=("${ARMS[$(( (j+k) % 5 ))]}"); done
  if (( i % 2 == 0 )); then rev=(); for ((j=4;j>=0;j--)); do rev+=("${order[$j]}"); done; order=("${rev[@]}"); fi   # ABBA：偶數輪反序
  pos=0; for a in "${order[@]}"; do pos=$((pos+1)); read -r la _ < /proc/loadavg; s=$EPOCHREALTIME; arm "$a" >/dev/null 2>&1; e=$EPOCHREALTIME
    printf '%s,%d,%d,%s,%s,%s,%s\n' "$a" "$i" "$pos" "$s" "$e" "$(python3 -c "print(round(($e-$s)*1000,2))")" "$la" >> "$OUT"; done
done
