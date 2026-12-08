# guest: $1 = <lib.so>:<label>. fpdiff-open with the preload (first), then without, in this one proot-fp instance
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}; O=$W/out-open
lib=${1%%:*}; lab=${1#*:}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) LC_ALL=C
cd /root; rm -f $O/$lab.stats
F8FP_STATS=$O/$lab.stats LD_PRELOAD=$lib $W/fpdiff-open $W/fpopen-corpus.txt > $O/$lab-fast.txt 2> $O/$lab-fast.err
$W/fpdiff-open $W/fpopen-corpus.txt > $O/$lab-plain.txt 2> $O/$lab-plain.err
awk '{h+=$2; f+=$3; if ($4!="on=1") off++} END {printf "stats procs=%d hits=%d falls=%d off=%d\n", NR, h, f, off+0}' $O/$lab.stats
python3 $W/fpcompare.py $O/$lab-plain.txt $O/$lab-fast.txt $lab --shared-tmp $( [ "${lab#mut-}" != "$lab" ] && echo --expect-diff)
