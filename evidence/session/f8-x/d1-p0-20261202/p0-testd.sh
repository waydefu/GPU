#!/data/data/com.termux/files/usr/bin/bash
# D1 P0: start a separate TEST daemon (MAX_ACTIVE=1, own run dir) for the refusal test; same start script.
F8D7_RUN=/data/data/com.termux/files/home/f8x-d1-p0-20261202/test-run F8D7_MAX_ACTIVE=1 bash /data/data/com.termux/files/home/build/f8d7/f8d7-start.sh
echo "test daemon start rc=$?"; cat /data/data/com.termux/files/home/f8x-d1-p0-20261202/test-run/start.log
