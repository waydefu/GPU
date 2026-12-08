W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
cd /root
echo "-- fast"; F8FP_STATS=/tmp/fp-probe2.txt LD_PRELOAD=${LIB:-$W/libf8fp.so} $W/probe-review2 | tee /tmp/pr2-fast.txt
echo "-- plain"; $W/probe-review2 | tee /tmp/pr2-plain.txt
cmp -s /tmp/pr2-fast.txt /tmp/pr2-plain.txt && echo PROBE-SAME || echo PROBE-DIFF; cat /tmp/fp-probe2.txt | head -2; rm -f /tmp/fp-probe2.txt

echo "-- RED: pre-review library (must differ)"; LD_PRELOAD=$W/mut-open/old-pre-review2.so $W/probe-review2 | tee /tmp/pr2-old.txt; cmp -s /tmp/pr2-old.txt /tmp/pr2-plain.txt && echo RED-BLIND || echo RED-OK
