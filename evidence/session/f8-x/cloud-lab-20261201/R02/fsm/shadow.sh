#!/bin/bash
# R02 CA-2 選項 C：影子 index。用法: shadow.sh sync <repo> <shadow> | shadow.sh git <repo> <shadow> <git 參數...>
mode=$1; repo=$2; sh=$3; shift 3
real=$repo/.git/index
trailer(){ tail -c 20 "$1" 2>/dev/null | od -An -tx1 | tr -d ' \n'; }   # index 檔尾 20 位元組＝整檔 SHA-1
sync(){
  want=$(trailer "$real"); have=$(cat "$sh.src" 2>/dev/null)
  if [ "$want" != "$have" ] || [ ! -f "$sh" ]; then
    cp -p "$real" "$sh.tmp" && mv -f "$sh.tmp" "$sh" && echo "$want" > "$sh.src"
    GIT_INDEX_FILE=$sh git -C "$repo" status --porcelain >/dev/null   # 寫 shadow（非 LK=0）：refresh＋token＋untracked cache
    echo resynced >&2
  fi
}
case $mode in sync) sync;; git) sync; GIT_INDEX_FILE=$sh GIT_OPTIONAL_LOCKS=0 git -C "$repo" "$@";; esac
