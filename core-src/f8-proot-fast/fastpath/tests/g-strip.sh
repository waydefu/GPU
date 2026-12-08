W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
cd /root
echo "child sees LD_PRELOAD (no strip): $(LD_PRELOAD=$W/libf8fp.so bash -c 'echo ${LD_PRELOAD:-none}')"
echo "child sees LD_PRELOAD (strip):    $(F8FP_STRIP_PRELOAD=1 LD_PRELOAD=$W/libf8fp.so bash -c 'echo ${LD_PRELOAD:-none}')"
rm -f /tmp/fp-st.txt; F8FP_STATS=/tmp/fp-st.txt F8FP_STRIP_PRELOAD=1 LD_PRELOAD=$W/libf8fp.so stat -c %i /etc/hostname >/dev/null; echo "stripped process itself: $(cut -d' ' -f2,4 /tmp/fp-st.txt) (hits on=)"
echo "Termux bionic tool under a stripped parent: $(F8FP_STRIP_PRELOAD=1 LD_PRELOAD=$W/libf8fp.so bash -c '/data/data/com.termux/files/usr/bin/true && echo ok')"
echo "... and without strip (expected to fail): $(LD_PRELOAD=$W/libf8fp.so bash -c '/data/data/com.termux/files/usr/bin/true 2>&1 | head -c 60; echo " rc=$?"')"
FPS_NOALARM=1 F8FP_STATS=/tmp/fp-st2.txt LD_PRELOAD=$W/libf8fp.so $W/fpstress /tmp/fp-stress-paths.txt 8 60; echo "stress with times rc=$?"
