#!/bin/bash
# P1 end to end: the new f8-git as Claude Desktop would start it, real f8-offload + f8-shard + proot-fp, real git.
set -u
WRAP=${F8_GIT_WRAP:-$(cd "$(dirname "$0")/../.." && pwd)/shard/f8-git}   # the deployed copy is ~/.local/bin/git
FPD=/data/data/com.termux/files/home/build/proot-fast/outfp-20261201-9e8e24e3
C=$(mktemp -d /tmp/f8fp-e2e.XXXX); echo "$FPD" > $C/enabled
DESK="/usr/lib/claude-desktop/claude-desktop --type=utility"
from() { local conf=$1; shift; ( export WRAP F8FP_CONF=$conf F8FP_SAMPLE=0 F8FP_STATS=$C/stats; exec -a "$DESK" python3 -c '
import os, subprocess, sys, time
t = time.perf_counter(); r = subprocess.run([os.environ["WRAP"]] + sys.argv[1:], capture_output=True); d = time.perf_counter() - t
sys.stdout.buffer.write(r.stdout); sys.stderr.write("rc=%d ms=%.0f\n" % (r.returncode, d * 1000))' "$@" ); }
for repo in /root/projects/clinic /root/projects/waydefu-GPU; do
  echo "== $repo"
  for i in 1 2 3; do
    from /nonexistent -C $repo --no-optional-locks status --porcelain=v2 -z > $C/old 2> $C/old.err
    rm -f $C/stats; from $C -C $repo --no-optional-locks status --porcelain=v2 -z > $C/fast 2> $C/fast.err
    echo "  round $i: old $(cat $C/old.err)  fast $(cat $C/fast.err)  same=$(cmp -s $C/old $C/fast && echo yes || echo NO)  lib=$(awk '{h+=$2; f+=$3; o=$4} END {print o, "hits", h, "falls", f}' $C/stats 2>/dev/null)  disabled=$([ -e $C/disabled ] && echo YES || echo no)"
  done
done
# index stability: status WITH optional locks (git may refresh/write .git/index), old and fast alternating
R=/root/projects/waydefu-GPU; i0=$(stat -c %Y.%Z $R/.git/index)
for i in 1 2 3; do from /nonexistent -C $R status --porcelain > /dev/null 2>&1; from $C -C $R status --porcelain > /dev/null 2>&1; done
i1=$(stat -c %Y.%Z $R/.git/index); echo "index mtime.ctime before $i0 after $i1 -> $([ "$i0" = "$i1" ] && echo unchanged || echo REWRITTEN)"
echo "log: $(cat $C/log 2>/dev/null)"; cat $C/stats 2>/dev/null | head -3; rm -rf $C
