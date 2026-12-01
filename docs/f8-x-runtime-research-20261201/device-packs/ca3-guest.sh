#!/bin/bash
# ca3-guest.sh <dir> <link|rename> <nfiles> — runs INSIDE the guest (under the COPY PRoot) or natively.
# Creates a throwaway repo in <dir> (never a real repo), sets core.createObject in THAT repo only,
# times `git add . && git commit` with bash's EPOCHREALTIME, then runs `git fsck --strict`.
# Output lines: ms=<add+commit ms>, objects=<loose count>, fsck_rc=<rc>.
set -u
d=$1 m=$2 n=$3
case "$m" in link|rename) ;; *) echo "bad mode $m"; exit 2 ;; esac
rm -rf "$d" && mkdir -p "$d" && cd "$d" || exit 2
git init -q . && git config user.email f8x@invalid && git config user.name f8x \
  && git config core.createObject "$m" || exit 2
for ((i = 1; i <= n; i++)); do
  mkdir -p "g$((i % 25))"
  printf 'c %d %d%d\n' "$i" "$RANDOM" "$RANDOM" > "g$((i % 25))/f$i.txt"
done
s=${EPOCHREALTIME/./}
git add . && git commit -qm x || exit 5
e=${EPOCHREALTIME/./}
echo "ms=$(( (e - s) / 1000 ))"
echo "objects=$(git count-objects | awk '{print $1}')"
git fsck --strict > /dev/null 2> "$d.fsck.err"
echo "fsck_rc=$?"
