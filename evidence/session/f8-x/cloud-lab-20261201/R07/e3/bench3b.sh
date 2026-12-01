#!/bin/bash
cd "$(dirname "$0")"; S=/tmp/r07-e3.sock
declare -A CMD=( [py]="python3 srv_py.py $S" [c_jansson]="./srv_c $S" [cpp_nlohmann]="./srv_cpp $S" [cpp_simdjson]="./srv_simd $S" [rs_serde]="./rsd/target/release/rsd $S" )
for rep in 1 2 3; do for name in py c_jansson cpp_nlohmann cpp_simdjson rs_serde; do for cfg in "4 200" "4 -300"; do
  set -- $cfg; K=$1; PB=$2
  ${CMD[$name]} & pid=$!; for i in $(seq 50); do [ -S $S ] && break; sleep 0.05; done
  idle=$(awk '/VmRSS/{print $2}' /proc/$pid/status)
  t0=$(awk '{print $14+$15}' /proc/$pid/stat)
  out=$(./lg $S $K 15000 $PB)
  t1=$(awk '{print $14+$15}' /proc/$pid/stat)
  rss=$(awk '/VmHWM/{print $2}' /proc/$pid/status)
  echo "$rep $name | $out | srvCPU_us/req=$(python3 -c "print(round(($t1-$t0)/100*1e6/(15000*$K+500*$K),1))") idleRSS_kB=$idle HWM_kB=$rss"
  kill $pid; wait $pid 2>/dev/null; rm -f $S
done; done; done
