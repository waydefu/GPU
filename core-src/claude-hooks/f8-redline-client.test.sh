#!/usr/bin/env bash
# Offline test for f8-redline-client: the wrapper must pass verdicts on and fail closed when the guard breaks.
# A copy of the wrapper is pointed at fake judges; the real hook files are never used. Run: bash f8-redline-client.test.sh
d=$(cd "$(dirname "$0")" && pwd); t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; fail=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
# judge <name> <exit code> <stdout>: a fake that records its stdin, prints, exits
judge() { printf '#!/bin/sh\ncat > "%s/%s.in"\nprintf %%s %q\nexit %s\n' "$t" "$1" "$3" "$2" > "$t/$1"; chmod +x "$t/$1"; }
# wrap <binary path> <python script path>: a wrapper copy using them (python3 -I <script> runs the fake via a shim)
wrap() {
  sed -e "s|^b=.*|b=$1|" -e "s|^py=.*|py=$2|" "$d/f8-redline-client" > "$t/client"; chmod +x "$t/client"
}
mkdir -p "$t/bin"; printf '#!/bin/sh\nshift\nexec "$@"\n' > "$t/bin/python3"; chmod +x "$t/bin/python3"  # python3 -I X -> X
run() { out=$(printf '%s' "$2" | PATH="$t/bin:$PATH" "$t/client" "$1" 2>"$t/err"); rc=$?; }
IN='{"tool_name":"Bash","tool_input":{"command":"ls"}}'

judge rs-allow 0 ''; judge py-x 1 'PYTHON-RAN'; wrap "$t/rs-allow" "$t/py-x"
run codex "$IN"; ok "binary allow: exit 0, no output, Python not run" '[ $rc -eq 0 ] && [ -z "$out" ] && [ ! -e "$t/py-x.in" ]'
ok "binary got the input" '[ "$(cat "$t/rs-allow.in")" = "$IN" ]'

judge rs-block 2 '{"decision":"block"}'; wrap "$t/rs-block" "$t/py-x"
run hermes "$IN"; ok "binary hermes block passes through with exit 2" '[ $rc -eq 2 ] && [ "$out" = "{\"decision\":\"block\"}" ]'

judge rs-crash 139 'partial'; judge py-deny 0 '{"decision":"deny"}'; wrap "$t/rs-crash" "$t/py-deny"
run agy "$IN"; ok "binary crash: Python judges the same input" '[ $rc -eq 0 ] && [ "$out" = "{\"decision\":\"deny\"}" ] && [ "$(cat "$t/py-deny.in")" = "$IN" ]'
ok "crashed binary output is dropped" '[[ $out != *partial* ]]'

wrap "$t/missing" "$t/py-deny"; run agy "$IN"
ok "binary missing: Python judges" '[ "$out" = "{\"decision\":\"deny\"}" ]'

judge py-crash 1 'trace'
for c in codex agy hermes; do
  wrap "$t/rs-crash" "$t/py-crash"; run $c "$IN"
  case $c in
    codex) ok "both broken, codex: deny JSON, exit 0" '[ $rc -eq 0 ] && [ "$(jq -r .hookSpecificOutput.permissionDecision <<<"$out")" = deny ]' ;;
    agy) ok "both broken, agy: deny JSON, exit 0" '[ $rc -eq 0 ] && [ "$(jq -r .decision <<<"$out")" = deny ]' ;;
    hermes) ok "both broken, hermes: block JSON, exit 2" '[ $rc -eq 2 ] && [ "$(jq -r .decision <<<"$out")" = block ]' ;;
  esac
done
ok "both broken: reason names internal-error and goes to stderr" 'grep -q "\[internal-error\]" "$t/err" && [[ $(jq -r .reason <<<"$out") == *internal-error* ]]'

judge py-hang 124 ''; wrap "$t/missing" "$t/py-hang"; run codex "$IN"
ok "Python killed/timed out (124) with no binary: deny" '[ "$(jq -r .hookSpecificOutput.permissionDecision <<<"$out")" = deny ]'

printf '#!/bin/sh\ncat >/dev/null\nsleep 30\n' > "$t/rs-hang"; chmod +x "$t/rs-hang"; wrap "$t/rs-hang" "$t/py-crash"
s0=$SECONDS; run codex "$IN"; el=$((SECONDS-s0))
ok "hung binary: given up after 3 s, then deny (before the client's 10 s)" '[ $el -le 9 ] && [ "$(jq -r .hookSpecificOutput.permissionDecision <<<"$out")" = deny ]'
wrap "$t/rs-hang" "$t/py-deny"; run agy "$IN"
ok "hung binary: Python judges instead" '[ "$out" = "{\"decision\":\"deny\"}" ]'

# both judges run with F8_REDLINE_VIA=hook, whatever the caller had (their decision-log rows say via=hook)
printf '#!/bin/sh\ncat >/dev/null\nprintf %%s "$F8_REDLINE_VIA" > "%s/rs-via.env"\nexit 139\n' "$t" > "$t/rs-via"
printf '#!/bin/sh\ncat >/dev/null\nprintf %%s "$F8_REDLINE_VIA" > "%s/py-via.env"\nexit 0\n' "$t" > "$t/py-via"
chmod +x "$t/rs-via" "$t/py-via"; wrap "$t/rs-via" "$t/py-via"; F8_REDLINE_VIA= run codex "$IN"
ok "binary and Python both see F8_REDLINE_VIA=hook" '[ "$(cat "$t/rs-via.env")" = hook ] && [ "$(cat "$t/py-via.env")" = hook ]'

# red control: the pre-2026-12-10 wrapper let a crashed binary's exit code through (fail-open on Codex/AGY)
cat > "$t/old" <<EOF
#!/bin/sh
b=$t/rs-crash
if [ -x "\$b" ]; then
  "\$b" --client "\$1"; rc=\$?
  [ \$rc -ne 126 ] && [ \$rc -ne 127 ] && exit \$rc
fi
exit 0
EOF
chmod +x "$t/old"; out=$(printf '%s' "$IN" | "$t/old" agy); rc=$?
ok "red control: old wrapper returned the crash code (no verdict)" '[ $rc -eq 139 ] && [[ $out != *deny* ]]'

# the real wrapper with the real Python reference judges a protected path (end to end, no binary)
wrap "$t/missing" "$d/f8-redline.py"; export F8_REDLINE_LOG= F8_REDLINE_ALLOW_DIR=$t/allow
out=$(printf '%s' '{"tool_name":"Bash","tool_input":{"command":"rm -rf /root/.claude"}}' | "$t/client" codex 2>/dev/null)
ok "end to end with the Python reference: delete-root denied" '[ "$(jq -r .hookSpecificOutput.permissionDecision <<<"$out")" = deny ]'
# the same with a scratch decision log and no F8_REDLINE_VIA from the caller: the row says hook
out=$(printf '%s' '{"tool_name":"Bash","tool_input":{"command":"rm -rf /root/.claude"}}' | env -u F8_REDLINE_VIA F8_REDLINE_LOG="$t/d.jsonl" "$t/client" codex 2>/dev/null)
ok "end to end: the decision-log row says via=hook" '[ "$(jq -r .via "$t/d.jsonl")" = hook ] && [ "$(jq -r .id "$t/d.jsonl")" = delete-root ]'
exit $fail
