# guest: $1 = <lib.so>:<label>. Runs in a proot-fp instance started with two extra binds whose ancestors are not in
# the rootfs: /fpglue/a/b (proot creates placeholder directories in the rootfs while it runs) and /root/fp-ro/a/b under a
# read-only /root/fp-ro (proot cannot, and glues a temporary rootfs in instead: /root/fp-ro/a exists for the guest, not on disk;
# a missing-name answer there would be wrong). mk: mkdir /root/fp-ro && chmod 555 /root/fp-ro before the instance starts. stat (fpdiff) and open/opendir (fpdiff-open) with the preload first, then without.
W=/data/data/com.termux/files/home/build/proot-fastpath; O=$W/out-open
lib=${1%%:*}; lab=${1#*:}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt):/fpglue/a/b:/root/fp-ro/a/b LC_ALL=C
cd /root
printf '%s\n' "-	/fpglue" "-	/fpglue/" "-	/fpglue/a" "-	/fpglue/a/" "-	/fpglue/a/b" "-	/fpglue/zz" "-	/fpglue/a/zz" "/	fpglue" "/	fpglue/a" "-	/root/fp-ro" "-	/root/fp-ro/a" "-	/root/fp-ro/a/" "-	/root/fp-ro/a/b" "-	/root/fp-ro/zz" "-	/root/fp-ro/a/zz" "/root	fp-ro/a" > /tmp/fp-glue-corpus.txt
rm -f $O/glue-$lab.stats
F8FP_STATS=$O/glue-$lab.stats LD_PRELOAD=$lib $W/fpdiff /tmp/fp-glue-corpus.txt > $O/glue-$lab-stat-fast.txt 2>&1
F8FP_STATS=$O/glue-$lab.stats LD_PRELOAD=$lib $W/fpdiff-open /tmp/fp-glue-corpus.txt > $O/glue-$lab-open-fast.txt 2>/dev/null
$W/fpdiff /tmp/fp-glue-corpus.txt > $O/glue-$lab-stat-plain.txt 2>&1
$W/fpdiff-open /tmp/fp-glue-corpus.txt > $O/glue-$lab-open-plain.txt 2>/dev/null
awk '{h+=$2; f+=$3; if ($4!="on=1") off++} END {printf "  stats procs=%d hits=%d falls=%d off=%d\n", NR, h, f, off+0}' $O/glue-$lab.stats
X=$( [ "${lab#mut-}" != "$lab" ] && echo --expect-diff)
python3 $W/fpcompare.py $O/glue-$lab-stat-plain.txt $O/glue-$lab-stat-fast.txt "glue stat $lab" $X | sed 's/^/  /'
python3 $W/fpcompare.py $O/glue-$lab-open-plain.txt $O/glue-$lab-open-fast.txt "glue open $lab" $X | sed 's/^/  /'
