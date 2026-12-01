#!/bin/bash
D=$(cd $(dirname $0) && pwd); R=$D/repo; SH=$D/shadow.idx; export F8X_FSM_SOCK=$D/fsmd.sock
cd $R; git config core.fsmonitor $D/hook; git config core.untrackedCache true
git checkout -q -- .; git clean -fdq; git reset -q
rm -f $SH $SH.src
ref(){ cp .git/index $D/idx.ref; GIT_INDEX_FILE=$D/idx.ref GIT_OPTIONAL_LOCKS=0 git -c core.fsmonitor= status --porcelain=v2 | sort; }
mine(){ $D/shadow.sh git $R $SH status --porcelain=v2 2>/dev/null | sort; }
cnt(){ GIT_INDEX_FILE=$SH GIT_OPTIONAL_LOCKS=0 strace -f -c -e trace=newfstatat git status --porcelain 2>&1 >/dev/null | awk '/newfstatat/{print $4}'; }
chk(){ a=$(mine); b=$(ref); if [ "$a" = "$b" ]; then echo "PASS $1 lstat=$(cnt)"; else echo "FAIL $1"; diff <(echo "$a") <(echo "$b")|head -4; fi; }
real0=$(sha256sum .git/index|cut -c1-16)
$D/shadow.sh sync $R $SH; chk baseline
echo x >> $(git ls-files|sed -n 5p); chk worktree-modify
sleep 2; $D/shadow.sh sync $R $SH   # 無變化不應 resync
echo y > untr.txt; chk untracked
f=$(git ls-files|sed -n 9p); echo s >> $f; git add $f; chk "STAGED-by-user(real index changed -> wrapper resync)"
git reset -q; chk unstage
mkdir nd; echo a > nd/a; chk new-dir; rm -r nd; chk del-dir
git add -A; git commit -qm shadowtest; chk after-commit
echo "--- 紅色對照 1：使用者 stage 之後不 resync，直接讀舊 shadow"
f=$(git ls-files|sed -n 15p); echo q >> $f; git add $f
a=$(GIT_INDEX_FILE=$SH GIT_OPTIONAL_LOCKS=0 git status --porcelain=v2|sort); b=$(ref); [ "$a" = "$b" ] && echo "RED1 NOT RED(bad)" || echo "RED1 correctly differs (stale shadow shows wrong staged state)"
echo "--- 紅色對照 2：影子 index 下跑變更型指令只寫影子，真 index 不變"
h1=$(sha256sum .git/index|cut -c1-16); f=$(git ls-files|sed -n 20p); echo z >> $f
GIT_INDEX_FILE=$SH git add $f; h2=$(sha256sum .git/index|cut -c1-16)
[ "$h1" = "$h2" ] && echo "RED2: git add under shadow did NOT touch real index (user's add silently lost) -> wrapper must allowlist read-only subcommands" || echo "real index changed"
echo "real index unchanged by ~30 shadow reads? (git log shows): $(git log --oneline|wc -l) commits"
