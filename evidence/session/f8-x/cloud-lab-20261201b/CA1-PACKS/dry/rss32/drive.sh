mine=$(awk '/^TracerPid/{print $2}' /proc/self/status); sh=0; rej=0
for i in $(seq 1 36); do
  if [ $((i%2)) = 1 ]; then sc='(sleep 301 >/dev/null 2>&1 &); awk "/^TracerPid/{print \$2}" /proc/self/status'; else sc='setsid sleep 301 >/dev/null 2>&1 & awk "/^TracerPid/{print \$2}" /proc/self/status'; fi
  out=$(F8C_SOCK=/tmp/r01s2b/rss32.sock /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/packs/dry/B6/ca1/v2/f8c3 "$sc"); if [ "$out" = "$mine" ]; then rej=$((rej+1)); else sh=$((sh+1)); fi
done
echo "requests=36 sharded=$sh rejected_to_inplace=$rej" > /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/packs/dry/rss32/drive.result
