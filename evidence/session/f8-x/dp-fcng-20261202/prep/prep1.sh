#!/data/data/com.termux/files/usr/bin/bash
# DP-FCNG prep 1 (user-authorized 2026-12-02, step 3 of 15-HANDOFF-PHONE-20261202.md): fetch + build chroot-ng at the
# App Installer pin, probe, help; download Alpine minirootfs. Writes only under the job dir. Nothing installed.
set -u
J=/data/data/com.termux/files/home/f8x-dp-fcng-20261202-A1; cd "$J" || exit 9
PIN=a41aa92e183adbb7806f269369393f229ccdba52
echo "== fetch"; mkdir -p fcng && cd fcng && git init -q . && git fetch -q --depth 1 https://github.com/sylirre/fake-chroot-ng "$PIN" && git checkout -q FETCH_HEAD; echo "fetch_rc=$?"
H=$(git rev-parse HEAD); echo "HEAD=$H"; [ "$H" = "$PIN" ] && echo "HEAD matches pin" || { echo "HEAD MISMATCH"; exit 4; }
echo "== build"; clang --version | head -1; make CC=clang -j"$(nproc)" > ../fcng-build.log 2>&1; echo "make_rc=$?"; ls -l build/chroot-ng && sha256sum build/chroot-ng
cd "$J"
echo "== probe"; ./fcng/build/chroot-ng --probe > probe.txt 2>&1; echo "probe_rc=$?"; cat probe.txt
echo "== help"; ./fcng/build/chroot-ng --help > help.txt 2>&1; echo "help_rc=$?"
echo "== alpine"; U=https://dl-cdn.alpinelinux.org/alpine/v3.22/releases/aarch64/alpine-minirootfs-3.22.8-aarch64.tar.gz
curl -fsSL -o alpine.tar.gz "$U"; echo "curl_rc=$?"; sha256sum alpine.tar.gz
echo "36091efacd083c1cf5a8c837272530bff4fc72db1fbfdef559f52de0d890bca4  alpine.tar.gz" | sha256sum -c
echo "hardlinks in tarball: $(tar tzvf alpine.tar.gz | sed -n '/^h/p' | wc -l)"; tar tzvf alpine.tar.gz | sed -n '/^h/p' | head -5
echo "== done"
