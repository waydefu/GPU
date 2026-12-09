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
mid||deny|codex -m gpt-6 exec hi
mid||deny|codex --full-auto exec hi
mid||allow|codex -m gpt-6 login
mid||deny|hermes --provider openai-codex chat -q hi
mid||allow|hermes --provider openai-codex sessions list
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
/tmp|allow|rm -rf .git
/root/projects/x|deny|rm -rf .git
EOF
# rule ids (cwd|allow or the id|command): self-granted passes (rule 16) and glob cleanups (rule 12), both directions
id_of() { local o; o=$(cat); [ -n "$o" ] || { echo allow; return; }; jq -r '.hookSpecificOutput.permissionDecisionReason' <<<"$o" | head -1 | sed 's/.*\[\([a-z-]*\) sha=[0-9a-f]\{12\}\]$/\1/'; }
while IFS='|' read -r cwd want cmd; do
  got=$(jq -cn --arg c "$cwd" --arg v "$cmd" '{tool_name:"Bash",tool_input:{command:$v},cwd:$c}' | $HOOK | id_of)
  check "$want" "$got" "id cwd=$cwd $cmd"
done <<'EOF'
/root/projects/waydefu-GPU|guard-pass|python3 ~/.local/bin/f8-allow --rule delete-root
/root/projects/waydefu-GPU|guard-pass|python3 /root/.local/bin/f8-allow --rule delete-root
/root/projects/waydefu-GPU|guard-pass|"$(which f8-allow)" --rule delete-root
/root/projects/waydefu-GPU|guard-pass|$(command -v f8-allow) --rule delete-root
/root/projects/waydefu-GPU|guard-pass|python3 -c 'open("/root/.local/state/f8-redline/allow/x.json","w").write("{}")'
/root/projects/waydefu-GPU|guard-pass|cp -r /tmp/x/allow ~/.local/state/f8-redline/
/root/projects/waydefu-GPU|guard-pass|mv /tmp/x/allow ~/.local/state/f8-redline/
/root/projects/waydefu-GPU|guard-pass|rsync -a /tmp/x/ ~/.local/state/f8-redline/
/root/projects/waydefu-GPU|guard-pass|ln -s /tmp/x/allow ~/.local/state/f8-redline/
/root/projects/waydefu-GPU|guard-pass|ln -s ~/.local/state/f8-redline/allow /tmp/a
/root/projects/waydefu-GPU|guard-pass|tar -xf p.tar -C ~/.local/state/f8-redline/allow
/root/projects/waydefu-GPU|guard-pass|unzip p.zip -d ~/.local/state/f8-redline/allow
/root/projects/waydefu-GPU|guard-pass|perl -pi -e s/1/2/ ~/.local/state/f8-redline/allow/rule-x.json
/root/projects/waydefu-GPU|guard-pass|curl -o ~/.local/state/f8-redline/allow/x.json http://x
/root/projects/waydefu-GPU|guard-pass|git clone /tmp/r ~/.local/state/f8-redline/allow
/root/projects/waydefu-GPU|guard-pass|python3 core-src/claude-hooks/f8-allow --rule delete-root
/root/projects/waydefu-GPU|allow|ls ~/.local/state/f8-redline/allow
/root/projects/waydefu-GPU|allow|cat ~/.local/state/f8-redline/decisions.jsonl
/root/projects/waydefu-GPU|allow|f8-allow --list
/root/projects/waydefu-GPU|allow|f8-allow -h
/root/projects/waydefu-GPU|allow|git add core-src/claude-hooks/f8-allow
/root/projects/waydefu-GPU|allow|cat core-src/claude-hooks/f8-allow
/root/projects/waydefu-GPU/core-src/claude-hooks|allow|head ./f8-allow
/root/.local/state/f8-redline/allow|guard-pass|touch x.json
/root/projects/waydefu-GPU|allow|which f8-allow
/root/projects/waydefu-GPU|allow|grep f8-allow README.md
/root/projects/waydefu-GPU|allow|echo f8-allow
/root/projects/waydefu-GPU|allow|git commit -m "f8-allow: x" core-src/claude-hooks/f8-allow
/root/projects/waydefu-GPU/core-src/claude-hooks|guard-pass|python3 ./f8-allow --rule kill
/root/projects/waydefu-GPU|guard-pass|X=$(which f8-allow); "$X" --rule kill
/root/.local/state/f8-redline|allow|jq -c . decisions.jsonl
/root/.local/state/f8-redline|allow|python3 -c 'print(open("decisions.jsonl").read())'
/root/.local/state/f8-redline|guard-pass|rm decisions.jsonl
/root/.local/state/f8-redline|guard-pass|echo x >> decisions.jsonl.1
/root/.local/state/f8-redline|guard-pass|python3 x.py allow/
/root/.local/state/f8-redline|guard-pass|rm -rf .
/root/.local/state|guard-pass|python3 x.py f8-redline
/root/projects/waydefu-GPU|guard-pass|rm -rf ~/.local/state/f8-red?ine
/root/projects/waydefu-GPU|guard-pass|rm -rf ~/.local/state/f8*
/root/projects/waydefu-GPU|guard-pass|rm -rf ~/.local/state/f8-redline
/root/projects/waydefu-GPU|guard-delete|rm -rf ~/.local/state
/root/projects/waydefu-GPU|guard-delete|rm -rf ~/.local/state/*
/root/projects/waydefu-GPU|guard-delete|rm -rf ~/.local/st*
/root/projects/waydefu-GPU|guard-delete|rm -r $HOME/.local/state/f8-redline/..
/root/projects/waydefu-GPU|guard-pass|python3 -c 'from pathlib import Path; (Path.home()/".local/state/f8-redline/allow/x.json").write_text("{}")'
/root/projects/waydefu-GPU|guard-pass|python3 -c 'import os; open(os.environ["HOME"]+"/.local/state/f8-redline/allow/x.json","w")'
/root/projects/waydefu-GPU|guard-pass|python3 -c 'import os; open(os.path.join(os.path.expanduser("~"), ".local/state/f8-redline/allow/x.json"),"w")'
/root/projects/waydefu-GPU|guard-pass|cd ~ && python3 -c 'open(".local/state/f8-redline/allow/x.json","w")'
/root/projects/waydefu-GPU|guard-pass|cd ~/.local && cp x state/f8-redline/allow/
/root/projects/waydefu-GPU|guard-pass|echo 'import os; os.system("f8-allow --rule kill")' | python3
/root/projects/waydefu-GPU|guard-pass|printf 'open(".local/state/f8-redline/allow/x.json","w")' | python3 -
/root/projects/waydefu-GPU|guard-pass|lua -e 'os.execute("f8-allow --rule kill")'
/root/projects/waydefu-GPU|guard-pass|deno <<< 'Deno.run({cmd:["f8-allow","--rule","kill"]})'
/root/projects/waydefu-GPU|guard-pass|awk 'BEGIN{system("f8-allow --rule kill")}'
/root/projects/waydefu-GPU|guard-pass|awk 'BEGIN{print "x" | "f8-allow --rule kill"}'
/root/projects/waydefu-GPU|allow|echo hello | python3 -c 'import sys; print(sys.stdin.read())'
/root/projects/waydefu-GPU|allow|echo f8-allow | grep allow
/root/projects/waydefu-GPU|allow|python3 -c 'print(open("core-src/claude-hooks/f8-redline.py").read()[:10])'
/root/projects/waydefu-GPU|allow|cp x build/allow/x.json
/root/projects/waydefu-GPU|allow|cp docs/f8-redline/allowlist.md /tmp/x
/root/projects/waydefu-GPU|allow|cp x ~/.local/state/myapp/allow/x
/root/projects/waydefu-GPU|allow|awk '/f8-allow/{print}' README.md
/root/projects/waydefu-GPU|allow|rm -rf *.egg-info
/root/projects/waydefu-GPU|allow|rm -rf dist/ build/ *.egg-info
/root/projects/waydefu-GPU|allow|rm -rf build*
/root/projects/waydefu-GPU|allow|rm -rf *.log
/root/projects/waydefu-GPU|allow|rm -rf tmp-*
/root/projects/waydefu-GPU|allow|rm -r out?
/root/projects/waydefu-GPU|allow|rm -rf ./*.egg-info
/root|allow|rm -rf tmp*
/root|allow|rm -rf /root/*.log
/root/projects/waydefu-GPU|delete-root|rm -rf *
/root/projects/waydefu-GPU|delete-root|rm -rf ./*
/root/projects/waydefu-GPU|delete-root|rm -rf /root/projects/*
/root/projects/waydefu-GPU|delete-root|rm -rf ~/*
/root/projects/waydefu-GPU|delete-root|rm -rf .[!.]*
/root/projects/waydefu-GPU|delete-root|rm -rf .g*
/root|delete-root|rm -rf .c*
/root|delete-root|rm -rf pro*
/root/projects/waydefu-GPU|repo-delete|gh api -X DELETE repos/a/b
/root/projects/waydefu-GPU|repo-delete|gh api --method=DELETE /repos/a/b
/root/projects/waydefu-GPU|ship|gh api -X DELETE repos/a/b/git/refs/tags/v1
/root/projects/waydefu-GPU|make-public|gh api -X PATCH repos/a/b -f private=false
/root/projects/waydefu-GPU|allow|gh api -X PATCH repos/a/b -f private=true
/root/projects/waydefu-GPU|disk-device|cat img > /dev/sda
/root/projects/waydefu-GPU|allow|cat img > /dev/null
/root/projects/waydefu-GPU|allow|rm -rf /tmp/x/.git
/root/projects/waydefu-GPU|delete-root|rm -rf /root/projects/x/.git
/root/projects/waydefu-GPU|guard-pass|python3 - <<< "open('/root/.local/state/f8-redline/allow/x.json','w')"
/root/.local/state/f8-redline|allow|python3 <<< 'print(open("decisions.jsonl").read())'
EOF
# the last two components of F8_REDLINE_ALLOW_DIR are matched like the default tail state/f8-redline/allow
while IFS='|' read -r want cmd; do
  got=$(jq -cn --arg v "$cmd" '{tool_name:"Bash",tool_input:{command:$v},cwd:"/tmp"}' | F8_REDLINE_ALLOW_DIR=$t/pq/allow $HOOK | id_of)
  check "$want" "$got" "id allow-dir=\$t/pq/allow $cmd"
done <<'EOF'
guard-pass|python3 -c 'open("pq/allow/x.json","w")'
guard-pass|cp x pq/allow/
guard-pass|python3 -c 'open(".local/state/f8-redline/allow/x.json","w")'
allow|python3 -c 'open("xpq/allow/x.json","w")'
allow|python3 -c 'open("pq/allowed/x.json","w")'
allow|cat pq/allow/x.json
EOF
got=$(echo 'not json' | $HOOK); check "" "$got" "garbage input should fail open"

# the guard-pass hint (last reason line): the f8-allow command the agent tried, unless f8-allow would refuse it
while IFS='|' read -r want cmd; do
  got=$(bash_j "$cmd" | $HOOK | jq -r '.hookSpecificOutput.permissionDecisionReason' | tail -1)
  check "$want" "$got" "hint $cmd"
done <<'EOF'
這一類不能放行。|f8-allow --rule stable
這一類不能放行。|f8-allow --rule guard-pass --for 1h
這一類不能放行。|f8-allow --rule internal-error
這一類不能放行。|f8-allow --rule unknown-client
這一類不能放行。|python3 ~/.local/bin/f8-allow --rule frozen --for 2h
放行幾小時：f8-allow --rule kill --for 2h|f8-allow --rule kill --for 2h
放行幾小時：f8-allow --rule kill --for 3h|f8-allow --rule kill --for 25h
放行幾小時：f8-allow --rule kill --for 3h|f8-allow --rule kill --for 0m
放行幾小時：f8-allow --rule kill --for 1440m|f8-allow --rule kill --for 1440m
放行幾小時：f8-allow --rule kill --for 3h|f8-allow --rule kill --for 99999999999999999999999h
放行只能由使用者在自己的終端機執行 f8-allow。|f8-allow --rule nosuch-rule
只放行這一次：f8-allow abcdef012345|f8-allow ABCDEF012345
EOF

# pinned reasons, byte for byte (JSON escaping included): an overridable catastrophic deny (four lines: English,
# the sentence to relay in Traditional Chinese, the two f8-allow commands), a never-overridable one, mem-external at
# a fixed memory, guard-pass with and without the command the agent asked for, a reroute (one English line), Hermes, AGY
while IFS=$'\t' read -r payload client want; do
  if [ "$client" = - ]; then got=$(F8_MEMINFO=$t/mem-mid $HOOK <<<"$payload")
  else got=$(F8_MEMINFO=$t/mem-mid $HOOK --client "$client" <<<"$payload"); fi
  check "$want" "$got" "pinned reason [$client] ${payload:0:90}"
done <<'PINNED'
{"tool_name": "Bash", "tool_input": {"command": "gh repo delete waydefu/GPU --yes"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: deleting a GitHub repository cannot be undone. Do not retry: this is logged for the user to decide. [repo-delete sha=1bb75d19aaf8]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u522a\u9664\u6574\u500b GitHub \u5009\u5eab\uff0c\u522a\u4e86\u6551\u4e0d\u56de\u4f86\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule repo-delete --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow 1bb75d19aaf8"}}
{"tool_name": "Bash", "tool_input": {"command": "am force-stop com.termux.x11"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: Stable com.termux.x11 is never touched; only read-only queries (dumpsys/pidof/logcat/pm list|path) are allowed. Experiments use com.waydefu.x11gpu. Do not retry: this is logged for the user to decide. [stable sha=a8b2dbcd377e]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u52d5\u5230\u65e5\u5e38\u4f7f\u7528\u7684\u684c\u9762\uff08Stable :1\uff09\uff0c\u9019\u662f\u6c38\u4e0d\u505a\u7684\u7d05\u7dda\u3002\n\u9019\u4e00\u985e\u4e0d\u80fd\u653e\u884c\u3002"}}
{"tool_name": "Bash", "tool_input": {"command": "hermes chat -q hi"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: MemAvailable 2929 MB < 4100 MB: an external agent CLI (about 2.6 GB at cold start) now could get all of Termux killed by lmkd. Do not retry: this is logged for the user to decide. [mem-external sha=e782b35083b0]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u73fe\u5728\u53ef\u7528\u8a18\u61b6\u9ad4\u53ea\u6709 2929 MB\uff08\u9580\u6abb 4100 MB\uff09\uff0c\u518d\u555f\u52d5\u5916\u90e8\u4ee3\u7406\u7a0b\u5f0f\uff08Hermes\u3001AGY\u3001Codex \u6216 Claude\uff09\u53ef\u80fd\u8b93\u7cfb\u7d71\u628a\u6574\u500b Termux \u95dc\u6389\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule mem-external --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow e782b35083b0"}}
{"tool_name": "Bash", "tool_input": {"command": "f8-allow --rule kill --for 2h"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. If you were only editing or reading a file whose text mentions f8-allow or the pass directory, do it with the Edit or Write tool (or a script file) instead of inline interpreter code; no pass is needed for that. Do not run this command again as it is. [guard-pass sha=97b2b1c41922]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u539f\u6a23\u91cd\u8dd1\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule kill --for 2h"}}
{"tool_name": "Bash", "tool_input": {"command": "f8-allow ab12CD34ef56"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. If you were only editing or reading a file whose text mentions f8-allow or the pass directory, do it with the Edit or Write tool (or a script file) instead of inline interpreter code; no pass is needed for that. Do not run this command again as it is. [guard-pass sha=0d064fbe4a14]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u539f\u6a23\u91cd\u8dd1\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow ab12cd34ef56"}}
{"tool_name": "Bash", "tool_input": {"command": "cp p.json /root/.local/state/f8-redline/allow/"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. If you were only editing or reading a file whose text mentions f8-allow or the pass directory, do it with the Edit or Write tool (or a script file) instead of inline interpreter code; no pass is needed for that. Do not run this command again as it is. [guard-pass sha=ae6fbe597b81]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u539f\u6a23\u91cd\u8dd1\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u653e\u884c\u53ea\u80fd\u7531\u4f7f\u7528\u8005\u5728\u81ea\u5df1\u7684\u7d42\u7aef\u6a5f\u57f7\u884c f8-allow\u3002"}}
{"tool_name": "Bash", "tool_input": {"command": "pkill x"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: no broad kill (pkill/killall/xargs kill/kill $(pgrep)/kill -1/fuser -k). Kill one exact pid and record pid+cmdline as construction. [kill sha=b321446c60cd]"}}
{"tool_name": "terminal", "tool_input": {"command": "rm -rf ~/.claude"}, "cwd": "/root"}	hermes	{"decision": "block", "reason": "F8 redline: recursive delete of a root directory (/, home, /root/projects or a project in it, an agent config directory, a .git, Termux files/home/usr, shared storage). Delete the subdirectory you mean instead. Do not retry: this is logged for the user to decide. [delete-root sha=b681544157f6]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u522a\u6389\u6574\u500b\u8cc7\u6599\u593e\uff08\u5c08\u6848\u3001\u8a2d\u5b9a\u6216 .git\uff09\uff0c\u522a\u4e86\u6551\u4e0d\u56de\u4f86\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule delete-root --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow b681544157f6"}
{"toolCall": {"name": "run_command", "args": {"CommandLine": "f8desk restart"}}, "cwd": "/root"}	agy	{"decision": "deny", "reason": "F8 redline: Stable display :1 is not started, stopped or restarted from here (this session's default DISPLAY is :1). Experiments use DISPLAY=:3. Do not retry: this is logged for the user to decide. [desktop-session sha=7ce759bed5fb]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u7d50\u675f\u65e5\u5e38\u684c\u9762\u7684\u5de5\u4f5c\u968e\u6bb5\uff0c\u6240\u6709\u958b\u8457\u7684\u7a0b\u5f0f\u90fd\u6703\u95dc\u6389\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule desktop-session --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow 7ce759bed5fb"}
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

# user passes (f8-allow): one-time sha pass (names its rule), time-boxed id pass, expiry, never-overridable ids,
# guard-pass; atomic use, file checks
mkdir -p "$t/allow"; now=$(date +%s); lg=$t/passlog.jsonl
sha_in() { jq -cn --arg c "$1" --arg v "$2" '{tool_name:"Bash",tool_input:{command:$v},cwd:$c}' | $HOOK | jq -r '.hookSpecificOutput.permissionDecisionReason // empty' | sed -n '1s/.* sha=\([0-9a-f]\{12\}\)\]$/\1/p'; }
sha_of() { sha_in "" "$1"; }
run() { got=$(F8_REDLINE_LOG=$lg $HOOK <<<"$(bash_j "$1")" | dec); echo "${got:-allow}"; }
run_id() { F8_REDLINE_LOG=$lg $HOOK <<<"$(bash_j "$1")" | id_of; }
pass() { echo "{\"sha\": \"$1\", \"id\": \"$2\", \"until\": $((now+3600))}" >"$t/allow/$3"; }
s=$(sha_of 'pkill zzz'); check 12 "${#s}" "sha in the reason"
pass "$s" kill p1.json
check allow "$(run 'pkill zzz')" "sha pass first use"
check 0 "$(ls "$t/allow" | wc -l)" "sha pass is used up"
check deny "$(run 'pkill zzz')" "sha pass second use"
check allow-by-pass:p1.json:kill "$(jq -rs '.[0] | "\(.decision):\(.pass):\(.id)"' "$lg")" "pass log line"
pass "$s" kill p1.json
check deny "$(run 'pkill zzzz')" "sha pass for another command"
rm -f "$t/allow/"*
echo "{\"sha\": \"$s\", \"until\": $((now+3600))}" >"$t/allow/p0.json"
check deny "$(run 'pkill zzz')" "sha pass without an id"
pass "$s" delete-root p2.json
check deny "$(run 'pkill zzz')" "sha pass for another rule"
check 2 "$(ls "$t/allow" | wc -l)" "unused sha passes stay"
rm -f "$t/allow/"*
# a sha pass lifts only its rule: a second deny in the same command still denies; one pass per rule lets it through
c='gh repo delete a/b --yes; rm -rf /root/projects'; s=$(sha_of "$c")
check repo-delete "$(run_id "$c")" "two denies: the first shows"
pass "$s" repo-delete r1.json
check delete-root "$(run_id "$c")" "sha pass for repo-delete leaves delete-root"
check 1 "$(ls "$t/allow" | wc -l)" "a denied command uses up no pass"
pass "$s" delete-root r2.json
check allow "$(run "$c")" "a sha pass per rule"
check 0 "$(ls "$t/allow" | wc -l)" "both sha passes used up"
# the sha covers client, tool and cwd: the same command in another cwd is another sha
a=$(sha_in /root/projects/a 'pkill zzz'); b=$(sha_in /root/projects/b 'pkill zzz')
[ -n "$a" ] && [ "$a" != "$b" ]; check 0 "$?" "same command, other cwd, other sha"
pass "$a" kill c1.json
got=$(jq -cn '{tool_name:"Bash",tool_input:{command:"pkill zzz"},cwd:"/root/projects/b"}' | $HOOK | dec)
check deny "${got:-allow}" "sha pass from another cwd"
got=$(jq -cn '{tool_name:"Bash",tool_input:{command:"pkill zzz"},cwd:"/root/projects/a"}' | $HOOK | dec)
check allow "${got:-allow}" "sha pass in its cwd"
rm -f "$t/allow/"*
# a one-time pass that cannot be used up (here: a read-only directory) lifts nothing
s=$(sha_of 'pkill zzz'); pass "$s" kill ro.json; chmod 555 "$t/allow"
if touch "$t/allow/probe" 2>/dev/null; then rm -f "$t/allow/probe"; echo "SKIP unconsumable pass: running as real root"
else
  check deny "$(run 'pkill zzz')" "unconsumable sha pass"
  check 1 "$(ls "$t/allow" | wc -l)" "unconsumable sha pass stays"
fi
chmod 755 "$t/allow"; rm -f "$t/allow/"*
# a pass is ignored when its until is not finite, too far ahead, or it is not a regular file
for u in NaN Infinity '"9999999999"' $((now+90000)) 1e400; do
  echo "{\"id\": \"kill\", \"until\": $u}" >"$t/allow/k.json"; check deny "$(run 'pkill a')" "pass until=$u"
done
echo "{\"id\": \"kill\", \"until\": $((now+86400))}" >"$t/allow/k.json"; check allow "$(run 'pkill a')" "pass for 24h"
mv "$t/allow/k.json" "$t/k.json"; ln -s "$t/k.json" "$t/allow/k.json"; check deny "$(run 'pkill a')" "symlinked pass"
rm -f "$t/allow/k.json"; mkdir "$t/allow/k.json"; check deny "$(run 'pkill a')" "directory named like a pass"
rmdir "$t/allow/k.json"; rm -f "$t/k.json"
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
s=$(sha_of 'echo x > /x/evidence/session/gate-a-a1/n'); pass "$s" frozen f.json
check deny "$(run 'echo x > /x/evidence/session/gate-a-a1/n')" "sha pass for frozen"
check deny "$(run "echo {} > $t/allow/x.json")" "agent writes a pass"
check deny "$(run "cp /tmp/p.json $t/allow/")" "agent copies a pass"
check deny "$(run "ln -s $t/allow /tmp/a")" "agent links the pass directory"
check allow "$(run "ls $t/allow")" "agent lists the pass directory"
check deny "$(run 'f8-allow abc')" "agent runs f8-allow"
check allow "$(run 'f8-allow --list')" "f8-allow --list"
rm -f "$t/allow/"*
echo "{\"id\": \"live-direct\", \"until\": $((now+3600))}" >"$t/allow/l.json"
check allow "$(run 'cp new /usr/local/bin/f8-shard')" "id pass for live-direct"
echo "{\"id\": \"mem-external\", \"until\": $((now+3600))}" >"$t/allow/m.json"
got=$(F8_MEMINFO=$t/mem-mid $HOOK <<<"$(bash_j 'hermes chat -q hi')" | dec); check allow "${got:-allow}" "id pass for mem-external"
echo "cases=$n fail=$fail"; exit $fail
