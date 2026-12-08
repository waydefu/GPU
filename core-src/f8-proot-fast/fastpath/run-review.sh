#!/bin/bash
# run-review.sh — drives tests/g-review.sh: non-mount cases share one proot-fp instance; every case that changes
# proot's bindings (or the root) gets a fresh instance, as a mount switches the fast path off for the whole instance.
# Prints SAME/DIFF per case and RED-OK/RED-BLIND per mutant; exit 1 on any unexpected DIFF or RED-BLIND.
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
run() { echo "$1" | tr ' ' '\n' > $W/job/cases.txt; timeout 600 /usr/local/bin/termux-bg-run --timeout 550 --tail 60 $W/job/n-review.sh | grep -v "^===\|TERMUX_BG\|rm: cannot"; }
{
run "renamecwd setresuid dirfdlong mapfixed altstack sig m2 red:mut-nomapguard/mapfixed red:mut-notrunc/dirfdlong red:mut-nochmod/m2"
for c in chroot syschroot mount othermount othermount-noenv othermount-bindcwd tamper; do run "$c" | grep -v "empty binds"; done
for c in chroot syschroot mount; do run "red:mut-noguards/$c" | grep -v "empty binds"; done
for c in othermount othermount-noenv othermount-bindcwd; do run "red:mut-nogen/$c" | grep -v "empty binds"; done
} | tee $W/job/review-last.txt
bad=$(grep -E "^DIFF|RED-BLIND|on=1" $W/job/review-last.txt | wc -l)
grep -q "keepfd lib: keepfd: had=1 close_range=0 kept=1 close=0 kept_after_close=1" $W/job/review-last.txt || bad=$((bad+1))
grep -q "keepfd RED mutant: keepfd: had=1 close_range=0 kept=0 close=-1 kept_after_close=0" $W/job/review-last.txt || bad=$((bad+1))
echo "REVIEW_RESULT unexpected=$bad"; [ "$bad" = 0 ]
