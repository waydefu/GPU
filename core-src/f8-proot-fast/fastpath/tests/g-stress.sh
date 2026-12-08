# guest: multithreaded self-check. Paths: tracked files and dirs of a repo, system paths, the fp-fixture (symlinks,
# link2symlink hard link, fifo, modes). Fast run with concurrent `git status` loops, a control without the preload,
# and red controls (mut-nouid must mismatch; mut-nol2s must mismatch through the writer thread alone).
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) LC_ALL=C GIT_OPTIONAL_LOCKS=0
repo=/root/projects/waydefu-GPU; P=/tmp/fp-stress-paths.txt
{ git -C $repo ls-files | sed "s#^#$repo/#" | awk 'NR % 7 == 0'; find $repo -path $repo/.git -prune -o -type d -print | head -300
  printf '%s\n' / /usr /usr/bin /usr/lib /usr/bin/git /usr/bin/python3 /etc /etc/hostname /etc/passwd /lib /bin /root /root/projects /usr/share/doc
  find /root/fp-fixture -mindepth 1 2>/dev/null; } | grep -v '^/tmp\|^/proc' \
  | grep -v '^/root/fp-fixture/\(noexec\|ro\|p\)\(/\|$\)' > $P   # owner-bit-lacking fixtures: proot itself answers 600 or 700 by path (slow_mode leaves them to proot)
echo "paths $(wc -l < $P)"
cd /root
git -C $repo -c core.checkStat=minimal status --porcelain=v2 > /tmp/fp-gs-base.txt 2>&1
gitloop() { n=0; bad=0; while [ -e /tmp/fp-stress-run ]; do LD_PRELOAD=$W/libf8fp.so git -C $repo -c core.checkStat=minimal status --porcelain=v2 > /tmp/fp-gs-$1.txt 2>&1; cmp -s /tmp/fp-gs-$1.txt /tmp/fp-gs-base.txt || bad=$((bad+1)); n=$((n+1)); done; echo "git-status loop $1: runs=$n mismatches=$bad"; }
touch /tmp/fp-stress-run
for i in 1 2 3 4; do gitloop $i & done
rm -f /tmp/fp-stress-stats.txt
# 4 min without the timer (throughput), then 1 min with a 100 Hz SIGALRM (proot itself slows to a crawl under it)
F8FP_STATS=/tmp/fp-stress-stats.txt FPS_NOALARM=1 LD_PRELOAD=$W/libf8fp.so $W/fpstress $P 8 240; echo "fast rc=$?"
F8FP_STATS=/tmp/fp-stress-stats.txt LD_PRELOAD=$W/libf8fp.so $W/fpstress $P 8 60; echo "fast+signals rc=$?"
rm -f /tmp/fp-stress-run; wait
awk '{h+=$2; f+=$3; if ($4!="on=1") off++} END {printf "fast-path stats: procs=%d hits=%d falls=%d off=%d\n", NR, h, f, off+0}' /tmp/fp-stress-stats.txt
FPS_NOALARM=1 $W/fpstress $P 8 30; echo "control (no preload) rc=$?"
FPS_NOALARM=1 LD_PRELOAD=$W/mut/mut-nouid.so $W/fpstress $P 4 15 > /tmp/fp-stress-red.txt 2>&1; r=$?; tail -2 /tmp/fp-stress-red.txt; echo "RED mut-nouid rc=$r (must be 1)"
# the writer thread's own red control: mut-nol2s breaks only link2symlink hard links, which nothing but the writer
# creates when the path list is one plain file; the same run without the writer must stay green
echo /etc/hostname > /tmp/fp-stress-min.txt
FPS_NOALARM=1 FPS_NOFORK=1 LD_PRELOAD=$W/mut/mut-nol2s.so $W/fpstress /tmp/fp-stress-min.txt 2 15 > /tmp/fp-stress-red2.txt 2>&1; r=$?; tail -2 /tmp/fp-stress-red2.txt; echo "RED mut-nol2s (writer) rc=$r (must be 1)"
FPS_NOWRITE=1 FPS_NOALARM=1 FPS_NOFORK=1 LD_PRELOAD=$W/mut/mut-nol2s.so $W/fpstress /tmp/fp-stress-min.txt 2 15 2>&1 | tail -1; echo "control mut-nol2s without the writer rc=${PIPESTATUS[0]} (must be 0)"
