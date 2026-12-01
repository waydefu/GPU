#!/bin/bash
# E8: keep target/tracer cores non-idle with nice-19 hogs (explicit pids) to separate idle-exit from IPI/ttwu
taskset -c 1 nice -n 19 sh -c 'while :; do :; done' & H1=$!
taskset -c 0 nice -n 19 sh -c 'while :; do :; done' & H0=$!
sleep 0.5
echo "--- hogs on cpu0+cpu1 (pids $H0 $H1)"
./ptdecomp 0 1 0 20000; ./ptreq 0 1 0 20000
kill $H0 $H1; wait $H0 $H1 2>/dev/null
echo "--- no hogs (control)"
./ptdecomp 0 1 0 20000
