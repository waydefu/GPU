# compare.py <c.out> <r.out> — per-input category and normalized-output comparison (G3). Prints a summary only.
# Frozen allowed difference D1: the T field has more digits than fit an int; C atoi truncates (UB in C),
# f8d7 rejects. Any other difference is a FAIL.
import sys, hashlib, collections
def load(p):
    d={}
    for l in open(p, errors='replace'):
        f=l.rstrip('\n').split('\t')
        if len(f)>=2: d[f[0]]=(f[1], hashlib.sha256(f[2].encode()).hexdigest() if len(f)>2 else '')
    return d
c,r=load(sys.argv[1]),load(sys.argv[2])
cnt=collections.Counter(); diffs=[]
for k in sorted(set(c)|set(r)):
    a,b=c.get(k),r.get(k)
    if a==b: cnt['same:'+a[0]]+=1; continue
    data=open(k,'rb').read()[1:]
    t=data.split(b'\0',1)[0]
    digits=t.lstrip(b' \t\n\v\f\r+-')
    n=len(digits)-len(digits.lstrip(b'0123456789'))
    if a and b and a[0]=='ACCEPT' and b[0]=='REJECT' and n>=10:
        cnt['allowed D1 (T overflow: C accepts, f8d7 rejects)']+=1
    else:
        cnt['UNEXPECTED DIFF']+=1; diffs.append((k,a and a[0],b and b[0]))
for k,v in sorted(cnt.items()): print(f'{v:7d}  {k}')
for d in diffs[:10]: print('  diff:',*d)
print('G3 differential:', 'PASS' if not diffs else 'FAIL', f'({len(set(c)|set(r))} inputs)')
