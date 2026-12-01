import json,time,sys,random
random.seed(1)
doc={"items":[{"id":i,"name":"item%d"%i,"tags":["a","b","c"],"v":random.random(),"nested":{"x":i,"y":[1,2,3],"s":"héllo"*3}} for i in range(2000)]}
s=json.dumps(doc)
def t(f,n):
    b=1e9
    for _ in range(7):
        t0=time.perf_counter()
        for _ in range(n): f()
        b=min(b,(time.perf_counter()-t0)/n)
    return b*1e3
def pyloop():
    a=0
    for i in range(200000): a+=i*3%7
    return a
print(f"{sys.executable} dumps_ms={t(lambda:json.dumps(doc),20):.3f} loads_ms={t(lambda:json.loads(s),20):.3f} pyloop_ms={t(pyloop,3):.2f}")
