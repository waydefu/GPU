#!/data/data/com.termux/files/usr/bin/bash
# f8d7 device build, step 1 of 15-HANDOFF-PHONE-20261202.md (user authorized 2026-12-02, incl. `pkg install rust` in Termux).
# Build/test only: nothing installed into the live runtime, no daemon started.
# Allowlist = readlink /proc/<TracerPid>/exe read from a Claude Bash call (guest, sed on /proc/self/status) at prep time.
set -u
J=/data/data/com.termux/files/home/f8x-f8d7-build-20261202; cd "$J" || exit 9
ALLOW=/data/data/com.termux/files/home/build/proot-fast/out8/bin/proot-fast8
export CARGO_HOME=$J/cargo-home
echo "== signal state: $(sed -n 's/^\(SigBlk\|SigIgn\):[[:space:]]*/\1=/p' /proc/self/status | tr '\n' ' ')"
echo "== G0 install"; if ! command -v cargo >/dev/null; then apt-get update > apt-update.log 2>&1; echo "apt_update_rc=$?"; DEBIAN_FRONTEND=noninteractive apt-get install -y rust > apt-install.log 2>&1; echo "apt_install_rc=$?"; fi
rustc -vV; cargo -V; clang --version | head -1
echo "== cargo fetch --locked"; ( cd f8d7 && cargo fetch --locked ) > fetch.log 2>&1; echo "fetch_rc=$?"
CAN=$(readlink -f "$ALLOW"); echo "allowlist=$CAN sha256=$(sha256sum "$CAN" | cut -c1-16)"
echo "== G6 build"; bash f8d7/build-f8d7.sh "$J/f8d7.bin" "$CAN"; echo "build_rc=$?"
export CARGO_TARGET_DIR=$J/f8d7.bin.cargo-target
echo "== cargo test"; ( cd f8d7 && F8D_TRACER_EXE="$CAN" cargo test --release --locked ) > cargo-test.log 2>&1; echo "test_rc=$?"; sed -n 's/^test result:/test result:/p' cargo-test.log
echo "== G2 layout"; ( cd f8d7 && F8D_TRACER_EXE="$CAN" cargo test --release --locked layout -- --nocapture ) > layout-rust.log 2>&1; echo "layout_test_rc=$?"
sed -n '/LAYOUT-BEGIN/,/LAYOUT-END/p' layout-rust.log > layout-rust.txt
clang -O0 -o layout f8d7/layout.c && ./layout > layout-c.raw; echo "layout_c_rc=$?"; sed -n '/LAYOUT-BEGIN/,/LAYOUT-END/p' layout-c.raw > layout-c.txt
clang -O0 -DLAYOUT_RED -o layout-red f8d7/layout.c && ./layout-red > layout-red.raw; sed -n '/LAYOUT-BEGIN/,/LAYOUT-END/p' layout-red.raw > layout-red.txt
echo "lines rust=$(wc -l < layout-rust.txt) c=$(wc -l < layout-c.txt) red=$(wc -l < layout-red.txt)"
[ -s layout-rust.txt ] && cmp -s layout-rust.txt layout-c.txt && echo "G2 SAME (rust == c)" || { echo "G2 DIFFERENT"; diff layout-c.txt layout-rust.txt | head -20; }
cmp -s layout-red.txt layout-c.txt && echo "RED CONTROL FAILED (red == c)" || echo "red control differs (expected)"
echo "== done"
