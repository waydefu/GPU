#!/usr/bin/env bash
# Build, verify, then atomically install the Rust redline hook to /root/.claude/hooks/bin/f8-redline.
# The exact staged bytes are what test.sh and diff.py check, and what gets renamed into place;
# any failure leaves the installed binary untouched. Run directly (it queues its own heavy steps).
#   ./install.sh [N_MUTATIONS] [SEED]      defaults: 1500, random (printed)
set -u
export PATH="$HOME/.cargo/bin:$PATH"  # Termux's Android rustc precedes rustup's on PATH here and fails to link (-llog)
d=$(cd "$(dirname "$0")" && pwd)
dst_dir=/root/.claude/hooks/bin; dst=$dst_dir/f8-redline
n=${1:-1500}; seed=${2:-$(python3 -c 'import random;print(random.SystemRandom().randrange(2**32))')}
echo "install: N=$n seed=$seed"
[ "$n" -ge 1500 ] || { echo "install: N must be >= 1500"; exit 1; }

f8-heavy nice -n 10 ~/.cargo/bin/cargo build --release -j 4 --manifest-path "$d/Cargo.toml" || { echo "install: build failed"; exit 1; }
mkdir -p "$dst_dir" || exit 1
stage=$(mktemp "$dst_dir/.f8-redline.XXXXXX") || exit 1
trap 'rm -f "$stage"' EXIT
cp "$d/target/release/f8-redline" "$stage" && chmod 755 "$stage" || { echo "install: staging failed"; exit 1; }

HOOK=$stage "$d/test.sh" || { echo "install: test.sh failed, nothing installed"; exit 1; }
RS_HOOK=$stage f8-heavy python3 -I "$d/diff.py" "$n" "$seed" | tail -12
[ "${PIPESTATUS[0]}" -eq 0 ] || { echo "install: diff.py failed (seed $seed), nothing installed"; exit 1; }

mv -f "$stage" "$dst" || { echo "install: rename failed"; exit 1; }
trap - EXIT
echo "install: OK -> $dst ($(sha256sum "$dst" | cut -c1-16))"
