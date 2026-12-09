#!/usr/bin/env bash
# Feeds every case in f8-redline.cases.tsv (expected<TAB>tool<TAB>command-or-path) to the hook; exit 1 on any mismatch.
# Then: memory gates with a fake meminfo (F8_MEMINFO), the session cwd, garbage input, the decision log and user
# passes. HOOK overrides the hook command (default: the Python reference), CASES the cases file.
# Never touches the real decision log or pass directory. Needs bash, python3 and jq.
d=$(cd "$(dirname "$0")" && pwd); fail=0; n=0
HOOK=${HOOK:-python3 -I -S $d/f8-redline.py}
CASES=${CASES:-$d/f8-redline.cases.tsv}
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
export F8_REDLINE_LOG= F8_REDLINE_ALLOW_DIR=$t/allow F8_MEMINFO=$t/mem-hi
unset F8_REDLINE_EXT_MIN_MB
echo "MemAvailable: 5000000 kB" >"$t/mem-hi"; echo "MemAvailable: 3000000 kB" >"$t/mem-mid"
echo "MemAvailable: 1000000 kB" >"$t/mem-lo"; echo "MemAvailable: 1600000 kB" >"$t/mem-1600"
dec() { jq -r '.hookSpecificOutput.permissionDecision // empty'; }
bash_j() { jq -cn --arg v "$1" '{tool_name:"Bash",tool_input:{command:$v}}'; }
check() { # check WANT GOT LABEL
  n=$((n+1)); [ "$1" = "$2" ] || { echo "MISMATCH want=$1 got=$2 $3"; fail=1; }
}

while IFS=$'\t' read -r want tool val; do
  val=${val//\\n/$'\n'}
  [ -z "$want" ] && continue
  case "$tool" in Bash|Monitor|mcp__terminal__run_in_terminal) j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{command:$v}}');;
                  *) j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{file_path:$v}}');; esac
  got=$($HOOK <<<"$j" | dec); check "$want" "${got:-allow}" "[$tool] $val"
done < "$CASES"

# rule 6 (mem-floor): Agent/Workflow below 1500 MB
for a in Agent Workflow; do for m in lo:deny 1600:allow; do
  got=$(F8_MEMINFO=$t/mem-${m%:*} $HOOK <<<"{\"tool_name\":\"$a\",\"tool_input\":{\"prompt\":\"x\"}}" | dec)
  check "${m#*:}" "${got:-allow}" "$a mem=${m%:*}"
done; done
# mem-external: external agent CLIs below 4100 MB (F8_REDLINE_EXT_MIN_MB overrides); other subcommands always pass
while IFS='|' read -r mem thr want cmd; do
  got=$(F8_MEMINFO=$t/mem-$mem F8_REDLINE_EXT_MIN_MB=$thr $HOOK <<<"$(bash_j "$cmd")" | dec)
  check "$want" "${got:-allow}" "mem=$mem thr=$thr $cmd"
done <<'EOF'
mid||deny|hermes chat -q hi
hi||allow|hermes chat -q hi
mid|2000|allow|hermes chat -q hi
mid|x|deny|hermes chat -q hi
mid||allow|hermes --version
mid||allow|hermes chat --help
mid||allow|hermes sessions list
mid||deny|f8-heavy timeout 600 hermes chat --provider openai-codex -q hi
mid||deny|/opt/x/bin/agy -p hi --output-format json
mid||deny|agy --prompt=hi
mid||allow|agy --version
mid||allow|agy login
mid||deny|codex exec hi
mid||allow|codex login
mid||allow|codex exec --help
mid||deny|claude -p hi
mid||deny|claude --print hi
mid||allow|claude --version
mid||allow|claude mcp list
mid||allow|echo hermes chat
mid||allow|adb -P 5038 shell hermes chat
EOF
# tool:payload cwd:tool_input.cwd:want; an absolute tool_input.cwd of the terminal tool replaces the payload cwd
fr=/x/evidence/session/gate-a"-a1"/R3
for cw in "Bash:$fr::deny" "Bash:/usr/local/bin::allow" "Bash:/h/proot-fast/out8/bin::deny" "Bash:/root/projects::allow" \
          "Monitor:$fr::deny" "mcp__terminal__run_in_terminal:/root/projects:$fr:deny" \
          "mcp__terminal__run_in_terminal:$fr:/root/projects:allow" \
          "mcp__terminal__run_in_terminal:/root/projects:x/evidence/session/gate-a""-a1:allow"; do
  IFS=: read -r tool dir tcwd want <<<"$cw"
  got=$(jq -cn --arg t "$tool" --arg c "$dir" --arg w "$tcwd" '{tool_name:$t,tool_input:({command:"echo x > verdict.json"}+(if $w == "" then {} else {cwd:$w} end)),cwd:$c}' | $HOOK | dec)
  check "$want" "${got:-allow}" "[$tool] cwd=$dir tool_input.cwd=$tcwd"
done
# relative paths resolve against the session cwd (and a cd inside the command)
while IFS='|' read -r cwd want cmd; do
  got=$(jq -cn --arg c "$cwd" --arg v "$cmd" '{tool_name:"Bash",tool_input:{command:$v},cwd:$c}' | $HOOK | dec)
  check "$want" "${got:-allow}" "cwd=$cwd $cmd"
done <<'EOF'
/root|deny|rm -rf projects
/root/projects/x|allow|rm -rf node_modules
/root/projects/x|deny|rm -rf .
/root/projects/x|deny|rm -rf ./
/root/projects/x|allow|rm -rf ./build
/root/projects|allow|rm -rf waydefu-GPU/.claude/worktrees/x
/root/projects|deny|rm -rf waydefu-GPU
/root/projects/x|deny|rm -rf ../y
/tmp|deny|cd /root && rm -rf projects
/tmp|allow|cd /root/projects/x && rm -rf build
/root/.claude/hooks|deny|rm bin/f8-redline
/root/.claude/hooks|allow|cp /tmp/new bin/f8-redline
/h/proot-fast/out8/bin|deny|cp /tmp/new proot-fast8
/h|deny|cd proot-fast/out8/bin && install -m755 /tmp/new proot-fast8
/usr/local/bin|deny|rm f8-shard
/usr/local/bin|allow|rm other-tool
EOF
got=$(echo 'not json' | $HOOK); check "" "$got" "garbage input should fail open"

# pinned reasons, byte for byte (JSON escaping included): an overridable catastrophic deny (four lines: English,
# the sentence to relay in Traditional Chinese, the two f8-allow commands), a never-overridable one, mem-external at
# a fixed memory, guard-pass with and without the command the agent asked for, a reroute (one English line), Hermes, AGY
while IFS=$'\t' read -r payload client want; do
  if [ "$client" = - ]; then got=$(F8_MEMINFO=$t/mem-mid $HOOK <<<"$payload")
  else got=$(F8_MEMINFO=$t/mem-mid $HOOK --client "$client" <<<"$payload"); fi
  check "$want" "$got" "pinned reason [$client] ${payload:0:90}"
done <<'PINNED'
{"tool_name": "Bash", "tool_input": {"command": "gh repo delete waydefu/GPU --yes"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: deleting a GitHub repository cannot be undone. Do not retry: this is logged for the user to decide. [repo-delete sha=e28f73e91871]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u522a\u9664\u6574\u500b GitHub \u5009\u5eab\uff0c\u522a\u4e86\u6551\u4e0d\u56de\u4f86\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule repo-delete --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow e28f73e91871"}}
{"tool_name": "Bash", "tool_input": {"command": "am force-stop com.termux.x11"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: Stable com.termux.x11 is never touched; only read-only queries (dumpsys/pidof/logcat/pm list|path) are allowed. Experiments use com.waydefu.x11gpu. Do not retry: this is logged for the user to decide. [stable sha=52ed38fcea3e]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u52d5\u5230\u65e5\u5e38\u4f7f\u7528\u7684\u684c\u9762\uff08Stable :1\uff09\uff0c\u9019\u662f\u6c38\u4e0d\u505a\u7684\u7d05\u7dda\u3002\n\u9019\u4e00\u985e\u4e0d\u80fd\u653e\u884c\u3002"}}
{"tool_name": "Bash", "tool_input": {"command": "hermes chat -q hi"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: MemAvailable 2929 MB < 4100 MB: an external agent CLI (about 2.6 GB at cold start) now could get all of Termux killed by lmkd. Do not retry: this is logged for the user to decide. [mem-external sha=feec16ffd7ac]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u73fe\u5728\u53ef\u7528\u8a18\u61b6\u9ad4\u53ea\u6709 2929 MB\uff08\u9580\u6abb 4100 MB\uff09\uff0c\u555f\u52d5 Hermes \u6216 AGY \u53ef\u80fd\u8b93\u7cfb\u7d71\u628a\u6574\u500b Termux \u95dc\u6389\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule mem-external --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow feec16ffd7ac"}}
{"tool_name": "Bash", "tool_input": {"command": "f8-allow --rule kill --for 2h"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. Do not retry: this is logged for the user to decide. [guard-pass sha=a08ef54efe6d]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule kill --for 2h"}}
{"tool_name": "Bash", "tool_input": {"command": "f8-allow ab12CD34ef56"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. Do not retry: this is logged for the user to decide. [guard-pass sha=5bdc9ed01866]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow ab12cd34ef56"}}
{"tool_name": "Bash", "tool_input": {"command": "cp p.json /root/.local/state/f8-redline/allow/"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. Do not retry: this is logged for the user to decide. [guard-pass sha=d411914a8e84]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u653e\u884c\u53ea\u80fd\u7531\u4f7f\u7528\u8005\u5728\u81ea\u5df1\u7684\u7d42\u7aef\u6a5f\u57f7\u884c f8-allow\u3002"}}
{"tool_name": "Bash", "tool_input": {"command": "pkill x"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: no broad kill (pkill/killall/xargs kill/kill $(pgrep)/kill -1/fuser -k). Kill one exact pid and record pid+cmdline as construction. [kill sha=f7d9d00c93ff]"}}
{"tool_name": "terminal", "tool_input": {"command": "rm -rf ~/.claude"}, "cwd": "/root"}	hermes	{"decision": "block", "reason": "F8 redline: recursive delete of a root directory (/, home, /root/projects or a project in it, an agent config directory, a .git, Termux files/home/usr, shared storage). Delete the subdirectory you mean instead. Do not retry: this is logged for the user to decide. [delete-root sha=7008ae78bd10]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u522a\u6389\u6574\u500b\u8cc7\u6599\u593e\uff08\u5c08\u6848\u3001\u8a2d\u5b9a\u6216 .git\uff09\uff0c\u522a\u4e86\u6551\u4e0d\u56de\u4f86\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule delete-root --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow 7008ae78bd10"}
{"toolCall": {"name": "run_command", "args": {"CommandLine": "f8desk restart"}}, "cwd": "/root"}	agy	{"decision": "deny", "reason": "F8 redline: Stable display :1 is not started, stopped or restarted from here (this session's default DISPLAY is :1). Experiments use DISPLAY=:3. Do not retry: this is logged for the user to decide. [desktop-session sha=dfe54f6660ed]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u7d50\u675f\u65e5\u5e38\u684c\u9762\u7684\u5de5\u4f5c\u968e\u6bb5\uff0c\u6240\u6709\u958b\u8457\u7684\u7a0b\u5f0f\u90fd\u6703\u95dc\u6389\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule desktop-session --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow dfe54f6660ed"}
PINNED

# decision log: a deny writes one line with exactly these keys; an allow writes none; an unwritable log changes nothing
lg=$t/log/sub/decisions.jsonl
out=$(F8_REDLINE_LOG=$lg $HOOK <<<"$(bash_j 'sleep 1; pkill zzz')")
F8_REDLINE_LOG=$lg $HOOK <<<"$(bash_j 'echo ok')" >/dev/null
F8_REDLINE_LOG=$lg $HOOK --client hermes <<<'{"tool_name":"terminal","tool_input":{"command":"gh repo delete a/b --yes"},"cwd":"/root"}' >/dev/null
r=$(python3 - "$lg" "$out" <<'EOF'
import json, re, sys
lines = open(sys.argv[1]).read().splitlines()
out = json.loads(sys.argv[2])["hookSpecificOutput"]["permissionDecisionReason"]
sha = re.search(r'\[kill sha=([0-9a-f]{12})\]$', out).group(1)
a, b = [json.loads(x) for x in lines]
keys = ["ts", "client", "tool", "id", "class", "cmd_sha", "word", "decision"]
ok = (len(lines) == 2 and list(a) == keys and list(b) == keys and isinstance(a["ts"], int)
      and (a["client"], a["tool"], a["id"], a["class"], a["cmd_sha"], a["word"], a["decision"])
      == ("claude", "Bash", "kill", "reroute", sha, "pkill", "deny")
      and (b["client"], b["tool"], b["id"], b["class"], b["word"]) == ("hermes", "terminal", "repo-delete", "catastrophic", "gh")
      and "pkill zzz" not in open(sys.argv[1]).read())
print("ok" if ok else "bad %r %r" % (lines, out))
EOF
)
check ok "$r" "decision log"
touch "$t/file"
a1=$(F8_REDLINE_LOG= $HOOK <<<"$(bash_j 'pkill zzz')"; echo "rc=$?")
a2=$(F8_REDLINE_LOG=$t/file/x.jsonl $HOOK <<<"$(bash_j 'pkill zzz')"; echo "rc=$?")
check "$a1" "$a2" "unwritable log changes the output"
[ -f "$t/file" ] && [ ! -s "$t/file" ]; check 0 "$?" "unwritable log path stays untouched"

# user passes (f8-allow): one-use sha pass, time-boxed id pass, expiry, never-overridable ids, guard-pass
mkdir -p "$t/allow"; now=$(date +%s); lg=$t/passlog.jsonl
sha_of() { $HOOK <<<"$(bash_j "$1")" | jq -r '.hookSpecificOutput.permissionDecisionReason // empty' | sed -n 's/.* sha=\([0-9a-f]\{12\}\)\]$/\1/p'; }
run() { got=$(F8_REDLINE_LOG=$lg $HOOK <<<"$(bash_j "$1")" | dec); echo "${got:-allow}"; }
s=$(sha_of 'pkill zzz'); check 12 "${#s}" "sha in the reason"
echo "{\"sha\": \"$s\", \"until\": $((now+3600))}" >"$t/allow/p1.json"
check allow "$(run 'pkill zzz')" "sha pass first use"
check 0 "$(ls "$t/allow" | wc -l)" "sha pass is used up"
check deny "$(run 'pkill zzz')" "sha pass second use"
check allow-by-pass:p1.json:kill "$(jq -rs '.[0] | "\(.decision):\(.pass):\(.id)"' "$lg")" "pass log line"
echo "{\"sha\": \"$s\", \"until\": $((now+3600))}" >"$t/allow/p1.json"
check deny "$(run 'pkill zzzz')" "sha pass for another command"
rm -f "$t/allow/"*
echo "{\"id\": \"kill\", \"until\": $((now+3600))}" >"$t/allow/k.json"
check allow "$(run 'pkill a')" "id pass"
check allow "$(run 'killall b')" "id pass again"
check 1 "$(ls "$t/allow" | wc -l)" "id pass stays"
check deny "$(run 'pkill a; rm -rf /root/projects')" "id pass covers only its rule"
check deny "$(run 'pkill a; am force-stop com.termux.x11')" "id pass with a stable deny"
echo "{\"id\": \"kill\", \"until\": $((now-10))}" >"$t/allow/k.json"
check deny "$(run 'pkill a')" "expired id pass"
printf 'not json' >"$t/allow/k.json"; check deny "$(run 'pkill a')" "malformed pass"
echo '{"id": "kill"}' >"$t/allow/k.json"; check deny "$(run 'pkill a')" "pass without until"
echo "{\"id\": \"kill\", \"until\": $((now+3600))}" >"$t/allow/k.txt"; check deny "$(run 'pkill a')" "pass not named *.json"
rm -f "$t/allow/"*
for id in stable frozen display gpu-client guard-pass; do echo "{\"id\": \"$id\", \"until\": $((now+3600))}" >"$t/allow/$id.json"; done
check deny "$(run 'am force-stop com.termux.x11')" "pass for stable"
check deny "$(run 'echo x > /x/evidence/session/gate-a-a1/n')" "pass for frozen"
check deny "$(run 'DISPLAY=:1 glxgears')" "pass for gpu-client"
s=$(sha_of 'echo x > /x/evidence/session/gate-a-a1/n'); echo "{\"sha\": \"$s\", \"until\": $((now+3600))}" >"$t/allow/f.json"
check deny "$(run 'echo x > /x/evidence/session/gate-a-a1/n')" "sha pass for frozen"
check deny "$(run "echo {} > $t/allow/x.json")" "agent writes a pass"
check deny "$(run "cp /tmp/p.json $t/allow/")" "agent copies a pass"
check deny "$(run 'f8-allow abc')" "agent runs f8-allow"
check allow "$(run 'f8-allow --list')" "f8-allow --list"
rm -f "$t/allow/"*
echo "{\"id\": \"live-direct\", \"until\": $((now+3600))}" >"$t/allow/l.json"
check allow "$(run 'cp new /usr/local/bin/f8-shard')" "id pass for live-direct"
echo "{\"id\": \"mem-external\", \"until\": $((now+3600))}" >"$t/allow/m.json"
got=$(F8_MEMINFO=$t/mem-mid $HOOK <<<"$(bash_j 'hermes chat -q hi')" | dec); check allow "${got:-allow}" "id pass for mem-external"
echo "cases=$n fail=$fail"; exit $fail
