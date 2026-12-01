import json,statistics as st,sys
E="/home/user/GPU/evidence/session/proot/ptrace-step0-20261201/"
for r in (1,2):
    p=json.load(open(f"{E}proot-{r}.json"))["res"]
    n=json.load(open(f"{E}native-{r}.json"))["res"]
    for k in p:
        if k not in n: print(r,k,"no native"); continue
        pm=st.median(p[k]["ms"]); nm=st.median(n[k]["ms"])
        print(f"r{r} {k:14s} proot_med={p[k]['median_ms']:8.1f} (recalc {pm:8.1f}) native_med={n[k]['median_ms']:8.1f} (recalc {nm:8.1f}) ratio={p[k]['median_ms']/n[k]['median_ms']:.2f} n={len(p[k]['ms'])}/{len(n[k]['ms'])}")
