#!/bin/bash
# Offline test for f8-resource-sample.sh. Run: bash f8-resource-sample.test.sh
export F8_SAMPLE_SYNC=1 F8_BATTERY_CMD=/nonexistent; h=$(dirname "$0")/f8-resource-sample.sh; d=$(mktemp -d); trap 'rm -rf "$d"' EXIT; fail=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
mkdir -p "$d/tz/thermal_zone0" "$d/tz/thermal_zone1" "$d/tz/thermal_zone2" "$d/tz/thermal_zone3"
echo cpu-0-0-0 > "$d/tz/thermal_zone0/type"; echo 41000 > "$d/tz/thermal_zone0/temp"
echo cpu-hw-trip-0 > "$d/tz/thermal_zone1/type"; echo 95000 > "$d/tz/thermal_zone1/temp"
echo gpuss-0 > "$d/tz/thermal_zone2/type"; echo 39000 > "$d/tz/thermal_zone2/temp"
echo cpu-1-0-0 > "$d/tz/thermal_zone3/type"; echo 43500 > "$d/tz/thermal_zone3/temp"
o=$(echo '{"session_id":"abc-123","hook_event_name":"Stop","prompt":"x"}' | F8_LEDGER_DIR=$d/l F8_THERMAL_DIR=$d/tz "$h"); rc=$?
ok "prints nothing, exit 0" '[ -z "$o" ] && [ $rc -eq 0 ]'
ok "one valid JSON line" 'python3 -c "import json,sys;r=[json.loads(l) for l in open(sys.argv[1])];assert len(r)==1" "$d/l/resources.jsonl"'
ok "session and event parsed" 'grep -q "\"session\":\"abc-123\",\"event\":\"Stop\"" "$d/l/resources.jsonl"'
ok "cpu max skips hw-trip zone" 'grep -q "\"cpu_max_mc\":43500,\"gpu_max_mc\":39000" "$d/l/resources.jsonl"'
ok "battery is null" 'grep -q "\"battery\":null" "$d/l/resources.jsonl"'
echo 'not json' | F8_LEDGER_DIR=$d/l F8_THERMAL_DIR=$d/none "$h"
ok "unreadable values are null, not 0" 'tail -1 "$d/l/resources.jsonl" | grep -q "\"session\":null,\"event\":null,.*\"cpu_max_mc\":null,\"gpu_max_mc\":null"'
o=$(echo '{}' | F8_LEDGER_DIR=/proc/nope F8_THERMAL_DIR=$d/tz "$h" 2>&1); rc=$?
ok "unwritable dir still silent, exit 0" '[ -z "$o" ] && [ $rc -eq 0 ]'
n=$(wc -l < "$d/l/resources.jsonl"); echo '{"session_id":"bg","hook_event_name":"Stop"}' | F8_SAMPLE_SYNC= F8_LEDGER_DIR=$d/l F8_THERMAL_DIR=$d/tz "$h"
for i in 1 2 3 4 5 6 7 8 9 10; do grep -q '"bg"' "$d/l/resources.jsonl" && break; read -r -t 0.3 _ < <(:) ; done
ok "detached mode writes a sample too" 'grep -q "\"session\":\"bg\"" "$d/l/resources.jsonl"'
bat() { echo '{"session_id":"bt"}' | F8_BATTERY_CMD=$1 F8_LEDGER_DIR=$d/b F8_THERMAL_DIR=$d/none "$h"; tail -1 "$d/b/resources.jsonl"; }
printf '#!/bin/bash\necho "{"\necho "  \\"percentage\\": 92,"\necho "}"\n' > "$d/ok"; printf '#!/bin/bash\necho garbage\n' > "$d/junk"; printf '#!/bin/bash\nsleep 10\n' > "$d/hang"; chmod +x "$d/ok" "$d/junk" "$d/hang"
ok "battery percentage parsed" 'bat "$d/ok" | grep -q "\"battery\":92,"'
ok "missing battery command is null" 'bat "$d/missing" | grep -q "\"battery\":null,"'
ok "garbage battery output is null" 'bat "$d/junk" | grep -q "\"battery\":null,"'
t0=$SECONDS; r=$(bat "$d/hang"); el=$((SECONDS-t0))
ok "hung battery command returns within ~3 s as null" '[ $el -le 4 ] && [[ $r == *"\"battery\":null,"* ]]'
ev() { echo "$1" | F8_LEDGER_DIR=$d/e F8_THERMAL_DIR=$d/none "$h"; tail -1 "$d/e/resources.jsonl"; }
ok "subagent start: agent type and id" 'ev "{\"session_id\":\"s1\",\"hook_event_name\":\"SubagentStart\",\"agent_id\":\"a1b2\",\"agent_type\":\"f8-scout\"}" | grep -q "\"agent_type\":\"f8-scout\",\"agent_id\":\"a1b2\",\"detail\":null}"'
ok "subagent stop: agent type and id" 'ev "{\"hook_event_name\":\"SubagentStop\",\"agent_id\":\"z9\",\"agent_type\":\"general-purpose\",\"last_assistant_message\":\"x\"}" | grep -q "\"event\":\"SubagentStop\",.*\"agent_type\":\"general-purpose\",\"agent_id\":\"z9\""'
ok "stop failure: error as detail" 'ev "{\"hook_event_name\":\"StopFailure\",\"error\":\"rate_limit\"}" | grep -q "\"agent_type\":null,\"agent_id\":null,\"detail\":\"rate_limit\"}"'
ok "permission denied: tool name, never the reason" 'ev "{\"hook_event_name\":\"PermissionDenied\",\"tool_name\":\"mcp__x__y\",\"reason\":\"secret words\"}" | grep -q "\"detail\":\"mcp__x__y\"}" && ! grep -q secret "$d/e/resources.jsonl"'
ok "notification: type, never the message" 'ev "{\"hook_event_name\":\"Notification\",\"message\":\"hello there\",\"notification_type\":\"permission_prompt\"}" | grep -q "\"detail\":\"permission_prompt\"}" && ! grep -q "hello there" "$d/e/resources.jsonl"'
ok "non-identifier value stays null" 'ev "{\"hook_event_name\":\"StopFailure\",\"error\":\"a b\\\"c\"}" | grep -q "\"detail\":null}"'
ok "agent fields only on subagent events" 'ev "{\"hook_event_name\":\"Stop\",\"agent_type\":\"f8-scout\"}" | grep -q "\"agent_type\":null"'
ok "every line still valid JSON" 'python3 -c "import json,sys;[json.loads(l) for l in open(sys.argv[1])]" "$d/e/resources.jsonl"'
exit $fail
