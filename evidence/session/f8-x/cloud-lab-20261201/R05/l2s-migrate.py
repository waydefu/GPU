#!/usr/bin/env python3 -I
"""R05 CA-3 prototype: convert PRoot-l2s two-hop loose objects into real files. Refuse anything off-shape.
usage: l2s-migrate.py <repo> [--apply]   (dry-run by default). Must run with no concurrent git writer."""
import os, sys, stat
repo = sys.argv[1]; apply_ = '--apply' in sys.argv
od = os.path.join(repo, '.git', 'objects')
conv = []; refused = []; names = {}
def hop(path):
    t = os.readlink(path); d, b = os.path.split(t)
    return d, b
for fan in sorted(os.listdir(od)):
    if len(fan) != 2: continue
    fd = os.path.join(od, fan)
    for n in sorted(os.listdir(fd)):
        p = os.path.join(fd, n)
        if n.startswith('.l2s.') or not os.path.islink(p): continue
        try:
            d1, b1 = hop(p)
            if not b1.startswith('.l2s.') or (d1 and os.path.basename(d1) != fan): raise ValueError('hop1 shape/dir')
            s1 = os.path.join(fd, b1)
            if not os.path.islink(s1): raise ValueError('hop1 target not symlink')
            d2, b2 = hop(s1)
            if not (b2.startswith(b1 + '.') and b2[len(b1)+1:].isdigit()) or (d2 and os.path.basename(d2) != fan): raise ValueError('hop2 shape/dir')
            s2 = os.path.join(fd, b2)
            st = os.lstat(s2)
            if not stat.S_ISREG(st.st_mode): raise ValueError('hop2 not regular')
            conv.append((p, s2, b1, b2, fd))
        except Exception as e:
            refused.append((p, str(e)))
print(f"convertible={len(conv)} refused={len(refused)}")
for p, why in refused[:5]: print("REFUSED", p, why)
if apply_:
    if refused: print("ABORT: refused entries present; no changes"); sys.exit(3)
    for p, s2, b1, b2, fd in conv:
        tmp = os.path.join(fd, 'tmp_migr_%d' % os.getpid())
        with open(s2, 'rb') as f, open(tmp, 'wb') as g: g.write(f.read()); g.flush(); os.fsync(g.fileno())
        os.chmod(tmp, 0o444); os.rename(tmp, p)
    for p, s2, b1, b2, fd in conv:
        for x in (b1, b2):
            try: os.unlink(os.path.join(fd, x))
            except FileNotFoundError: pass
    print("applied", len(conv))
