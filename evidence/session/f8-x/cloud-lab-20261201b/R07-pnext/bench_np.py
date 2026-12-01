#!/usr/bin/env python3
"""pnext 量測驅動：ABBA 交錯，逐次 CSV。每個啟動的程序以明確 pid 管理，逾時只殺自己的 pid 樹。
用法：bench.py CASE OUT.csv NBLOCKS [armA=NAME:BIN ...]  （A、B 依序為 ABBA 的 A、B）
CASE: git1 | git4s | git4p | stat1 | stat4
"""
import os,sys,time,subprocess,resource,hashlib,threading,csv,signal,shlex
F8X=os.environ['F8X']; REPO=F8X+'/lab/repo'; HERE=os.path.dirname(os.path.abspath(__file__))
case,out,nb=sys.argv[1],sys.argv[2],int(sys.argv[3]); arms=[a.split('=',1) for a in sys.argv[4:]]  # name=bin
ENV=dict(os.environ); ENV.update(GIT_OPTIONAL_LOCKS='0',GIT_CONFIG_GLOBAL='/dev/null',GIT_CONFIG_NOSYSTEM='1',LC_ALL='C')
G=f"git -c core.preloadIndex=false -C {REPO} status --porcelain"
def cmd(binp):
    pre=[binp,'-r','/'] if binp else []
    if case in ('git1','git4p'): return pre+shlex.split(G)
    if case=='git4s': return pre+['/bin/sh','-c','for i in 1 2 3 4; do '+G+' >/dev/null & done; wait']
    if case=='stat1': return pre+[HERE+'/statloop','-n','100000','-p','1']
    if case=='stat4': return pre+[HERE+'/statloop','-n','100000','-p','4']
def lav(): return float(open('/proc/loadavg').read().split()[0])
def descendants(root):
    kids={}; 
    for d in os.listdir('/proc'):
        if d.isdigit():
            try: s=open(f'/proc/{d}/stat').read(); pp=int(s[s.rindex(')')+2:].split()[1]); kids.setdefault(pp,[]).append(int(d))
            except Exception: pass
    out=[root]; i=0
    while i<len(out): out+=kids.get(out[i],[]); i+=1
    return out
def sampler(root,stop,res):
    hwm=0;thr=0;rss=0;seen=set()
    while not stop.is_set():
        for p in descendants(root):
            try:
                exe=os.readlink(f'/proc/{p}/exe')
                st=dict(l.split(':',1) for l in open(f'/proc/{p}/status').read().splitlines() if ':' in l)
                if exe in sup_bins:
                    seen.add(p); hwm=max(hwm,int(st['VmHWM'].split()[0])); thr=max(thr,int(st['Threads'].strip()))
            except Exception: pass
        time.sleep(0.004)
    res['hwm_kb']=hwm; res['thr']=thr; res['nsup']=len(seen)
sup_bins=set(os.path.realpath(b) for n,b in arms if b)
def one(name,binp,block,pos):
    c=cmd(binp); l0=lav(); res={}; stop=threading.Event()
    r0=resource.getrusage(resource.RUSAGE_CHILDREN); t0=time.perf_counter()
    if case=='git4p':
        ps=[subprocess.Popen(c,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=ENV,start_new_session=True) for _ in range(4)]
        rs=res; th0=threading.Thread(target=sampler,args=(ps[0].pid,stop,rs),daemon=True); th0.start()
        outs=[p.communicate(timeout=120) for p in ps]; rc=max(p.returncode for p in ps); o=outs[0][0]; e=outs[0][1]; pid=ps[0].pid
    else:
        p=subprocess.Popen(c,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=ENV,start_new_session=True); pid=p.pid
        th0=threading.Thread(target=sampler,args=(pid,stop,res),daemon=True); th0.start()
        try: o,e=p.communicate(timeout=120)
        except subprocess.TimeoutExpired:
            os.killpg(pid,signal.SIGKILL); o,e=p.communicate(); 
        rc=p.returncode
    wall=time.perf_counter()-t0; stop.set(); th0.join()
    r1=resource.getrusage(resource.RUSAGE_CHILDREN)
    h=hashlib.sha256(o).hexdigest()[:12] if case.startswith('git') else ''
    extra=o.decode(errors='replace').strip().replace('\n',' | ')[:120] if case.startswith('stat') else ''
    return dict(case=case,arm=name,block=block,pos=pos,wall_ms=round(wall*1e3,2),cpu_user_ms=round((r1.ru_utime-r0.ru_utime)*1e3,1),cpu_sys_ms=round((r1.ru_stime-r0.ru_stime)*1e3,1),
      loadavg1_start=l0,rc=rc,out_sha=h,sup_hwm_kb=res.get('hwm_kb'),sup_threads=res.get('thr'),n_sup=res.get('nsup'),note=extra,stderr_head=e.decode(errors='replace')[:80].replace('\n',' '))
rows=[]
order=[0,1,1,0]  # ABBA
for b in range(nb):
    # 等待 loadavg1 降到 <=1.0（最長 120 s），超過則標記
    t=time.time()
    while lav()>1.0 and time.time()-t<120: time.sleep(2)
    for pos,i in enumerate(order):
        n,bp=arms[i]; bp=bp or None
        rows.append(one(n,bp,b,pos)); 
with open(out,'w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print('wrote',out,len(rows))
