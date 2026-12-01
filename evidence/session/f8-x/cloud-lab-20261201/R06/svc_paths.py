import re,sys,collections
P={56:'openat',79:'newfstatat',291:'statx',78:'readlinkat',48:'faccessat',439:'faccessat2',221:'execve',281:'execveat',49:'chdir',34:'mkdirat',35:'unlinkat',36:'symlinkat',37:'linkat',38:'renameat',276:'renameat2',53:'fchmodat',54:'fchownat',88:'utimensat',437:'openat2',17:'getcwd',43:'statfs',40:'mount',264:'name_to_handle_at',5:'setxattr',6:'lsetxattr',8:'getxattr',9:'lgetxattr',11:'listxattr',12:'llistxattr',14:'removexattr'}
for f in sys.argv[1:]:
    ins=[]
    for l in open(f):
        m=re.match(r'\s*([0-9a-f]+):\s+(.*)',l)
        if m: ins.append(m.group(2).strip())
    c=collections.Counter(); tot=0
    for i,t in enumerate(ins):
        if t.startswith('svc'):
            tot+=1
            for j in range(i-1,max(i-12,0),-1):
                m=re.match(r'mov\s+[wx]8, #(0x[0-9a-f]+|\d+)',ins[j])
                if m:
                    n=int(m.group(1),0)
                    if n in P:c[P[n]]+=1
                    break
    print(f,'total',tot,'path-class sites',sum(c.values()),dict(c))
