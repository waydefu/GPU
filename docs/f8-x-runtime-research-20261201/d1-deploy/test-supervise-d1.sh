#!/bin/bash
# test-supervise-d1.sh — offline check of d1-deploy/f8d7-supervise.py (runs in the PRoot guest) with a C stand-in
# daemon NAMED f8d7 that answers every request with "rc 125" and logs "f8d7: reject (parse)" like the real refusal
# path. Hang = a flag file: the stand-in then blocks in its accept loop with SIGTERM ignored (so the KILL path runs;
# SIGSTOP cannot be used here because the guest's PRoot tracer resumes a stopped tracee). One supervisor cycle per call.
set -u
H=$(cd "$(dirname "$0")" && pwd); t=$(mktemp -d); pass=0; fail=0
export F8D7_RUN=$t/run F8D7_BIN=$t/f8d7 F8D7_PY=$(command -v python3) F8D7_START=$H/f8d7-start.sh F8D7_SUPERVISE=/nonexistent \
       F8D7_CONF_NATIVE=$t/conf F8D7_PROBE_TIMEOUT_S=1 F8D7_FAILS=3 F8D7_SUPERVISE_ONCE=1 STUB_HANG_FILE=$t/hang
mkdir -p "$t/conf"; touch "$t/conf/enabled"
cat > "$t/stub.c" <<'C'
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <signal.h>
#include <stdlib.h>
int main(int c, char **v) {           /* stand-in for f8d7: refuse everything, log like f8d7's reject() */
  const char *hang = getenv("STUB_HANG_FILE");
  int s = socket(AF_UNIX, SOCK_STREAM, 0); struct sockaddr_un a = {.sun_family = AF_UNIX};
  strncpy(a.sun_path, v[1], sizeof a.sun_path - 1); unlink(v[1]);
  if (bind(s, (void *)&a, sizeof a) || listen(s, 8)) return 1;
  for (;;) { if (hang && access(hang, F_OK) == 0) { signal(SIGTERM, SIG_IGN); for (;;) pause(); }
    int k = accept(s, 0, 0); if (k < 0) continue; char b[256]; if (read(k, b, sizeof b) > 0) {
      fprintf(stderr, "f8d7: reject (parse)\n"); fflush(stderr); if (write(k, "rc 125\n", 7) < 0) {} } close(k);
    if (hang && access(hang, F_OK) == 0) { signal(SIGTERM, SIG_IGN); for (;;) pause(); } }
}
C
gcc -O2 -o "$t/f8d7" "$t/stub.c" || { echo "cannot build the stand-in"; exit 2; }
pids() { for c in /proc/[0-9]*; do [ "$(cat $c/comm 2>/dev/null)" = f8d7 ] && grep -qaF "$t/run" $c/cmdline 2>/dev/null && echo "${c#/proc/}"; done; }
cleanup() { for p in $(pids); do kill -CONT "$p" 2>/dev/null; kill -9 "$p" 2>/dev/null; done; rm -rf "$t"; }; trap cleanup EXIT
chk() { if [ "$1" = "$2" ]; then pass=$((pass+1)); echo "ok   $3"; else fail=$((fail+1)); echo "FAIL $3: want [$1] got [$2]"; fi; }
sup() { python3 "$H/f8d7-supervise.py"; }
j() { python3 -c "import json,sys; print(json.load(open('$t/run/health.json'))[sys.argv[1]])" "$1"; }
sup; read -r p1 _ < "$t/run/f8d7.pid" 2>/dev/null; chk "1" "$(pids | wc -l)" "daemon not alive + enabled -> supervisor starts it"
sup; chk "1|no" "$(j probes_ok)|$([ -e "$t/run/unhealthy" ] && echo yes || echo no)" "probe answered rc 125 -> healthy"
rm "$t/conf/enabled"; kill "$p1"; sleep 0.3; rm -f "$t/run/f8d7.pid"
sup; chk "0" "$(pids | wc -l)" "D1 off (no enabled) -> supervisor starts nothing"
touch "$t/conf/enabled"; sup; read -r p2 _ < "$t/run/f8d7.pid"
touch "$t/hang"; F8C=$t/run/f8d7.sock python3 -c 'import socket,os; s=socket.socket(socket.AF_UNIX); s.connect(os.environ["F8C"]); s.sendall(b"x"); s.recv(16)'; rm -f "$t/hang.tmp"
sup; chk "yes|1" "$([ -e "$t/run/unhealthy" ] && echo yes || echo no)|$(j fails)" "hung daemon: probe fails -> unhealthy (new commands go to v1)"
sup; rm -f "$t/hang"; sup; read -r p3 _ < "$t/run/f8d7.pid"
chk "1|yes|1" "$(j recoveries)|$([ "$p3" != "$p2" ] && echo yes || echo no)|$(pids | wc -l)" "3rd failure -> main pid killed (TERM ignored, then KILL), new daemon"
grep -q "construction: KILL main pid=$p2" "$t/run/health.log" && chk 1 1 "KILL logged as construction" || chk 1 0 "KILL logged as construction"
! grep -q "supervisor error" "$t/run/health.log" && chk 1 1 "no supervisor error during recovery" || chk 1 0 "no supervisor error during recovery ($(grep "supervisor error" "$t/run/health.log" | head -1))"
sup; chk "no" "$([ -e "$t/run/unhealthy" ] && echo yes || echo no)" "good probe clears unhealthy"
# reconciliation: two extra client "125" hand-backs the daemon never logged -> anomaly after two checks
echo "$EPOCHSECONDS 125" >> "$t/conf/fallback.log"; echo "$EPOCHSECONDS conn" >> "$t/conf/fallback.log"
sup; chk "yes|yes" "$([ -e "$t/run/anomaly" ] && echo yes || echo no)|$([ -e "$t/conf/disabled" ] && echo yes || echo no)" "unmatched 125 -> SUSPECTED DUPLICATE, D1 disabled (an older surplus refusal has expired and does not hide it)"
chk "1" "$(j client_125)" "'conn' hand-backs are not counted as 125"
# red control: a matched 125 (the daemon did log a reject for it) must not raise an anomaly
rm -rf "$t/run" "$t/conf"; mkdir -p "$t/conf"; touch "$t/conf/enabled"
for p in $(pids); do kill -CONT "$p"; kill -9 "$p"; done; sleep 0.3
sup; sup; F8C=$t/run/f8d7.sock python3 -c 'import socket,os; s=socket.socket(socket.AF_UNIX); s.connect(os.environ["F8C"]); s.sendall(b"x"); s.recv(16)'
echo "$EPOCHSECONDS 125" >> "$t/conf/fallback.log"; sleep 0.3; sup; sup
chk "no" "$([ -e "$t/run/anomaly" ] && echo yes || echo no)" "matched 125 (daemon logged the reject) -> no anomaly"
echo "summary: $pass passed, $fail failed"; [ "$fail" = 0 ]
