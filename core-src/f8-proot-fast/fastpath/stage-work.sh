#!/bin/bash
# stage-work.sh — from inside the proot guest, fill a separate work dir $F8FP_BUILD_DIR (already holding a build-fp.sh
# output in out/) with what reg-all.sh / reg-rest.sh / run-review.sh expect: the scripts and sources from this tree,
# the test binaries (-O2: the same flags rebuild ~/build/proot-fastpath's copies byte for byte), runners and job
# wrappers. Refuses the default dir (~/build/proot-fastpath), whose state is earlier work's record.
set -euo pipefail
D=/data/data/com.termux/files/home/build/proot-fastpath
W=${F8FP_BUILD_DIR:?set F8FP_BUILD_DIR}; [ "$W" != "$D" ] || { echo "refusing the default work dir" >&2; exit 2; }
[ -x "$W/out/bin/proot-fp" ] || { echo "no $W/out/bin/proot-fp: run build-fp.sh first" >&2; exit 1; }
S=$(cd "$(dirname "$0")" && pwd); T=$S/tests
mkdir -p "$W/job" "$W/mut" "$W/mut-open" "$W/out-open"
cp "$S"/reg-all.sh "$S"/reg-rest.sh "$S"/run-review.sh "$S"/mk-jobs.sh "$S"/libf8fp.c "$W/"
cp "$T"/*.c "$T"/*.py "$T"/make-mutants.sh "$T"/make-mutants-open.sh "$T"/mk-open-fixtures.sh "$T"/fpopen-corpus.txt "$W/"
cp "$T"/g-*.sh "$W/job/"
cd "$W"
gcc -O2 -shared -fPIC -o libf8fp.so libf8fp.c
gcc -O1 -shared -fPIC -o v-O1.so libf8fp.c; gcc -O0 -shared -fPIC -o v-O0.so libf8fp.c   # g-diff.sh's rev-parse line
for b in fpdiff fpdiff-open fpstress fptests probe-review2 vforktest fpwrdiff; do gcc -O2 -o $b $b.c; done
gcc -O2 -shared -fPIC -o libtblock.so tblock.c; gcc -O2 -o tblockmain tblockmain.c -L"$W" -ltblock -Wl,-rpath,"$W"
# n-tblock.sh's red control runs the loader from before patch 14 (patch 17 does not touch the loader)
mkdir -p out/libexec-pre14; cp "$D/out/libexec-pre14/loader" out/libexec-pre14/loader
./mk-open-fixtures.sh /root/fpopen-fixtures | tail -1
python3 gen-runners.py "$W/job"
./mk-jobs.sh
echo STAGE_OK
