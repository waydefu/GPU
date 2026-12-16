# review regressions. Cases come from job/cases.txt (one proot instance per run: a mount bumps proot-fp's binding
# counter for the whole instance, after which the fast path is off there). Each case runs without and with libf8fp;
# "fast N" is how many lookups the preloaded run answered itself (0 = the comparison says nothing).
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
LIB=${LIB:-$W/libf8fp.so}
cd /root
# Case dirs live under one base in the rootfs (not a bind such as /tmp). A mount case binds <dir>/dst to <dir>/src for
# the rest of this proot instance, so its `rm -rf` below removes src through dst and leaves dst behind; the next run
# (a fresh instance, no such binding) clears the base first. Before 2026-12-16 the dirs were /root/fpt.XXXX and 36 piled up.
# One base per work dir, so two reviews of different work dirs never clear each other's cases.
T=${F8FP_TMP:-/root/.cache/f8fp-review/$(printf %s "$W" | cksum | cut -d' ' -f1)}; rm -rf "$T"; mkdir -p "$T"
for c in $(cat $W/job/cases.txt); do
  case $c in red:*) set -- $(echo ${c#red:} | tr / ' '); m=$1; k=$2
    d1=$(mktemp -d "$T"/fpt.XXXX); d2=$(mktemp -d "$T"/fpt.XXXX)
    b=$(LD_PRELOAD=$W/mut/$m.so $W/fptests $k $d2 2>&1 | sed "s|$d2|D|g"); a=$($W/fptests $k $d1 2>&1 | sed "s|$d1|D|g")
    rm -rf "$d1" "$d2"; [ "$a" != "$b" ] && echo "RED-OK $m/$k" || echo "RED-BLIND $m/$k (mutant agrees with proot)"; continue;; esac
  d1=$(mktemp -d "$T"/fpt.XXXX); d2=$(mktemp -d "$T"/fpt.XXXX); rm -f /tmp/fpt-st.txt
  # the preloaded run goes first: a mount case changes proot's bindings for the whole instance
  b=$(cd /root && LD_PRELOAD=$LIB F8FP_STATS=/tmp/fpt-st.txt $W/fptests $c $d2 2>&1 | sed "s|$d2|D|g")
  a=$(cd /root && $W/fptests $c $d1 2>&1 | sed "s|$d1|D|g")
  n=$(awk '{h+=$2} END {print h+0}' /tmp/fpt-st.txt 2>/dev/null); n=${n:-n/a}
  rm -rf "$d1" "$d2"
  if [ "$a" = "$b" ]; then echo "SAME $c (fast $n): $a"; else echo "DIFF $c (fast $n)"; echo "   proot: $a"; echo "   fast : $b"; fi
done
echo "keepfd lib: $(LD_PRELOAD=$LIB $W/fptests keepfd)"; echo "keepfd RED mutant: $(LD_PRELOAD=$W/mut/mut-nokeepfd.so $W/fptests keepfd)"
F8FP_BINDS= LD_PRELOAD=$LIB F8FP_STATS=/tmp/fpt-b.txt stat -c %i /tmp > /dev/null; echo "empty binds: $(grep -o 'on=[01]' /tmp/fpt-b.txt)"; rm -f /tmp/fpt-b.txt
