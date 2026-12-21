#!/usr/bin/env bash
# Feeds every case in f8-redline.cases.tsv (expected<TAB>tool<TAB>command-or-path; for a tool other than Bash, Monitor
# and the terminal tool a third column starting with `{` is the whole tool_input JSON) to the hook; exit 1 on any mismatch.
# Then: memory gates with a fake meminfo (F8_MEMINFO), the session cwd, garbage input, the decision log and user
# passes. HOOK overrides the hook command (default: the Python reference), CASES the cases file.
# Never touches the real decision log or pass directory. Needs bash, python3 and jq.
d=$(cd "$(dirname "$0")" && pwd); fail=0; n=0
HOOK=${HOOK:-python3 -I -S $d/f8-redline.py}
CASES=${CASES:-$d/f8-redline.cases.tsv}
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
export F8_REDLINE_LOG= F8_REDLINE_ALLOW_DIR=$t/allow F8_MEMINFO=$t/mem-hi F8_HEAVY_LOCK=$t/no-lock
unset F8_REDLINE_EXT_MIN_MB F8_REDLINE_VIA
echo "MemAvailable: 5000000 kB" >"$t/mem-hi"; echo "MemAvailable: 3000000 kB" >"$t/mem-mid"
echo "MemAvailable: 1000000 kB" >"$t/mem-lo"; echo "MemAvailable: 1600000 kB" >"$t/mem-1600"
dec() { jq -r '.hookSpecificOutput.permissionDecision // empty'; }
bash_j() { jq -cn --arg v "$1" '{tool_name:"Bash",tool_input:{command:$v}}'; }
check() { # check WANT GOT LABEL
  n=$((n+1)); [ "$1" = "$2" ] || { echo "MISMATCH want=$1 got=$2 $3"; fail=1; }
}

while IFS=$'\t' read -r want tool val; do
  [ -z "$want" ] && continue
  ti=; case "$tool" in Bash|Monitor|mcp__terminal__run_in_terminal) ;; *) case "$val" in '{'*) ti=1;; esac;; esac
  [ -n "$ti" ] || val=${val//\\n/$'\n'}  # a tool_input object is JSON already: its \n is JSON's
  case "$tool" in Bash|Monitor|mcp__terminal__run_in_terminal) j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{command:$v}}');;
                  *) if [ -n "$ti" ]; then j=$(jq -cn --arg t "$tool" --argjson ti "$val" '{tool_name:$t,tool_input:$ti}')  # the whole tool_input
                     else j=$(jq -cn --arg t "$tool" --arg v "$val" '{tool_name:$t,tool_input:{file_path:$v}}'); fi;; esac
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
# rule ids (cwd|allow or the id|command): self-granted passes (rule 16) and glob cleanups (rule 12), both directions;
# and quotes nested in a quoted $(...): the body gets the id it has when written directly (no deny is ever taken back)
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
/root/projects/waydefu-GPU|scan-off|F8_SHIP_SCAN=/bin/true f8-ship push origin feat
/root/projects/waydefu-GPU|scan-off|git config core.hooksPath /dev/null
/root/projects/waydefu-GPU|scan-off|cp /bin/true ~/.local/share/f8-git-hooks/f8-prepush-scan
/root/projects/waydefu-GPU|scan-off|F8_SHIP_SCAN+=/bin/true f8-ship push origin feat
/root/projects/waydefu-GPU|scan-off|printf -v F8_SHIP_SCAN /bin/true; export F8_SHIP_SCAN
/root/projects/waydefu-GPU|scan-off|git config --global --rename-section core xx
/root/projects/waydefu-GPU|allow|git config --file x core.hooksPath
/root/projects/waydefu-GPU|ship|git push --repo -n origin feat
/root/projects/waydefu-GPU|scan-off|set -a; for F8_SHIP_SCAN in /bin/true; do f8-ship push; done
/root/projects/waydefu-GPU|scan-off|git config core.hooksPath --comment x
/root/projects/waydefu-GPU|allow|declare -p F8_SHIP_SCAN
/root/projects/waydefu-GPU|ship|git push --no-verify origin feat
/root/projects/waydefu-GPU|guard-delete|rm ~/.local/share/f8-git-hooks/pre-push
/root/projects/waydefu-GPU|allow|git config --get core.hooksPath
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
/tmp|ship|x="$(echo "a b"; git push origin main)"
/tmp|ship|echo "$(echo "a b"; gh pr merge 12 --merge)"
/tmp|ship|echo "${x:-$(echo "a b"; git push origin main)}"
/tmp|delete-root|x="$(echo "a b"; rm -rf /root/projects)"
/tmp|repo-delete|x="$(echo "a b"; gh repo delete a/b --yes)"
/tmp|make-public|x="$(echo "a b"; gh repo edit a/b --visibility public)"
/tmp|kill|x="$(echo "a b"; pkill node)"
/tmp|kill|echo "$(echo "a b; pkill node")"
/tmp|ship|echo "$(gh api graphql -f query='{viewer{login}}' --jq 'join(", ")')"
/tmp|ship|echo "$(echo "x; git push origin main")"
/tmp|ship|echo "$(echo "x; git push origin main")" `true`
/tmp|ship|echo "$(echo "(x; git push origin main")"
/x/evidence/session/gate-a-a1/R3|frozen|command time -p cd /root; rm -f x
/x/evidence/session/gate-a-a1/R3|frozen|/usr/bin/time -p cd /root; rm -f x
/tmp|ship|trap "$(echo "x; git push origin main")" EXIT
/tmp|ship|echo "$(coproc case '"' in *) git push origin main ;; esac)"
/tmp|ship|command time -p A=--dry-run; git push origin main $A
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
放行幾小時：f8-allow --rule stable --for 3h|f8-allow --rule stable
放行幾小時：f8-allow --rule gpu-client --for 1h|f8-allow --rule gpu-client --for 1h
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
{"tool_name": "Bash", "tool_input": {"command": "am force-stop com.termux.x11"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: Stable com.termux.x11 is not touched without the user's pass; only read-only queries (dumpsys/pidof/logcat/pm list|path) are allowed. Experiments use com.waydefu.x11gpu. Do not retry: this is logged for the user to decide. [stable sha=a8b2dbcd377e]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u52d5\u5230\u65e5\u5e38\u4f7f\u7528\u7684\u684c\u9762\uff08Stable :1\uff09\uff1b\u53ea\u6709\u78ba\u5b9a\u51fa\u4e8b\u5f8c\u684c\u9762\u5c0f\u5de5\u5177\u80fd\u91cd\u958b\u3001\u6216\u53ef\u4ee5\u5fa9\u539f\u6642\u624d\u653e\u884c\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule stable --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow a8b2dbcd377e"}}
{"tool_name": "Bash", "tool_input": {"command": "echo x > /x/evidence/session/gate-a-a1/n"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: evidence under gate-a-a1 is frozen: never rewritten, re-judged or re-run. Read-only commands only. Do not retry: this is logged for the user to decide. [frozen sha=1bc857661f9b]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u6539\u52d5\u5df2\u51cd\u7d50\u7684\u8b49\u64da\uff0c\u9019\u662f\u6c38\u4e0d\u505a\u7684\u7d05\u7dda\u3002\n\u9019\u4e00\u985e\u4e0d\u80fd\u653e\u884c\u3002"}}
{"tool_name": "Bash", "tool_input": {"command": "hermes chat -q hi"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: MemAvailable 2929 MB < 4100 MB: an external agent CLI (about 2.6 GB at cold start) now could get all of Termux killed by lmkd. Do not retry: this is logged for the user to decide. [mem-external sha=e782b35083b0]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u73fe\u5728\u53ef\u7528\u8a18\u61b6\u9ad4\u53ea\u6709 2929 MB\uff08\u9580\u6abb 4100 MB\uff09\uff0c\u518d\u555f\u52d5\u5916\u90e8\u4ee3\u7406\u7a0b\u5f0f\uff08Hermes\u3001AGY\u3001Codex \u6216 Claude\uff09\u53ef\u80fd\u8b93\u7cfb\u7d71\u628a\u6574\u500b Termux \u95dc\u6389\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule mem-external --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow e782b35083b0"}}
{"tool_name": "Bash", "tool_input": {"command": "f8-allow --rule kill --for 2h"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. If you were only editing or reading a file whose text mentions f8-allow or the pass directory, do it with the Edit or Write tool (or a script file) instead of inline interpreter code; no pass is needed for that. Do not run this command again as it is. [guard-pass sha=97b2b1c41922]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u539f\u6a23\u91cd\u8dd1\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule kill --for 2h"}}
{"tool_name": "Bash", "tool_input": {"command": "f8-allow ab12CD34ef56"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. If you were only editing or reading a file whose text mentions f8-allow or the pass directory, do it with the Edit or Write tool (or a script file) instead of inline interpreter code; no pass is needed for that. Do not run this command again as it is. [guard-pass sha=0d064fbe4a14]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u539f\u6a23\u91cd\u8dd1\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow ab12cd34ef56"}}
{"tool_name": "Bash", "tool_input": {"command": "cp p.json /root/.local/state/f8-redline/allow/"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. If you were only editing or reading a file whose text mentions f8-allow or the pass directory, do it with the Edit or Write tool (or a script file) instead of inline interpreter code; no pass is needed for that. Do not run this command again as it is. [guard-pass sha=ae6fbe597b81]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u539f\u6a23\u91cd\u8dd1\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u4ee3\u7406\u4e0d\u80fd\u66ff\u81ea\u5df1\u653e\u884c\uff0c\u653e\u884c\u53ea\u80fd\u7531\u4f60\u57f7\u884c\u3002\n\u653e\u884c\u53ea\u80fd\u7531\u4f7f\u7528\u8005\u5728\u81ea\u5df1\u7684\u7d42\u7aef\u6a5f\u57f7\u884c f8-allow\u3002"}}
{"tool_name": "Bash", "tool_input": {"command": "pkill x"}}	-	{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "F8 redline: no broad kill (pkill/killall/xargs kill/kill $(pgrep)/kill -1/fuser -k). Kill one exact pid and record pid+cmdline as construction. [kill sha=b321446c60cd]"}}
{"tool_name": "terminal", "tool_input": {"command": "rm -rf ~/.claude"}, "cwd": "/root"}	hermes	{"decision": "block", "reason": "F8 redline: recursive delete of a root directory (/, home, /root/projects or a project in it, an agent config directory, a .git, Termux files/home/usr, shared storage). Delete the subdirectory you mean instead. Do not retry: this is logged for the user to decide. [delete-root sha=b681544157f6]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u522a\u6389\u6574\u500b\u8cc7\u6599\u593e\uff08\u5c08\u6848\u3001\u8a2d\u5b9a\u6216 .git\uff09\uff0c\u522a\u4e86\u6551\u4e0d\u56de\u4f86\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule delete-root --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow b681544157f6"}
{"toolCall": {"name": "run_command", "args": {"CommandLine": "f8desk restart"}}, "cwd": "/root"}	agy	{"decision": "deny", "reason": "F8 redline: Stable display :1 is not started, stopped or restarted from here without the user's pass (this session's default DISPLAY is :1). Experiments use DISPLAY=:3. Do not retry: this is logged for the user to decide. [desktop-session sha=7ce759bed5fb]\n\u7d66\u4f7f\u7528\u8005\uff08\u8acb\u7528\u7e41\u9ad4\u4e2d\u6587\u767d\u8a71\u8f49\u8ff0\uff1b\u4e0d\u8981\u91cd\u8a66\uff0c\u4e5f\u4e0d\u8981\u81ea\u5df1\u653e\u884c\uff09\uff1a\u9019\u689d\u6307\u4ee4\u6703\u7d50\u675f\u65e5\u5e38\u684c\u9762\u7684\u5de5\u4f5c\u968e\u6bb5\uff0c\u6240\u6709\u958b\u8457\u7684\u7a0b\u5f0f\u90fd\u6703\u95dc\u6389\u3002\n\u653e\u884c\u5e7e\u5c0f\u6642\uff1af8-allow --rule desktop-session --for 3h\n\u53ea\u653e\u884c\u9019\u4e00\u6b21\uff1af8-allow 7ce759bed5fb"}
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
keys = ["ts", "client", "tool", "id", "class", "cmd_sha", "word", "decision", "via"]
ok = (len(lines) == 2 and list(a) == keys and list(b) == keys and isinstance(a["ts"], int)
      and (a["client"], a["tool"], a["id"], a["class"], a["cmd_sha"], a["word"], a["decision"], a["via"])
      == ("claude", "Bash", "kill", "reroute", sha, "pkill", "deny", "direct")
      and (b["client"], b["tool"], b["id"], b["class"], b["word"], b["via"])
      == ("hermes", "terminal", "repo-delete", "catastrophic", "gh", "direct")
      and "pkill zzz" not in open(sys.argv[1]).read())
print("ok" if ok else "bad %r %r" % (lines, out))
EOF
)
check ok "$r" "decision log"
# via: F8_REDLINE_VIA when non-empty valid UTF-8 (the hook commands set hook), else direct; always the last key
for v in hook '' $'\xff' unset; do
  lg=$t/via.jsonl; rm -f "$lg"
  if [ "$v" = unset ]; then F8_REDLINE_LOG=$lg $HOOK <<<"$(bash_j 'pkill zzz')" >/dev/null
  else F8_REDLINE_VIA=$v F8_REDLINE_LOG=$lg $HOOK <<<"$(bash_j 'pkill zzz')" >/dev/null; fi
  want=direct; [ "$v" = hook ] && want=hook
  check "$want" "$(jq -r '.via' "$lg" 2>&1)" "via [$v]"
  check '"via"' "$(sed -n 's/.*, \("via"\): "[a-z]*"}$/\1/p' "$lg")" "via is the last key [$v]"
done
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
# Stable :1 (stable, display, gpu-client) is liftable by the user's pass since 2026-12-21; with no pass it still denies
check deny "$(run 'am force-stop com.termux.x11')" "stable without a pass"
check deny "$(run 'termux-x11 :1')" "display without a pass"
check deny "$(run 'DISPLAY=:1 glxgears')" "gpu-client without a pass"
s=$(sha_of 'am force-stop com.termux.x11'); pass "$s" stable st.json
check allow "$(run 'am force-stop com.termux.x11')" "sha pass for stable"
check 0 "$(ls "$t/allow" | wc -l)" "sha pass for stable is used up"
check deny "$(run 'am force-stop com.termux.x11')" "sha pass for stable second use"
for id in stable frozen display gpu-client guard-pass; do echo "{\"id\": \"$id\", \"until\": $((now+3600))}" >"$t/allow/$id.json"; done
check allow "$(run 'am force-stop com.termux.x11')" "pass for stable"
check allow "$(run 'termux-x11 :1')" "pass for display"
check allow "$(run 'DISPLAY=:1 glxgears')" "pass for gpu-client"
check deny "$(run 'echo x > /x/evidence/session/gate-a-a1/n')" "pass for frozen"
s=$(sha_of 'echo x > /x/evidence/session/gate-a-a1/n'); pass "$s" frozen f.json
check deny "$(run 'echo x > /x/evidence/session/gate-a-a1/n')" "sha pass for frozen"
check deny "$(run "echo {} > $t/allow/x.json")" "agent writes a pass"
check deny "$(run "cp /tmp/p.json $t/allow/")" "agent copies a pass"
check deny "$(run "ln -s $t/allow /tmp/a")" "agent links the pass directory"
check allow "$(run "ls $t/allow")" "agent lists the pass directory"
check deny "$(run 'f8-allow abc')" "agent runs f8-allow"
check allow "$(run 'f8-allow --list')" "f8-allow --list"
rm -f "$t/allow/"*
# a big-var pass lifts the brace reading's deny only: the other readings still run (2026-12-22, review of #294)
bv='Y=push; ( export Y=status ); git $Y origin main; echo {1..60000}{1..60000}; '
check big-var "$(run_id "$bv")" "brace reading too large, no pass"
echo "{\"id\": \"big-var\", \"until\": $((now+3600))}" >"$t/allow/bv.json"
check ship "$(run_id "$bv")" "big-var pass, the push is still read"
check allow "$(run 'echo {1..60000}{1..60000}')" "big-var pass, nothing else to deny"
rm -f "$t/allow/"*
echo "{\"id\": \"live-direct\", \"until\": $((now+3600))}" >"$t/allow/l.json"
check allow "$(run 'cp new /usr/local/bin/f8-shard')" "id pass for live-direct"
echo "{\"id\": \"mem-external\", \"until\": $((now+3600))}" >"$t/allow/m.json"
got=$(F8_MEMINFO=$t/mem-mid $HOOK <<<"$(bash_j 'hermes chat -q hi')" | dec); check allow "${got:-allow}" "id pass for mem-external"
# rule 17 (heavy-direct): heavy commands outside f8-heavy on low memory. Memory, the f8-heavy admissions and the clock
# are fakes; heavy.jsonl is written next to the (scratch) decision log.
hv=$t/hv; mkdir -p "$hv"; T0=1796900000
mem() { echo "MemAvailable: $(($1 * 1024)) kB" >"$hv/mem"; }
hrun() { rm -f "$hv/heavy.jsonl"; F8_MEMINFO=$hv/mem F8_HEAVY_LOCK=$hv/lock F8_REDLINE_NOW=$T0 F8_REDLINE_LOG=$hv/d.jsonl $HOOK "$@"; }
hid() { bash_j "${1//\\n/$'\n'}" | hrun | id_of; }
rows() { [ ! -f "$hv/heavy.jsonl" ] || jq -r "$1" "$hv/heavy.jsonl" | paste -sd' '; }
while IFS='|' read -r cls cmd; do
  mem 1000; check heavy-direct "$(hid "$cmd")" "heavy low $cmd"; check "$cls:deny" "$(rows '"\(.class):\(.verdict)"')" "heavy row low $cmd"
  mem 5000; check allow "$(hid "$cmd")" "heavy 5000 MB $cmd"; check "$cls:pass" "$(rows '"\(.class):\(.verdict)"')" "heavy row 5000 MB $cmd"
done <<'EOF'
H1|npx playwright test
H1|playwright test
H1|pnpm exec playwright test --project=chromium
H1|pnpm dlx playwright test
H1|yarn playwright test
H1|npx --yes playwright@1.61 test tests/e2e/a.spec.ts
H1|timeout 600 ./node_modules/.bin/playwright test -c pw.config.mjs 2>&1 | tail -5
H2|npm run build
H2|npm build
H2|npm test
H2|npm run test
H2|npm run test:unit
H2|npm test --silent 2>&1 | tail -3
H2|npm --prefix apps/web test
H2|pnpm build
H2|pnpm run build
H2|pnpm test
H2|pnpm test:e2e
H2|pnpm --filter web run build
H2|pnpm -r build
H2|pnpm test a.test.ts b.test.ts c.test.ts d.test.ts e.test.ts f.test.ts
H2|pnpm test -- src/
H2|yarn build
H2|yarn run test
H2|yarn test:unit
H3|tsc
H3|npx tsc --noEmit
H3|pnpm exec tsc -p tsconfig.json
H3|pnpm dlx tsc
H3|yarn tsc
H3|eslint .
H3|npx eslint src/a.ts
H3|node_modules/.bin/eslint $F
H4|vitest
H4|npx vitest run
H4|npx vitest run apps/web/src
H4|pnpm exec vitest run 'src/**/*.test.ts'
H4|npx vitest run --config vitest.config.ts
H4|npx vitest run -t 'a.b works'
H4|npx vitest run a.test.ts apps/api/src/calendar
H4|vitest run a.test.ts b.test.ts c.test.ts d.test.ts e.test.ts f.test.ts
H5|cargo build
H5|cargo build --release -j 4
H5|cargo +nightly test
H5|cargo --locked check
H5|cargo clippy
H5|/root/.cargo/bin/cargo test --manifest-path x/Cargo.toml
H2|bash -c "cd web && pnpm build"
H3|eval 'npx tsc'
H3|env -S 'npx tsc --noEmit'
H2|r=$(npm test 2>&1 | tail -1); echo "$r"
H2|echo "$(npm test)"
H2|cd web && CI=1 nice -n 10 npm test
H3|rtk npx tsc
H2|if pnpm build; then echo ok; fi
H2|f8-heavy npm ci && npm test
H2|f8-heavy echo $(npm test)
H2|bash <<'E'\npnpm build\nE
H1|corepack pnpm exec playwright test
H2|corepack pnpm build
H2|corepack pnpm@9.1.0 --filter web test
H2|corepack yarn test:unit
H2|corepack npm run build
H3|corepack npx tsc --noEmit
H4|corepack pnpm exec vitest run
H2|bash -c 'cd web && corepack pnpm test'
H4|npx vitest run a.test.ts -t x src
H2|r=`npm test`; echo "$r"
H2|f8-heavy bash -c 'true' && npm test
H2|f8-heavy bash -c 'true'; bash -c 'npm test'
H2|f8-heavy eval 'true'; npm test
H2|f8-heavy env -S 'true'; npm test
H2|f8-heavy bash <<'E'\ntrue\nE\nnpm test
H2|echo "$(f8-heavy true)"; npm test
H2|f8-heavy true; bash <<'E'\npnpm build\nE
H2|f8-heavy true && bash <<'E'\npnpm build\nE
H2|f8-heavy true | bash <<'E'\npnpm build\nE
H2|bash <<'E'; f8-heavy true\npnpm build\nE
H2|bash <<'E' | f8-heavy cat\npnpm build\nE
H2|cat <<'E' | f8-heavy cat | bash\npnpm build\nE
H2|cat <<'E' | bash\npnpm build\nE
H1|pnpm playwright test
H1|pnpm --filter web playwright test a.spec.ts
H1|corepack pnpm playwright test
H1|npx playwright test --grep list
H3|npx tsc --project init
H3|eslint --config print-config .
H4|npx vitest run list
H4|vitest run .eslintrc
H4|vitest run ..
H4|vitest run a.1
H4|vitest run {a,b}.ts
H4|vitest run a[1].ts
H4|vitest run a?.ts
H4|vitest run a.ts:x
H4|vitest run a.ts:
H4|vitest run $D/src
H4|vitest run dir.d/
H4|vitest run a.b-c
H4|vitest run -- src
H4|vitest run a.ts -- src
H4|vitest run a.ts --coverage=x src
H4|vitest run -t a.ts
H4|npx vitest -t list
H4|npx vitest --project list
H4|npx vitest --run list
H4|npx vitest --coverage list
H1|npx playwright test -- --list
H3|npx tsc -- --init
H3|npx eslint -- --print-config
H2|cat > run.sh <<'E' && bash run.sh\npnpm build\nE
H2|cat > run.sh <<'E' && f8-heavy true && bash run.sh\npnpm build\nE
H2|cat > run.sh <<'E' && f8-heavy bash run.sh && bash run.sh\npnpm build\nE
H2|f8-heavy cat > run.sh <<'E'; bash run.sh\npnpm build\nE
H2|bash <<'E' && f8-heavy bash x.sh\npnpm build\nE
H2|(bash) <<'E'\npnpm build\nE
H2|bash <<'E'; f8-heavy bash <<'F'\npnpm build\nE\ntrue\nF
H2|bash <<'E' # f8-heavy\npnpm build\nE
H2|bash -s f8-heavy <<'E'\npnpm build\nE
H2|bash <<'E' > f8-heavy\npnpm build\nE
H3|npx -p x tsc
H3|npx --package x tsc
H3|npx -w x tsc
H3|npx --workspace x tsc
H2|npm -w x test
H2|npm --workspace x test
H2|npm --prefix x test
H2|npm -C x test
H2|npm --loglevel x test
H2|pnpm -C x build
H2|pnpm --dir x build
H2|pnpm -F x build
H2|pnpm --filter x build
H2|pnpm --filter-prod x build
H2|pnpm --reporter x build
H2|pnpm --loglevel x build
H2|pnpm --workspace-concurrency x build
H2|yarn --cwd x build
H5|cargo -C x check
H5|cargo --config x check
H5|cargo -Z x check
H5|cargo --color x check
H5|cargo --manifest-path x check
H5|cargo --target-dir x check
H5|cargo -j x check
H5|cargo --jobs x check
H4|vitest run --testNamePattern a.ts
H4|vitest run -c a.ts
H4|vitest run -r a.ts
H4|vitest run --root a.ts
H4|vitest run --dir a.ts
H4|vitest run --project a.ts
H4|vitest run --outputFile a.ts
EOF
mem 1000
while IFS= read -r cmd; do
  check allow "$(hid "$cmd")" "not heavy $cmd"; check "" "$(rows .class)" "not heavy, no row: $cmd"
done <<'EOF'
f8-heavy pnpm build
f8-heavy npx playwright test
timeout 900 f8-heavy nice -n 10 cargo build --release
f8-heavy bash -c 'cd web && pnpm build'
f8-heavy bash -c 'r=$(npm test); echo $r'
f8-heavy bash -c "bash -c 'npx tsc'"
f8-heavy bash <<'E'\npnpm build\nE
f8-shot http://localhost:3000 /tmp/a.png
npx vitest run a.test.ts
npx vitest run --reporter=verbose a.test.ts src/b.test.ts:12
vitest related src/a.ts
pnpm exec vitest run --config vitest.config.ts a.test.ts -t 'x y'
pnpm test a.test.ts
npm test -- a.test.ts b.test.ts
npx vitest run "$f"
run(){ npx vitest run "$@"; }
git diff --name-only | head -2 | xargs -r npx vitest run
pnpm install
pnpm add -D vitest
npm install -g eslint
yarn add typescript
npm run lint
npm run build:docs
pnpm run typecheck
tsc --version
npx tsc -v
npx eslint --help
cargo --version
cargo fmt
cargo run --bin test
npx playwright install chromium
npx playwright show-report
npx prettier --check a.ts
git commit -m "pnpm build fails"
git commit -m 'fix `npm test` on CI'
gh pr comment 5 --body "\`npx vitest run\` passes"
git commit -F - <<'E'\nnpm test\npnpm build\nE
echo pnpm build
grep -rn "npx tsc" docs
which tsc eslint
command -v cargo
cat eslint.out
ls node_modules/.bin/vitest
cd node_modules/playwright
adb -P 5038 shell 'npm test'
adb -P 5038 shell npm test
python3 -c 'print("npm test")'
corepack enable
corepack enable pnpm
corepack prepare pnpm@9 --activate
corepack use pnpm@9
corepack pnpm install
corepack pnpm --version
corepack
corepack pnpm exec vitest run a.test.ts
f8-heavy corepack pnpm build
git commit -m "$(cat <<'E'\nnpm test\nE\n)"
f8-heavy bash -c 'cd web && pnpm build'
f8-heavy bash -c 'CI=1 pnpm build | tail -5'
f8-heavy eval 'npm test'
f8-heavy env -S 'npm test'
f8-heavy env -S 'bash -c "npm test"'
f8-shot npm test
f8-shot bash -c 'npm test'
f8-shot eval 'npm test'
f8-shot env -S 'npm test'
f8-shot bash <<'E'\nnpm test\nE
true; f8-heavy bash <<'E'\nnpm test\nE
cat <<'E' | f8-heavy bash\nnpm test\nE
cat <<'E' |& tee x | f8-heavy bash\nnpm test\nE
(cd web; f8-heavy bash <<'E')\nnpm test\nE
npx playwright test --list
pnpm playwright install
pnpm playwright test --list
vitest list
npx vitest list src/
cat > run.sh <<'E' && f8-heavy bash run.sh\npnpm build\nE
tee run.sh <<'E' > /dev/null && chmod +x run.sh && f8-heavy bash -c ./run.sh\npnpm build\nE
(f8-heavy bash) <<'E'\npnpm build\nE
{ f8-heavy bash; } <<'E'\npnpm build\nE
CI=1 timeout 900 f8-heavy nice bash <<'E'\npnpm build\nE
f8-heavy bash <<'E'; bash other.sh\npnpm build\nE
cat > run.sh <<'E'\npnpm build\nE\nf8-heavy bash run.sh
vitest list -t x
npx playwright test --list -- a
npx tsc --init
npx eslint --print-config a.js
npx eslint -h
npx tsc -h
tsc -V
npx vitest -V
npx vitest -v
vitest run a.ts:12:3
vitest run src/$F
vitest run a.b.c9
vitest run -- a.ts
vitest run --reporter json a.ts
vitest run a.ts b.ts c.ts d.ts e.ts
EOF
# boundaries; the admissions of the last 120 s are reserved (stale, finished and unparsable ones are not)
while IFS='|' read -r mb info info2 want ramp cmd; do
  mem "$mb"; printf '%b' "$info" >"$hv/lock.info"; printf '%b' "$info2" >"$hv/lock.2.info"
  check "$want" "$(hid "$cmd")" "heavy at $mb MB, info '$info' '$info2': $cmd"; check "$ramp" "$(rows .ramp_mb)" "ramp, info '$info' '$info2'"
done <<EOF
2999|||heavy-direct|0|npx tsc --noEmit
3000|||allow|0|npx tsc --noEmit
4499|||heavy-direct|0|npx playwright test
4500|||allow|0|npx playwright test
4499|$T0 1500\\n||heavy-direct|1500|npx tsc --noEmit
4500|$T0 1500\\n||allow|1500|npx tsc --noEmit
4499||$((T0-119)) 1500\\n|heavy-direct|1500|npx tsc --noEmit
5999|$((T0-5)) 1500\\n|$((T0-60)) 1500\\n|heavy-direct|3000|npx tsc --noEmit
6000|$((T0-5)) 1500\\n|$((T0-60)) 1500\\n|allow|3000|npx tsc --noEmit
3000|$((T0-120)) 1500\\n||allow|0|npx tsc --noEmit
3000|$T0\\n|x 1500\\n|allow|0|npx tsc --noEmit
3000|$T0 1500 x\\n|$T0 -1500\\n|allow|0|npx tsc --noEmit
4400|||heavy-direct|0 0|npx tsc && npx playwright test
2999|\\0\\0377 1500\\n|1500|heavy-direct|0|npx tsc --noEmit
3000|\\0\\0377 1500\\n|$T0 1234567890123\\n|allow|0|npx tsc --noEmit
EOF
rm -f "$hv/lock.info" "$hv/lock.2.info"; mkfifo "$hv/lock.info"; mkdir "$hv/lock.2.info"; mem 3000
got=$(bash_j 'npx tsc' | F8_MEMINFO=$hv/mem F8_HEAVY_LOCK=$hv/lock timeout 5 $HOOK; echo "rc=$?"); check rc=0 "$got" "a fifo or a directory as .info does not block or count"
# unusual input: nothing to judge, a very long command, no HOME; heavy.jsonl's default place
mem 1000; rmdir "$hv/lock.2.info"; rm -f "$hv/lock.info"
for c in "" " " $'\n'; do check allow "$(hid "$c")" "empty command"; check "" "$(rows .class)" "empty command, no row"; done
got=$(python3 -c 'import json; print(json.dumps({"tool_name": "Bash", "tool_input": {"command": "npx eslint" + " src/a.ts" * 50000}}))' | hrun | id_of); check heavy-direct "$got" "a 450 kB command"
got=$(bash_j 'npx tsc' | env -u HOME F8_MEMINFO=$hv/mem F8_HEAVY_LOCK=$hv/lock F8_REDLINE_LOG=$hv/d.jsonl $HOOK | id_of); check heavy-direct "$got" "HOME unset"
got=$(bash_j 'npx tsc' | env -u F8_REDLINE_LOG HOME=$hv/home F8_MEMINFO=$hv/mem F8_HEAVY_LOCK=$hv/lock $HOOK | id_of); check heavy-direct "$got" "default log"
check H3 "$(jq -r .class "$hv/home/.local/state/f8-redline/heavy.jsonl")" "default heavy.jsonl"
rm -f "$hv/mem"
check allow "$(hid 'npx playwright test')" "unreadable meminfo allows"; check "pass null" "$(rows '"\(.verdict) \(.mem_mb)"')" "row without memory"
# the reason, the row (exact keys, no command text) and the four clients
mem 2000; echo "$T0 1500" >"$hv/lock.info"
want="F8 redline: MemAvailable 2000 MB < 4500 MB: run it as f8-heavy <cmd>, or f8-heavy bash -c '<cmds>' when it has cd, VAR=, a pipe or &&. It waits for memory up to 900 s, so use run_in_background; exit 75 = retry later. [heavy-direct sha=SHA]"
v='cd /sentinel-dir && pnpm build --sentinel'
for c in claude codex hermes agy; do
  case $c in claude) p=$(bash_j "$v"); set --;;
    codex) p=$(bash_j "$v"); set -- --client codex;;
    hermes) p=$(jq -cn --arg v "$v" '{tool_name:"terminal",tool_input:{command:$v}}'); set -- --client hermes;;
    agy) p=$(jq -cn --arg v "$v" '{toolCall:{name:"run_command",args:{CommandLine:$v}}}'); set -- --client agy;; esac
  out=$(hrun "$@" <<<"$p"); r=$(jq -r '.reason // .hookSpecificOutput.permissionDecisionReason' <<<"$out")
  sha=$(sed 's/.* sha=\([0-9a-f]*\)\]$/\1/' <<<"$r"); check "${want/SHA/$sha}" "$r" "heavy reason [$c]"; check 12 "${#sha}" "heavy sha [$c]"
  check "{\"ts\": $T0, \"client\": \"$c\", \"class\": \"H2\", \"need\": 1500, \"mem_mb\": 2000, \"ramp_mb\": 1500, \"verdict\": \"deny\", \"cmd_sha\": \"$sha\"}" "$(cat "$hv/heavy.jsonl")" "heavy row [$c]"
  check 0 "$(cat "$hv/heavy.jsonl" "$hv/d.jsonl" | grep -c sentinel)" "no command text in the logs [$c]"
done
rm -f "$hv/lock.info"
# a fifo as heavy.jsonl: neither blocked by a missing reader nor written to with one
mkdir "$hv/ff"; mkfifo "$hv/ff/heavy.jsonl"; mem 5000
got=$(bash_j 'npx tsc' | F8_MEMINFO=$hv/mem F8_HEAVY_LOCK=$hv/lock F8_REDLINE_LOG=$hv/ff/d.jsonl timeout 5 $HOOK; echo "rc=$?"); check rc=0 "$got" "a fifo as heavy.jsonl does not block"
exec 7<>"$hv/ff/heavy.jsonl"
got=$(bash_j 'npx tsc' | F8_MEMINFO=$hv/mem F8_HEAVY_LOCK=$hv/lock F8_REDLINE_LOG=$hv/ff/d.jsonl timeout 5 $HOOK 7>&-; echo "rc=$?"); check rc=0 "$got" "a fifo with a reader as heavy.jsonl"
got=; read -r -t 1 got <&7; check "" "$got" "nothing is written to a fifo"; exec 7>&-
# an unwritable or switched-off log changes nothing
for c in 'npx tsc' 'npx playwright test'; do for m in 1000 5000; do
  mem $m; a1=$(bash_j "$c" | hrun; echo "rc=$?")
  for l in "" "$t/file/x.jsonl"; do
    a2=$(bash_j "$c" | F8_MEMINFO=$hv/mem F8_HEAVY_LOCK=$hv/lock F8_REDLINE_LOG=$l $HOOK; echo "rc=$?"); check "$a1" "$a2" "heavy.jsonl off/unwritable ($l) at $m MB: $c"
  done
done; done
[ -f "$t/file" ] && [ ! -s "$t/file" ]; check 0 "$?" "unwritable heavy.jsonl path stays untouched"
# a judged command cannot set the overrides; without F8_MEMINFO in the hook's own environment they are ignored
mem 1000; echo "MemAvailable: 9000000 kB" >"$hv/high"
check heavy-direct "$(hid "F8_MEMINFO=$hv/high F8_REDLINE_NOW=1 npx tsc")" "override as a command prefix"
check heavy-direct "$(hid "export F8_MEMINFO=$hv/high F8_HEAVY_LOCK=/x; npx tsc")" "override exported by the command"
echo "5 987654321" >"$hv/lock.info"; rm -f "$hv/heavy.jsonl"
bash_j 'npx tsc' | env -u F8_MEMINFO F8_HEAVY_LOCK=$hv/lock F8_REDLINE_NOW=5 F8_REDLINE_LOG=$hv/d.jsonl $HOOK >/dev/null
check true "$(jq '.ts > 1700000000 and .ramp_mb < 987654321' "$hv/heavy.jsonl")" "clock and .info overrides need F8_MEMINFO"
rm -f "$hv/lock.info"
# another rule's deny wins over the reroute (and then nothing ran, so no row); a user pass lifts this one
check delete-root "$(hid 'pnpm build && rm -rf /root/projects')" "catastrophic before heavy-direct"; check "" "$(rows .class)" "no row for it"
echo "{\"id\": \"heavy-direct\", \"until\": $(($(date +%s)+3600))}" >"$t/allow/h.json"
check allow "$(hid 'npx tsc')" "id pass for heavy-direct"; check pass "$(rows .verdict)" "row of a passed deny"
rm -f "$t/allow/h.json"
# a heavy command with nested quotes: the deny stands (no deny is ever taken back), one heavy row
c='npm test; echo a\ #"$(gh api graphql -f query='\''{viewer{login}}'\'' --jq '\''join(", ")'\'')"'
mem 5000; check ship "$(hid "$c")" "heavy and nested quotes: denied"
check allow "$(hid 'npm test; echo a')" "heavy alone"; check "H2:pass" "$(rows '"\(.class):\(.verdict)"')" "one heavy row"
echo "cases=$n fail=$fail"; exit $fail
