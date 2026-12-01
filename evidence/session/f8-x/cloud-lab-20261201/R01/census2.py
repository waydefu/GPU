import sys,re,collections
# 以 strace -k 第一個堆疊框的函式名分組（libc 內「發出 svc 的函式」），非 libc 名稱即為站點歸屬；比對 libf8fp 的包裝名單
cov=set(open(sys.argv[2]).read().split())
cnt=collections.Counter(); pend=None
for line in open(sys.argv[1],errors='replace'):
    if line.startswith(' > '):
        if pend:
            m=re.match(r' > [^(]*\(([^+)]*)',line); fn=m.group(1) if m else '?'
            cnt[(pend,fn)]+=1; pend=None
    else:
        if 'unfinished' in line: pend=None; continue
        m=re.match(r'(?:\d+ +)?(?:<\.\.\. )?([a-z_0-9]+)[ (]',line); pend=m.group(1) if m else None
tot=sum(cnt.values()); 
print(sys.argv[1],"total",tot)
for (s,f),v in cnt.most_common(12): print(f"   {v:6d} {s:10s} {f}")
