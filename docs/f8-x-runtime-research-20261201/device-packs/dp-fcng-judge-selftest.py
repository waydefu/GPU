#!/usr/bin/env python3
"""dp-fcng-judge-selftest.py — offline check of dp-fcng-judge.py on synthetic jobs (one per verdict).
Usage: python3 dp-fcng-judge-selftest.py   (prints one line per case and PASS/FAIL; exit 0 only if all match)."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
FREEZE = "FCNG_ROUNDS=4\nFCNG_ROUNDS_MIN=4\nFCNG_TRUE_N=20\nCELL_TIMEOUT_S=600\nFCNG_PROMISING_MAX=0.5\nFCNG_NOT_PROMISING_MIN=0.8\n"
COMPAT = ["uname", "id_u", "sh_c", "ls_root", "proc_self", "pipe", "symlink", "rename", "hardlink", "apt", "git", "python3", "node"]
def job(ratio, out_b=None, b_fail=(), b_w2_rc=0):
    d = tempfile.mkdtemp(prefix="fcng-selftest-")
    open(f"{d}/FREEZE.md", "w").write(FREEZE)
    open(f"{d}/cells.tsv", "w").write("compat-A\tok\trc=0\ncompat-B\tok\trc=0\n")
    for arm, fails in (("A", ()), ("B", b_fail)):
        open(f"{d}/compat-{arm}.txt", "w").write("".join(f"C_{c}=rc{1 if c in fails else 0}:x\n" for c in COMPAT))
    rows = ["round\tarm\twork\tms\trc\tout"]
    for r in range(1, 5):
        for arm in ("A", "B"):
            for w, base, out in (("W1", 1000, "n=20"), ("W2", 2000, "300"), ("W3", 4000, "50220"), ("W4", 800, "12345"), ("W5", 3000, "tree")):
                ms = base if arm == "A" else int(base * ratio)
                o = out_b if (arm == "B" and out_b and w == "W3") else out
                rc = b_w2_rc if (arm == "B" and w == "W2") else 0
                rows.append(f"{r}\t{arm}\t{w}\t{ms}\t{rc}\t{o}")
    open(f"{d}/fcng.tsv", "w").write("\n".join(rows) + "\n")
    return d
cases = [("PROMISING", job(0.3)), ("NOT-PROMISING", job(1.0)), ("INCONCLUSIVE", job(0.65)),
         ("INVALID", job(0.3, out_b="99999")), ("NO-GO-COMPAT", job(0.3, b_fail=("symlink",))),
         ("NO-GO-COMPAT", job(0.3, b_w2_rc=1))]
ok = True
for want, d in cases:
    out = subprocess.run([sys.executable, f"{HERE}/dp-fcng-judge.py", d], capture_output=True, text=True).stdout
    v = [l for l in out.splitlines() if l.startswith("VERDICT:")]
    got = v[0].split()[1] if v else "?"
    good = got == want; ok &= good
    print(f"{'PASS' if good else 'FAIL'}  want {want:14s} got {v[0] if v else out.strip()[:120]}")
print("selftest:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
