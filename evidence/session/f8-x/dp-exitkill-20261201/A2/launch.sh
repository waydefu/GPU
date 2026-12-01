#!/data/data/com.termux/files/usr/bin/bash
# Launcher (not a frozen pack file). User decisions 2026-12-01: battery temp via the 'battery' thermal zone (sidecar,
# m°C/100 -> d°C file); guard thermal root = mirror of /sys/class/thermal WITHOUT the constant 95 °C cpu-hw-trip-* zones.
J=/data/data/com.termux/files/home/f8x-dp-exitkill-20261201-A2
export PATH="$J/shim:$PATH"   # A2 harness correction, see FREEZE §E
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
F8X_THERMAL_ROOT="$J/thermal" F8X_BATTERY_TEMP="$J/bat_dC" F8X_FREEZE_SHA256=5546a3e6b0faa791501684e7cd91880e2af6d797cccbd84374b0f26115277713 bash "$J/dp-exitkill-run.sh" "$J"
rc=$?
kill "$SC" 2>/dev/null; echo "runner rc=$rc; sidecar $SC stopped"   # construction: our own sidecar only
exit $rc
