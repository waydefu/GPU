#!/bin/bash
# Offline END-TO-END dry run of the PILOT branch of dp01-run.sh with fake device pieces (CLOUD, no device).
# The runner is copied with only its hard-coded Termux paths / proot-hash check rewritten for the test; the pilot logic is untouched.
set -u
HERE=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d /tmp/claude-0/s4c-pilot.XXXX); J=$T/job; mkdir -p $J/out8/bin $T/th/thermal_zone0 $T/repo; fail=0
ck() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fail=1; fi; }
echo "MemAvailable: 4000000 kB" > $T/meminfo; echo cpu-0 > $T/th/thermal_zone0/type; echo 40000 > $T/th/thermal_zone0/temp; echo 300 > $T/bat
( cd $T/repo && git init -q && echo a > a && git add a && git -c user.email=t@t -c user.name=t commit -qm i )
cp $HERE/b/{dp01-run.sh,dp01-freq.sh,f8x-guard.sh,f8x-mechbench.c} $J/; cp /home/user/GPU/docs/f8-x-runtime-research-20261201/device-packs/{f8x-pin.py,f8x-probe.c} $J/
echo "x" > $J/bench.py; echo fake > $J/out8/bin/proot-fast8
cat > $J/run-copy.sh <<'EOS'
#!/bin/bash
# fake guest runner: last argument is the output json (bench.py contract); records which cells were attempted
out=${@: -1}; echo "$out" >> "$(dirname "$out")/attempted.txt"
echo '{"res":{"git_status":{"median_ms":500.0}}}' > "$out"
EOS
chmod +x $J/run-copy.sh
# test copy of the runner: Termux paths -> local tools; proot-hash check bypassed; native-repo source -> tiny repo
sed -i -e "s#^PY=.*#PY=$(command -v python3)#" -e "s#^G=.*#G=$(command -v git)#" -e "s#^G_SRC=.*#G_SRC=$T/repo#" -e 's#^grep -q 4a6bc677.*#true \\#' $J/dp01-run.sh
sed -i -e 's#^  || die 4 "proot copy hash is not fast9+09c"#  true#' $J/dp01-run.sh
# FREEZE (PILOT=1): template values, pinned inputs
python3 -I - "$J" <<'EOP'
import hashlib, re, sys, os
J = sys.argv[1]; t = open("/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R03/s4c/b/dp01-FREEZE.template.md").read()
t = t.replace("PILOT=0 ", "PILOT=1 ", 1).replace("ROUNDS=4 ", "ROUNDS=3 ", 1).replace("NATIVE_RUNS=18", "NATIVE_RUNS=3").replace("CELL_TIMEOUT_S=900", "CELL_TIMEOUT_S=60").replace("HOUSEKEEPING_CPU=1", "HOUSEKEEPING_CPU=1").replace("FREQ_INTERVAL_MS=50", "FREQ_INTERVAL_MS=200")
def h(f): return hashlib.sha256(open(os.path.join(J, f), "rb").read()).hexdigest()
t = re.sub(r"^INPUT_SHA256=<64 hex>  (\S+)$", lambda m: f"INPUT_SHA256={h(m.group(1))}  {m.group(1)}", t, flags=re.M)
open(J + "/FREEZE.md", "w").write(t)
EOP
fz=$(sha256sum $J/FREEZE.md | cut -d' ' -f1)
mkdir -p $T/sys; for c in 0 1 2 3; do mkdir -p $T/sys/cpu$c/cpufreq; echo 1500000 > $T/sys/cpu$c/cpufreq/scaling_cur_freq; done
export F8X_FREEZE_SHA256=$fz F8X_MEMINFO=$T/meminfo F8X_THERMAL_ROOT=$T/th F8X_BATTERY_TEMP=$T/bat F8X_SYSFS_CPU=$T/sys
bash $J/dp01-run.sh $J > $T/run.out 2>&1; rc=$?
ck "pilot runner exits 0 (rc=$rc)" '[ $rc -eq 0 ]'
ck "pilot marker written" '[ -f $J/pilot.marker ]'
att=$(sed "s#.*/wl-r[0-9]*-##;s#\.json##" $J/attempted.txt | sort | uniq -c | tr -s " " | tr "\n" ";")
ck "only U / U0 / U2 cells were attempted (3 rounds x 3): got [$att]" '[ "$att" = " 3 U; 3 U0; 3 U2;" ]'
ck "RED: no S2/S6/C23/X23/X23B/X23F/POSB/X26 file, cell or log in the pilot job" '! ls $J | grep -E "wl-r[0-9]+-(S2|S6|C23|X23|X23B|X23F|POSB|X26)" ; ! grep -Eq "S2|S6|C23|X23|POSB|X26" $J/cells.tsv'
ck "RED: no mech/pipepp files and no mechbench build in the pilot job" '! ls $J | grep -E "^(mech|pw)-r" ; [ ! -x $J/f8x-mechbench ]'
ck "native control ran (3 runs x 3 placements)" '[ $(wc -l < $J/native-control.txt) -eq 9 ]'
ck "cells.tsv has 9 ok/INVALID workload rows in the standard format" '[ $(awk -F"\t" "NF>=2" $J/cells.tsv | wc -l) -eq 9 ]'
ck "sha256sums.txt produced (to be hashed into the formal FREEZE)" '[ -s $J/sha256sums.txt ]'
python3 -I $HERE/b/dp01-judge.py --pilot $J > $T/judge.out 2>&1; ck "judge --pilot accepts this job (rc=$?)" 'grep -qE "^(OK|UNDERPOWERED|NOISY_ENV|INSUFFICIENT_PILOT)" $T/judge.out'
cat $T/judge.out | head -2
# formal attempt FREEZE checks (pilot_check): extract the function from the runner and run it against fake FREEZE variants
chk() { ( export J=$T/fz; mkdir -p $J; printf '%s\n' "$1" > $J/FREEZE.md; source $HERE/b/f8x-guard.sh >/dev/null 2>&1; die() { echo "DIE: $*"; exit 3; }; ROUNDS=$2; ROUNDS_CAP=12; eval "$(sed -n '/^pilot_check()/,/^}/p' $HERE/b/dp01-run.sh)"; pilot_check ) 2>&1; }
good="PILOT_JOB=pilot-A0
PILOT_SHA256=$(printf 'x' | sha256sum | cut -d' ' -f1)
PILOT_ROUNDS_REC=8"
ck "formal FREEZE with pilot record and ROUNDS>=rec passes" '[ -z "$(chk "$good" 8)" ]'
ck "RED: formal FREEZE without PILOT_JOB dies" 'chk "$(echo "$good" | grep -v PILOT_JOB)" 8 | grep -q "lacks PILOT_JOB"'
ck "RED: formal FREEZE without PILOT_SHA256 dies" 'chk "$(echo "$good" | grep -v PILOT_SHA256)" 8 | grep -q "lacks PILOT_SHA256"'
ck "RED: ROUNDS below the pilot recommendation dies" 'chk "$good" 6 | grep -q "PILOT_ROUNDS_REC=8"'
ck "RED: recommendation above ROUNDS_CAP dies (underpowered)" 'chk "$(echo "$good" | sed s/REC=8/REC=15/)" 15 | grep -q "underpowered"'
rm -rf $T; exit $fail
