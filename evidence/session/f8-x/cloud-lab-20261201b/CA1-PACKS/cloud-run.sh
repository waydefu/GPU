#!/bin/bash
# cloud-run.sh <ca1a|ca1b> <job dir>：cloud-dryrun.sh 建好 job 後，持量測鎖執行 runner（雲端 guard 開關只在這裡設）
PK=$1; J=$2; H=$(cat "$J.FREEZE.sha256")
flock "$F8X/lab/.bench.lock" env TMPDIR=/tmp/r01s2b F8X_FREEZE_SHA256=$H F8X_ALLOW_NO_THERMAL=1 F8X_THERMAL_ROOT=$J/fake F8X_BATTERY_TEMP=$J/fake/battery_temp F8X_MAX_SECONDS=3000 bash "$J/dp-$PK-run.sh" "$J" > "$J/run.out" 2>&1
echo "rc=$?" >> "$J/run.out"
