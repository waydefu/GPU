#!/data/data/com.termux/files/usr/bin/bash
# f8d7-start.sh — start the D1 relay daemon f8d7 (TERMUX NATIVE; DRAFT, 16-D1-DEPLOYMENT-DESIGN.md).
# Started by f8-offload (through a shard and termux-bg-run --rc-file, which writes no log) when the daemon is not alive, or by hand.
# One instance (flock); a live daemon is left alone. The daemon gets a CLEAN signal state (empty mask, every catchable
# signal at SIG_DFL) and its own session: termux-bg-run children block SIGPIPE/SIGINT/SIGQUIT/SIGUSR1 (SigBlk
# 0x80001206) and a background start ignores SIGINT/SIGQUIT; f8d7 only resets SIGPIPE before exec, so anything else
# would reach every guest command. Exit codes: 0 running, 3 no binary, 4 did not become ready, 5 alive without socket,
# 6 pidfile not written. Failures are counted in start.failcount (f8-offload stops auto-starting at 5).
# After a successful start it also launches the health monitor f8d7-supervise.py (single instance).
set -u
P=/data/data/com.termux/files/usr
RUN=${F8D7_RUN:-$P/var/run/f8d7}
BIN=${F8D7_BIN:-/data/data/com.termux/files/home/build/f8d7/bin/f8d7}
MAXA=${F8D7_MAX_ACTIVE:-32}
PY=${F8D7_PY:-$P/bin/python3}
umask 077; mkdir -p "$RUN" || exit 2
L() { echo "$(date '+%F %T') $*" >> "$RUN/start.log"; }
fin() { local rc=$?; if [ "$rc" = 0 ]; then rm -f "$RUN/start.failcount"
  else local f=0; { read -r f < "$RUN/start.failcount"; } 2>/dev/null; echo $(( ${f:-0} + 1 )) > "$RUN/start.failcount"; fi
  echo "$rc" > "$RUN/start.rc.tmp" && mv -f "$RUN/start.rc.tmp" "$RUN/start.rc"; }   # termux-bg-run --rc-file
trap fin EXIT
exec 9> "$RUN/start.lock"; flock -n 9 || { trap - EXIT; exit 0; }   # another start is running: leave its count/rc alone
for f in start.log f8d7.log; do [ -f "$RUN/$f" ] && [ "$(stat -c %s "$RUN/$f")" -gt 1048576 ] && mv -f "$RUN/$f" "$RUN/$f.1"; done
pstat() { { read -r -a a < "/proc/$1/stat"; } 2>/dev/null && [ "${a[1]}" = "(f8d7)" ] && [ "${a[2]}" != Z ] && echo "${a[21]}"; }
probe() { "$PY" -I -c 'import socket,sys; s=socket.socket(socket.AF_UNIX); s.settimeout(1); s.connect(sys.argv[1])' "$1" 2>/dev/null; }
# health monitor (f8d7-supervise.py, §13): one instance by its own flock, so starting it every time is harmless.
# Also on the "already running" path, so a supervisor that died is brought back by the next start (fable review M4).
SUP=${F8D7_SUPERVISE:-/data/data/com.termux/files/home/build/f8d7/f8d7-supervise.py}
# The background job must be setsid itself: "[ -r ] && setsid … &" backgrounds a bash SUBSHELL that keeps fd 9 (the
# start lock) and waits for the supervisor, so every later start found the lock taken (P1 step 0, device run).
sup() { [ -r "$SUP" ] || return 0; setsid "$PY" -I "$SUP" < /dev/null > /dev/null 2>> "$RUN/health.log" 9>&- & }
p= st=; { read -r p st < "$RUN/f8d7.pid"; } 2>/dev/null
if [ -n "$p" ] && [ "$(pstat "$p")" = "$st" ]; then
  [ -S "$RUN/f8d7.sock" ] && { sup; exit 0; }
  L "pid $p alive but no socket: not starting a second daemon (stop it by hand)"; exit 5
fi
[ -x "$BIN" ] || { L "no executable $BIN"; exit 3; }
rm -f "$RUN/f8d7.sock" "$RUN/f8d7.pid"   # stale after a crash, TERM or reboot: f8d7 unlinks only at its own start
# python3: bash cannot unblock signals or un-ignore what it inherited ignored. Exec f8d7 in a new session (same pid).
"$PY" -I -c '
import os, signal, sys
signal.pthread_sigmask(signal.SIG_SETMASK, [])
for s in range(1, signal.NSIG):
    if s in (signal.SIGKILL, signal.SIGSTOP): continue
    try: signal.signal(s, signal.SIG_DFL)
    except (OSError, ValueError, RuntimeError): pass
os.setsid()
fd = os.open(sys.argv[3], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
os.dup2(fd, 1); os.dup2(fd, 2); os.close(fd)
n = os.open("/dev/null", os.O_RDONLY); os.dup2(n, 0); os.close(n)
os.execv(sys.argv[1], [sys.argv[1], sys.argv[2], "relay", sys.argv[4]])
' "$BIN" "$RUN/f8d7.sock" "$RUN/f8d7.log" "$MAXA" 9>&- &
pid=$!
# ready = the process is f8d7 (exec done) AND the socket accepts a connection (a stale socket was removed above)
st=; for _ in $(seq 1 50); do st=$(pstat "$pid") && probe "$RUN/f8d7.sock" && break; st=; sleep 0.1; done
if [ -z "$st" ]; then kill "$pid" 2>/dev/null; L "not ready after 5 s; construction: TERM pid=$pid"; exit 4; fi
if ! { echo "$pid $st" > "$RUN/f8d7.pid.tmp" && mv -f "$RUN/f8d7.pid.tmp" "$RUN/f8d7.pid"; } 2>/dev/null; then
  kill "$pid" 2>/dev/null; rm -f "$RUN/f8d7.sock"; L "pidfile not written; construction: TERM pid=$pid"; exit 6; fi
L "started pid=$pid $(sed -n 's/^\(SigBlk\|SigIgn\):[[:space:]]*/\1=/p' "/proc/$pid/status" | tr '\n' ' ')"
sup
