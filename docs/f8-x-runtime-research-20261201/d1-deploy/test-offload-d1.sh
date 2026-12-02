#!/bin/bash
# test-offload-d1.sh — offline check of the D1 branch in d1-deploy/f8-offload (run inside the PRoot guest: needs
# TracerPid != 0). Stubs: a process whose comm is "f8d7" (a copy of sleep), a socket file, a client, a shard that
# refuses (rc 3 -> f8-offload runs the script in place), a starter. Nothing live is touched.
set -u
H=$(cd "$(dirname "$0")" && pwd); O=$H/f8-offload; t=$(mktemp -d); pass=0; fail=0
trap 'kill "$sp" "$op" ${zp:-} 2>/dev/null; rm -rf "$t"' EXIT
mkdir -p "$t/conf" "$t/run"
cp /bin/sleep "$t/f8d7"; "$t/f8d7" 300 & sp=$!; sleep 300 & op=$!
python3 -c 'import socket,sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])' "$t/run/f8d7.sock"
printf '#!/bin/bash\necho "CLIENT sock=$F8C_SOCK script=$1"\n' > "$t/client"
printf '#!/bin/bash\ntouch %s/shard.called; exit 3\n' "$t" > "$t/shard"
printf '#!/bin/bash\ntouch %s/starter.called\n' "$t" > "$t/starter"
chmod +x "$t/client" "$t/shard" "$t/starter"
st() { awk '{print $22}' "/proc/$1/stat"; }
CL=$t/client
SCR='echo INPLACE; [ -z "${F8D7_SKIP:-}${F8C_FALLBACK:-}" ] || echo LEAK'
run() { rm -f "$t/shard.called" "$t/starter.called"
  out=$(env F8D7_CONF="$t/conf" F8D7_RUN="$t/run" F8D7_CLIENT="$CL" F8D7_SELF="$O" F8D7_STARTER="$t/starter" F8_OFFLOAD_SHARD="$t/shard" "$@" "$O" "$SCR" 2>&1); sleep 0.5
  got="$( [ -e "$t/shard.called" ] && echo shard)$( [ -e "$t/starter.called" ] && echo +starter)"; }
chk() { if [ "$1" = "$2" ]; then pass=$((pass+1)); echo "ok   $3"; else fail=$((fail+1)); echo "FAIL $3: want [$1] got [$2]"; fi; }
touch "$t/conf/enabled"
echo "$sp $(st $sp)" > "$t/run/f8d7.pid"
run;               chk "CLIENT sock=$t/run/f8d7.sock script=$SCR|" "$out|$got" "enabled + alive -> f8c5, no shard"
echo "$sp 1" > "$t/run/f8d7.pid"
run;               chk "INPLACE|shard+starter" "$out|$got" "starttime mismatch (pid reuse) -> v1 shard path + background start"
run;               chk "INPLACE|shard" "$out|$got" "start stamp < 60 s old -> no second start"
rm -f "$t/conf/start.stamp"; echo "$op $(st $op)" > "$t/run/f8d7.pid"
run;               chk "INPLACE|shard+starter" "$out|$got" "pidfile names a process that is not f8d7 -> not alive"
rm -f "$t/conf/start.stamp"; echo "$sp $(st $sp)" > "$t/run/f8d7.pid"; mv "$t/run/f8d7.sock" "$t/run/x.sock"
run;               chk "INPLACE|shard+starter" "$out|$got" "socket missing -> not alive"
mv "$t/run/x.sock" "$t/run/f8d7.sock"; touch "$t/conf/disabled"
run;               chk "INPLACE|shard" "$out|$got" "disabled flag -> v1, no start"
rm -f "$t/conf/disabled" "$t/conf/enabled"
run;               chk "INPLACE|shard" "$out|$got" "not enabled -> v1 (current behaviour)"
touch "$t/conf/enabled"
run env CLAUDE_PROJECT_DIR=/x; chk "INPLACE|" "$out|$got" "hook/MCP (CLAUDE_PROJECT_DIR) -> in place, untouched"
run env F8_NO_OFFLOAD=1;       chk "INPLACE|" "$out|$got" "F8_NO_OFFLOAD -> in place"
echo garbage > "$t/conf/start.stamp"; echo "$sp 1" > "$t/run/f8d7.pid"
run;               chk "INPLACE|shard+starter" "$out|$got" "malformed stamp is treated as old"
echo $((EPOCHSECONDS + 86400)) > "$t/conf/start.stamp"
run;               chk "INPLACE|shard+starter" "$out|$got" "stamp in the future (clock went back) -> start anyway"
rm -f "$t/conf/start.stamp"; echo 5 > "$t/run/start.failcount"
run;               chk "INPLACE|shard" "$out|$got" "5 failed starts -> no more auto-start, v1"
rm -f "$t/run/start.failcount" "$t/conf/start.stamp"; echo "$sp $(st $sp)" > "$t/run/f8d7.pid"; CL=$t/nonexistent
run;               chk "INPLACE|shard+starter" "$out|$got" "client missing -> v1 (not rc 127)"
CL=$t/client; rm -f "$t/conf/start.stamp"
bash -c "cp /bin/true $t/z/f8d7 2>/dev/null || { mkdir -p $t/z; cp /bin/true $t/z/f8d7; }; $t/z/f8d7 & exec sleep 300" & zp=$!; sleep 0.5
zc=$(for c in /proc/[0-9]*; do [ "$(awk '{print $4}' $c/stat 2>/dev/null)" = "$zp" ] && echo "${c#/proc/}"; done | head -1)
echo "$zc $(st $zc)" > "$t/run/f8d7.pid"; zs=$(awk '{print $2 $3}' /proc/$zc/stat)
run;               chk "(f8d7)Z|INPLACE|shard+starter" "$zs|$out|$got" "zombie f8d7 -> not alive"; kill $zp 2>/dev/null
rm -f "$t/conf/start.stamp" "$t/conf/fallback.log"; echo "$sp $(st $sp)" > "$t/run/f8d7.pid"
run env F8D7_SKIP=1; chk "INPLACE|shard|1" "$out|$got|$(wc -l < "$t/conf/fallback.log")" "F8D7_SKIP (handed back by f8c5) -> v1, logged, not leaked to the script"
# end to end with the real client: f8c5 cannot connect (socket without listener) -> execs f8-offload again -> v1
if gcc -O2 -o "$t/f8c5" "$H/../device-packs/ca1/f8c5.c" 2>/dev/null; then
  CL=$t/f8c5; rm -f "$t/conf/fallback.log"
  run;             chk "INPLACE|shard|1" "$out|$got|$(wc -l < "$t/conf/fallback.log" 2>/dev/null)" "real f8c5, connect refused -> back to f8-offload -> v1 (never in place first)"
  chk "conn" "$(awk '{print $2}' "$t/conf/fallback.log")" "hand-back reason logged (conn) for reconciliation"
  CL=$t/client
else chk built not-built "build f8c5"; fi
# starter chain fails before f8d7-start.sh runs (no start.rc) -> f8-offload counts it; with start.rc it does not
rm -f "$t/conf/start.stamp" "$t/run/start.failcount" "$t/run/start.rc"; echo "$sp 1" > "$t/run/f8d7.pid"
printf '#!/bin/bash\nexit 4\n' > "$t/starter-bad"; printf '#!/bin/bash\necho 4 > %s/run/start.rc; exit 4\n' "$t" > "$t/starter-ran"; chmod +x "$t/starter-bad" "$t/starter-ran"
run env F8D7_STARTER="$t/starter-bad"; chk "1" "$(cat "$t/run/start.failcount" 2>/dev/null)" "starter chain failed before the script -> failcount +1"
rm -f "$t/conf/start.stamp" "$t/run/start.failcount"; echo 0 > "$t/run/start.rc"   # stale rc of an earlier success
run env F8D7_STARTER="$t/starter-bad"; chk "1" "$(cat "$t/run/start.failcount" 2>/dev/null)" "chain failed with a stale start.rc=0 left over -> still counted (P0 red control)"
rm -f "$t/conf/start.stamp" "$t/run/start.failcount"
run env F8D7_STARTER="$t/starter-ran"; chk "" "$(cat "$t/run/start.failcount" 2>/dev/null)" "script ran (start.rc exists) -> f8-offload does not count again"
# f8c5 does not forward F8C_* into the command's environment (daemon side stand-in records the request)
if [ -x "$t/f8c5" ]; then
  python3 -c '
import socket, sys, os
s = socket.socket(socket.AF_UNIX); s.bind(sys.argv[1]); s.listen(1)
c, _ = s.accept(); d = b""
while b"\0" in d or not d:
    try:
        x = c.recv(65536)
    except OSError: break
    d += x
    if not x or len(d) > 2000: break
open(sys.argv[2], "w").write("F8C" if b"F8C_" in d else "clean")
c.sendall(b"pid 1\nrc 0\n"); c.close()' "$t/envd.sock" "$t/envd.out" & ep=$!; sleep 0.5
  F8C_SOCK=$t/envd.sock F8C_FALLBACK=$O F8C_OTHER=x "$t/f8c5" true; r=$?; wait $ep 2>/dev/null
  chk "0|clean" "$r|$(cat "$t/envd.out" 2>/dev/null)" "f8c5 strips F8C_* from the forwarded environment"
fi
# supervisor's unhealthy flag: a live daemon is bypassed while it is set
rm -f "$t/conf/start.stamp"; echo "$sp $(st $sp)" > "$t/run/f8d7.pid"; touch "$t/run/unhealthy"
run;               chk "INPLACE|shard" "$(echo "$out")|${got%+starter}" "unhealthy flag -> v1 even though the daemon looks alive"
rm -f "$t/run/unhealthy"
echo "summary: $pass passed, $fail failed"; [ "$fail" = 0 ]
