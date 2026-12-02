#!/bin/bash
# test-start-d1.sh — offline check of d1-deploy/f8d7-start.sh with a stand-in daemon (runs in the PRoot guest).
# The stand-in is a small C program NAMED f8d7 (so /proc/<pid>/stat comm is "(f8d7)"; under PRoot a shebang script
# shows its interpreter's name); STUB_MODE selects its behaviour:
# bind after 0.5 s and serve / never bind. Every daemon this test starts is killed by pid at the end (construction).
set -u
H=$(cd "$(dirname "$0")" && pwd); S=$H/f8d7-start.sh; t=$(mktemp -d); pass=0; fail=0
export F8D7_RUN=$t/run F8D7_BIN=$t/f8d7 F8D7_PY=$(command -v python3) F8D7_SUPERVISE=/nonexistent
cat > "$t/stub.c" <<'C'
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
int main(int c, char **v) {           /* stand-in for f8d7: v[1] = socket path */
  const char *m = getenv("STUB_MODE");
  if (m && !strcmp(m, "nobind")) { sleep(60); return 0; }
  usleep(500000);                     /* the start script must wait for the real bind, not a stale socket file */
  int s = socket(AF_UNIX, SOCK_STREAM, 0); struct sockaddr_un a = {.sun_family = AF_UNIX};
  strncpy(a.sun_path, v[1], sizeof a.sun_path - 1); unlink(v[1]);
  if (bind(s, (void *)&a, sizeof a) || listen(s, 8)) return 1;
  for (;;) { int k = accept(s, 0, 0); if (k >= 0) close(k); }
}
C
gcc -O2 -o "$t/f8d7" "$t/stub.c" || { echo "cannot build the stand-in"; exit 2; }
pids() { for c in /proc/[0-9]*; do [ "$(sed -n 's/^Name:\t//p' $c/status 2>/dev/null)" = f8d7 ] && grep -qaF "$t/run" $c/cmdline 2>/dev/null && echo "${c#/proc/}"; done; }
cleanup() { for p in $(pids); do kill "$p" 2>/dev/null; done; rm -rf "$t"; }; trap cleanup EXIT
chk() { if [ "$1" = "$2" ]; then pass=$((pass+1)); echo "ok   $3"; else fail=$((fail+1)); echo "FAIL $3: want [$1] got [$2]"; fi; }
run() { bash "$S"; rc=$?; }
conn() { python3 -c 'import socket,sys; s=socket.socket(socket.AF_UNIX); s.connect(sys.argv[1])' "$t/run/f8d7.sock" 2>/dev/null && echo up || echo down; }
run; read -r p1 _ < "$t/run/f8d7.pid"; chk "0|1|f8d7" "$rc|$(pids | wc -l)|$(sed -n 's/^Name:\t//p' /proc/$p1/status)" "fresh start: rc 0, one daemon, pidfile names it"
chk "0" "$(cat "$t/run/start.rc")" "rc file written for termux-bg-run --rc-file"
run; chk "0|$p1|1" "$rc|$(cut -d' ' -f1 "$t/run/f8d7.pid")|$(pids | wc -l)" "second start is a no-op"
kill "$p1"; sleep 0.3; [ -S "$t/run/f8d7.sock" ] && stale=yes || stale=no
run; c=$(conn); read -r p2 _ < "$t/run/f8d7.pid"; chk "yes|0|1|up" "$stale|$rc|$(pids | wc -l)|$c" "restart over a stale socket: ready only once the socket accepts"
[ "$p2" != "$p1" ] && chk 1 1 "new pid recorded" || chk 1 0 "new pid recorded"
rm -f "$t/run/f8d7.sock"
run; chk "5|1" "$rc|$(pids | wc -l)" "alive without socket: exit 5, no second daemon"
chk "1" "$(cat "$t/run/start.failcount")" "failure counted"
kill "$p2"; sleep 0.3
STUB_MODE=nobind run; chk "4|0|2" "$rc|$(pids | wc -l)|$(cat "$t/run/start.failcount")" "never binds: exit 4, process killed, failcount 2"
run; chk "0|" "$rc|$(cat "$t/run/start.failcount" 2>/dev/null)" "success resets the failure count"
exec 7> "$t/run/start.lock"; flock 7; echo 3 > "$t/run/start.failcount"; echo 9 > "$t/run/start.rc"
run; chk "0|3|9" "$rc|$(cat "$t/run/start.failcount")|$(cat "$t/run/start.rc")" "lock held by another start -> exit 0, count and rc untouched"
exec 7>&-; rm -f "$t/run/start.failcount"
grep -q 'started pid=.*SigBlk=' "$t/run/start.log" && chk 1 1 "start.log records the daemon's SigBlk/SigIgn" || chk 1 0 "start.log records SigBlk/SigIgn"
# a long-lived supervisor must not keep the start lock (P1 step 0 device finding)
for p in $(pids); do kill "$p" 2>/dev/null; done; sleep 0.3; rm -f "$t/run/f8d7.pid" "$t/run/f8d7.sock"
printf '#!/usr/bin/env python3\nimport time\ntime.sleep(30)\n' > "$t/fake-sup.py"
F8D7_SUPERVISE=$t/fake-sup.py run; sleep 0.5
flock -n "$t/run/start.lock" true && lk=free || lk=held
chk "0|free" "$rc|$lk" "start lock is free while a (fake) supervisor keeps running"
for c in /proc/[0-9]*; do grep -qaF "$t/fake-sup.py" $c/cmdline 2>/dev/null && kill "${c#/proc/}" 2>/dev/null; done
echo "summary: $pass passed, $fail failed"; [ "$fail" = 0 ]
