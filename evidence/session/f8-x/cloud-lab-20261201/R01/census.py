import sys,re,collections
# 讀 strace -f -k 輸出：每個 syscall 行後接 " > module(func+off) [addr]" 堆疊；取第一個堆疊框所屬模組。
cnt=collections.Counter(); first=None; pend=None
for line in open(sys.argv[1],errors='replace'):
    if line.startswith(' > '):
        if pend is not None:
            m=re.match(r' > ([^(\[]*)',line); mod=m.group(1).strip() if m else '?'
            cnt[(pend,mod)]+=1; pend=None
    else:
        if 'unfinished' in line: pend=None; continue
        m=re.match(r'(?:\d+ +)?(?:<\.\.\. )?([a-z_0-9]+)[ (]',line)
        pend=m.group(1) if m else None
tot=sum(cnt.values()); libc=sum(v for (s,m),v in cnt.items() if 'libc.so' in m or 'ld-linux' in m)
print(f"{sys.argv[2]}: total={tot} in_libc_or_ldso={libc} outside={tot-libc}")
out=collections.Counter()
for (s,m),v in cnt.items():
    if not('libc.so' in m or 'ld-linux' in m): out[(s,m.split('/')[-1] or m)]+=v
for k,v in out.most_common(8): print("   ",v,k)
