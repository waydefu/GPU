J=$1; F8X_PACK=test
F8X_THERMAL_ROOT=$T/th F8X_BATTERY_TEMP=$T/bat F8X_MEMINFO=$T/meminfo
. "$J/f8x-guard.sh"
guard_init runner.sh f8x-guard.sh
R=$(freeze_num ROUNDS); echo "ROUNDS=$R"
gate; echo gate-ok
run_cell 1 sleep 5; echo "timeout-rc=$?"
watch_start
( sleep 1; echo 90000 > $T/th/thermal_zone0/temp ) &
run_cell 30 sleep 20; echo "watched-rc=$?"
sleep 5 & own $! TERM "leftover sleeper"; LEFT=$!
echo "leftover=$LEFT"
exit 0
# tamper
