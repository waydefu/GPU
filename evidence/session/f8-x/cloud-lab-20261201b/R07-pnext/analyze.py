import csv,glob,statistics as st,collections,sys
def load(names):
    rows=[]
    for n in names:
        try: rows+=list(csv.DictReader(open(n)))
        except FileNotFoundError: pass
    return rows
def blocks(rows):
    b=collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows: b[(r['case'],r['block'],r.get('_f',''))][r['arm']].append(r)
    return b
def report(case,files,A,B):
    rows=[]
    for f in files:
        try:
            for r in csv.DictReader(open(f)): r['_f']=f; rows.append(r)
        except FileNotFoundError: pass
    if not rows: print(case,'NO DATA'); return
    bl=blocks(rows); ra=[];rb=[];flag=0;used=0;faster=0;ratios=[]
    allA=[];allB=[]
    for k,d in sorted(bl.items()):
        la=max(float(r['loadavg1_start']) for r in d[A]+d[B]); 
        wa=[float(r['wall_ms']) for r in d[A]]; wb=[float(r['wall_ms']) for r in d[B]]
        if not wa or not wb: continue
        if la>1.0:
            flag+=1
            if not __import__('os').environ.get('ALL'): continue
        used+=1; ma,mb=st.median(wa),st.median(wb); ratios.append(ma/mb); faster+= (mb<ma); allA+=wa; allB+=wb
    bad=[r for r in rows if r['rc']!='0']
    sha={a:set(r['out_sha'] for r in rows if r['arm']==a) for a in (A,B)}
    def med(arm,col): 
        v=[float(r[col]) for r in rows if r['arm']==arm and r[col] not in('','None')]; return round(st.median(v),1) if v else None
    print(f"== {case}: 區塊 用={used} FLAGGED={flag} 每臂樣本={len(allA)}; rc!=0 {len(bad)} 次; out_sha {A}={sha[A]} {B}={sha[B]}")
    if allA:
        print(f"   中位 wall_ms {A}={st.median(allA):.1f} (p10-p90 {sorted(allA)[len(allA)//10]:.1f}-{sorted(allA)[len(allA)*9//10]:.1f})  {B}={st.median(allB):.1f} (p10-p90 {sorted(allB)[len(allB)//10]:.1f}-{sorted(allB)[len(allB)*9//10]:.1f})")
        print(f"   比值 median({A})/median({B}) 以全部樣本={st.median(allA)/st.median(allB):.3f}; 配對區塊比值中位={st.median(ratios):.3f} 範圍 {min(ratios):.2f}-{max(ratios):.2f}; {B}較快區塊 {faster}/{used}={100*faster/used:.0f}%")
    print(f"   CPU(user+sys) 中位 ms {A}={ (med(A,'cpu_user_ms') or 0)+(med(A,'cpu_sys_ms') or 0):.0f}  {B}={(med(B,'cpu_user_ms') or 0)+(med(B,'cpu_sys_ms') or 0):.0f}; supervisor HWM kB {A}={med(A,'sup_hwm_kb')} {B}={med(B,'sup_hwm_kb')}; 最大執行緒 {A}={med(A,'sup_threads')} {B}={med(B,'sup_threads')}")
    if case.startswith('stat'):
        notes=collections.defaultdict(list)
        import re
        for r in rows:
            m=re.search(r'mean_ns_per_op=(\d+)',r['note'])
            if m: notes[r['arm']].append(int(m.group(1)))
        print('   statloop mean_ns_per_op 中位',{a:int(st.median(v)) for a,v in notes.items()})
report('git1',['git1.csv'],'UP','PN'); report('git1np(preloadIndex=false,探索)',['git1np.csv'],'UP','PN'); report('git4s',['git4s.csv'],'UP','PN'); report('git4p',['git4p.csv'],'UP','PN')
report('stat1',['stat1.csv'],'UP','PN'); report('stat4',['stat4a.csv','stat4b.csv','stat4c.csv','stat4d.csv'],'UP','PN'); report('A-A git1',['aa.csv'],'UP','UP2')
