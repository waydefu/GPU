# analyze.py — ET-04 second rerun summary per FREEZE.md (same classification as the first rerun; adds the identity oracle).
# v2: subprocess output decoded with errors="replace" (v1 crashed on non-UTF-8 comm bytes echoed by the oracle; criteria unchanged).
import glob,os,re,subprocess,collections
def sh(c): return subprocess.run(c,shell=True,capture_output=True,text=True,errors="replace")
def classify(binp,f):
    r=sh(f"{binp} {f} 2>&1"); t=r.stdout+r.stderr
    if 'FZ IDENTITY BYPASS' in t: return 'IDENTITY-BYPASS','-',[]
    m=re.search(r'ERROR: AddressSanitizer: ([\w-]+)',t); u=re.search(r'runtime error: (.*)',t)
    kind=m.group(1) if m else ('UBSan: '+u.group(1)[:60] if u else 'no-report')
    rw=re.search(r'\n(READ|WRITE) of size',t); fr=re.findall(r'\n\s+#\d+ 0x\w+ in (\w+) ',t)
    return kind,(rw.group(1) if rw else '-'),fr[:2]
def red(tag,binp):
    out={}
    for s in (1,2,3):
        fs=sorted(glob.glob(f'artifacts/{tag}-s{s}/crash-*')); c=collections.Counter()
        for f in fs:
            k,rw,fr=classify(binp,f); c[k+' '+rw+(' @'+'/'.join(fr) if fr else '')]+=1
        log=open(f'logs/{tag}-s{s}.log').read(); el=re.search(r'elapsed=([\d.]+)',log)
        out[s]=c; print(f'{tag}-s{s}: crash檔={len(fs)} elapsed={el.group(1) if el else "?"}s')
        for k,v in c.most_common(): print(f'    {v} x {k}')
    return out
print('== 判準 1：redC'); r=red('redC','./fz_red')
ok1=all(any('split0' in k and 'READ' in k for k in r[s]) and any('heap-buffer-overflow WRITE' in k and 'handle' in k for k in r[s]) for s in (1,2,3))
print('判準 1:', 'MET' if ok1 else 'NOT MET (batch INVALID)')
print('== 判準 2：unfixed（身分閘紅對照）'); u=red('unfixed','./fz_unfixed')
n2=sum(1 for s in (1,2,3) if any(k.startswith('IDENTITY-BYPASS') for k in u[s]))
c2='MET' if n2==3 else ('PARTIAL' if n2>0 else 'NOT MET'); print(f'判準 2: {c2} ({n2}/3 seeds found FZ IDENTITY BYPASS)')
print('== 判準 3、4：fixed／fixed-wrongexe'); res={}
for tag,seeds in (('fixed',(1,2,3)),('fixed-wrongexe',(1,))):
    for s in seeds:
        t=open(f'logs/{tag}-s{s}.log').read()
        errs=len(re.findall(r'ERROR: AddressSanitizer|runtime error|ERROR: libFuzzer|FZ IDENTITY BYPASS',t))
        fz=re.search(r'FZ_STATS calls=(\d+) reached_end=(\d+)',t); el=re.search(r'elapsed=([\d.]+)',t); rc=re.search(r'\nrc=(\d+)',t)
        art=sum(len(glob.glob(f'artifacts/{tag}-s{s}/{p}-*')) for p in ('crash','timeout','oom','leak'))
        ex=re.search(r'stat::number_of_executed_units: (\d+)',t); cov=re.findall(r'cov: (\d+) ft: (\d+)',t)
        res[(tag,s)]=(errs,art,int(fz.group(2)) if fz else -1)
        print(f'{tag}-s{s}: rc={rc.group(1) if rc else "?"} elapsed={el.group(1) if el else "?"}s errors={errs} crash/timeout/oom檔={art} execs={ex.group(1) if ex else "?"} {fz.group(0) if fz else "FZ_STATS missing"} last_cov={cov[-1] if cov else "?"}')
p2=all(res[('fixed',s)][0]==0 and res[('fixed',s)][1]==0 for s in (1,2,3)); p3=all(res[('fixed',s)][2]>=1000 for s in (1,2,3))
w=res[('fixed-wrongexe',1)][2]
print('判準 4:', 'MET (reached_end=0)' if w==0 else f'NOT MET (reached_end={w})')
v='PASS' if p2 and p3 else ('INVALID（閘未被穿過）' if p2 else 'FAIL')
print('VERDICT fixed (memory):', v if ok1 else 'INVALID (harness red control not met)')
print('VERDICT fixed (identity gate):', (v if c2!='NOT MET' else 'NOT SHOWN (oracle red control not met)') + f' [oracle {c2}]')
