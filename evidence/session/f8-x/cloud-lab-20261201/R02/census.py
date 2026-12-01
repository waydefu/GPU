#!/usr/bin/env python3
# 解析 strace -f 輸出（含 unfinished/resumed）：總 syscall、路徑類、ENOENT、重複路徑
import sys,re,collections
pathcalls={'openat','open','stat','lstat','newfstatat','fstatat64','statx','access','faccessat','faccessat2','readlink','readlinkat','execve','getcwd','statfs','openat2','getdents64'}
tot=0;path=0;enoent=0;paths=collections.Counter();enp=collections.Counter();names=collections.Counter()
rx=re.compile(r'^(\d+)\s+([a-z_0-9]+)\((.*)\)\s+= (-?\d+|\?)(.*)$')
ux=re.compile(r'^(\d+)\s+([a-z_0-9]+)\((.*?),?\s*<unfinished \.\.\.>$')
rs=re.compile(r'^(\d+)\s+<\.\.\. ([a-z_0-9]+) resumed>(.*)\)\s+= (-?\d+|\?)(.*)$')
pend={}
def rec(n,args,rest):
    global tot,path,enoent
    tot+=1; names[n]+=1
    if n in pathcalls:
        path+=1
        q=re.findall(r'"((?:[^"\\]|\\.)*)"',args); p=q[0] if q else ''
        paths[(n,p)]+=1
        if 'ENOENT' in rest: enoent+=1; enp[(n,p)]+=1
for l in open(sys.argv[1],errors='replace'):
    l=l.rstrip('\n')
    m=rx.match(l)
    if m: _,n,a,r,rest=m.groups(); rec(n,a,rest); continue
    m=ux.match(l)
    if m: pend[m.group(1)]=(m.group(2),m.group(3)); continue
    m=rs.match(l)
    if m:
        pid,n,a2,r,rest=m.groups(); n0,a0=pend.pop(pid,(n,''))
        rec(n,a0+a2,rest)
rep=sum(c-1 for c in paths.values() if c>1)
repen=sum(c-1 for c in enp.values() if c>1)
print(f"total={tot} path_calls={path} enoent={enoent} repeated_path_calls={rep} repeated_enoent={repen} distinct_path_calls={len(paths)}")
print("top syscalls:",names.most_common(6))
