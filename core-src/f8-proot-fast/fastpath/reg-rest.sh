#!/bin/bash
# reg-rest.sh — second half of reg-all.sh (open/DIR/fstat slice, trampoline, live baseline, compat, Electron); one
# heavy step at a time, each behind its own f8-heavy memory gate; Chromium/Electron last with a higher gate
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}; cd $W
B() { F8_HEAVY_MIN_MB=${2:-1500} f8-heavy timeout 1500 /usr/local/bin/termux-bg-run --timeout 1400 --tail 60 "$1" 2>&1 | grep -v "^===\|TERMUX_BG\|rm: cannot\|call counts"; echo "  [mem after: $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo) MB]"; }
echo "### open diff"; B job/n-diff-open.sh
echo "### open mutants"; B job/n-mut-open.sh
echo "### review-2 probes"; B job/n-probe-review2.sh
echo "### glue (missing bind ancestors)"; B job/n-glue.sh
echo "### glibc lock"; B job/n-glibclock.sh
echo "### write-then-read diff"; B job/n-wrdiff.sh
echo "### multithread stress (5 min)"; B job/n-stress.sh
echo "### tramp blocker"; B job/n-tblock.sh
echo "### live vs fp (no preload)"; B job/n-fpbase.sh >/dev/null; B job/n-livebase.sh >/dev/null
python3 fpcompare.py job/fp-out-livebase.txt job/fp-out-fpbase.txt "live fast9+09c vs proot-fp (no preload)" --shared-tmp
echo "### compat"; B job/n-compat.sh 2500 | tail -30
echo "### electron"; B job/n-electron-fp.sh 2500 | tail -6
