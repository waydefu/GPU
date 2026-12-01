#!/bin/bash
# Offline checks for shard/f8-git (the ~/.local/bin/git wrapper), 2026-12-01. Run under a proot tracer (f8-offload
# needs one). A fake git reports its own TracerPid, so "offloaded" is observed, not assumed.
# R cases are the red-on-purpose controls: they must show what the wrapper changes.
set -u
export F8FP_CONF=/nonexistent   # keep the live fast-path switch (/root/.config/f8fp) out of these old-path cases
HERE=$(cd "$(dirname "$0")/.." && pwd); WRAP=${F8_GIT_WRAP:-$HERE/shard/f8-git}
W=$(mktemp -d /tmp/t-f8git-XXXX); n=0; fails=0
# check <name> <1 if ok> [info]; an empty, unquoted $(...) shifts info into $2, so print whatever came after the name
check() { n=$((n+1)); if [ "${2:-}" = 1 ]; then echo "PASS $1"; else fails=$((fails+1)); echo "FAIL $1 ${3:-${2:-}}"; fi; }
cat > "$W/fakegit" <<'EOF'
#!/bin/bash
for a in "$@"; do [ "$a" = slow ] && exec -a "f8git-slow-$F8_TOKEN" bash -c 'sleep 30; :'; done
echo "tracer=$(awk '/^TracerPid:/{print $2}' /proc/self/status) lcm=${LC_MESSAGES-unset} args=$*"
for a in "$@"; do [ "$a" = --stdin ] && { printf 'stdin='; cat; echo; }; done
exit 0
EOF
chmod +x "$W/fakegit"
# run "$WRAP args..." from a parent whose argv[0] is $1; prints the wrapper's stdout, then "rc=<n>"
from() { local p=$1; shift; F8_ARGS=$(printf '%s\037' "$@") exec -a "$p" python3 -c '
import os, subprocess, sys
r = subprocess.run([os.environ["F8_WRAP"]] + os.environ["F8_ARGS"].split("\x1f")[:-1], capture_output=True, input=os.environ.get("F8_IN", "").encode())
sys.stdout.write(r.stdout.decode(errors="replace")); os.environ.get("F8_OUT") and open(os.environ["F8_OUT"], "wb").write(r.stdout); sys.stdout.write("stderr=" + r.stderr.decode(errors="replace").replace("\n", " ") + "\n"); print("rc=%d" % r.returncode)'; }
export F8_WRAP=$WRAP
DESK="/usr/lib/claude-desktop/claude-desktop --type=utility"; CLI="/root/.config/Claude/claude-code/2.1.330/x/claude --output-format stream-json"
me=$(awk '/^TracerPid:/{print $2}' /proc/self/status)
tr_of() { sed -n 's/^tracer=\([0-9]*\).*/\1/p' <<< "$1"; }

# R1 another caller (a shell): in place on our tracer, locale untouched
o=$( (F8_GIT_REAL=$W/fakegit from /bin/bash status) ); check R1.other_caller_in_place $([ "$(tr_of "$o")" = "$me" ] && grep -q "lcm=unset" <<< "$o" && echo 1) "$o"
# 2 Claude Desktop + status: offloaded (another tracer), English messages
o=$( (F8_GIT_REAL=$W/fakegit from "$DESK" --no-optional-locks -c core.quotepath=false status --porcelain=v2 -z) ); t=$(tr_of "$o")
check T2.desktop_status_offloaded $([ -n "$t" ] && [ "$t" != "$me" ] && [ "$t" != 0 ] && grep -q "lcm=C" <<< "$o" && echo 1) "$o"
# 3 Claude Code CLI + -C <dir> diff: the subcommand is found after -C's value; offloaded
o=$( (F8_GIT_REAL=$W/fakegit from "$CLI" -C "$W" diff --stat) ); t=$(tr_of "$o")
check T3.cli_dash_C_diff_offloaded $([ -n "$t" ] && [ "$t" != "$me" ] && echo 1) "$o"
# 4 Desktop + rev-parse (cheap, not listed): in place, but English
o=$( (F8_GIT_REAL=$W/fakegit from "$DESK" rev-parse HEAD) ); check T4.desktop_cheap_in_place_english $([ "$(tr_of "$o")" = "$me" ] && grep -q "lcm=C" <<< "$o" && echo 1) "$o"
# 5 Desktop + a listed subcommand that reads stdin: in place, stdin reaches git
o=$( (F8_IN=hello F8_GIT_REAL=$W/fakegit from "$DESK" ls-files --stdin) ); check T5.stdin_stays_in_place $([ "$(tr_of "$o")" = "$me" ] && grep -q "stdin=hello" <<< "$o" && echo 1) "$o"
# 6 F8_NO_OFFLOAD=1 keeps it in place
o=$( (F8_NO_OFFLOAD=1 F8_GIT_REAL=$W/fakegit from "$DESK" status) ); check T6.no_offload_env $([ "$(tr_of "$o")" = "$me" ] && echo 1) "$o"

# real git
R=$W/repo; mkdir "$R" && cd "$R" && /usr/bin/git init -q && /usr/bin/git config user.email t@t && /usr/bin/git config user.name t
printf 'a\n' > a.txt; printf 'b\n' > '中文 檔.txt'; /usr/bin/git add . && /usr/bin/git commit -qm init; printf 'a2\n' >> a.txt; printf 'u\n' > untracked.txt
LC_MESSAGES=C /usr/bin/git -c core.quotepath=false status --porcelain=v2 --branch -z > "$W/want"
(F8_OUT=$W/got from "$DESK" -c core.quotepath=false status --porcelain=v2 --branch -z >/dev/null)
check T7.real_status_bytes_identical $([ -s "$W/want" ] && cmp -s "$W/want" "$W/got" && echo 1) "$(od -c "$W/got" | head -2)"
o=$(from "$DESK" diff --exit-code); check T8.real_diff_exit_code_1 $(grep -q "^rc=1$" <<< "$o" && grep -q "^+a2" <<< "$o" && echo 1) "$(tail -2 <<< "$o")"
o=$(F8_IN=hello from "$DESK" hash-object --stdin); check T9.real_hash_object_stdin $(grep -q "^b6fc4c620b67d95f953a5c1c1230aaab5db5a1b0" <<< "$o" && echo 1) "$o"
cd "$W"
# R10 control: plain git in a non-repo prints this box's zh_TW message (what Claude could not match)
e=$(/usr/bin/git status 2>&1); check R10.plain_git_not_english $(! grep -q "not a git repository" <<< "$e" && echo 1) "$e"
o=$(from "$DESK" status --porcelain=v2); check T10.desktop_non_repo_english_128 $(grep -q "not a git repository" <<< "$o" && grep -q "^rc=128$" <<< "$o" && echo 1) "$o"
# 11 SIGTERM to the wrapper stops the offloaded git (Desktop kills git on timeout)
export F8_TOKEN=$$-$RANDOM
( F8_GIT_REAL=$W/fakegit F8_WRAP=$WRAP exec -a "$DESK" python3 -c '
import os, subprocess, time
p = subprocess.Popen([os.environ["F8_WRAP"], "log", "slow"]); time.sleep(2.5); p.terminate(); p.wait(10)' ) &
sleep 1.5; up=$(pgrep -f "f8git-slow-$F8_TOKEN" | head -1); wait
for _ in 1 2 3 4 5 6; do pgrep -f "f8git-slow-$F8_TOKEN" >/dev/null || break; sleep 0.5; done
check T11.sigterm_stops_offloaded $([ -n "$up" ] && ! pgrep -f "f8git-slow-$F8_TOKEN" >/dev/null && echo 1) "seen=$up left=$(pgrep -f "f8git-slow-$F8_TOKEN")"
rm -rf "$W"
echo "RESULT $((n-fails))/$n"; [ $fails = 0 ] && echo F8_GIT_TESTS_PASS || echo F8_GIT_TESTS_FAIL; exit $((fails>0))
