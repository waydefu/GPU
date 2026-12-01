#!/usr/bin/env bash
# Feeds every case in f8-redline.cases.tsv to f8-redline.py; exit 1 on any mismatch.
# Agent memory gate is checked below with a fake meminfo (F8_MEMINFO).
d=$(dirname "$0"); fail=0; n=0
while IFS=$'\t' read -r want tool val; do
  val=${val//\\n/$'\n'}
  [ -z "$want" ] && continue; n=$((n+1))
  case "$tool" in Bash) j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{command:$v}}');;
                  *)    j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{file_path:$v}}');; esac
  got=$(python3 -I -S "$d/f8-redline.py" <<<"$j" | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "$want" ] || { echo "MISMATCH want=$want got=$got [$tool] $val"; fail=1; }
done < "$d/f8-redline.cases.tsv"

t=$(mktemp); a='{"tool_name":"Agent","tool_input":{"prompt":"x"}}'
for kb in 1000000:deny 1600000:allow; do
  echo "MemAvailable: ${kb%:*} kB" >"$t"; n=$((n+1))
  got=$(F8_MEMINFO=$t python3 -I -S "$d/f8-redline.py" <<<"$a" | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "${kb#*:}" ] || { echo "MISMATCH agent mem=${kb%:*} got=$got"; fail=1; }
done; rm -f "$t"
for cw in "frozen:/x/evidence/session/gate-a""-a1/R3:deny" "live:/usr/local/bin:ask" "plain:/root/projects:allow"; do
  IFS=: read -r _ dir want <<<"$cw"; n=$((n+1))
  got=$(jq -cn --arg c "$dir" '{tool_name:"Bash",tool_input:{command:"echo x > verdict.json"},cwd:$c}' | python3 -I -S "$d/f8-redline.py" | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "$want" ] || { echo "MISMATCH cwd=$dir want=$want got=$got"; fail=1; }
done
n=$((n+1)); [ -z "$(echo 'not json' | python3 -I -S "$d/f8-redline.py")" ] || { echo "MISMATCH garbage input should fail open"; fail=1; }
echo "cases=$n fail=$fail"; exit $fail
