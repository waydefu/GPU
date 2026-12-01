B=$1; DP=$2
mine=$(grep TracerPid /proc/self/status | awk '{print $2}')
for i in $(seq 1 40); do
  out=$(F8C_SOCK=/tmp/r01s2b/cap.sock $B/f8c3 'setsid sleep 301 >/dev/null 2>&1 & grep TracerPid /proc/self/status' | awk '{print $2}')
  h=$(ps -o pid= --ppid $DP | wc -l)
  echo "$i tracer=$out mine=$mine handles=$h"
done
