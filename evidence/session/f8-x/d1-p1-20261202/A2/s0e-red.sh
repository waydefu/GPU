#!/bin/bash
# P1 0e red control: daemon WITHOUT supervisor, SIGSTOP, 90 s: no restart, no unhealthy; then SIGCONT+TERM (construction).
J=/data/data/com.termux/files/home/f8x-d1-p1-20261202-A2; TR=$J/test-run-red
read -r P0 S0 < $TR/f8d7.pid; [ "$(cat /proc/$P0/comm)" = f8d7 ] || { echo "no red daemon"; exit 2; }
kill -STOP $P0; echo "construction: SIGSTOP red pid=$P0"; python3 -c "import time; time.sleep(90)"
read -r P1 _ < $TR/f8d7.pid; echo "after 90 s: pidfile_pid=$P1 same=$([ "$P1" = "$P0" ] && echo yes || echo no) unhealthy=$([ -e $TR/unhealthy ] && echo yes || echo no) supervisor=$([ -e $TR/supervise.pid ] && echo yes || echo no)"
kill -CONT $P0; kill $P0; echo "construction: SIGCONT+TERM red pid=$P0"
