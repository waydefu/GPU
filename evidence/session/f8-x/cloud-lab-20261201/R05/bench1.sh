#!/bin/bash
F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
cd $F8X/work/R05/r; D=$F8X/work/R05/f8watchd; S=$F8X/work/R05/sock; P=$F8X/lab/termux-proot/src/proot; G=/usr/bin/git
export GIT_OPTIONAL_LOCKS=0
git checkout -q -- .; git clean -fdq
$D serve $PWD $S 2>/dev/null & DP=$!; sleep 1
git config core.fsmonitor "$D hook $S"; git config core.untrackedCache true; env -u GIT_OPTIONAL_LOCKS git status >/dev/null; git status >/dev/null; env -u GIT_OPTIONAL_LOCKS git status >/dev/null
for M in 0 10 200 2000; do
  git checkout -q -- .; env -u GIT_OPTIONAL_LOCKS git status >/dev/null
  git ls-files | head -$M | while read f; do echo m >> $f; done
  for i in 1 2 3; do env -u GIT_OPTIONAL_LOCKS git status >/dev/null; done
  echo "== dirty=$M"
  hyperfine -N -w 2 -r 12 --export-json ../b1-$M.json \
   -n native-scan "$G -c core.fsmonitor= -c core.untrackedCache=false status --porcelain" \
   -n native-f8watch "$G status --porcelain" \
   -n proot-scan "$P -r / -l -w $PWD $G -c core.fsmonitor= -c core.untrackedCache=false status --porcelain" \
   -n proot-f8watch "$P -r / -l -w $PWD $G status --porcelain" 2>&1 | grep -E "Time|^Benchmark"
done
kill $DP
