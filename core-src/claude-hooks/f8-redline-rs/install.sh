#!/usr/bin/env bash
# Build, verify, then atomically install the Rust redline hook to /root/.claude/hooks/bin/f8-redline.
# The exact staged bytes are what test.sh and diff.py check, and what gets renamed into place;
# any failure leaves the installed binary untouched. Run directly (it queues its own heavy steps).
#   ./install.sh [N_MUTATIONS] [SEED]      defaults: 1500, random (printed)
set -u
export PATH="$HOME/.cargo/bin:$PATH"  # Termux's Android rustc precedes rustup's on PATH here and fails to link (-llog)
d=$(cd "$(dirname "$0")" && pwd)
dst_dir=/root/.claude/hooks/bin; dst=$dst_dir/f8-redline
py_src=$d/../f8-redline.py; py_dst=/root/.claude/hooks/f8-redline.py
# The binary defers to the installed .py whenever that differs from the one it embeds (drift guard), so the tests below
# must judge the build against its own source, and the .py is installed together with the binary.
export F8_REDLINE_PY=$py_src
n=${1:-1500}; seed=${2:-$(python3 -c 'import random;print(random.SystemRandom().randrange(2**32))')}
echo "install: N=$n seed=$seed"
[ "$n" -ge 1500 ] || { echo "install: N must be >= 1500"; exit 1; }
# deploying a live tool waits for the reviews f8-ship merge left owed in this repository (#99)
(cd "$d" && python3 -I "$d/../../git-hooks/f8-ship" owed) || { echo "install: review owed (above), nothing installed"; exit 1; }

f8-heavy nice -n 10 ~/.cargo/bin/cargo build --release -j 4 --manifest-path "$d/Cargo.toml" || { echo "install: build failed"; exit 1; }
mkdir -p "$dst_dir" || exit 1
stage=$(mktemp "$dst_dir/.f8-redline.XXXXXX") || exit 1
trap 'rm -f "$stage"' EXIT
cp "$d/target/release/f8-redline" "$stage" && chmod 755 "$stage" || { echo "install: staging failed"; exit 1; }

HOOK=$stage "$d/test.sh" || { echo "install: test.sh failed, nothing installed"; exit 1; }
RS_HOOK=$stage f8-heavy python3 -I "$d/diff.py" "$n" "$seed" | tail -12
[ "${PIPESTATUS[0]}" -eq 0 ] || { echo "install: diff.py failed (seed $seed), nothing installed"; exit 1; }
RS_HOOK=$stage f8-heavy python3 -I "$d/brace_diff.py" 3000 "$seed" | tail -6
[ "${PIPESTATUS[0]}" -eq 0 ] || { echo "install: brace_diff.py failed (seed $seed), nothing installed"; exit 1; }

# .py first: until the binary follows, the old binary sees a different .py and hands every call to it (new rules, slower)
cp "$py_src" "$py_dst.new" && chmod 600 "$py_dst.new" && mv -f "$py_dst.new" "$py_dst" || { echo "install: reference .py not installed, binary left untouched"; exit 1; }
mv -f "$stage" "$dst" || { echo "install: rename failed"; exit 1; }
trap - EXIT
# the user's side of the guard (lifting a deny) is installed with the guard it talks to
mkdir -p "$HOME/.local/bin" && install -m 755 "$d/../f8-allow" "$HOME/.local/bin/f8-allow" || { echo "install: guard installed, but f8-allow was not: copy $d/../f8-allow to ~/.local/bin by hand"; exit 1; }
echo "install: OK -> $dst ($(sha256sum "$dst" | cut -c1-16)), $py_dst ($(sha256sum "$py_dst" | cut -c1-16))"
