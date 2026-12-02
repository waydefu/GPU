#!/bin/bash
# D1 P0 step 4 (guest, from a Claude Bash call): the auto-start chain exactly as in d1-deploy/f8-offload
# (f8-shard -> termux-bg-run --rc-file -> f8d7-start.sh; v2 of the start.rc check, after the first red control did not go red), after stopping the daemon by its pidfile (construction);
# red control: same chain with a missing start script must leave no start.rc and add 1 to start.failcount.
set -u
D7=/data/data/com.termux/files/usr/var/run/f8d7; SHARD=/usr/local/bin/f8-shard
p=; { read -r p st < "$D7/f8d7.pid"; } 2>/dev/null; if [ -n "$p" ] && [ "$(cat /proc/$p/comm 2>/dev/null)" = f8d7 ]; then kill "$p" && echo "construction: TERM daemon pid=$p (pidfile, starttime $st)"; else echo "no production daemon running"; fi; sleep 0.5
starter() { ( exec >/dev/null 2>&1 </dev/null; { echo pending > "$D7/start.rc"; } 2>/dev/null
      "$SHARD" /usr/local/bin/termux-bg-run --timeout 20 --rc-file "$D7/start.rc" "$1"
      r=; { read -r r < "$D7/start.rc"; } 2>/dev/null; case $r in ""|pending) ;; *) r=ran ;; esac
      [ "$r" = ran ] || { f=0; { read -r f < "$D7/start.failcount"; } 2>/dev/null
        case $f in ""|*[!0-9]*) f=0 ;; esac; { echo $((f + 1)) > "$D7/start.failcount"; } 2>/dev/null; } ) & wait $!; }
s=$EPOCHREALTIME; starter /data/data/com.termux/files/home/build/f8d7/f8d7-start.sh; e=$EPOCHREALTIME
read -r p2 _ < "$D7/f8d7.pid"; echo "chain: start.rc=$(cat "$D7/start.rc" 2>/dev/null) pid=$p2 comm=$(cat /proc/$p2/comm 2>/dev/null) new=$([ "$p2" != "$p" ] && echo yes || echo no) secs=$(python3 -c "print(round($e-$s,1))")"
python3 -c 'import socket,sys; s=socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); print("connect ok")' "$D7/f8d7.sock"
rm -f "$D7/start.failcount"; starter /data/data/com.termux/files/home/build/f8d7/no-such-start.sh
echo "red: start.rc=$(cat "$D7/start.rc" 2>/dev/null || echo none) failcount=$(cat "$D7/start.failcount" 2>/dev/null || echo none)"
rm -f "$D7/start.failcount"; echo "failcount reset (red control done)"
