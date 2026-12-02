#!/bin/bash
# P1 step 2: 30 alternating rounds ON (live /root/.config/f8d7, enabled) vs OFF (empty conf dir = v1) of
# `f8-offload <probe>`; the probe prints its tracer pid and the tracer's parent comm. Red controls: dead pidfile, F8_NO_OFFLOAD.
J=/data/data/com.termux/files/home/f8x-d1-p1-20261202-A2; O=/root/.local/bin/f8-offload; cd $J
q='t=$(sed -n "s/^TracerPid:\s*//p" /proc/self/status); pp=$(awk "{print \$4}" /proc/$t/stat); echo "$t $(cat /proc/$pp/comm)"'
me=$(sed -n 's/^TracerPid:\s*//p' /proc/self/status); echo "outer_tracer=$me" > step2.tsv
one() { local s e r; s=$EPOCHREALTIME; r=$("$@" "$O" "$q"); e=$EPOCHREALTIME; echo "$1 $(python3 -c "print(round(($e-$s)*1000,1))") $r" >> step2.tsv; }
for i in $(seq 1 30); do if [ $((i % 2)) = 1 ]; then one env; one env F8D7_CONF=$J/off-conf; else one env F8D7_CONF=$J/off-conf; one env; fi; done
echo "99999 $(awk '{print $22}' /proc/1/stat)" > dead-run/f8d7.pid
for i in 1 2 3 4 5; do r=$(F8D7_RUN=$J/dead-run "$O" "$q"); echo "red-dead $r" >> step2.tsv; done
for i in 1 2 3 4 5; do r=$(F8_NO_OFFLOAD=1 "$O" "$q"); echo "red-noofl $r" >> step2.tsv; done
python3 - "$me" <<'PY'
import sys, statistics as s
me = sys.argv[1]; on=[]; off=[]; on_ok=0; dead_v1=0; noofl_in=0
for l in open("step2.tsv"):
    f = l.split()
    if f[0] == "env" and len(f) == 4:                       # ON: "env ms tracer comm"
        on.append(float(f[1])); on_ok += (f[3] == "f8d7" and f[2] != me)
    elif f[0] == "env" : pass
    elif f[0].startswith("env"): pass
    elif f[0] == "red-dead": dead_v1 += (f[2] != "f8d7" and f[1] != me)
    elif f[0] == "red-noofl": noofl_in += (f[1] == me)
for l in open("step2.tsv"):
    f = l.split()
    if f[0] == "env" and len(f) == 5: off.append(float(f[2]))   # OFF: "env F8D7_CONF=… ms tracer comm"
print(f"ON n={len(on)} via_d1={on_ok}/{len(on)} p50={s.median(on):.1f} ms | OFF n={len(off)} p50={s.median(off):.1f} ms | ratio={s.median(on)/s.median(off):.3f} (gate <=0.40, 30/30)")
print(f"red dead-pidfile -> v1: {dead_v1}/5 (gate 5/5) | red F8_NO_OFFLOAD -> in place: {noofl_in}/5 (gate 5/5)")
PY
