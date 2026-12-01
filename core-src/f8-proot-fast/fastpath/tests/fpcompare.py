#!/usr/bin/env python3
"""fpcompare.py <a> <b> <label> [--expect-diff] [--shared-tmp]: compare two fpdiff outputs block by block, ignoring
ino and times (per-process /proc objects; ctime moved by proot's temporary chmod). --shared-tmp also ignores nlink,
size and blocks of sticky world-writable directories (/tmp: other sessions add and remove entries between two runs).
Prints PASS/FAIL; exit 1 on FAIL."""
import re, sys
VOL = re.compile(r"(ino|a|m|c|b)=[0-9.]+")
def blocks(f):
    out, key, sub = {}, None, ""
    for l in open(f):
        l = l.rstrip("\n")
        if l.startswith("["): key, sub = l, ""; out.setdefault(key, []); continue
        if l.startswith(" dirfd"): sub = "dirfd:"; continue
        if key:
            l = VOL.sub(r"\1=*", l.strip())
            if SHARED_TMP and "mode=41777" in l: l = re.sub(r"(nlink|size|blk)=[0-9/]+", r"\1=*", l)
            out[key].append(sub + l)
    return out
SHARED_TMP = "--shared-tmp" in sys.argv
a, b, label = blocks(sys.argv[1]), blocks(sys.argv[2]), sys.argv[3]
bad = [k for k in a if a[k] != b.get(k)] + [k for k in b if k not in a]
want_diff = "--expect-diff" in sys.argv
ok = (len(bad) > 0) if want_diff else (len(bad) == 0 and len(a) > 0)
print(f"{'PASS' if ok else 'FAIL'} {label}: {len(a)} blocks, {len(bad)} differing{' (must differ)' if want_diff else ''} {bad[:6]}")
sys.exit(0 if ok else 1)
