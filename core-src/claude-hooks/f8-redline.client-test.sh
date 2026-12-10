#!/usr/bin/env bash
# Feeds f8-redline.client-cases.tsv (expected<TAB>client<TAB>raw stdin, one JSON line) to the hook in --client mode.
# expected: codex allow|deny; hermes allow|block (block must exit 2); agy allow|deny. HOOK overrides the command.
# Never touches the real decision log or pass directory; memory is faked high (the mem-external cases are in f8-redline.test.sh).
d=$(dirname "$0"); fail=0; n=0; HOOK=${HOOK:-python3 -I -S $d/f8-redline.py}
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; echo "MemAvailable: 5000000 kB" >"$t/mem"
export F8_REDLINE_LOG= F8_REDLINE_ALLOW_DIR=$t/allow F8_MEMINFO=$t/mem F8_HEAVY_LOCK=$t/no-lock
while IFS=$'\t' read -r want client raw; do
  [ -z "$want" ] && continue; n=$((n+1))
  out=$(printf "%s" "$raw" | $HOOK --client "$client"); rc=$?
  case $client in
    codex) got=$(jq -r '.hookSpecificOutput.permissionDecision // empty' <<<"$out" 2>/dev/null);;
    hermes) got=$(jq -r '.decision // empty' <<<"$out" 2>/dev/null); [ "$got" = block ] && [ $rc -ne 2 ] && got="block-rc$rc";;
    agy) got=$(jq -r '.decision // empty' <<<"$out" 2>/dev/null);;
    *) got=$(jq -r '.hookSpecificOutput.permissionDecision // empty' <<<"$out" 2>/dev/null); [ "$got" = deny ] && [ $rc -ne 2 ] && got="deny-rc$rc";;
  esac
  got=${got:-allow}; [ "$got" = allow ] && [ $rc -ne 0 ] && got="allow-rc$rc"
  [ "$got" = "$want" ] || { echo "MISMATCH want=$want got=$got [$client] ${raw:0:120}"; fail=1; }
done < "$d/f8-redline.client-cases.tsv"
echo "client-cases=$n fail=$fail"; exit $fail
