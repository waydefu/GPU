#!/data/data/com.termux/files/usr/bin/bash
# Native clone of the LOCAL termux-proot-upstream tree (user: use the local copy), pinned to v5.1.107.92.
J=/data/data/com.termux/files/home/f8x-dp-exitkill-20261201-A3; cd $J || exit 9
SRC=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs/root/projects/GPU加速/src/termux-proot-upstream
git clone -q --no-local --no-checkout "$SRC" proot-src && git -C proot-src -c advice.detachedHead=false checkout -q 7266fb3e8516535682f5a9c8f3a7e70f6506eddb
echo "rc=$? head=$(git -C proot-src rev-parse HEAD) dirty=$(git -C proot-src status --porcelain | wc -l)"
