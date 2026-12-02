#!/data/data/com.termux/files/usr/bin/bash
# DP-FCNG arm A: job COPY of proot-fast8 (fast9+09c) on the job rootfs. Guest env = exactly PATH/HOME/LC_ALL (via env -i, same as B).
J=/data/data/com.termux/files/home/f8x-dp-fcng-20261202-A2
exec /data/data/com.termux/files/usr/bin/env -i PROOT_LOADER=$J/out8/libexec/loader PROOT_TMP_DIR=$J/tmp PROOT_L2S_DIR=$J/rootfs/.l2s \
  $J/out8/bin/proot-fast8 -0 --link2symlink -r $J/rootfs -b /proc -b /dev -b $J/work:/work -w /work \
  /usr/bin/env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C "$@"
