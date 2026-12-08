W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
cd /root && LD_PRELOAD=$W/libf8fp.so python3 $W/perf3.py 5 $W/count/perf3.json
