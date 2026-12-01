#!/bin/bash
# O10c: tracer death vs tracee fate, n=5 per arm, non-zombie counting, strace capture of the orphan.
# Arms: upstream TERM / QUIT / KILL, EXITKILL-patched KILL. CLOUD-x86_64-VM, functional (not timed).
D=$(cd "$(dirname "$0")" && pwd)
UP=$D/../../lab/termux-proot/src/proot; EK=$D/proot-exitkill/src/proot
live() { ps -eo stat,comm | awk -v n="$1" '$2==n && $1 !~ /^Z/' | wc -l; }
for arm in up-TERM up-QUIT up-KILL ek-KILL; do
  P=$UP; [ "${arm%%-*}" = ek ] && P=$EK; sig=${arm#*-}
  for i in 1 2 3 4 5; do
    b=f8xc${arm//-/}$i; s=f8xs${arm//-/}$i; cp /bin/sleep "$D/$b"; cp /bin/bash "$D/$s"
    printf '#!%s\nsetsid %s/%s 300 &\n( %s/%s 300 ) &\nwait\n' "$D/$s" "$D" "$b" "$D" "$b" > "$D/w-$arm-$i"; chmod +x "$D/w-$arm-$i"
    "$P" -r / "$D/w-$arm-$i" >/dev/null 2>&1 & tp=$!
    sleep 1; before=$(live "$b")
    kill -"$sig" "$tp"; sleep 2
    after=$(live "$b"); orphan=$(ps -eo pid,stat,comm | awk -v n="$s" '$3==n && $2 !~ /^Z/ {print $1" "$2}' | head -1)
    echo "arm=$arm trial=$i sleeps_before=$before sleeps_after=$after orphan_script=[${orphan:-none}]"
    if [ -n "$orphan" ] && [ "$i" = 1 ]; then
      op=${orphan%% *}
      { echo "# strace -p $op (1 s), arm=$arm trial=$i"; grep -E '^(State|TracerPid|Seccomp)' /proc/$op/status; timeout 1 strace -p "$op" 2>&1 | head -6; } > "$D/o10c-strace-$arm.txt" 2>&1
    fi
    for p in $(ps -eo pid,stat,comm | awk -v a="$b" -v c="$s" '($3==a || $3==c) && $2 !~ /^Z/ {print $1}'); do kill -KILL "$p"; done
    rm -f "$D/$b" "$D/$s" "$D/w-$arm-$i"
  done
done
