#!/bin/bash
R=$1
for s in aa mismatch compatred nested; do J=$R/$s; ( cd $J && export F8X_FREEZE_SHA256=$(cat ../$s.FREEZE.sha256) F8X_THERMAL_ROOT=$R/th F8X_BATTERY_TEMP=$R/none F8X_MAX_SECONDS=3600 && timeout 3000 bash dp-fcng-run.sh $J > run.out 2>&1; echo "== $s rc=$?"; cat fcng-summary.txt 2>/dev/null || tail -4 run.out ); done
echo ALLDONE
