#!/usr/bin/env python3
"""WEBGPU-SOAK-01 sampler, derived from webgpu-diag-20261221/d-sample.py. Two changes only (WEBGPU-SOAK-01-FREEZE.md):
one line every 1.0 s instead of 0.5 s, and the shim's last submit counter is read from the last 8 KiB of its log (the log
grows by one line per 64 submits, so re-reading the whole file every sample would grow with the run).
Usage: s-sample.py <main pid> <x3 pid or -> <out.tsv> <shim log dir> <phase file> <stop file>
Every 1.0 s until the main pid is gone or <stop file> exists: one line
  <epoch> <phase> <MemAvailable MB> <swap used MB> <kind>:<pid>:<VmRSS kB>:<VmSwap kB>:<fds> ... shim_submit=<n|null>
for the main pid's whole process tree and X3. Writes <stop file> with the reason when swap grew >= 900 MB since the
first sample or MemAvailable < 3400 MB (the runner's mem-guard trips at 1536 MB / 3000 MB)."""
import os, sys, time, re
main, x3, out, shimdir, phasef, stopf = sys.argv[1:7]
def meminfo():
    m = {}
    for l in open('/proc/meminfo'):
        k, v = l.split(':', 1); m[k] = int(v.split()[0])
    return m['MemAvailable'] // 1024, (m['SwapTotal'] - m['SwapFree']) // 1024
def kids():
    ch = {}
    for p in os.listdir('/proc'):
        if not p.isdigit(): continue
        try: s = open(f'/proc/{p}/stat').read(); pp = s[s.rindex(')') + 2:].split()[1]
        except (OSError, ValueError, IndexError): continue
        ch.setdefault(pp, []).append(p)
    return ch
def tree(root, ch):
    out, q = [root], [root]
    while q: n = ch.get(q.pop(), []); out += n; q += n
    return out
def kind(p):
    try: c = open(f'/proc/{p}/cmdline', 'rb').read().replace(b'\0', b' ').decode('utf-8', 'replace')
    except OSError: return None
    for t in ('gpu-process', 'renderer', 'zygote', 'utility'):
        if f'--type={t}' in c: return 'gpu' if t == 'gpu-process' else t
    if '--type=' in c: return 'other'
    if c.startswith('termux-x11gpu'): return 'x3'
    return 'browser'
def status(p):
    r = s = 0
    try:
        for l in open(f'/proc/{p}/status'):
            if l.startswith('VmRSS:'): r = int(l.split()[1])
            elif l.startswith('VmSwap:'): s = int(l.split()[1])
        f = len(os.listdir(f'/proc/{p}/fd'))
    except OSError: return None
    return r, s, f
def submit(gp):
    try:
        with open(os.path.join(shimdir, f'shim-{gp}.log'), 'rb') as fh:
            fh.seek(0, 2); n = fh.tell(); fh.seek(max(0, n - 8192)); tail = fh.read().decode('utf-8', 'replace')
    except OSError: return 'null'
    t = [l for l in tail.splitlines() if l.startswith('tick')]
    m = re.search(r' submit=(\d+)', t[-1]) if t else None
    return m.group(1) if m else 'null'
sw0 = None
with open(out, 'a') as o:
    while os.path.exists(f'/proc/{main}') and not os.path.exists(stopf):
        ma, sw = meminfo(); sw0 = sw if sw0 is None else sw0
        try: ph = open(phasef).read().strip() or '-'
        except OSError: ph = '-'
        parts, gp = [], None
        for p in tree(main, kids()) + ([x3] if x3 != '-' else []):
            k, st = kind(p), status(p)
            if k is None or st is None: continue
            parts.append(f'{k}:{p}:{st[0]}:{st[1]}:{st[2]}'); gp = p if k == 'gpu' else gp
        o.write(f'{time.time():.3f} {ph} {ma} {sw} ' + ' '.join(parts) + f' shim_submit={submit(gp) if gp else "null"}\n'); o.flush()
        if sw - sw0 >= 900 or ma < 3400:
            open(stopf, 'w').write(f'swap_growth_mb={sw - sw0} mem_available_mb={ma}\n'); break
        time.sleep(1.0)
