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
  out=$(env F8FP_CONF="$t/nofp" F8D7_CONF="$t/conf" F8D7_RUN="$t/run" F8D7_CLIENT="$CL" F8D7_SELF="$O" F8D7_STARTER="$t/starter" F8_OFFLOAD_SHARD="$t/shard" "$@" "$O" "$SCR" 2>&1); sleep 0.5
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
# --- P2 fast path under D1 (docs/F8-FASTPATH-P2-DESIGN-20261208.md) ---
# fake fp install under a test prefix; fake caller-tracer argv/environ; a client stub that shows F8C_FP and the script
rm -f "$t/conf/start.stamp"; echo "$sp $(st $sp)" > "$t/run/f8d7.pid"
FPD=$t/fpout1/; mkdir -p "$FPD/bin" "$FPD/lib" "$FPD/libexec" "$t/fpc" "$t/root/usr/bin"
TRX=$(readlink -f "/proc/$(awk '/^TracerPid/{print $2}' /proc/self/status)/exe")
ln -s "$TRX" "$FPD/bin/proot-fp"; : > "$FPD/lib/libf8fp.so"; : > "$FPD/libexec/loader"
echo "$FPD" > "$t/fpc/enabled"
printf '%s\0' /x/proot --rootfs=/r --bind=/a:/b --bind=/c --link2symlink /bin/bash > "$t/tcmd"
printf '%s\0' X=1 "PROOT_L2S_DIR=$t/root/.l2s" > "$t/tenv"
printf '#!/bin/bash\nprintf "FP=%%s|%%s" "${F8C_FP:-}" "$1"\n' > "$t/client-fp"; chmod +x "$t/client-fp"
runfp() { out=$(env F8D7_CONF="$t/conf" F8D7_RUN="$t/run" F8D7_CLIENT="$t/client-fp" F8D7_SELF="$O" F8D7_STARTER="$t/starter" \
  F8_OFFLOAD_SHARD="$t/shard" F8FP_CONF="$t/fpc" F8FP_PREFIX="$t/fpout" F8FP_TRACER_CMDLINE="$t/tcmd" F8FP_TRACER_ENVIRON="$t/tenv" \
  "$@" "$O" "$SCR" 2>&1); }
runfp;                        chk "FP=|$SCR" "$out" "fp enabled, no bash-enabled -> no flag, script unchanged"
runfp env F8_SHARD_PROOT="${FPD}bin/proot-fp"; chk "FP=1|$SCR" "$out" "P1 git (F8_SHARD_PROOT = enabled proot-fp) -> flag, script unchanged"
runfp env F8_SHARD_PROOT=/elsewhere/proot-fp;  chk "FP=|$SCR" "$out" "F8_SHARD_PROOT naming another binary -> no flag"
touch "$t/fpc/bash-enabled"
runfp;                        chk "FP=|$SCR" "$out" "bash-enabled but no P2-EXECSTRIP (proot-fp without patch 17) -> no flag, no prefix"
echo patch17 > "${FPD}P2-EXECSTRIP"
runfp; w=$out
chk 'FP=1|__f8u=$_ __f8t=0' "${out%%;*}" "bash-enabled + P2-EXECSTRIP -> flag and guarded prefix"
chk "$SCR|no-newline" "${out: -${#SCR}}|$([[ $out == *$'\n'* ]] && echo newline || echo no-newline)" "prefix is on the script's first line; original script at the end, unchanged"
runfp env F8FP_TRACER_CMDLINE="$t/missing"; chk "FP=|$SCR" "$out" "tracer cmdline unreadable -> no flag, no error text"
runfp env F8FP_TRACER_ENVIRON="$t/missing"; chk "FP=|$SCR" "$out" "tracer environ unreadable -> no flag, no error text"
runfp env F8_NO_FP=1;         chk "FP=|$SCR" "$out" "F8_NO_FP (f8-git comparison run) -> no flag, no prefix"
touch "$t/fpc/disabled"; runfp; chk "FP=|$SCR" "$out" "fp disabled -> no flag"; rm -f "$t/fpc/disabled"
echo /data/elsewhere/ > "$t/fpc/enabled"; runfp; chk "FP=|$SCR" "$out" "enabled names a dir outside the install prefix -> no flag"
echo "$t/fpout1/../fpout1/" > "$t/fpc/enabled"; runfp; chk "FP=|$SCR" "$out" "enabled path with .. -> no flag"
echo "$FPD" > "$t/fpc/enabled"
printf '%s\0' /x/proot --rootfs=/r --bind=/a:/b -b /c /bin/bash > "$t/tcmd"; runfp; chk "FP=|$SCR" "$out" "unknown tracer option (-b, value in next word) -> fail closed, no flag"
printf '%s\0' /x/proot --rootfs=/r --link2symlink /bin/bash > "$t/tcmd"; runfp; chk "FP=|$SCR" "$out" "no bind in tracer argv -> no flag"
printf '%s\0' /x/proot --rootfs=/r --bind=/a:/b --bind=/c --link2symlink /bin/bash > "$t/tcmd"
printf '%s\0' X=1 > "$t/tenv"; runfp; chk "FP=|$SCR" "$out" "no PROOT_L2S_DIR -> no flag"
printf '%s\0' X=1 "PROOT_L2S_DIR=$t/root/.l2s" > "$t/tenv"
out=$(env F8D7_SKIP=1 F8C_FP=1 F8FP_CONF="$t/nofp" F8D7_CONF="$t/conf" F8D7_RUN="$t/run" F8_OFFLOAD_SHARD="$t/shard" "$O" 'echo "fp=${F8C_FP:-} hb=${F8FP_HANDBACK:-}"' 2>&1)
chk "fp= hb=" "$out" "handed back by f8c (F8D7_SKIP) -> v1, F8C_FP not left in the command's environment, no F8FP_HANDBACK for an unwrapped script"
# the generated prefix itself: under a tracer that IS the enabled proot-fp (symlink to this tracer) -> preload set;
# under one that is not -> no preload, one log line; exit status and $0 of the script kept
P=${w#FP=1|}; P=${P%"$SCR"}
r=$(bash -c "$P"'echo "pre=${LD_PRELOAD:-none} root=${F8FP_ROOT:-} binds=${F8FP_BINDS:-} t=${__f8t:-gone}${__f8u:-gone}$(type -t __f8r) 0=$0"; exit 7' zero); rc=$?
chk "pre=${FPD}lib/libf8fp.so root=$t/root binds=/b:/c t=gonegone 0=zero|7" "$r|$rc" "prefix under proot-fp: preload, root, binds set; helper vars and function gone; \$0 and rc kept"
L='echo "l=$LINENO u=$_"
echo "l=$LINENO"'
chk "$(env _=/u/x bash -c "$L")" "$(env _=/u/x bash -c "$P$L")" "prefix keeps LINENO and the script's initial \$_"
rm -f "$FPD/bin/proot-fp"; cp /bin/true "$FPD/bin/proot-fp"; : > "$t/fpc/log"
r=$(bash -c "$P"$'\n''echo "pre=${LD_PRELOAD:-none}"; exit 3'); rc=$?
chk "pre=none|3|1" "$r|$rc|$(grep -c 'not under proot-fp' "$t/fpc/log")" "prefix under another tracer: no preload, rc kept, one log line"
chk "" "$( [ -e "$t/fpc/disabled" ] && echo disabled)" "guard mismatch does not write disabled"
: > "$t/fpc/log"
out=$(env F8D7_SKIP=1 F8FP_CONF="$t/nofp" F8D7_CONF="$t/conf" F8D7_RUN="$t/run" F8_OFFLOAD_SHARD="$t/shard" "$O" "$P"'echo "pre=${LD_PRELOAD:-none} hb=${F8FP_HANDBACK:-}"' 2>&1)
chk "pre=none hb=|0" "$out|$(grep -c 'not under proot-fp' "$t/fpc/log")" "wrapped script handed back (v1 runs it, not proot-fp) -> no preload, no log line, F8FP_HANDBACK gone"
echo "summary: $pass passed, $fail failed"; [ "$fail" = 0 ]
