#!/usr/bin/env python3
"""ca1b-judge-selftest.py <job dir with ca1b/ data> — 在複本上竄改資料，驗證判讀的每個分支（含應 INVALID／ELIMINATED 的）。只讀原 job。"""
import csv, json, os, shutil, subprocess, sys, tempfile
J = sys.argv[1]; HERE = os.path.dirname(os.path.abspath(__file__))
def run(mut, name):
    T = tempfile.mkdtemp(prefix="jst-", dir="/tmp/r01s2b")
    shutil.copytree(f"{J}/ca1b", f"{T}/ca1b"); shutil.copy(f"{J}/FREEZE.md", T)
    mut(T)
    r = subprocess.run([sys.executable, f"{HERE}/ca1b-judge.py", T], capture_output=True, text=True)
    v = json.load(open(f"{T}/ca1b-judge.json"))["verdict"]; print(f"{name:42s} -> {v[:90]}"); return v
def scale(arm, k):
    def m(T):
        rows = list(csv.reader(open(f"{T}/ca1b/abba.csv"))); out = []
        for tag, a, i, pos, s, e, rc in rows:
            if a == arm: e = str(float(s) + (float(e) - float(s)) * k)
            out.append([tag, a, i, pos, s, e, rc])
        csv.writer(open(f"{T}/ca1b/abba.csv", "w")).writerows(out)
    return m
def drop_red(T):
    L = [l for l in open(f"{T}/ca1b/semantic.tsv") if not (l.startswith("v2x\t") and "\tFAIL\t" in l)]; open(f"{T}/ca1b/semantic.tsv", "w").writelines(L)
def fail(test):
    def m(T):
        L = [l.replace("\tPASS\t", "\tFAIL\t") if (l.startswith("v2\t" + test + "\t")) else l for l in open(f"{T}/ca1b/semantic.tsv")]; open(f"{T}/ca1b/semantic.tsv", "w").writelines(L)
    return m
def deaths(T): open(f"{T}/ca1b/daemon-deaths.txt", "w").write("3 per 100\n")
res = {}
res["baseline"] = run(lambda T: None, "baseline (unmodified dry-run data)")
res["red-control-blind"] = run(drop_red, "red control v2x never FAILs")
res["AA-out-of-tol"] = run(scale("v1b", 2.0), "A/A: v1b made 2x slower")
res["v2-slow"] = run(scale("v2", 6.0), "v2 6x slower (ratio > COND)")
res["v2-mid"] = run(scale("v2", 3.2), "v2 3.2x slower (0.15 -> ~0.49)")
res["v15-fast"] = run(scale("v15", 0.2), "v1.5 5x faster (within 1.5x of v2)")
res["dup-exec"] = run(fail("exactly-once"), "v2 exactly-once FAIL")
res["semantic-fail"] = run(fail("env"), "v2 env FAIL (p50 ok)")
res["daemon-deaths"] = run(deaths, "daemon deaths 3 per 100")
json.dump(res, open(f"{J}/ca1b-judge-selftest.json", "w"), indent=1, ensure_ascii=False)
