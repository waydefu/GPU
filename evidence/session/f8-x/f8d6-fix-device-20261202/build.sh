#!/data/data/com.termux/files/usr/bin/bash
# f8d6 rebuild after the PR #81 fixes (user: "你直接修"). Nothing installed or started.
# Allowlist = readlink /proc/<TracerPid>/exe read from a Claude Bash call (guest) at prep time: /data/data/com.termux/files/home/build/proot-fast/out8/bin/proot-fast8
cd /data/data/com.termux/files/home/f8x-f8d6-build-20261202-r2 || exit 9
CAN=$(readlink -f "/data/data/com.termux/files/home/build/proot-fast/out8/bin/proot-fast8"); echo "allowlist=$CAN"; sha256sum "$CAN" | cut -c1-16
rm -f f8d6 f8d6.hardening.txt; bash ./build-f8d6.sh /data/data/com.termux/files/home/f8x-f8d6-build-20261202-r2/f8d6 "$CAN"; echo "build_rc=$?"
echo "--- gate test (native)"; clang -O2 -DF8D_TRACER_EXE="\"/data/data/com.termux/files/home/f8x-f8d6-build-20261202-r2/t-native\"" -o t-native test-f8d6-gate.c 2> t-native.build.log; echo "t_build_rc=$?"; ./t-native; echo "t_rc=$?"
echo "--- red check of the new gate: truncated report must fail"; head -n 9 f8d6.hardening.txt > trunc.txt; ( [ "$(grep -c '^PASS' trunc.txt || true)" = 6 ] && ! grep -q '^FAIL' trunc.txt ) && echo "gate WRONGLY passes truncated report" || echo "gate rejects truncated report (expected; PASS lines in trunc=$(grep -c '^PASS' trunc.txt))"
