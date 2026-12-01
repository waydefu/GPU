C=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/v2/f8c
ok(){ [ "$1" = "$2" ] && echo "PASS $3" || echo "FAIL $3 (got '$1' want '$2')"; }
$C 'exit 0'; ok $? 0 rc0; $C 'exit 7'; ok $? 7 rc7; $C 'nonexistent_cmd_zz'; ok $? 127 rc127; $C 'kill -9 $$'; ok $? 137 sigkill-as-137
a=$($C 'seq 1 300000; seq 1 3 >&2' 2>&1 | md5sum); b=$(bash -c 'seq 1 300000; seq 1 3 >&2' 2>&1 | md5sum); ok "$a" "$b" "big-output-md5(stdout+stderr 合流順序)"
a=$(FOO=bar $C 'echo $FOO'); ok "$a" bar env; cd /usr/lib; a=$($C pwd); ok "$a" /usr/lib cwd; cd /
a=$($C 'ls /proc/self/fd | wc -l; readlink /proc/self/fd/0'); echo "stdin/fd: $(echo $a|tr '\n' ' ')"
a=$($C 'grep TracerPid /proc/self/status' | awk '{print ($2>0)}'); ok $a 1 "子指令確在新 tracer 下(TracerPid>0)"
mine=$(grep TracerPid /proc/self/status | awk '{print $2}'); theirs=$($C 'grep TracerPid /proc/self/status' | awk '{print $2}'); [ "$mine" != "$theirs" ] && echo "PASS 新 tracer≠呼叫者 tracer ($mine vs $theirs)" || echo "FAIL same tracer"
# 孤兒：client 被 SIGKILL
$C 'echo $$ > /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/orph.pid; sleep 30' & cp=$!; sleep 0.6; kill -9 $cp; sleep 0.5; op=$(cat /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/orph.pid); [ -d /proc/$op ] && echo "FAIL 孤兒 $op 仍存活" || echo "PASS client SIGKILL 後子行程已被清除"
# 後備：daemon 不在 → in-place
F8C_SOCK=/nonexistent a=$($C 'echo fallback-ok'); ok "$a" fallback-ok "daemon 不在→in-place"
# 紅色對照：把 daemon 回覆改成「不接受」不可行→改測「呼叫者無 tracer」→ in-place
