#!/bin/bash
# test-fp-d7.sh — integration test of the fp tracer in f8d7 (fast-path P2 S1) and the client f8c6 (S2).
# Runs in the PRoot guest (a Claude Bash call). Starts its OWN daemons natively (termux-bg-run -> d1-deploy/f8d7-start.sh
# with F8D7_RUN/F8D7_BIN pointing under $B/run-test, no supervisor), sends commands with f8c6 and stops every daemon it
# started by its recorded pid at the end (construction: pid + cmdline are printed). The live daemon is not touched.
# Prebuilt binaries (build-f8d7.sh, allowlist = out8 proot-fast8), each NAMED f8d7 (f8d7-start.sh checks the comm):
#   $B/bin/fp/f8d7    F8D_FP_DIR=$FPD   (env BIN_FP=<path to a binary named f8d7> replaces it, e.g. the integration build)
#   $B/bin/nofp/f8d7  no F8D_FP_DIR
#   $B/bin/mut/f8d7   RED: copy of the crate with `fp: fp_flag(fields[0])` replaced by `fp: false` in proto.rs, F8D_FP_DIR=$FPD
# Items: (a) fp build + F8C_FP=1 -> proot-fp with the outfp loaders; (b) fp build, no flag (and F8C_FP != "1") -> proot-fast8;
# (c) no-fp build + F8C_FP=1 -> proot-fast8 and one log line; (d) rc/stdout/stderr relayed in every case;
# (e) red: the mutant daemon, and f8c5 (no flag support), must fail the (a) check.
set -u
H=$(cd "$(dirname "$0")" && pwd); CA1=${H%/*}; START=$(cd "$H/../../.." && pwd)/d1-deploy/f8d7-start.sh
B=${F8D7_P2:-/data/data/com.termux/files/home/build/f8d7-p2}; RT=$B/run-test
FPD=${FPD:-/data/data/com.termux/files/home/build/proot-fast/outfp-20261201-9e8e24e3}
FAST8=/data/data/com.termux/files/home/build/proot-fast/out8/bin/proot-fast8
TB=/data/data/com.termux/files/usr/bin
pass=0; fail=0
chk() { if [ "$1" = "$2" ]; then pass=$((pass+1)); echo "ok   $3"; else fail=$((fail+1)); echo "FAIL $3: want [$1] got [$2]"; fi; }
[ -x "$START" ] || [ -r "$START" ] || { echo "no $START"; exit 2; }
bin() { if [ "$1" = fp ] && [ -n "${BIN_FP:-}" ]; then echo "$BIN_FP"; else echo "$B/bin/$1/f8d7"; fi; }
for v in fp nofp mut; do [ -x "$(bin $v)" ] || { echo "missing $(bin $v) (see header)"; exit 2; }; done
mkdir -p "$RT"
cp "$START" "$RT/f8d7-start.sh"; START=$RT/f8d7-start.sh   # the daemon runs natively: /root/projects is a guest-only path
gcc -O2 -Wall -o "$RT/f8c6" "$CA1/f8c6.c" && gcc -O2 -Wall -o "$RT/f8c5" "$CA1/f8c5.c" || { echo "cannot build the clients"; exit 2; }
printf '#!/bin/sh\necho FALLBACK\nexit 99\n' > "$RT/fallback.sh"; chmod 700 "$RT/fallback.sh"
MYT=$(sed -n 's/^TracerPid:[[:space:]]*//p' /proc/self/status)
myldr=$(tr '\0' '\n' < "/proc/$MYT/environ" | grep '^PROOT_LOADER' | sed 's/^/env:/')

ours() { # pid -> success if it is an f8d7 started by this test (comm f8d7, cmdline names $RT)
  [ "$(sed -n 's/^Name:\t//p' "/proc/$1/status" 2>/dev/null)" = f8d7 ] && grep -qaF "$RT/" "/proc/$1/cmdline" 2>/dev/null; }
stop() { local p; { read -r p _ < "$RT/$1/f8d7.pid"; } 2>/dev/null || return 0
  if ours "$p"; then echo "construction: TERM pid=$p cmdline=$(tr '\0' ' ' < /proc/$p/cmdline)"; kill "$p"; fi
  for _ in $(seq 1 20); do ours "$p" || break; sleep 0.1; done; rm -f "$RT/$1/f8d7.pid" "$RT/$1/f8d7.sock"; }
trap 'for v in fp nofp mut; do stop $v; done' EXIT
start() { # variant -> daemon running on $RT/<v>/f8d7.sock
  local R=$RT/$1; stop "$1"; mkdir -p "$R"; rm -f "$R/f8d7.log" "$R/start.rc"
  printf '#!%s/bash\nexport F8D7_RUN=%q F8D7_BIN=%q F8D7_SUPERVISE=/nonexistent F8D7_MAX_ACTIVE=4\nexec %s/bash %q\n' \
    "$TB" "$R" "$(bin "$1")" "$TB" "$START" > "$R/launch.sh"; chmod 700 "$R/launch.sh"
  termux-bg-run --rc-file "$R/start.rc" --timeout 60 "$R/launch.sh" > "$R/bg-run.out" 2>&1
  local p=; { read -r p _ < "$R/f8d7.pid"; } 2>/dev/null
  if [ "$(cat "$R/start.rc" 2>/dev/null)" = 0 ] && [ -n "$p" ] && ours "$p"; then echo "started $1 daemon pid=$p"; return 0; fi
  echo "cannot start the $1 daemon:"; cat "$R/bg-run.out" "$R/start.log" 2>/dev/null; exit 3; }

SCRIPT='t=$(sed -n "s/^TracerPid:[[:space:]]*//p" /proc/self/status); echo "tracer=$t"; echo "exe=$(readlink /proc/$t/exe)"
tr "\0" "\n" < /proc/$t/environ | grep "^PROOT_LOADER" | sed "s/^/env:/"; echo "f8c=$(env | grep -c "^F8C_")"
echo to-stderr >&2; exit 7'
send() { # variant client F8C_FP-value -> $o (stdout) $e (stderr) $rc
  o=$(env -u F8C_FP ${3:+F8C_FP=$3} F8C_SOCK="$RT/$1/f8d7.sock" F8C_FALLBACK="$RT/fallback.sh" "$RT/$2" "$SCRIPT" 2> "$RT/err"); rc=$?
  e=$(cat "$RT/err"); }
# (d) + "really relayed by a new tracer": rc, stderr, no F8C_* in the command, not run in place / by the fallback
relayed() { local t; t=$(sed -n 's/^tracer=//p' <<< "$o")
  chk "7|to-stderr|f8c=0|new" "$rc|$e|$(grep '^f8c=' <<< "$o")|$([ -n "$t" ] && [ "$t" != "$MYT" ] && echo new || echo "same:$t")" "$1: rc, stdout, stderr relayed by a new tracer"; }
exe_env() { printf '%s\n' "$(sed -n 's/^exe=//p' <<< "$o")" "$(grep '^env:' <<< "$o")"; }
want_fp=$(printf '%s\n' "$FPD/bin/proot-fp" "env:PROOT_LOADER=$FPD/libexec/loader$( [ -f "$FPD/libexec/loader32" ] && printf '\nenv:PROOT_LOADER_32=%s' "$FPD/libexec/loader32")")
want_fast8=$(printf '%s\n' "$FAST8" "$myldr")
nlog() { grep -c '+fp requested but unavailable' "$RT/$1/f8d7.log" 2>/dev/null || true; }

start fp; start nofp; start mut
send fp f8c6 1;   relayed "(a)"; chk "$want_fp" "$(exe_env)" "(a) fp build + F8C_FP=1: proot-fp, PROOT_LOADER(_32) from outfp only"
send fp f8c6 "";  relayed "(b)"; chk "$want_fast8" "$(exe_env)" "(b) fp build, no flag: proot-fast8, caller's loader env"
send fp f8c6 yes; relayed "(b2)"; chk "$want_fast8" "$(exe_env)" "(b2) fp build, F8C_FP=yes (not exactly 1): proot-fast8"
chk 0 "$(nlog fp)" "(b) fp build logged no fallback line"
send nofp f8c6 1; relayed "(c)"; chk "$want_fast8" "$(exe_env)" "(c) no-fp build + F8C_FP=1: proot-fast8"
chk 1 "$(nlog nofp)" "(c) no-fp build logged exactly one fallback line"
grep -F '+fp requested' "$RT/nofp/f8d7.log"
send nofp f8c6 ""; relayed "(c2)"; chk "$want_fast8|1" "$(exe_env)|$(nlog nofp)" "(c2) no-fp build, no flag: proot-fast8, no new log line"
# (e) red controls: each must FAIL the (a) check (counted as ok when it differs)
send mut f8c6 1; relayed "(e1)"
[ "$(exe_env)" != "$want_fp" ] && chk 1 1 "(e1) RED mutant daemon (ignores +fp) fails (a): got $(sed -n 's/^exe=//p' <<< "$o")" || chk red-fails passes "(e1) RED mutant daemon"
send fp f8c5 1; relayed "(e2)"
[ "$(exe_env)" != "$want_fp" ] && chk 1 1 "(e2) RED f8c5 client (no flag) fails (a): got $(sed -n 's/^exe=//p' <<< "$o")" || chk red-fails passes "(e2) RED f8c5 client"
echo "summary: $pass passed, $fail failed"; [ "$fail" = 0 ]
