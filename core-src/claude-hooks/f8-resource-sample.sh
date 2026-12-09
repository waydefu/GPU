#!/bin/bash
# Claude Code hook (UserPromptSubmit, Stop, SubagentStart, SubagentStop, StopFailure, PermissionDenied, Notification):
# append one resource sample per event for the task ledger. Subagent events add agent_type and agent_id; StopFailure adds
# its error, PermissionDenied the tool name, Notification its type (as "detail"). Free text (prompts, reasons, messages)
# is never written.
# Prints nothing (UserPromptSubmit stdout would enter the model's context) and always exits 0.
# Bash builtins only, except `timeout` for the battery command (skipped when that command is absent).
# Unreadable values are written as null, never 0. Battery comes from termux-battery-status (3 s cap); null if missing, hung or unparsable.
out=${F8_LEDGER_DIR:-/root/.local/share/f8-ledger}/resources.jsonl
tz=${F8_THERMAL_DIR:-/sys/class/thermal}
IFS= read -r -d '' -t 1 in || true
sid=null ev=null
[[ $in =~ \"session_id\"[[:space:]]*:[[:space:]]*\"([A-Za-z0-9_-]+)\" ]] && sid="\"${BASH_REMATCH[1]}\""
[[ $in =~ \"hook_event_name\"[[:space:]]*:[[:space:]]*\"([A-Za-z]+)\" ]] && ev="\"${BASH_REMATCH[1]}\""
# Only identifier-shaped values are copied; anything else stays null.
field() { [[ $in =~ \"$1\"[[:space:]]*:[[:space:]]*\"([A-Za-z0-9_.:-]{1,128})\" ]] && printf '"%s"' "${BASH_REMATCH[1]}" || printf null; }
atype=null aid=null detail=null
case $ev in
  '"SubagentStart"'|'"SubagentStop"') atype=$(field agent_type); aid=$(field agent_id) ;;
  '"StopFailure"') detail=$(field error) ;;
  '"PermissionDenied"') detail=$(field tool_name) ;;
  '"Notification"') detail=$(field notification_type) ;;
esac
sample() {
  mem=null
  while read -r k v _; do [[ $k == MemAvailable: && $v =~ ^[0-9]+$ ]] && { mem=$v; break; }; done 2>/dev/null < /proc/meminfo
  cpu=null gpu=null
  for z in "$tz"/thermal_zone*; do
    { read -r ty < "$z/type" && read -r t < "$z/temp"; } 2>/dev/null || continue
    [[ $t =~ ^[0-9]+$ ]] || continue
    case $ty in
      cpu-hw-trip*) ;;
      cpu*) [[ $cpu == null || $t -gt $cpu ]] && cpu=$t ;;
      gpuss*) [[ $gpu == null || $t -gt $gpu ]] && gpu=$t ;;
    esac
  done
  load=null
  { read -r l _ < /proc/loadavg; } 2>/dev/null && [[ $l =~ ^[0-9.]+$ ]] && load=$l
  bat=null
  bcmd=${F8_BATTERY_CMD:-/data/data/com.termux/files/usr/bin/termux-battery-status}
  if [[ -x $bcmd ]]; then
    bo=$(timeout 3 "$bcmd" 2>/dev/null < /dev/null)
    [[ $bo =~ \"percentage\"[[:space:]]*:[[:space:]]*([0-9]+) ]] && bat=${BASH_REMATCH[1]}
  fi
  printf -v now '%(%s)T' -1
  { [[ -d ${out%/*} ]] || mkdir -p "${out%/*}"; } 2>/dev/null
  printf '{"ts":%s,"session":%s,"event":%s,"mem_available_kb":%s,"cpu_max_mc":%s,"gpu_max_mc":%s,"loadavg1":%s,"battery":%s,"agent_type":%s,"agent_id":%s,"detail":%s}\n' \
    "$now" "$sid" "$ev" "$mem" "$cpu" "$gpu" "$load" "$bat" "$atype" "$aid" "$detail" >> "$out" 2>/dev/null
}
# Reading 96 thermal zones takes ~240 ms under PRoot: do it detached so the hook returns in ~50 ms.
# F8_SAMPLE_SYNC=1 (tests) samples in the foreground.
if [[ -n ${F8_SAMPLE_SYNC:-} ]]; then sample > /dev/null 2>&1; else ( sample & ) < /dev/null > /dev/null 2>&1; fi
exit 0
