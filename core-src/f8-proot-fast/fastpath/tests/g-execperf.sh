# guest: exec-heavy cost of the fast path's per-process init. 3 rounds, rotating order; ms per launch.
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) LC_ALL=C
cd /root/projects/waydefu-GPU
t() { s=$(date +%s%N); for i in $(seq 200); do $2 > /dev/null 2>&1; done; e=$(date +%s%N); echo "$1 $(( (e-s)/200000 ))"; }
for r in 1 2 3; do
  for m in plain fast; do
    if [ $m = fast ]; then export LD_PRELOAD=$W/libf8fp.so; else unset LD_PRELOAD; fi
    t "$m true" /bin/true; t "$m git-rev-parse" "git rev-parse HEAD"; t "$m git-status" "git -c core.checkStat=minimal status --porcelain"
  done
done 2>&1 | awk '{k=$1" "$2; v[k]=v[k]" "$3} END {for (k in v) print k ":" v[k] " (us per launch, 3 rounds; until 2026-12-01 16:00 this label said "x0.1 ms" by mistake)"}' | sort
