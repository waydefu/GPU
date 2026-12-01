#!/bin/bash
# O10b: does PTRACE_O_EXITKILL make every tracee die when the tracer is SIGKILLed? Upstream vs patched copy.
D=$(cd "$(dirname "$0")" && pwd)
live() { ps -eo stat,comm | awk -v n="$1" '$2==n && $1 !~ /^Z/' | wc -l; }
spin() { ps -eo stat,args | awk -v n="$1" 'index($0,n) && $1 ~ /^R/' | grep -vc awk; }
for v in upstream exitkill; do
  case $v in upstream) P=$D/../../lab/termux-proot/src/proot ;; exitkill) P=$D/proot-exitkill/src/proot ;; esac
  b=f8xek$v; cp /bin/sleep "$D/$b"
  printf '#!/bin/bash\nsetsid %s/%s 300 &\n( %s/%s 300 ) &\nwait\n' "$D" "$b" "$D" "$b" > "$D/ekb-$v.sh"; chmod +x "$D/ekb-$v.sh"
  "$P" -r / "$D/ekb-$v.sh" >/dev/null 2>&1 & tp=$!
  sleep 1; before=$(live "$b")
  kill -KILL "$tp"; sleep 2
  echo "proot=$v SIGKILL tracer: sleeps live_before=$before live_after=$(live "$b") spinning_script=$(spin ekb-$v.sh)"
  for p in $(ps -eo pid,stat,args | awk -v n="ekb-$v.sh" 'index($0,n) && $2 !~ /^Z/ && !/awk/ {print $1}') \
           $(ps -eo pid,stat,comm | awk -v n="$b" '$3==n && $2 !~ /^Z/ {print $1}'); do kill -KILL "$p"; done
done
echo "--- regression smoke on the patched copy:"
"$D/proot-exitkill/src/proot" -r / /bin/sh -c 'echo ok; ls / >/dev/null && echo ls-ok; (sleep 0.2 &) ; wait; echo done'
