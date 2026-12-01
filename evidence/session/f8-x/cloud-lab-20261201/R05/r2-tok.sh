#!/bin/bash
F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
cd $F8X/work/R05/r; D=$F8X/work/R05/f8watchd; S=$F8X/work/R05/sock; P=$F8X/lab/termux-proot/src/proot; G=/usr/bin/git
unset GIT_OPTIONAL_LOCKS
git checkout -q -- .; git clean -fdq
$D serve $PWD $S 2>/dev/null & DP=$!; sleep 1
git config core.fsmonitor "$D hook $S"; git config core.untrackedCache true
for i in 1 2 3; do git status >/dev/null; done   # primed with locks
# mutate: touch 300 files (mtime only -> becomes "maybe dirty" in log, content same) and create 20 new files in 20 dirs
git ls-files | sed -n '1000,1299p' | xargs touch
for d in $(git ls-files | xargs -n1 dirname | sort -u | head -20); do echo n > $d/new_$$.txt; done
export GIT_OPTIONAL_LOCKS=0
echo "== state A: locks=0 queries, token never advanced (log grows)"
hyperfine -N -w1 -r8 --export-json ../r2-A.json -n proot-locks0-stale "$P -r / -l -w $PWD $G status --porcelain" 2>&1 | grep -E "Time"
unset GIT_OPTIONAL_LOCKS
echo "== daemon-side refresh (native git status with locks), then locks=0 queries"
/usr/bin/time -f "refresh native %e s" $G status >/dev/null; $G status > /dev/null
export GIT_OPTIONAL_LOCKS=0
hyperfine -N -w1 -r8 --export-json ../r2-B.json -n proot-locks0-refreshed "$P -r / -l -w $PWD $G status --porcelain" 2>&1 | grep -E "Time"
unset GIT_OPTIONAL_LOCKS; git checkout -q -- .; git clean -fdq; kill $DP
