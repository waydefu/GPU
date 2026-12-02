#!/bin/bash
# runtests.sh <W> — upstream chroot-ng suite under qemu-aarch64 (x86_64 host: seccomp tier inert, -R carries translation)
W=$1
for v in pinned head; do
  ( cd $W/$v && st=$(date +%s); timeout 2400 make test > test.log 2>&1; echo "rc=$? elapsed=$(( $(date +%s) - st ))s" >> test.log )
  echo "== $v: $(grep -E '^== summary' $W/$v/test.log | tail -1) $(tail -1 $W/$v/test.log)"
done
echo TESTSDONE
