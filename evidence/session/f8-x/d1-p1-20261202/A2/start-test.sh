#!/data/data/com.termux/files/usr/bin/bash
# P1 step 0: start the TEST daemons natively (env does not pass through am, so it is set here).
J=/data/data/com.termux/files/home/f8x-d1-p1-20261202-A2; S=/data/data/com.termux/files/home/build/f8d7/f8d7-start.sh
F8D7_RUN=$J/test-run F8D7_CONF_NATIVE=$J/test-conf bash $S; echo "test daemon (with supervisor) rc=$?"
F8D7_RUN=$J/test-run-cap F8D7_CONF_NATIVE=$J/test-conf-cap F8D7_MAX_ACTIVE=1 F8D7_SUPERVISE=/nonexistent bash $S; echo "cap daemon (MAX_ACTIVE=1, no supervisor) rc=$?"
sleep 1; cat $J/test-run/start.log $J/test-run-cap/start.log; echo "supervisor pid: $(cat $J/test-run/supervise.pid 2>/dev/null)"; cat /proc/$(cat $J/test-run/supervise.pid)/cmdline | tr '\0' ' '; echo
