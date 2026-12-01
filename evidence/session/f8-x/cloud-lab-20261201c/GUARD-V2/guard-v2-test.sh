#!/bin/bash
# guard-v2-test.sh <f8x-guard.sh> : fake sysfs, no device. Cases from the device run of 2026-12-01.
set -u
G=$1; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mk() { mkdir -p "$T/th/thermal_zone$1"; echo "$2" > "$T/th/thermal_zone$1/type"; echo "$3" > "$T/th/thermal_zone$1/temp"; }
mk 0 cpu-hw-trip-0 95000; mk 1 cpu-0-0 41000; mk 2 battery 33500; mk 3 cpu-1-1 44000; mkdir -p "$T/j"
run() { (cd "$T/j"; J=$T/j F8X_THERMAL_ROOT=$T/th F8X_BATTERY_TEMP=$T/no-such-file bash -c ". '$G'; echo \"cpu=\$(cpu_temp_mc) bat=\$(bat_temp_dc) why=[\$(check_env)]\"" 2>&1); }
echo "1 trip zone 95000 + cpu 44000, battery node missing -> zone fallback; expect cpu=44000 bat=335 why=[]: $(run)"
echo 90000 > "$T/th/thermal_zone3/temp"
echo "2 RED real cpu zone at 90000; expect abort reason:                              $(run)"
echo 41000 > "$T/th/thermal_zone3/temp"; rm -rf "$T/th/thermal_zone2"
echo "3 RED battery node and zone both missing; expect unreadable abort:              $(run)"
