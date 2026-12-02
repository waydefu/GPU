#!/data/data/com.termux/files/usr/bin/bash
# DP-FCNG arm B: fake-chroot-ng (pin a41aa92, seccomp tier, no -R) on the same rootfs. /proc emulated and /dev whitelist passed
# through by default (A binds host /proc and /dev). Fake root -u (A: -0); hardlinks -l into <rootfs>/.l2s (A: --link2symlink, PROOT_L2S_DIR=<rootfs>/.l2s).
J=/data/data/com.termux/files/home/f8x-dp-fcng-20261202-A2
exec /data/data/com.termux/files/usr/bin/env -i TMPDIR=$J/tmp \
  $J/fcng/build/chroot-ng -u -l -b $J/work:/work -w /work $J/rootfs \
  /usr/bin/env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C "$@"
