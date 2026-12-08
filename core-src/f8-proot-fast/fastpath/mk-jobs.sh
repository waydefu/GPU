#!/bin/bash
# mk-jobs.sh — the native job wrappers reg-all.sh / reg-rest.sh / run-review.sh hand to termux-bg-run (it takes a
# script path only). Run after gen-runners.py has written job/run-fp.sh, job/run-live.sh and job/binds.txt.
set -e
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}; J=$W/job
w() { printf '#!/data/data/com.termux/files/usr/bin/bash\n%s\n' "$2" > "$J/$1"; chmod +x "$J/$1"; }
for t in review diff compat fpbase probe-review2; do w n-$t.sh "exec $J/run-fp.sh $J/g-$t.sh"; done
w n-electron-fp.sh "exec $J/run-fp.sh $J/g-electron.sh"
w n-livebase.sh "exec $J/run-live.sh $J/g-livebase.sh"
w n-diff-open.sh "exec $J/run-fp.sh $J/g-diff-open.sh $W/libf8fp.so:new"
w n-mut-open.sh "$(for m in mut-nolowfd mut-onebatch mut-noseek mut-nol2sfstat mut-nofstatwiden mut-nofstatuid mut-nocloexecdir mut-nofollow mut-noslashdir mut-noenoentleaf; do
  echo "$J/run-fp.sh $J/g-diff-open.sh $W/mut-open/$m.so:$m 2>&1 | grep -v '^call counts' | sed 's/^/  /'"; done)"
R=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs
# /var/tmp/fp-ro: an empty read-only fixture (proot must glue /var/tmp/fp-ro/a in a temporary rootfs). Not at the rootfs
# top, where a root-level directory could only be removed by the user; not under /root either: under PRoot a mode-555
# directory gets a new ctime on every stat, and a file manager watching the home folder (Thunar) then reloads it forever
# and stops answering (docs/PITFALLS-LOG.md 2026-12-02). Made writable and removed again when the glue runs end.
w n-glue.sh "mkdir -p $R/var/tmp/fp-ro && chmod 555 $R/var/tmp/fp-ro
# bind source: a private empty directory; the shared \$PREFIX/tmp changes under other programs while the run compares
mkdir -p $W/glue-src
export FP_EXTRA_ARGS='--bind=$W/glue-src:/fpglue/a/b --bind=$W/glue-src:/var/tmp/fp-ro/a/b'
$J/run-fp.sh $J/g-glue.sh $W/libf8fp.so:new
$J/run-fp.sh $J/g-glue.sh $W/mut-open/mut-noglue.so:mut-noglue
chmod 755 $R/var/tmp/fp-ro && rmdir $R/var/tmp/fp-ro"
w n-tblock.sh "$J/run-fp.sh $J/g-tblock.sh patch14-loader
PROOT_LOADER=$W/out/libexec-pre14/loader $J/run-fp.sh $J/g-tblock.sh RED-pre14-loader"
w n-glibclock.sh "exec $J/run-fp.sh $J/g-glibclock.sh"
w n-wrdiff.sh "exec $J/run-fp.sh $J/g-wrdiff.sh"
w n-stress.sh "exec $J/run-fp.sh $J/g-stress.sh"
w n-count.sh "mkdir -p $W/count; for w in none git_status walk_lstat py_import node_require git_grep; do for m in '' ':fast'; do
  FP_VERBOSE=5 $J/run-fp.sh $J/g-count.sh \"\$w\$m\" 2> \"$W/count/\$w\${m#:}.log\" > \"$W/count/\$w\${m#:}.out\"; done; done; echo COUNT-DONE"
w n-perf-count.sh "exec $J/run-fp.sh $J/g-perf-count.sh"
echo "jobs written: $(ls $J/n-*.sh | wc -l)"
