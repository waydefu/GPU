import os, sys, time, json, statistics as st
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
REPO = sys.argv[1]
JS = json.dumps([{"k": i, "v": "x" * 20, "a": [1, 2, 3]} for i in range(60000)])  # ~ 3 MB
def tree_scan():
    n = 0
    for r, d, f in os.walk(REPO):
        if '.git' in d: d.remove('.git')
        for x in f: os.lstat(os.path.join(r, x)); n += 1
    return n
def text_search():
    hit = 0
    for r, d, f in os.walk(REPO):
        if '.git' in d: d.remove('.git')
        for x in f:
            with open(os.path.join(r, x), 'rb') as fh:
                if b'needle_zz' in fh.read(): hit += 1
    return hit
def json_sum():
    return len(json.loads(JS))
def job(kind):
    return {'tree': tree_scan, 'text': text_search, 'json': json_sum, 'mix': lambda: (tree_scan(), text_search(), json_sum())}[kind]()
def run(kind, mode, n=4):
    t = time.perf_counter()
    if mode == 'single': job(kind)
    else:
        ex = (ThreadPoolExecutor if mode == 'threads' else ProcessPoolExecutor)(n)
        list(ex.map(job, [kind] * n)); ex.shutdown()
    return (time.perf_counter() - t) * 1000
if __name__ == '__main__':
    print("kind,mode,rep,ms")
    for kind in ('tree', 'text', 'json', 'mix'):
        for rep in range(5):
            for mode in ('single', 'threads', 'procs'):
                print(f"{kind},{mode},{rep},{run(kind, mode):.1f}")
