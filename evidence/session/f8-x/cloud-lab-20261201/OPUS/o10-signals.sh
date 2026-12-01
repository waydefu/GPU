#!/bin/bash
# O10: which signal to the PRoot tracer reaps every tracee (incl. setsid'd)? Counts only NON-zombie processes.
D=$(cd "$(dirname "$0")" && pwd); P=$D/../../lab/termux-proot/src/proot
live() { ps -eo stat,comm | awk -v n="$1" '$2==n && $1 !~ /^Z/' | wc -l; }
for sig in TERM QUIT KILL; do
  b=f8xs$sig; cp /bin/sleep "$D/$b"
  printf '#!/bin/bash\nsetsid %s/%s 300 &\n( %s/%s 300 ) &\nwait\n' "$D" "$b" "$D" "$b" > "$D/ek-$sig.sh"; chmod +x "$D/ek-$sig.sh"
  "$P" -r / "$D/ek-$sig.sh" 2>/dev/null & tp=$!
  sleep 1; before=$(live "$b")
  kill -"$sig" "$tp"; sleep 2; after=$(live "$b")
  echo "signal=$sig tracer=$tp live_before=$before live_after=$after"
  for p in $(ps -eo pid,stat,comm | awk -v n="$b" '$3==n && $2 !~ /^Z/ {print $1}'); do kill -KILL "$p"; done
done
