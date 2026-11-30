#!/bin/bash
# test_f8_offload.sh [f8-offload path] — offline checks for shard/f8-offload (2026-11-30). Run inside a proot
# tracer with a live shard daemon. Every case prints PASS/FAIL; the R cases are controls that must differ.
set -u
O=${1:-$(dirname "$0")/../shard/f8-offload}
O=$(readlink -f "$O")
JOBS=/data/data/com.termux/files/usr/tmp/f8-shard
fail=0; n=0
ok()  { n=$((n+1)); echo "PASS $1"; }
bad() { n=$((n+1)); fail=$((fail+1)); echo "FAIL $1: $2"; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1" "got [$2] want [$3]"; fi; }
mytracer=$(awk '/^TracerPid/{print $2}' /proc/self/status)
[ "$mytracer" != 0 ] || { echo "INVALID: not under a proot tracer"; exit 2; }
jobs_before=$(ls -1d "$JOBS"/2* 2>/dev/null | wc -l)
W=$(mktemp -d /tmp/t-offload.XXXXXX)
sl() { ps -eo comm=,args= | awk -v a="$1" '$1=="sleep" && $3==a' | grep -q .; }
kill_sl() { ps -eo pid=,comm=,args= | awk -v a="$1" '$2=="sleep" && $4==a {print $1}' | xargs -r kill 2>/dev/null; }
# baselines: the caller itself may run inside f8-offload (CLAUDE_CODE_SHELL_PREFIX), so count only what the tests add
base_tails=$(ps -eo pid=,comm=,args= | awk '$2=="tail" && /f8-offload\./ {print $1}' | tr '\n' ' ')
base_tmp=$(ls -d /tmp/f8-offload.* 2>/dev/null | tr '\n' ' ')
helpers() { ps -eo pid=,comm=,args= | awk -v b=" $base_tails" '$2=="tail" && /f8-offload\./ && index(b, " " $1 " ")==0' | wc -l; }
newtmp() { local n=0 d; for d in /tmp/f8-offload.*; do [ -e "$d" ] || continue; case " $base_tmp " in *" $d "*) ;; *) n=$((n+1));; esac; done; echo $n; }

# 1 stdout / stderr / exit code
"$O" 'echo hello; echo oops >&2; exit 7' > "$W/o" 2> "$W/e"; rc=$?
check T1.rc "$rc" 7; check T1.out "$(cat "$W/o")" hello; check T1.err "$(cat "$W/e")" oops

# 2 runs under another tracer; R2 control (F8_NO_OFFLOAD) must stay on ours
t=$("$O" "awk '/^TracerPid/{print \$2}' /proc/self/status")
if [ -n "$t" ] && [ "$t" != "$mytracer" ] && [ "$t" != 0 ]; then ok "T2.other_tracer($t)"; else bad T2.other_tracer "tracer [$t] mine $mytracer"; fi
t=$(F8_NO_OFFLOAD=1 "$O" "awk '/^TracerPid/{print \$2}' /proc/self/status")
check R2.control_same_tracer "$t" "$mytracer"

# 3 large output byte-exact
check T3.large_sha "$("$O" 'seq 1 300000' | sha256sum)" "$(seq 1 300000 | sha256sum)"

# 4 quoting, newlines, unicode, expansion happen exactly as bash -c would
s=$'printf "%s|" "a b" \'c"d\' 中文 "$((6*7))"\necho "x\\ty"'
check T4.quoting "$("$O" "$s")" "$(/bin/bash -c "$s")"

# 5 environment and cwd come along
check T5.env_cwd "$(cd /tmp && FOO=bar "$O" 'echo "$FOO $(pwd -P)"')" "bar /tmp"

# 6 Claude-style command string: eval plus the cwd file the CLI reads back
"$O" "source /dev/null && eval 'cd /usr && echo hi' && pwd -P >| $W/cwd" > "$W/o6"
check T6.claude_style "$(cat "$W/o6")|$(cat "$W/cwd" 2>/dev/null)" "hi|/usr"

# 7 SIGTERM to the wrapper stops the command
"$O" 'sleep 31.71; echo done' > "$W/o7" 2>&1 & p=$!
read -t 3 < /dev/zero 2>/dev/null || true
kill -0 $p && sl 31.71 && started=1 || started=0
kill -TERM $p; wait $p; rc=$?
gone=1; for i in $(seq 30); do sl 31.71 || { gone=0; break; }; read -t 0.2 < /dev/zero 2>/dev/null; done
check T7.term "started=$started rc=$rc orphan=$gone" "started=1 rc=143 orphan=0"

# 8 SIGKILL to the wrapper alone: the watchdog under the new tracer stops the command
"$O" 'sleep 32.71' > /dev/null 2>&1 & p=$!
read -t 3 < /dev/zero 2>/dev/null || true
sl 32.71 && started=1 || started=0
kill -KILL $p; wait $p 2>/dev/null
gone=1; for i in $(seq 40); do sl 32.71 || { gone=0; break; }; read -t 0.2 < /dev/zero 2>/dev/null; done
read -t 2 < <(sleep 2)
check T8.kill_watchdog "started=$started orphan=$gone helpers=$(helpers) tmp=$(newtmp)" "started=1 orphan=0 helpers=0 tmp=0"
kill_sl 32.71

# 9 no f8-shard: runs in place
t=$(F8_OFFLOAD_SHARD=/nonexistent "$O" "echo x; awk '/^TracerPid/{print \$2}' /proc/self/status" | tr '\n' ' ')
check T9.no_shard_in_place "$t" "x $mytracer "

# 10 f8-shard refuses before starting: runs in place exactly once
cat > "$W/refuse" <<'EOF'
#!/bin/bash
echo "F8_SHARD_REFUSE test" >&2; exit 3
EOF
chmod +x "$W/refuse"
F8_OFFLOAD_SHARD=$W/refuse "$O" "echo once >> $W/count; echo ran"; rc=$?
check T10.refuse_fallback_once "rc=$rc runs=$(wc -l < "$W/count")" "rc=0 runs=1"

# 11 a command killed by a signal reports 128+n
"$O" 'kill -9 $$'; check T11.signal_rc "$?" 137

# 12 a daemon the command leaves behind keeps running, as without the prefix
"$O" 'nohup sleep 7.31 > /dev/null 2>&1 &'
read -t 1 < /dev/zero 2>/dev/null || true
sl 7.31 && alive=1 || alive=0
check T12.daemon_survives "$alive" 1
kill_sl 7.31

# 15 stdout and stderr to one file (the Bash tool's case) keep their interleaved order
"$O" 'for i in 1 2 3 4 5; do echo o$i; echo e$i >&2; done' > "$W/o15" 2>&1
check T15.same_file_order "$(tr '\n' ' ' < "$W/o15")" "o1 e1 o2 e2 o3 e3 o4 e4 o5 e5 "

# 16 SIGINT works inside the script (the shard daemon starts jobs with INT/QUIT/HUP ignored)
s=$(date +%s); r=$("$O" 'sleep 33.71 & kill -INT $!; wait $!; echo $?'); e=$(( $(date +%s) - s ))
check T16.sigint_default "$r fast=$([ "$e" -lt 10 ] && echo 1 || echo 0)" "130 fast=1"
kill_sl 33.71

# 13 cleanup: no wrapper temp dirs, no job dirs (they hold a copy of the environment)
check T13.tmp_clean "$(newtmp)" 0
check T13.jobs_clean "$(ls -1d "$JOBS"/2* 2>/dev/null | wc -l)" "$jobs_before"

# 17 hooks keep their stdin JSON (CLAUDE_PROJECT_DIR set => in place); R17 red control: a Bash-tool command still gets /dev/null
check T17.hook_stdin "$(echo '{"k":1}' | CLAUDE_PROJECT_DIR=/x "$O" 'cat')" '{"k":1}'
check R17.bash_tool_stdin "$(echo '{"k":1}' | env -u CLAUDE_PROJECT_DIR "$O" 'cat')" ''

# 14 overhead, informational
for i in 1 2 3 4 5; do s=$(date +%s%N); "$O" true; e=$(date +%s%N); echo $(( (e - s) / 1000000 )); done | sort -n | tr '\n' ' ' | sed 's/^/INFO T14.overhead_ms /;s/$/\n/'
for i in 1 2 3; do s=$(date +%s%N); F8_NO_OFFLOAD=1 "$O" true; e=$(date +%s%N); echo $(( (e - s) / 1000000 )); done | sort -n | tr '\n' ' ' | sed 's/^/INFO R14.in_place_ms /;s/$/\n/'

rm -rf "$W"
echo "RESULT $((n - fail))/$n"; [ "$fail" = 0 ] && echo F8_OFFLOAD_TESTS_PASS || echo F8_OFFLOAD_TESTS_FAIL
[ "$fail" = 0 ]
