W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
for d in /root /data/data/com.termux/files/home/build / /usr; do cd $d; rm -f /tmp/fp-pr.txt; F8FP_STATS=/tmp/fp-pr.txt LD_PRELOAD=$W/libf8fp.so stat -c %i /etc/hostname > /dev/null; echo "cwd $d: $(cut -d' ' -f4,9 /tmp/fp-pr.txt)"; done
