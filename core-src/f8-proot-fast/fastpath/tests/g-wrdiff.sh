# guest: write-then-read differential (P2 design §3 item 2). fpwrdiff runs its sequence without the preload, with
# libf8fp.so, and with two red controls (mut-nouid: ids; mut-nol2s: lstat of a link2symlink hard link), each in its own
# fresh directory under /var/tmp (rootfs, not a bind: the fast path answers there; not under /root, see PITFALLS G1).
# The preloaded run must equal the plain one and every red control must differ. Exit 1 otherwise.
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}; O=$W/out-open
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) LC_ALL=C
cd /root; mkdir -p $O; rm -rf /var/tmp/fpwr-*; bad=0
$W/fpwrdiff /var/tmp/fpwr-plain > $O/wr-plain.txt 2>&1 || { echo "FAIL plain run rc=$?"; bad=1; }
grep -q "^STEP" $O/wr-plain.txt && { echo "FAIL a step failed in the plain run:"; grep "^STEP" $O/wr-plain.txt; bad=1; }
for l in libf8fp.so:new mut/mut-nouid.so:mut-nouid mut/mut-nol2s.so:mut-nol2s; do
	lib=${l%%:*} lab=${l#*:}; rm -f $O/wr-$lab.stats
	[ -f $W/$lib ] || { echo "FAIL $lab: $W/$lib missing (a red control that never loads is no control)"; bad=1; continue; }
	F8FP_STATS=$O/wr-$lab.stats LD_PRELOAD=$W/$lib $W/fpwrdiff /var/tmp/fpwr-$lab > $O/wr-$lab.txt 2>&1
	n=$(diff $O/wr-plain.txt $O/wr-$lab.txt | grep -c '^[<>]')
	hits=$(awk '{h+=$2} END {print h+0}' $O/wr-$lab.stats 2>/dev/null)
	if [ "$lab" = new ]; then
		[ "$n" = 0 ] && [ "${hits:-0}" -gt 0 ] && echo "PASS wrdiff new: $(wc -l < $O/wr-plain.txt) lines, 0 differing, fast-path hits=$hits" \
			|| { echo "FAIL wrdiff new: $n differing lines, hits=$hits"; diff $O/wr-plain.txt $O/wr-$lab.txt | head -20; bad=1; }
	else
		[ "$n" -gt 0 ] && [ "${hits:-0}" -gt 0 ] && echo "RED-OK $lab: $n differing lines (must differ), fast-path hits=$hits" \
			|| { echo "RED-BLIND $lab: $n differing lines, hits=$hits"; bad=1; }
	fi
done
rm -rf /var/tmp/fpwr-*
echo "WRDIFF_RESULT unexpected=$bad"; exit $bad
