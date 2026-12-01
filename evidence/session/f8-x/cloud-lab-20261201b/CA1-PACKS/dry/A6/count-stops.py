import re,collections,json,sys
cur=None;n=0;cnt=collections.defaultdict(list);sc=collections.defaultdict(collections.Counter)
tmp=collections.Counter()
for l in open(sys.argv[1],errors='replace'):
    m=re.search(r'translate\("/" \+ "/?MARK-(\w+)-(\d+)-(begin|end)"',l)
    if m:
        a,i,k=m.group(1),int(m.group(2)),m.group(3)
        if k=='begin': cur=a; n=0; tmp=collections.Counter()
        elif cur==a:
            cnt[a].append(n-1); sc[a].update(tmp); cur=None   # 扣掉 end 標記自己的 stat
        continue
    if cur and 'sysenter start' in l:
        n+=1; s=re.search(r'start: ([a-z_0-9]+)\(',l); tmp[s.group(1) if s else '?']+=1
for a,v in cnt.items(): print(f"{a:8s} per-command stops: {v}  median {sorted(v)[len(v)//2]}  top: {sc[a].most_common(4)}")
json.dump(dict(cnt),open(sys.argv[2],'w'))
