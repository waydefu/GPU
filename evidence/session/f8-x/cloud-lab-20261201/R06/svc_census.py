import re,sys,collections
f=sys.argv[1]
L=open(f).read().split('\n')
ins=[]
for l in L:
    m=re.match(r'\s*([0-9a-f]+):\s+(.*)',l)
    if m: ins.append((int(m.group(1),16),m.group(2).strip()))
sites=[i for i,(a,t) in enumerate(ins) if t.startswith('svc')]
print(f,'svc sites:',len(sites))
follow=collections.Counter(); nums=collections.Counter(); unk=0
lr_leaf=0
for i in sites:
    nxt=' ; '.join(t.split('\t')[0] if False else t for a,t in ins[i+1:i+3])
    follow[re.sub(r'[0-9a-fx#,\-]+','N',ins[i+1][1].split()[0])+' '+ins[i+2][1].split()[0]]+=1
    n=None
    for j in range(i-1,max(i-12,0),-1):
        m=re.match(r'mov\s+[wx]8, #(0x[0-9a-f]+|\d+)',ins[j][1])
        if m: n=int(m.group(1),0);break
    if n is None: unk+=1
    else: nums[n]+=1
print('syscall nr resolved statically:',len(sites)-unk,'unresolved(dynamic x8):',unk)
print('follow patterns:',follow.most_common(8))
print('distinct nrs:',len(nums))
print('top nrs:',nums.most_common(12))
