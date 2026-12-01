#!/data/data/com.termux/files/usr/bin/bash
# Launcher (not a frozen pack file). User decisions 2026-12-01: battery temp via the 'battery' thermal zone (sidecar,
# m°C/100 -> d°C file); guard thermal root = mirror of /sys/class/thermal WITHOUT the constant 95 °C cpu-hw-trip-* zones.
J=/data/data/com.termux/files/home/f8x-dp-exitkill-20261201-A1
Z=; mkdir -p "$J/thermal"; rm -f "$J"/thermal/thermal_zone*
for z in /sys/class/thermal/thermal_zone*; do n=$(cat "$z/type" 2>/dev/null)
  case "$n" in battery) Z=$z;; cpu-hw-trip-*) echo "excluded $(basename $z) $n";; cpu*|*cpuss*|*cpu-*) ln -s "$z" "$J/thermal/$(basename $z)";; esac; done
echo "thermal mirror zones: $(ls "$J/thermal" | wc -l)"
[ -n "$Z" ] || { echo "no battery thermal zone"; exit 8; }
bat() { local t; read -r t < "$Z/temp" && echo $((t/100)); }
bat > "$J/bat_dC" || exit 8
( while :; do v=$(bat) && echo "$v" > "$J/bat_dC.tmp" && mv -f "$J/bat_dC.tmp" "$J/bat_dC"; sleep 1; done ) &
SC=$!
echo "sidecar pid=$SC zone=$Z bat_dC=$(cat "$J/bat_dC")"
F8X_THERMAL_ROOT="$J/thermal" F8X_BATTERY_TEMP="$J/bat_dC" F8X_FREEZE_SHA256=4c6d98957a486e71e22d3623819fd9cf1a1f2af3f6b5bafbfdb466780e53dfe5 bash "$J/dp-exitkill-run.sh" "$J"
rc=$?
kill "$SC" 2>/dev/null; echo "runner rc=$rc; sidecar $SC stopped"   # construction: our own sidecar only
exit $rc
