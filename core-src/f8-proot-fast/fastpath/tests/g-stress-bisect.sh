W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) LC_ALL=C
P=/tmp/fp-stress-paths.txt; cd /root
run() { label=$1; shift; s=$(date +%s); env "$@" $W/fpstress $P 8 20 2>&1 | sed "s/^/  $label: /" | tail -2; }
run "plain all-on      " FPS_X=1
run "fast  all-on      " LD_PRELOAD=$W/libf8fp.so
run "fast  no-alarm    " LD_PRELOAD=$W/libf8fp.so FPS_NOALARM=1
run "fast  no-fork     " LD_PRELOAD=$W/libf8fp.so FPS_NOFORK=1
run "fast  no-cwd      " LD_PRELOAD=$W/libf8fp.so FPS_NOCWD=1
run "fast  only-workers" LD_PRELOAD=$W/libf8fp.so FPS_NOALARM=1 FPS_NOFORK=1 FPS_NOCWD=1
run "plain only-workers" FPS_NOALARM=1 FPS_NOFORK=1 FPS_NOCWD=1
