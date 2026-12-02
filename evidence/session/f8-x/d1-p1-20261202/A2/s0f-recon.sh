#!/bin/bash
# P1 0f: reconciliation on the device (test dirs). Red first (matched 125 -> no anomaly over 3 cycles), then real.
J=/data/data/com.termux/files/home/f8x-d1-p1-20261202-A2; TR=$J/test-run; FB=$J/test-conf/fallback.log
probe() { python3 -c 'import socket,sys; s=socket.socket(socket.AF_UNIX); s.settimeout(3); s.connect(sys.argv[1]); s.sendall(b"0\0"); print(s.recv(16))' "$TR/f8d7.sock"; }
rm -f $TR/anomaly $J/test-conf/disabled
echo "red: malformed request -> $(probe); then one 125 line"; echo "$EPOCHSECONDS 125" >> $FB
python3 -c "import time; time.sleep(50)"; echo "red after 50 s (3+ cycles): anomaly=$([ -e $TR/anomaly ] && echo yes || echo no) (gate no)"
echo "$EPOCHSECONDS 125" >> $FB; t0=$EPOCHSECONDS; ta=
while [ $((EPOCHSECONDS - t0)) -lt 60 ]; do [ -e $TR/anomaly ] && [ -e $J/test-conf/disabled ] && { ta=$((EPOCHSECONDS - t0)); break; }; sleep 1; done
echo "real: unmatched 125 -> anomaly+disabled after ${ta:-never} s (gate <=40)"; cat $TR/anomaly 2>/dev/null
