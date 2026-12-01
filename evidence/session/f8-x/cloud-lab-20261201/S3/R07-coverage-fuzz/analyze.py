import glob,os,re,subprocess,collections,json
out=[]
def sh(c): return subprocess.run(c,shell=True,capture_output=True,text=True)
def classify(binp,f):
    r=sh(f"{binp} {f} 2>&1"); t=r.stdout+r.stderr
    m=re.search(r'ERROR: AddressSanitizer: ([\w-]+)',t); u=re.search(r'runtime error: (.*)',t)
    kind=m.group(1) if m else ('UBSan: '+u.group(1)[:60] if u else 'no-report')
    rw=re.search(r'\n(READ|WRITE) of size',t)
    fr=re.findall(r'\n\s+#\d+ 0x\w+ in (\w+) ',t)
    return kind,(rw.group(1) if rw else '-'),fr[:2]
print('== 紅對照 crash 分類（逐一重放）')
for tag in ['redA','redB','redC']:
    for s in (1,2,3):
        fs=sorted(glob.glob(f'artifacts/{tag}-s{s}/crash-*'))
        c=collections.Counter()
        for f in fs:
            k,rw,fr=classify('./fz_red',f); c[k+' '+rw+' @'+'/'.join(fr)]+=1
        log=open(f'logs/{tag}-s{s}.log').read()
        el=re.search(r'elapsed=([\d.]+)',log); ex=re.search(r'number_of_executed_units: (\d+)',log)
        print(f'{tag}-s{s}: crash檔={len(fs)} elapsed={el.group(1) if el else "?"}s execs={ex.group(1) if ex else "?"}')
        for k,v in c.items(): print(f'    {v} x {k}')
print('== 修正版統計')
for tag in ['fixedA','fixedC','gateB']:
    for s in (1,2,3):
        p=f'logs/{tag}-s{s}.log'
        if not os.path.exists(p): continue
        t=open(p).read()
        last=[l for l in t.splitlines() if re.match(r'#\d+\s+(DONE|REDUCE|NEW|pulse|INITED)',l)]
        done=[l for l in t.splitlines() if ' DONE ' in l]
        errs=len(re.findall(r'ERROR: AddressSanitizer|runtime error|ERROR: libFuzzer',t))
        fz=re.search(r'FZ_STATS calls=(\d+) reached_end=(\d+)',t); el=re.search(r'elapsed=([\d.]+)',t); rc=re.search(r'rc=(\d+)',t)
        crashes=len(glob.glob(f'artifacts/{tag}-s{s}/crash-*'))+len(glob.glob(f'artifacts/{tag}-s{s}/timeout-*'))+len(glob.glob(f'artifacts/{tag}-s{s}/oom-*'))
        print(f'{tag}-s{s}: rc={rc.group(1) if rc else "?"} elapsed={el.group(1) if el else "?"}s errors={errs} crash/timeout/oom檔={crashes} {fz.group(0) if fz else "FZ_STATS missing"} | {done[-1].strip()[:110] if done else (last[-1].strip()[:110] if last else "")}')
