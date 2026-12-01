import csv,statistics as st,collections,sys
d=collections.defaultdict(list); ld=collections.defaultdict(list)
for r in csv.DictReader(open(sys.argv[1])): d[r['arm']].append(float(r['ms'])); ld[r['arm']].append(float(r['loadavg1']))
print(f"{sys.argv[1]}")
for a in ['v1','v15','v2d','v2r','inplace']:
    v=sorted(d[a]); n=len(v); q=lambda p: v[min(n-1,int(p*n))]
    print(f"  {a:8s} n={n} min {v[0]:.1f} p50 {st.median(v):.1f} p90 {q(.9):.1f} p99~max {v[-1]:.1f}  loadavg1 {st.mean(ld[a]):.1f}")
m=lambda a: st.median(d[a])
print(f"  p50 比：v1/v15 {m('v1')/m('v15'):.2f}  v15/v2d {m('v15')/m('v2d'):.2f}  v15/v2r {m('v15')/m('v2r'):.2f}  v2r/v2d {m('v2r')/m('v2d'):.2f}  v1/v2d {m('v1')/m('v2d'):.2f}")
