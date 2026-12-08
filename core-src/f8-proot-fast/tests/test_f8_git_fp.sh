#!/bin/bash
# Offline checks for the P1 fast-path branch of shard/f8-git (2026-12-01). A stub f8-offload records the script it gets
# and the F8_SHARD_* it sees; a fake tracer argv/environ stands in for /proc/<tracer>. Run under a proot tracer.
set -u
WRAP=${F8_GIT_WRAP:-$(cd "$(dirname "$0")/.." && pwd)/shard/f8-git}
W=$(mktemp -d /tmp/t-f8gitfp-XXXX); n=0; fails=0
check() { n=$((n+1)); if [ "${2:-}" = 1 ]; then echo "PASS $1"; else fails=$((fails+1)); echo "FAIL $1 ${3:-${2:-}}"; fi; }
FP=$W/out-fp; mkdir -p $FP/bin $FP/lib $FP/libexec $W/conf $W/rootfs/usr/bin
touch $FP/bin/proot-fp $FP/lib/libf8fp.so $FP/libexec/loader; chmod +x $FP/bin/proot-fp
printf '%s\0' /x/proot-fast8 --link2symlink --sysvipc --kernel-release=x -L --change-id=0:0 --rootfs=. --cwd=/root \
  --bind=/dev --bind=/proc --bind=/a/tmp:/tmp --bind=/data/data/com.termux/files/home /usr/bin/env -i bash > $W/argv.ok
# a bind before the odd option: an option misread as the guest command would leave the later binds out
printf '%s\0' /x/proot-fast8 --link2symlink --bind=/proc -b /dev:/dev --bind=/data --rootfs=. /usr/bin/env > $W/argv.shortbind
printf '%s\0' /x/proot-fast8 --link2symlink --bind=/proc -w /root --bind=/dev /usr/bin/env > $W/argv.wsep
printf '%s\0' PATH=/bin "PROOT_L2S_DIR=$W/rootfs/.l2s" > $W/environ
# stub f8-offload: records, then answers like git would; FAKE_RC / FAKE_DIFF / FAKE_SLEEP steer it
cat > $W/off <<'EOS'
#!/bin/bash
{ printf 'SCRIPT %s\n' "$1"; printf 'PROOT %s\nTENV %s\nNOFP %s\n' "${F8_SHARD_PROOT-unset}" "${F8_SHARD_TRACER_ENV-unset}" "${F8_NO_FP-unset}"; } >> "$STUB_LOG"
[ -n "${FAKE_SLEEP:-}" ] && { trap 'echo TERMED >> "$STUB_LOG"; exit 143' TERM; sleep "$FAKE_SLEEP" & wait $!; echo AFTER >> "$STUB_LOG"; }
[ -n "${FAKE_EXEC:-}" ] && { F8_GIT_REAL= bash -c "$1" > /dev/null 2>&1; }
case $1 in *LD_PRELOAD=*) [ -n "${FAKE_DIFF:-}" ] && echo "fast-answer" || echo "same-answer" ;; *) echo "same-answer" ;; esac
exit "${FAKE_RC:-0}"
EOS
chmod +x $W/off
DESK="/usr/lib/claude-desktop/claude-desktop --type=utility"
run() { local p=$1; shift; export "$@"; exec -a "$p" python3 -c '
import os, subprocess, sys
r = subprocess.run([os.environ["WRAP"], "status", "--porcelain"], capture_output=True)
sys.stdout.write(r.stdout.decode()); print("rc=%d" % r.returncode)'; }
mkdir -p $W/tmp
base=(WRAP=$WRAP TMPDIR=$W/tmp F8_GIT_REAL=/bin/true F8_GIT_OFFLOAD=$W/off F8FP_CONF=$W/conf F8FP_PREFIX=$W/out F8FP_TRACER_CMDLINE=$W/argv.ok F8FP_TRACER_ENVIRON=$W/environ F8FP_SAMPLE=0 STUB_LOG=$W/log)
reset() { rm -f $W/conf/* $W/log; }

reset; o=$(run "$DESK" "${base[@]}"); check U0.not_enabled_old_way $(grep -q "PROOT unset" $W/log && ! grep -q LD_PRELOAD $W/log && echo 1) "$(cat $W/log)"
reset; echo "$FP" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}")
check U1.enabled_fast $(grep -q "PROOT $FP/bin/proot-fp" $W/log && grep -q "TENV PROOT_LOADER=$FP/libexec/loader" $W/log && grep -q "LD_PRELOAD=$FP/lib/libf8fp.so F8FP_STRIP_PRELOAD=1" $W/log && grep -q "F8FP_ROOT=$W/rootfs" $W/log && echo 1) "$(cat $W/log)"
check U1b.binds_guest_side $(grep -q 'F8FP_BINDS=/dev:/proc:/tmp:/data/data/com.termux/files/home ' $W/log && echo 1) "$(grep SCRIPT $W/log)"
reset; echo "$FP" > $W/conf/enabled; : > $W/conf/disabled; o=$(run "$DESK" "${base[@]}"); check U2.disabled_flag_old_way $(grep -q "PROOT unset" $W/log && echo 1)
reset; echo "/elsewhere/out-fp" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}"); check U3.outside_prefix_old_way $(grep -q "PROOT unset" $W/log && echo 1)
reset; echo "$FP" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}" F8FP_TRACER_CMDLINE=$W/argv.shortbind); check U4.short_bind_fails_closed $(grep -q "PROOT unset" $W/log && echo 1)
reset; echo "$FP" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}" F8FP_TRACER_CMDLINE=$W/argv.wsep); check U5.separate_value_fails_closed $(grep -q "PROOT unset" $W/log && echo 1)
waitfor() { for k in $(seq 50); do eval "$1" && return 0; sleep 0.2; done; return 1; }
# 6 the script f8-offload gets checks its tracer: run in place (not proot-fp) it switches the fast path off
reset; echo "$FP" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}" FAKE_EXEC=1); check U6.not_under_proot_fp_disables $([ -e $W/conf/disabled ] && grep -q "not under proot-fp" $W/conf/log && echo 1) "$o $(cat $W/conf/log 2>/dev/null)"
# 7 sample: old/fast/old agree -> "sample ok", stays on; the sample's temp dir is removed
reset; rm -rf $W/tmp/*; echo "$FP" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}" F8FP_SAMPLE=1)
waitfor '[ -s $W/conf/log ]'; check U7.sample_ok_stays_on $([ ! -e $W/conf/disabled ] && grep -q "sample ok" $W/conf/log && grep -q "same-answer" <<< "$o" && [ -z "$(ls $W/tmp)" ] && echo 1) "$o $(cat $W/conf/log 2>/dev/null) tmp=$(ls $W/tmp)"
# P2: the sample's two "old" runs must opt out of fp (F8_NO_FP=1), the fast run must not
check U7b.sample_old_runs_opt_out_of_fp $([ "$(grep -c '^NOFP 1$' $W/log)" = 2 ] && [ "$(grep -c '^NOFP unset$' $W/log)" = 2 ] && echo 1) "$(grep NOFP $W/log | tr '\n' ' ')"
# 8 sample: the fast run differs from two agreeing old runs -> off, evidence kept
reset; rm -rf $W/tmp/*; echo "$FP" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}" F8FP_SAMPLE=1 FAKE_DIFF=1)
waitfor '[ -e $W/conf/disabled ]'; check U8.sample_mismatch_disables $([ -e $W/conf/disabled ] && grep -q "SAMPLE MISMATCH" $W/conf/log && [ -n "$(ls $W/tmp)" ] && echo 1) "$o $(cat $W/conf/log 2>/dev/null)"
# 8b odd version paths and binds stay the old way
for v in "$W/out-fp/../out-fp" "$W/out fp"; do reset; echo "$v" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}"); check "U3b.odd_path[$v]" $(grep -q "PROOT unset" $W/log && echo 1); done
for b in "--bind=/h:/g:/c" "--bind=/h:/g!" "--bind=/h:rel" "--bind=/h:/a//b"; do printf '%s\0' /x/proot-fast8 --link2symlink --bind=/proc "$b" --rootfs=. /usr/bin/env > $W/argv.odd
  reset; echo "$FP" > $W/conf/enabled; o=$(run "$DESK" "${base[@]}" F8FP_TRACER_CMDLINE=$W/argv.odd); check "U4b.odd_bind[$b]" $(grep -q "PROOT unset" $W/log && echo 1); done
reset; o=$(run "/bin/bash" "${base[@]}"); check R1.other_caller_untouched $([ ! -e $W/log ] && grep -q "^rc=0$" <<< "$o" && echo 1) "$o"
# TERM reaches f8-offload (it used to be exec'd)
reset; echo "$FP" > $W/conf/enabled
( export "${base[@]}" FAKE_SLEEP=5; exec -a "$DESK" python3 -c '
import os, subprocess, time, signal
p = subprocess.Popen([os.environ["WRAP"], "status"]); time.sleep(1.5); p.send_signal(signal.SIGTERM); print("rc=%d" % p.wait())' ) > $W/term.out 2>&1
check U9.term_forwarded $(grep -q TERMED $W/log && echo 1) "$(cat $W/term.out; cat $W/log)"
reset; echo "$FP" > $W/conf/enabled
( export "${base[@]}" FAKE_SLEEP=3; exec -a "$DESK" python3 -c '
import os, subprocess, time, signal
p = subprocess.Popen([os.environ["WRAP"], "status"]); time.sleep(1.0); p.send_signal(signal.SIGKILL); print("rc=%d" % p.wait())' ) > $W/kill.out 2>&1
sleep 3; check U10.sigkill_stops_it $(grep -q "SCRIPT" $W/log && ! grep -q AFTER $W/log && echo 1) "$(cat $W/kill.out; cat $W/log)"
echo "f8-git fast-path offline: $((n - fails))/$n PASS"; rm -rf "$W"; [ "$fails" = 0 ]
