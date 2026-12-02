#!/data/data/com.termux/files/usr/bin/bash
# dp-fcng-run.sh <job dir> — F8-X research pack DP-FCNG: fake-chroot-ng (no ptrace) vs the frozen copy of
# proot-fast8 (fast9+09c) on the SAME job-private rootfs. Research only: no verdict here authorizes any change.
# Run from TERMUX NATIVE via launch.template.sh v3. Prerequisites (device-packs/README.md, DP-FCNG):
#   <job>/rootfs/        fresh rootfs extracted for this job only (never the live proot-distro rootfs)
#   <job>/run-A.sh       wrapper: proot-fast8 COPY on <job>/rootfs, binds /proc /dev and <job>/work at /work, cwd /work
#   <job>/run-B.sh       wrapper: fake-chroot-ng on the same rootfs with the same binds/cwd/env (written from its README)
#   <job>/out8/bin/proot-fast8 (sha256 4a6bc677…), the fake-chroot-ng binary named in FREEZE, this script,
#   dp-fcng-guest.sh, dp-fcng-judge.py, f8x-guard.sh, FREEZE.md (hashed OUTSIDE the job dir first)
# Writes only under <job>. Never touches the live out8/, the live rootfs or L2S dir, Stable :1, or any process it
# did not start. Kills are construction only (run_cell timeouts of its own cells).
set -u
J=${1:?job dir}
F8X_PACK=dp-fcng
. "$J/f8x-guard.sh"
FCNG_BIN=$(sed -n 's/^FCNG_BIN=\([^ ]*\).*/\1/p' "$J/FREEZE.md" | head -n 1)
[ -n "$FCNG_BIN" ] || { echo "FREEZE.md lacks FCNG_BIN=<path relative to the job>"; exit 3; }
guard_init dp-fcng-run.sh dp-fcng-guest.sh dp-fcng-judge.py f8x-guard.sh run-A.sh run-B.sh out8/bin/proot-fast8 "$FCNG_BIN"
[ "$(sha256sum out8/bin/proot-fast8 | cut -d' ' -f1)" = 4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660 ] \
  || die 4 "proot copy is not fast9+09c"
[ -d rootfs/usr/bin ] || die 4 "job rootfs missing"
case "$(readlink -f rootfs)" in "$J"/*) ;; *) die 4 "rootfs must be a real directory inside the job";; esac
ROUNDS=$(freeze_num FCNG_ROUNDS)
NTRUE=$(freeze_num FCNG_TRUE_N)
TIMEOUT=$(freeze_num CELL_TIMEOUT_S)
mkdir -p work && cp dp-fcng-guest.sh work/guest.sh
printf 'round\tarm\twork\tms\trc\tout\n' > fcng.tsv
ms() { python3 -c "import sys; print(int((float(sys.argv[2])-float(sys.argv[1]))*1000))" "$1" "$2"; }
watch_start
for arm in A B; do
  gate; run_cell "$TIMEOUT" ./run-$arm.sh /bin/sh /work/guest.sh compat > compat-$arm.txt 2>&1
  rc=$?; cell "compat-$arm" "$([ $rc -eq 0 ] && echo ok || echo INVALID)" "rc=$rc"
done
one() {   # one ROUND ARM
  local r=$1 a=$2 w t0 t1 rc out i
  gate; t0=$EPOCHREALTIME; rc=0
  for i in $(seq 1 "$NTRUE"); do run_cell "$TIMEOUT" ./run-$a.sh /bin/true > /dev/null 2>&1 || { rc=$?; break; }; done
  t1=$EPOCHREALTIME; printf '%s\t%s\tW1\t%s\t%s\t%s\n' "$r" "$a" "$(ms "$t0" "$t1")" "$rc" "n=$NTRUE" >> fcng.tsv
  for w in W2 W3 W4 W5; do
    # Not inside $(...): run_cell/own must run in this shell (they track the pid) and also print log lines.
    gate; t0=$EPOCHREALTIME; run_cell "$TIMEOUT" ./run-$a.sh /bin/sh /work/guest.sh "$w" > cell.out 2>&1; rc=$?
    t1=$EPOCHREALTIME; out=$(sed -n 's/^OUT=//p' cell.out | tail -n 1); printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$r" "$a" "$w" "$(ms "$t0" "$t1")" "$rc" "${out:-null}" >> fcng.tsv
  done
}
for r in $(seq 1 "$ROUNDS"); do
  if [ $((r % 2)) -eq 1 ]; then order="A B B A"; else order="B A A B"; fi
  for a in $order; do one "$r" "$a"; done
done
watch_stop
python3 dp-fcng-judge.py "$J" > fcng-summary.txt 2>&1; log "$(grep '^VERDICT' fcng-summary.txt)"
sha256sum ./*.tsv ./*.txt ./*.log > sha256sums.txt
log "done"
