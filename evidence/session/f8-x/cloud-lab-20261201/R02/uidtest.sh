#!/bin/bash
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 HOME=/tmp
cd /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/uidrepo; git config --unset core.fsmonitor 2>/dev/null; git config core.untrackedCache false
for cs in default minimal; do
  git config core.checkstat $cs; git config core.trustctime true
  git status --porcelain >/dev/null; git status --porcelain >/dev/null     # 原生寫 index（uid 1000）
  n0=$(GIT_OPTIONAL_LOCKS=0 strace -f -c -e trace=openat git status --porcelain 2>&1 >/dev/null | awk '/openat/{print $4}')
  # PRoot fake_id0：stat 顯示 uid 0
  /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -0 -r / -l -w $PWD /usr/bin/git status --porcelain >/dev/null
  n1=$(GIT_OPTIONAL_LOCKS=0 strace -f -c -e trace=openat /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -0 -r / -l -w $PWD /usr/bin/git status --porcelain 2>&1 >/dev/null | awk '/openat/{print $4}')
  n2=$(GIT_OPTIONAL_LOCKS=0 strace -f -c -e trace=openat git status --porcelain 2>&1 >/dev/null | awk '/openat/{print $4}')
  echo "checkstat=$cs: native穩態openat=$n0 | proot-0 寫入後穩態openat(含proot自身)=$n1 | 回到原生 openat=$n2"
done
