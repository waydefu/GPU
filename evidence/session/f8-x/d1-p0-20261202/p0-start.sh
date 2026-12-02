#!/data/data/com.termux/files/usr/bin/bash
# D1 P0 step 2 (user 2026-12-02: 「授權 P0」): start f8d7 twice, check signal state, stop by pidfile (construction) and
# restart; red control: the same f8d7 started WITHOUT the python reset (other run dir) must show SIGPIPE blocked.
set -u
J=/data/data/com.termux/files/home/f8x-d1-p0-20261202; cd "$J" || exit 9
RUN=/data/data/com.termux/files/usr/var/run/f8d7; S=/data/data/com.termux/files/home/build/f8d7/f8d7-start.sh
BIN=/data/data/com.termux/files/home/build/f8d7/bin/f8d7
sig() { sed -n 's/^\(SigBlk\|SigIgn\):[[:space:]]*/\1=/p' /proc/$1/status | tr '\n' ' '; }
echo "launcher: $(sig $$)"
bash "$S"; echo "start1 rc=$?"; read -r p1 s1 < "$RUN/f8d7.pid"; echo "pid=$p1 comm=$(cat /proc/$p1/comm) $(sig $p1)"
bash "$S"; echo "start2 rc=$?"; read -r p2 _ < "$RUN/f8d7.pid"; echo "same_pid=$([ "$p1" = "$p2" ] && echo yes || echo no) daemons=$(for c in /proc/[0-9]*; do [ "$(cat $c/comm 2>/dev/null)" = f8d7 ] && echo x; done | wc -l)"
kill "$p1"; echo "construction: TERM pid=$p1 (pidfile, comm f8d7, starttime $s1)"; sleep 0.5
bash "$S"; echo "restart rc=$?"; read -r p3 _ < "$RUN/f8d7.pid"; echo "restart pid=$p3 new=$([ "$p3" != "$p1" ] && echo yes || echo no) $(sig $p3)"
python3 -c 'import socket,sys; s=socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); print("connect ok")' "$RUN/f8d7.sock"
# red control
R=$J/red-run; mkdir -p "$R"; "$BIN" "$R/f8d7.sock" relay 32 > "$R/log" 2>&1 & rp=$!; sleep 1
echo "RED (no reset) pid=$rp $(sig $rp)"; kill "$rp"; echo "construction: TERM red pid=$rp"
cat "$RUN/start.log"
