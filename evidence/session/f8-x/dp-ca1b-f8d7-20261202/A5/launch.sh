#!/data/data/com.termux/files/usr/bin/bash
# launch.template.sh — copy to <job>/launch.sh, fill in the three values, then run:  termux-bg-run <job>/launch.sh
# Why (device 2026-12-01, tool defect 5): termux-bg-run accepts ONE script path and no arguments, so
# "termux-bg-run bash <runner> <job>" cannot be used as written in earlier versions of the README.
# This wrapper is NOT one of the frozen pack files: it only sets the job, the runner and the FREEZE hash,
# and gives the runner the signal state of daily use (below).
# Since f8x-guard.sh v2 the thermal workarounds of the 2026-12-01 run (zone mirror without cpu-hw-trip-*,
# battery sidecar) are built in, so nothing else belongs here.
#
# Signal state (v3, PR #77 review, 2026-12-01): processes started by termux-bg-run inherit a signal mask that
# BLOCKS SIGPIPE (and SIGINT, SIGQUIT, SIGUSR1; SigBlk 0000000080001206 on the device), and a blocked signal
# survives fork and exec. A guest started from such a runner gets EPIPE instead of SIGPIPE, so
# `seq 1 1000000 | head -1` prints "write error: Broken pipe" with PIPESTATUS "1 0". Daily Claude Bash calls
# do not block SIGPIPE (SigBlk 0000000000000002). The first DP-CA1B semantic diffs came from this mask, not
# from PRoot. So the runner is started with an EMPTY mask and SIGPIPE at its default action (on the device the
# runner still shows SigBlk 0000000080000000: Bionic keeps signal 32 blocked and pthread_sigmask cannot clear it).
# python3 is used because bash cannot unblock a signal. Python itself sets SIGPIPE and SIGXFSZ to SIG_IGN at
# start-up and an ignored signal survives exec, so both are reset to SIG_DFL before execv; a red check
# below refuses to start the runner if SIGPIPE is still blocked or ignored.
set -u
J=/data/data/com.termux/files/home/f8x-dp-ca1b-20261202-A5          # absolute job dir
RUNNER=dp-ca1b-run.sh                                     # e.g. dp-ca3-run.sh, inside $J
export F8X_FREEZE_SHA256=17b40fc8d0ec069dd1252127d567fcebe8b4d1d327ef14026be4c9a426c2767e
case "$J$RUNNER$F8X_FREEZE_SHA256" in *REPLACE-WITH*) echo "fill in launch.sh first"; exit 2 ;; esac
sigstate() { sed -n 's/^\(SigBlk\|SigIgn\):[[:space:]]*/\1=/p' /proc/self/status | tr '\n' ' '; }
echo "launcher signal state (inherited): $(sigstate)" > "$J/launch.out"
python3 -I -c '
import os, signal, sys
signal.pthread_sigmask(signal.SIG_SETMASK, [])
for s in (signal.SIGPIPE, signal.SIGXFSZ):
    signal.signal(s, signal.SIG_DFL)
os.execv(sys.argv[1], [sys.argv[1], "-c", sys.argv[2], "launch", sys.argv[3], sys.argv[4]])
' "$BASH" '
b=$(sed -n "s/^SigBlk:[[:space:]]*//p" /proc/self/status); i=$(sed -n "s/^SigIgn:[[:space:]]*//p" /proc/self/status)
echo "runner signal state: SigBlk=$b SigIgn=$i"
[ -n "$b" ] && [ -n "$i" ] || { echo "cannot read the signal state: refusing to start"; exit 2; }   # fail closed (Fable review, 2026-12-01)
if (((0x$b >> 12) & 1 )) || (( (0x$i >> 12) & 1 )); then echo "SIGPIPE still blocked or ignored: refusing to start"; exit 2; fi
exec "$BASH" "$1/$2" "$1"
' "$J" "$RUNNER" >> "$J/launch.out" 2>&1
rc=$?
echo "runner rc=$rc" >> "$J/launch.out"
exit "$rc"
