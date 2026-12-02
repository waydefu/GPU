# Re-analysis of step2.tsv: arm labels come from the fixed schedule (round i odd: ON then OFF; even: OFF then ON),
# not from the results. The first analysis in step2.sh could not tell the arms apart (both rows start with "env").
import statistics as s
rows = [l.split() for l in open("step2.tsv")]
me = rows[0][0].split("=")[1]
timed = [r for r in rows[1:] if r[0] == "env"][:60]
on, off, on_ok, off_d1 = [], [], 0, 0
for k, r in enumerate(timed):
    i, first = k // 2 + 1, k % 2 == 0
    arm = ("ON" if first else "OFF") if i % 2 == 1 else ("OFF" if first else "ON")
    ms, tr, comm = float(r[1]), r[2], r[3]
    if arm == "ON": on.append(ms); on_ok += (comm == "f8d7" and tr != me)
    else: off.append(ms); off_d1 += (comm == "f8d7")
dead = [r for r in rows if r[0] == "red-dead"]; noofl = [r for r in rows if r[0] == "red-noofl"]
print(f"ON n={len(on)} via_d1={on_ok}/{len(on)} p50={s.median(on):.1f} ms | OFF n={len(off)} (OFF rows via f8d7: {off_d1}) p50={s.median(off):.1f} ms | ratio={s.median(on)/s.median(off):.3f} (gate <=0.40, 30/30)")
print(f"red dead-pidfile -> v1: {sum(r[2] != 'f8d7' and r[1] != me for r in dead)}/{len(dead)} (gate 5/5) | red F8_NO_OFFLOAD -> in place: {sum(r[1] == me for r in noofl)}/{len(noofl)} (gate 5/5)")
