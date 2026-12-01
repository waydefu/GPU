# analyze.py — ET-04 rerun summary per FREEZE.md (adapted from S3 analyze.py: same classification and counters).
import glob,os,re,subprocess,collections
def sh(c): return subprocess.run(c,shell=True,capture_output=True,text=True)
def classify(binp,f):
    r=sh(f"{binp} {f} 2>&1"); t=r.stdout+r.stderr
    m=re.search(r'ERROR: AddressSanitizer: ([\w-]+)',t); u=re.search(r'runtime error: (.*)',t)
    kind=m.group(1) if m else ('UBSan: '+u.group(1)[:60] if u else 'no-report')
    rw=re.search(r'\n(READ|WRITE) of size',t)
    fr=re.findall(r'\n\s+#\d+ 0x\w+ in (\w+) ',t)
    return kind,(rw.group(1) if rw else '-'),fr[:2]
ok1=True
print('== 判準 1：紅對照 redC（逐一重放 crash 檔）')
for s in (1,2,3):
    fs=sorted(glob.glob(f'artifacts/redC-s{s}/crash-*')); c=collections.Counter(); split0=handle_w=0
    for f in fs:
        k,rw,fr=classify('./fz_red',f); c[k+' '+rw+' @'+'/'.join(fr)]+=1
        if fr and fr[0]=='split0' and rw=='READ': split0+=1
        if 'heap-buffer-overflow' in k and rw=='WRITE' and 'handle' in fr: handle_w+=1
    log=open(f'logs/redC-s{s}.log').read(); el=re.search(r'elapsed=([\d.]+)',log)
    good=split0>0 and handle_w>0; ok1&=good
    print(f'redC-s{s}: crash檔={len(fs)} elapsed={el.group(1) if el else "?"}s split0-READ={split0} handle-WRITE={handle_w} -> {"OK" if good else "NOT MET"}')
    for k,v in c.most_common(): print(f'    {v} x {k}')
print('判準 1:', 'MET' if ok1 else 'NOT MET (batch INVALID)')
res={}
print('== 判準 2、3：f8d4／f8d6（各 3 種子 × 120 s）；判準 4：f8d6-wrongexe')
for tag,seeds in (('f8d4',(1,2,3)),('f8d6',(1,2,3)),('f8d6-wrongexe',(1,))):
    for s in seeds:
        t=open(f'logs/{tag}-s{s}.log').read()
        errs=len(re.findall(r'ERROR: AddressSanitizer|runtime error|ERROR: libFuzzer',t))
        fz=re.search(r'FZ_STATS calls=(\d+) reached_end=(\d+)',t); el=re.search(r'elapsed=([\d.]+)',t); rc=re.search(r'\nrc=(\d+)',t)
        art=sum(len(glob.glob(f'artifacts/{tag}-s{s}/{p}-*')) for p in ('crash','timeout','oom','leak'))
        ex=re.search(r'stat::number_of_executed_units: (\d+)',t); cov=re.findall(r'cov: (\d+) ft: (\d+)',t)
        res[(tag,s)]=(errs,art,int(fz.group(2)) if fz else -1)
        print(f'{tag}-s{s}: rc={rc.group(1) if rc else "?"} elapsed={el.group(1) if el else "?"}s errors={errs} crash/timeout/oom檔={art} execs={ex.group(1) if ex else "?"} {fz.group(0) if fz else "FZ_STATS missing"} last_cov={cov[-1] if cov else "?"}')
v={}
for tag in ('f8d4','f8d6'):
    p2=all(res[(tag,s)][0]==0 and res[(tag,s)][1]==0 for s in (1,2,3)); p3=all(res[(tag,s)][2]>=1000 for s in (1,2,3))
    v[tag]=('PASS' if p2 and p3 else ('INVALID（閘未被穿過）' if p2 else 'FAIL'))
w=res[('f8d6-wrongexe',1)][2]
print('判準 4:', 'MET (allowlist blocks: reached_end=0)' if w==0 else f'NOT MET (reached_end={w})')
for tag in ('f8d4','f8d6'): print(f'VERDICT {tag}:', v[tag] if ok1 else 'INVALID (harness red control not met)')
