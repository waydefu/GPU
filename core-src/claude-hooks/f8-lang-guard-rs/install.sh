#!/usr/bin/env bash
# Build, test the exact staged bytes, then atomically install the Stop hook to /root/.claude/hooks/bin/f8-lang-guard.
# Any failure leaves the installed binary untouched. Registering it in ~/.claude/settings.json is a separate step (README).
set -u
export PATH="$HOME/.cargo/bin:$PATH"  # Termux's Android rustc precedes rustup's on PATH here and fails to link (-llog)
d=$(cd "$(dirname "$0")" && pwd)
dst_dir=/root/.claude/hooks/bin; dst=$dst_dir/f8-lang-guard
f8-heavy nice -n 10 cargo build --release -j 4 --manifest-path "$d/Cargo.toml" || { echo "install: build failed"; exit 1; }
mkdir -p "$dst_dir" || exit 1
stage=$(mktemp "$dst_dir/.f8-lang-guard.XXXXXX") || exit 1
trap 'rm -f "$stage"' EXIT
cp "$d/target/release/f8-lang-guard" "$stage" && chmod 755 "$stage" || { echo "install: staging failed"; exit 1; }
HOOK=$stage python3 -B "$d/../test_f8_lang_guard.py" || { echo "install: tests failed, nothing installed"; exit 1; }
mv -f "$stage" "$dst" || { echo "install: rename failed"; exit 1; }
trap - EXIT
echo "install: OK -> $dst ($(sha256sum "$dst" | cut -c1-16))"
