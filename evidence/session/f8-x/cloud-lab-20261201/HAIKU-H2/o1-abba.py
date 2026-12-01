# H2 round2: interleaved ABBA re-check of Opus O1 cell A (unpinned) vs B (all on cpu0), same config (-l -w), CLOUD-x86_64-VM
import subprocess, time, statistics as st, json, sys, os
H2 = "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/HAIKU/H2"
F8X = "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x"
P = f"{F8X}/lab/termux-proot/src/proot"; R = f"{F8X}/lab/repo"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
cells = {
  "A-unpinned": [P, "-r", "/", "-l", "-w", R, "/usr/bin/git", "status", "--porcelain"],
  "B-all-cpu0": ["/usr/bin/taskset", "-c", "0", P, "-r", "/", "-l", "-w", R, "/usr/bin/git", "status", "--porcelain"],
}
seq = sys.argv[1]  # e.g. ABBA...
pairs = int(sys.argv[2])
order = (seq * pairs)[: 2 * pairs * 2]
res = {"A-unpinned": [], "B-all-cpu0": []}
exits = {"A-unpinned": set(), "B-all-cpu0": set()}
# warmup
for k in cells: subprocess.run(cells[k], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV)
for ch in order:
    name = "A-unpinned" if ch == "A" else "B-all-cpu0"
    t0 = time.perf_counter()
    p = subprocess.run(cells[name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV)
    res[name].append((time.perf_counter() - t0) * 1000); exits[name].add(p.returncode)
out = {"order": seq, "pairs": pairs, "samples": res, "exit_codes": {k: sorted(v) for k, v in exits.items()}}
for k in res:
    v = res[k]; print(f"{k}: n={len(v)} median={st.median(v):.1f} mean={st.mean(v):.1f} min={min(v):.1f} max={max(v):.1f} exit={sorted(exits[k])}")
print(f"ratio A/B median={st.median(res['A-unpinned'])/st.median(res['B-all-cpu0']):.3f} mean={st.mean(res['A-unpinned'])/st.mean(res['B-all-cpu0']):.3f}")
json.dump(out, open(f"{H2}/o1-abba-{seq}-{pairs}.json", "w"), indent=1)
