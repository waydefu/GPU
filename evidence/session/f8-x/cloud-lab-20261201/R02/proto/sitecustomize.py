# R02 原型 H2：FileFinder 目錄 stat 記憶化（僅限唯讀前綴；invalidate_caches() 時清空）
import sys
import _frozen_importlib_external as E
import os
_RO=tuple(os.environ.get("R02_RO","").split(":"))+("/usr/local/lib/python3.13","/usr/lib/python3","/root/.local/lib/python3.13/site-packages")
_orig=E._path_stat
_memo={}
def _pstat(p):
    if p.startswith(_RO):
        r=_memo.get(p)
        if r is None:
            r=_memo[p]=_orig(p)   # 例外(ENOENT)照常拋出、不記憶
        return r
    return _orig(p)
E._path_stat=_pstat
import importlib
_inv=importlib.invalidate_caches
def invalidate_caches():
    _memo.clear(); _inv()
importlib.invalidate_caches=invalidate_caches
