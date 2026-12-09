#!/usr/bin/env bash
# Feeds every case in f8-redline.cases.tsv to f8-redline.py; exit 1 on any mismatch.
# Agent/Workflow memory gate is checked below with a fake meminfo (F8_MEMINFO).
d=$(dirname "$0"); fail=0; n=0
while IFS=$'\t' read -r want tool val; do
  val=${val//\\n/$'\n'}
  [ -z "$want" ] && continue; n=$((n+1))
  case "$tool" in Bash|Monitor|mcp__terminal__run_in_terminal) j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{command:$v}}');;
                  *) j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{file_path:$v}}');; esac
  got=$(python3 -I -S "$d/f8-redline.py" <<<"$j" | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "$want" ] || { echo "MISMATCH want=$want got=$got [$tool] $val"; fail=1; }
done < "$d/f8-redline.cases.tsv"

t=$(mktemp)
for a in Agent Workflow; do for kb in 1000000:deny 1600000:allow; do
  echo "MemAvailable: ${kb%:*} kB" >"$t"; n=$((n+1))
  got=$(F8_MEMINFO=$t python3 -I -S "$d/f8-redline.py" <<<"{\"tool_name\":\"$a\",\"tool_input\":{\"prompt\":\"x\"}}" | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "${kb#*:}" ] || { echo "MISMATCH $a mem=${kb%:*} got=$got"; fail=1; }
done; done; rm -f "$t"
# tool:payload cwd:tool_input.cwd:want; an absolute tool_input.cwd of the terminal tool replaces the payload cwd
fr=/x/evidence/session/gate-a"-a1"/R3
for cw in "Bash:$fr::deny" "Bash:/usr/local/bin::ask" "Bash:/root/projects::allow" "Monitor:$fr::deny" \
          "mcp__terminal__run_in_terminal:/root/projects:$fr:deny" "mcp__terminal__run_in_terminal:$fr:/root/projects:allow" \
          "mcp__terminal__run_in_terminal:/root/projects:x/evidence/session/gate-a""-a1:allow"; do
  IFS=: read -r tool dir tcwd want <<<"$cw"; n=$((n+1))
  got=$(jq -cn --arg t "$tool" --arg c "$dir" --arg w "$tcwd" '{tool_name:$t,tool_input:({command:"echo x > verdict.json"}+(if $w == "" then {} else {cwd:$w} end)),cwd:$c}' | python3 -I -S "$d/f8-redline.py" | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "$want" ] || { echo "MISMATCH [$tool] cwd=$dir tool_input.cwd=$tcwd want=$want got=$got"; fail=1; }
done
n=$((n+1)); [ -z "$(echo 'not json' | python3 -I -S "$d/f8-redline.py")" ] || { echo "MISMATCH garbage input should fail open"; fail=1; }
echo "cases=$n fail=$fail"; exit $fail
