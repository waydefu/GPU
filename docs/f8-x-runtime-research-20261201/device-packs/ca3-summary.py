#!/usr/bin/env python3
"""ca3-summary.py <job> — judge DP-CA3 (ADR D2) strictly from FREEZE.md and ca3.tsv.

Rules are fixed here and in FREEZE.md before any data exists; this script never tunes them.
null stays null (never 0); a missing arm is INVALID, not FAIL.
"""
import re
import statistics
import sys

J = sys.argv[1]
freeze = open(f"{J}/FREEZE.md").read()


def num(key):
    m = re.search(rf"^{key}=([0-9][0-9.]*)", freeze, re.M)
    if not m:
        sys.exit(f"FREEZE.md lacks {key}")
    return float(m.group(1))


SPEEDUP_MIN, INCONCL_MIN, NATIVE_TOL = num("CA3_SPEEDUP_MIN"), num("CA3_INCONCLUSIVE_MIN"), num("CA3_NATIVE_TOL")
with open(f"{J}/ca3.tsv") as f:
    head = f.readline().rstrip("\n").split("\t")
    rows = [dict(zip(head, l.rstrip("\n").split("\t"))) for l in f if l.strip()]


def val(r, k):
    return None if r[k] in ("null", "") else float(r[k])


def pairs(arm):
    by = {}
    for r in rows:
        if r["arm"] == arm and r["rc"] == "0" and val(r, "git_ms") is not None:
            by.setdefault(r["pair"], {})[r["mode"]] = r
    return [p for p in by.values() if "link" in p and "rename" in p]


out = []
P = pairs("proot")
link = [r for r in rows if r["arm"] == "proot" and r["mode"] == "link"]
ren = [r for r in rows if r["arm"] == "proot" and r["mode"] == "rename"]
n_expected = int(num("CA3_PAIRS"))
out.append(f"complete proot pairs: {len(P)} of {n_expected}")
verdict = None
# Positive control: link mode under link2symlink must create .l2s artifacts in the job L2S dir.
if not link or any((val(r, "l2s_delta") or 0) <= 0 for r in link):
    verdict = "INVALID (positive control: a link run created no .l2s; link2symlink not exercised)"
elif len(P) < n_expected:
    verdict = "INVALID (missing pairs; not re-run, see FREEZE rerun rule)"
else:
    ratios = [val(p["link"], "git_ms") / val(p["rename"], "git_ms") for p in P]
    med = statistics.median(ratios)
    out.append("link/rename git_ms ratios: " + ", ".join(f"{x:.3f}" for x in ratios) + f"; median {med:.3f}")
    ren_l2s = [val(r, "l2s_delta") for r in ren]
    ren_fsck = [r["fsck_rc"] for r in ren]
    lnk_fsck = [r["fsck_rc"] for r in link]
    out.append(f"rename l2s_delta: {ren_l2s}; rename fsck_rc: {ren_fsck}; link fsck_rc (finding only): {lnk_fsck}")
    if any(x != 0 for x in ren_l2s) or any(x != "0" for x in ren_fsck):
        verdict = "D2 ELIMINATED (rename produced .l2s or fsck failed)"
    elif med >= SPEEDUP_MIN:
        verdict = f"D2 PASS (median {med:.3f} >= {SPEEDUP_MIN}; 0 new .l2s; fsck clean)"
    elif med >= INCONCL_MIN:
        verdict = f"D2 INCONCLUSIVE ({INCONCL_MIN} <= median {med:.3f} < {SPEEDUP_MIN}): not adopted now, not eliminated"
    else:
        verdict = f"D2 ELIMINATED (median {med:.3f} < {INCONCL_MIN})"
N = pairs("native")
if N:
    nr = statistics.median(val(p["link"], "git_ms") / val(p["rename"], "git_ms") for p in N)
    ok = abs(nr - 1) <= NATIVE_TOL
    out.append(f"native control median link/rename {nr:.3f}: {'within' if ok else 'OUTSIDE'} +-{NATIVE_TOL} (diagnostic only)")
else:
    out.append("native control: null (no complete pairs)")
out.append("VERDICT: " + verdict)
print("\n".join(out))
