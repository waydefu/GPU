#!/data/data/com.termux/files/usr/bin/bash
# Rebuild f8d7 for DP-CA1B A5 with allowlist = this job's out8/bin/proot-fast8 (runner check). Same source/toolchain as
# evidence/session/f8-x/f8d7-device-build-20261202; offline (--locked, CARGO_HOME of that job). Nothing started.
set -u
J=/data/data/com.termux/files/home/f8x-dp-ca1b-20261202-A5; cd "$J" || exit 9
export CARGO_HOME=/data/data/com.termux/files/home/f8x-f8d7-build-20261202/cargo-home CARGO_NET_OFFLINE=true CARGO_TARGET_DIR=$J/f8d7-target
CAN=$(readlink -f "$J/out8/bin/proot-fast8"); echo "allowlist=$CAN"
bash f8d7-src/build-f8d7.sh "$J/ca1/v2/f8d7" "$CAN"; echo "build_rc=$?"
( cd f8d7-src && F8D_TRACER_EXE="$CAN" cargo test --release --locked ) > f8d7-test.log 2>&1; echo "test_rc=$?"; sed -n 's/^test result:/test result:/p' f8d7-test.log
