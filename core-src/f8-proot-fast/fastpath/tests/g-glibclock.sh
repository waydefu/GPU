W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
cd /root; for l in libf8fp.so mut-open/mut-glibc238.so; do rm -f /tmp/fp-gl.txt; F8FP_STATS=/tmp/fp-gl.txt LD_PRELOAD=$W/$l stat -c %i /etc/hostname > /dev/null; echo "$l: $(cut -d' ' -f4,9 /tmp/fp-gl.txt)"; done
grep -q 'on=0 .*gate=12' /tmp/fp-gl.txt && echo 'RED-OK glibc lock' || echo 'RED-BLIND glibc lock'
