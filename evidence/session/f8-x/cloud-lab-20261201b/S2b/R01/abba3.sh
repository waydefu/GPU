#!/bin/bash
# 三臂 ABBA（v1 v1.5 v2r=f8d3 relay），逐次樣本 CSV。usage: abba3.sh N out.csv
N=$1; OUT=$2; S=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s1s2; B=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/s2b
arm(){ case $1 in v1) "$S/bin1/f8-offload" true;; v15) "$S/bin15/f8-offload" true;; v2r) F8C_SOCK=/tmp/r01s2b/r3.sock "$B/f8c3" true;; esac; }
ARMS=(v1 v15 v2r); echo "arm,iter,pos,start_s,end_s,ms,loadavg1" > "$OUT"
for ((i=1;i<=N;i++)); do k=$(( (i-1) % 3 )); order=(); for ((j=0;j<3;j++)); do order+=("${ARMS[$(( (j+k) % 3 ))]}"); done
  if (( i % 2 == 0 )); then order=("${order[2]}" "${order[1]}" "${order[0]}"); fi
  pos=0; for a in "${order[@]}"; do pos=$((pos+1)); read -r la _ < /proc/loadavg; s=$EPOCHREALTIME; arm "$a" >/dev/null 2>&1; e=$EPOCHREALTIME
    printf '%s,%d,%d,%s,%s,%s,%s\n' "$a" "$i" "$pos" "$s" "$e" "$(python3 -c "print(round(($e-$s)*1000,2))")" "$la" >> "$OUT"; done; done
