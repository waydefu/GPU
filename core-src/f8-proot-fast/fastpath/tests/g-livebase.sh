W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
$W/fpdiff $W/job/fp-corpus.txt > $W/job/fp-out-livebase.txt 2>&1
