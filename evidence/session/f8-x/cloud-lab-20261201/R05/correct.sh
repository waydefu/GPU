#!/bin/bash
F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
cd $F8X/work/R05/r; D=$F8X/work/R05/f8watchd; S=$F8X/work/R05/sock; unset GIT_OPTIONAL_LOCKS
git checkout -q -- .; git clean -fdq
$D serve $PWD $S 2>/dev/null & DP=$!; sleep 1
git config core.fsmonitor "$D hook $S"; git config core.untrackedCache true
for i in 1 2 3; do git status >/dev/null; done
chk(){ a=$(git status --porcelain|sort); b=$(git -c core.fsmonitor= -c core.untrackedCache=false status --porcelain|sort); if [ "$a" = "$b" ]; then echo "PASS $1 ($(echo "$a"|grep -c .) entries)"; else echo "FAIL $1"; diff <(echo "$a") <(echo "$b")|head -5; fi; }
chk base
f=$(git ls-files|head -1); echo x >> $f; chk modify
d=$(git ls-files|sed -n 4000p); rm $d; chk delete
mkdir -p newdir/sub; echo a > newdir/sub/f; chk newdir
echo b >> newdir/sub/g; chk file-in-new-subdir
git mv $(git ls-files|sed -n 10p) renamed.c; chk gitmv
chmod +x $(git ls-files|sed -n 20p); chk chmod
dd=$(git ls-files|sed -n 6000p|xargs dirname); mv $dd ${dd}_moved; chk dirrename
touch -d '2001-01-01' $(git ls-files|sed -n 30p); chk touch-only
python3 -c "
import mmap,os
p=os.popen('git ls-files|sed -n 40p').read().strip()
fd=os.open(p,os.O_RDWR); m=mmap.mmap(fd,0); m[0:1]=b'Z'; m.flush(); m.close(); os.close(fd)"
chk mmap-write
echo q > ${dd}_moved/brandnew.c; chk new-file-in-moved-dir
git checkout -q -- . ; git clean -fdq; chk restore
# red: null hook
f=$(git ls-files|sed -n 50p); git -c core.fsmonitor=$F8X/lab/fsmon-null.sh status >/dev/null; sleep 1; echo y >> $f
n=$(git -c core.fsmonitor=$F8X/lab/fsmon-null.sh status --porcelain|wc -l); t=$(git -c core.fsmonitor= status --porcelain|wc -l); echo "RED null-hook fsm=$n truth=$t"
git checkout -q -- .; kill $DP
