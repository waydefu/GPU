#!/data/data/com.termux/files/usr/bin/bash
# launch.template.sh — copy to <job>/launch.sh, fill in the three values, then run:  termux-bg-run <job>/launch.sh
# Why (device 2026-12-01, tool defect 5): termux-bg-run accepts ONE script path and no arguments, so
# "termux-bg-run bash <runner> <job>" cannot be used as written in earlier versions of the README.
# This wrapper is NOT one of the frozen pack files: it only sets the job, the runner and the FREEZE hash.
# Since f8x-guard.sh v2 the thermal workarounds of the 2026-12-01 run (zone mirror without cpu-hw-trip-*,
# battery sidecar) are built in, so nothing else belongs here.
set -u
J=/data/data/com.termux/files/home/REPLACE-WITH-JOB-DIR          # absolute job dir
RUNNER=REPLACE-WITH-RUNNER.sh                                     # e.g. dp-ca3-run.sh, inside $J
export F8X_FREEZE_SHA256=REPLACE-WITH-HASH-RECORDED-OUTSIDE-THE-JOB
case "$J$RUNNER$F8X_FREEZE_SHA256" in *REPLACE-WITH*) echo "fill in launch.sh first"; exit 2 ;; esac
bash "$J/$RUNNER" "$J" > "$J/launch.out" 2>&1
rc=$?
echo "runner rc=$rc" >> "$J/launch.out"
exit "$rc"
