#!/data/data/com.termux/files/usr/bin/bash
# dp-ca3-run.sh <job dir> — F8-X V5 / ADR D2: core.createObject=link vs rename, git add+commit,
# under the hash-verified COPY of fast9+09c with a JOB-PRIVATE link2symlink directory.
# Run from TERMUX NATIVE. Prerequisites (see device-packs/README.md, DP-CA3):
#   <job>/out8/                 copy of the frozen fast9+09c baseline (proot-fast8 sha256 4a6bc677…)
#   <job>/run-copy.sh           generated inside the guest by dp01-gen-runner.py (never published)
#   <job>/run-copy-l2s.sh       run-copy.sh with PROOT_L2S_DIR replaced by <job>/l2s (see README)
#   <job>/ca3-guest.sh, ca3-summary.py, f8x-guard.sh, this script
#   <job>/FREEZE.md             thresholds + INPUT_SHA256 pins, hashed OUTSIDE the job dir first
# Writes only under <job>. Never touches real repos, the live out8/, the live L2S dir, or Stable :1.
set -u
J=${1:?job dir}
F8X_PACK=dp-ca3
. "$J/f8x-guard.sh"
guard_init dp-ca3-run.sh f8x-guard.sh ca3-guest.sh ca3-summary.py run-copy-l2s.sh out8/bin/proot-fast8
[ "$(sha256sum out8/bin/proot-fast8 | cut -d' ' -f1)" = 4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660 ] \
  || die 4 "proot copy is not fast9+09c"

PAIRS=$(freeze_num CA3_PAIRS)
NFILES=$(freeze_num CA3_NFILES)
NPAIRS=$(freeze_num CA3_NATIVE_PAIRS)
TIMEOUT=$(freeze_num CELL_TIMEOUT_S)
L2S="$J/l2s"
mkdir -p "$L2S" "$J/ca3" "$J/native"
# The copy must use the job-private link2symlink dir, and must run with link2symlink at all;
# otherwise the link arm measures nothing (the positive control below would catch it too).
[ "$(grep -o "PROOT_L2S_DIR=[^ ]*" run-copy-l2s.sh | sort -u)" = "PROOT_L2S_DIR=$L2S" ] \
  || die 5 "run-copy-l2s.sh must set PROOT_L2S_DIR=$L2S exactly once"
grep -q -e "--link2symlink" -e " -l " run-copy-l2s.sh || die 5 "copy does not run with link2symlink"

l2s_count() { find "$L2S" -mindepth 1 2>/dev/null | wc -l; }
printf 'arm\tpair\tmode\twall_ms\tgit_ms\tl2s_delta\tfsck_rc\trc\n' > ca3.tsv
record() {   # arm pair mode wall_ms out_file rc l2s_delta
  local g f
  g=$(sed -n 's/^ms=//p' "$5"); f=$(sed -n 's/^fsck_rc=//p' "$5")
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "${g:-null}" "${7:-null}" "${f:-null}" "$6" >> ca3.tsv
  if [ "$6" -eq 0 ] && [ -n "$g" ]; then cell "$1-p$2-$3" ok ""; else cell "$1-p$2-$3" INVALID "rc=$6"; fi
}

log "DP-CA3 start pairs=$PAIRS nfiles=$NFILES native_pairs=$NPAIRS"
watch_start
for r in $(seq 1 "$PAIRS"); do
  order="link rename"; [ $((r % 2)) -eq 0 ] && order="rename link"   # ABBA
  for m in $order; do
    gate
    b=$(l2s_count); s=${EPOCHREALTIME/./}
    run_cell "$TIMEOUT" ./run-copy-l2s.sh /bin/bash "$J/ca3-guest.sh" "$J/ca3/p${r}_$m" "$m" "$NFILES" \
      > "ca3-p$r-$m.out" 2>&1
    rc=$?; e=${EPOCHREALTIME/./}; a=$(l2s_count)
    record proot "$r" "$m" $(( (e - s) / 1000 )) "ca3-p$r-$m.out" "$rc" $(( a - b ))
  done
done
# Should-not-change control: Termux-native git, no PRoot, no link2symlink (cloud: 1.05x).
for r in $(seq 1 "$NPAIRS"); do
  order="link rename"; [ $((r % 2)) -eq 0 ] && order="rename link"
  for m in $order; do
    gate
    s=${EPOCHREALTIME/./}
    run_cell "$TIMEOUT" bash "$J/ca3-guest.sh" "$J/native/p${r}_$m" "$m" "$NFILES" > "native-p$r-$m.out" 2>&1
    rc=$?; e=${EPOCHREALTIME/./}
    record native "$r" "$m" $(( (e - s) / 1000 )) "native-p$r-$m.out" "$rc" null
  done
done
watch_stop
python3 ca3-summary.py "$J" > ca3-summary.txt 2>&1; log "summary rc=$?"
# run-copy*.sh hold the live tracer's (filtered) environment: never publish them.
sha256sum ./*.tsv ./*.out ./*.txt ./*.log > sha256sums.txt
log "done"
