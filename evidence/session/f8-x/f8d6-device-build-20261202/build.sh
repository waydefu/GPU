#!/data/data/com.termux/files/usr/bin/bash
# f8d6 device build (step 1, authorized 2026-12-02): native readlink of the live tracer exe, then build-f8d6.sh. Nothing installed or started.
cd /data/data/com.termux/files/home/f8x-f8d6-build-20261202 || exit 9
EXE=$(readlink /proc/31088/exe); CAN=$(readlink -f "$EXE")
echo "native readlink /proc/31088/exe = $EXE"; echo "canonical = $CAN"; echo "same_as_guest=$([ "$EXE" = "/data/data/com.termux/files/home/build/proot-fast/out8/bin/proot-fast8" ] && echo yes || echo no)"
sha256sum "$CAN"
bash ./build-f8d6.sh /data/data/com.termux/files/home/f8x-f8d6-build-20261202/f8d6 "$CAN"; echo "build_rc=$?"
