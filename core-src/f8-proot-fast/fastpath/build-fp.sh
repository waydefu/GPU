#!/data/data/com.termux/files/usr/bin/bash
# Isolated build of fast9+09c + 10..14 + 17 (fast path, 2026-12-01/08). Output only under $F8FP_BUILD_DIR/out (default
# ~/build/proot-fastpath/out; patches are read from that dir); never touches ~/build/proot-fast/out8 (the live tracer).
set -euo pipefail
PREFIX_DIR=/data/data/com.termux/files/usr
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
rm -rf "$W/build" && mkdir -p "$W/build" "$W/out/bin" "$W/out/libexec" "$W/build/home" "$W/build/tmp" && rm -f "$W/out/P2-EXECSTRIP"
cd "$W/build" && "$PREFIX_DIR/bin/unzip" -q /data/data/com.termux/files/home/build/proot-fast/proot-5.1.107.92.zip
SRC=$(ls -d "$W"/build/proot-*)
SERIES="01-proot-fast-bwrap-compat 02-proot-fast2-kompat-lean 03-proot-fast5-stat-at-enter 04-proot-fast6-statx-at-enter \
         05-proot-fast7-peercred 06-proot-fast8-autoshard 07-proot-fast9-ioctl-bpf 08-proot-fast9-geteventmsg \
         09-proot-fast9-no-close-stop 09b-terra-claude-host-fix 09c-netlink-socket-identity 10-f8-fastpath-trampoline-bpf 11-f8-fastpath-cwd-sync 12-f8-fastpath-binding-gen 13-f8-fastpath-widened-list 14-f8-fastpath-loader-tramp \
         17-f8-fastpath-exec-strip-preload"
for p in $SERIES; do
  "$PREFIX_DIR/bin/patch" -d "$SRC" -p1 --fuzz=0 --batch -s < "$W/$p.patch"
done
env -i PATH="$PREFIX_DIR/bin:/system/bin:/bin" PREFIX="$PREFIX_DIR" HOME="$W/build/home" TMPDIR="$W/build/tmp" \
  CPPFLAGS='-DARG_MAX=131072 -DVERSION=\"5.1.107.92-fast9fp\"' \
  "$PREFIX_DIR/bin/make" -C "$SRC/src" proot SHELL="$PREFIX_DIR/bin/sh" CC="$PREFIX_DIR/bin/clang" \
  OBJCOPY="$PREFIX_DIR/bin/llvm-objcopy" PROOT_WITH_LIBANDROID_SHMEM=true PROOT_UNBUNDLE_LOADER="$W/out/libexec" -j2 > "$W/build.log" 2>&1
install -m 755 "$SRC/src/proot" "$W/out/bin/proot-fp"
install -m 755 "$SRC/src/loader/loader" "$W/out/libexec/loader"
[ -f "$SRC/src/loader/loader-m32" ] && install -m 755 "$SRC/src/loader/loader-m32" "$W/out/libexec/loader32"
"$PREFIX_DIR/bin/strings" "$W/out/bin/proot-fp" | grep -c "5.1.107.92-fast9fp" > /dev/null
sha256sum "$W/out/bin/proot-fp" "$W/out/libexec/loader" > "$W/out/sha256.txt"
# P2-EXECSTRIP: this proot-fp strips libf8fp.so on non-glibc exec (patch 17, sha256 of the patch applied); f8-offload
# (S3) is to turn the Bash preload on only when it is there. Removed above, so a build without patch 17 never keeps an old one.
case " $SERIES " in *" 17-f8-fastpath-exec-strip-preload "*)
  sha256sum < "$W/17-f8-fastpath-exec-strip-preload.patch" | cut -d' ' -f1 > "$W/out/P2-EXECSTRIP" ;; esac
echo BUILD_FP_OK
