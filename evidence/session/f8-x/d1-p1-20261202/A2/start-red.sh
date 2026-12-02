#!/data/data/com.termux/files/usr/bin/bash
J=/data/data/com.termux/files/home/f8x-d1-p1-20261202-A2
F8D7_RUN=$J/test-run-red F8D7_CONF_NATIVE=$J/test-conf-red F8D7_SUPERVISE=/nonexistent bash /data/data/com.termux/files/home/build/f8d7/f8d7-start.sh; echo "red daemon (no supervisor) rc=$?"
