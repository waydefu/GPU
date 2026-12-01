#!/bin/sh
# mk-open-fixtures.sh <dir> — build the tree fpopen-corpus.txt refers to (rerunnable; clears old contents, keeps <dir>).
set -e
D=${1:?usage: mk-open-fixtures.sh <dir>}
case "$D" in ""|/) echo "refusing $D" >&2; exit 2;; esac
mkdir -p "$D"; D=$(cd "$D" && pwd)
chmod -R u+rwx "$D" 2>/dev/null || true
find "$D" -mindepth 1 -delete
cd "$D"
echo "hello fixtures" > file
: > empty
echo secret > noperm
mkdir noperm-dir                     # empty, so it stays deletable at mode 000
mkdir big
i=0; while [ $i -lt 3000 ]; do : > "big/f$(printf %04d $i)"; i=$((i+1)); done
mkdir -p sub/deep nest/a/b
echo leaf > sub/deep/leaf; echo x > sub/x; echo y > sub/y; echo ab > nest/a/b/c
ln -s file rel-file-link
ln -s sub/deep rel-dir-link
ln -s ../file sub/up-link
ln -s "$D/file" abs-file-link
ln -s "$D/sub" abs-dir-link
ln -s loop-b loop-a; ln -s loop-a loop-b; ln -s self-loop self-loop
ln -s no-such-target dangling
ln file hard                         # PRoot link2symlink emulates this with .l2s
mkfifo fifo
ln -s fifo fifo-link
L=$(printf 'n%.0s' $(seq 1 254)); echo long > "$L"
chmod 000 noperm noperm-dir
echo "fixtures ready in $D"
