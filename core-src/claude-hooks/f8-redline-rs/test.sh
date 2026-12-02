#!/usr/bin/env bash
# Copy of ../f8-redline.test.sh, parametrised: HOOK (default: the Rust release binary) and
# CASES (default: ../f8-redline.cases.tsv). Exit 1 on any mismatch.
#   HOOK="python3 -I -S ../f8-redline.py" ./test.sh   runs the same cases against Python.
d=$(cd "$(dirname "$0")" && pwd)
HOOK=${HOOK:-$d/target/release/f8-redline}
CASES=${CASES:-$d/../f8-redline.cases.tsv}
# pyclass.rs tables and MAX_DEPTH (src/pyjson.rs) were taken from one CPython; another one may differ.
pyv=$(python3 -c 'import sys;print(sys.version.split()[0])')
genv=$(sed -n '1s/.* from Python \([^ ]*\) .*/\1/p' "$d/src/pyclass.rs")
[ "$pyv" = "$genv" ] || { echo "python3 is $pyv but src/pyclass.rs was generated from ${genv:-?}: regenerate with" \
  "'python3 -I tools/gen_pyclass.py > src/pyclass.rs', re-measure MAX_DEPTH in src/pyjson.rs, rebuild."; exit 1; }
ulimit -v 1500000  # a runaway hook must not push the phone into lmkd
fail=0; n=0
while IFS=$'\t' read -r want tool val; do
  val=${val//\\n/$'\n'}
  [ -z "$want" ] && continue; n=$((n+1))
  case "$tool" in Bash|Monitor|mcp__terminal__run_in_terminal) j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{command:$v}}');;
                  *) j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{file_path:$v}}');; esac
  got=$($HOOK <<<"$j" | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "$want" ] || { echo "MISMATCH want=$want got=$got [$tool] $val"; fail=1; }
done < "$CASES"

t=$(mktemp)
for a in Agent Workflow; do for kb in 1000000:deny 1600000:allow; do
  echo "MemAvailable: ${kb%:*} kB" >"$t"; n=$((n+1))
  got=$(F8_MEMINFO=$t $HOOK <<<"{\"tool_name\":\"$a\",\"tool_input\":{\"prompt\":\"x\"}}" | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "${kb#*:}" ] || { echo "MISMATCH $a mem=${kb%:*} got=$got"; fail=1; }
done; done; rm -f "$t"
# tool:payload cwd:tool_input.cwd:want; an absolute tool_input.cwd of the terminal tool replaces the payload cwd
fr=/x/evidence/session/gate-a"-a1"/R3
for cw in "Bash:$fr::deny" "Bash:/usr/local/bin::ask" "Bash:/root/projects::allow" "Monitor:$fr::deny" \
          "mcp__terminal__run_in_terminal:/root/projects:$fr:deny" "mcp__terminal__run_in_terminal:$fr:/root/projects:allow" \
          "mcp__terminal__run_in_terminal:/root/projects:x/evidence/session/gate-a""-a1:allow"; do
  IFS=: read -r tool dir tcwd want <<<"$cw"; n=$((n+1))
  got=$(jq -cn --arg t "$tool" --arg c "$dir" --arg w "$tcwd" '{tool_name:$t,tool_input:({command:"echo x > verdict.json"}+(if $w == "" then {} else {cwd:$w} end)),cwd:$c}' | $HOOK | jq -r '.hookSpecificOutput.permissionDecision // empty'); got=${got:-allow}
  [ "$got" = "$want" ] || { echo "MISMATCH [$tool] cwd=$dir tool_input.cwd=$tcwd want=$want got=$got"; fail=1; }
done
n=$((n+1)); [ -z "$(echo 'not json' | $HOOK)" ] || { echo "MISMATCH garbage input should fail open"; fail=1; }
echo "cases=$n fail=$fail"
# --client codex|hermes|agy: the reference runner, pointed at the same hook (it appends --client X)
HOOK=$HOOK bash "$d/../f8-redline.client-test.sh" || fail=1
exit $fail
