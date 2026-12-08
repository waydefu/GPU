W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) LC_ALL=C
D=/root/fp-fixture/noexec; chmod 600 $D; ls -ld $D; ino=$(stat -c %i $D)
cd /root
echo "-- plain:"; $W/widenrace $D $D/f 10; echo "rc=$?"; ls -ld $D
echo "-- fast (debug lib):"; rm -f /tmp/fp-wr-stats.txt; F8FP_STATS=/tmp/fp-wr-stats.txt F8FP_DBG_INO=$ino LD_PRELOAD=$W/dbg/libf8fp-dbgwiden.so $W/widenrace $D $D/f 10 2>/tmp/fp-widen-dbg.txt; echo "rc=$?"; ls -ld $D
echo "stats: $(cat /tmp/fp-wr-stats.txt)"; echo "debug lines: $(grep -c DBG /tmp/fp-widen-dbg.txt)"; grep DBG /tmp/fp-widen-dbg.txt | head -3
