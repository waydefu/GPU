#!/data/data/com.termux/files/usr/bin/bash
# DP-FCNG: upstream test suite on Termux native (record only, not judged). Builds/tests inside the job's fcng/ checkout.
set -u
cd /data/data/com.termux/files/home/f8x-dp-fcng-20261202-A1/fcng || exit 9
mkdir -p tests/.cache/rootfs/alpine && tar -xzf ../alpine.tar.gz -C tests/.cache/rootfs/alpine --no-same-owner && echo "pristine alpine for CNG_ALPINE extracted"
make CC=clang test > ../upstream-test.log 2>&1; echo "make_test_rc=$?"
tail -15 ../upstream-test.log
