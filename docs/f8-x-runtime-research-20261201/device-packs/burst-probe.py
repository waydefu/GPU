#!/usr/bin/env python3
"""burst-probe.py <label> <reps> : 3 s burn on cpu6+cpu7, 0.1 s sampling of all CPU zones (no *trip*) + battery zone.
Per rep: baseline max, peak (zone), seconds until max >= 85 C (null if never), max 2 s after the burn, battery before/after."""
import os, sys, time, glob, json, multiprocessing as mp
label, reps = sys.argv[1], int(sys.argv[2])
Z=[]; B=None
for z in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
    try: n=open(z+"/type").read().strip()
    except OSError: continue
    if n=="battery": B=z+"/temp"
    elif n.startswith(("cpu","cpullc")) and "trip" not in n: Z.append((n,z+"/temp"))
rd=lambda: {n:int(open(p).read()) for n,p in Z}
bat=lambda: int(open(B).read())/1000
def burn(c,s):
    os.sched_setaffinity(0,{c}); t=time.time()+s
    while time.time()<t: pass
out=[]
for i in range(reps):
    time.sleep(20)                      # let it fall back between reps
    b0=bat(); base=max(rd().values())/1000
    ps=[mp.Process(target=burn,args=(c,3)) for c in (6,7)]; t0=time.time(); [p.start() for p in ps]
    peak=(0,None); t85=None
    while time.time()-t0<3.05:
        r=rd(); k=max(r,key=r.get); v=r[k]/1000
        if v>peak[0]: peak=(v,k)
        if t85 is None and v>=85: t85=round(time.time()-t0,1)
        time.sleep(0.1)
    [p.join() for p in ps]; time.sleep(2); after=max(rd().values())/1000
    rec={"label":label,"rep":i+1,"bat_before":b0,"base_max":base,"peak":peak[0],"peak_zone":peak[1],"t_to_85":t85,"max_2s_after":after,"bat_after":bat()}
    out.append(rec); print(json.dumps(rec), flush=True)
