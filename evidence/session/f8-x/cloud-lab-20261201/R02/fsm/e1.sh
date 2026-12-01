#!/bin/bash
# E1: LK=0 only 部署下，髒度累積對 lstat/內容讀取的影響
cd "$1"; export F8X_FSM_SOCK=$2
cnt(){ GIT_OPTIONAL_LOCKS=0 strace -f -c -e trace=newfstatat,openat git status --porcelain 2>&1 >/dev/null | awk '/newfstatat|openat/{printf "%s=%s ",$NF,$4}'; }
git status --porcelain >/dev/null; git status --porcelain >/dev/null   # 持久化 token + UC
echo "t0 baseline: $(cnt)"
i=0; for f in $(git ls-files | sed -n '1000,1199p'); do touch $f; done   # 200 檔 touch（內容不變）
echo "touch200, LK=0 run1: $(cnt)"; echo "touch200, LK=0 run2: $(cnt)"
ref=$(cp .git/index /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/fsm/idx.r; GIT_INDEX_FILE=$PWD//tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/fsm/idx.r GIT_OPTIONAL_LOCKS=0 git -c core.fsmonitor= status --porcelain | sort | md5sum)
mine=$(GIT_OPTIONAL_LOCKS=0 git status --porcelain | sort | md5sum); [ "$ref" = "$mine" ] && echo "correct (touch200,LK=0)" || echo "WRONG"
echo "refresher(無 LK=0 的 native status): "; git status --porcelain >/dev/null
echo "after refresh, LK=0: $(cnt)"
