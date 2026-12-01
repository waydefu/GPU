#!/data/data/com.termux/files/usr/bin/bash
# dp-exitkill-run.sh <job dir> — F8-X V6 / ADR D4, v4.
# Builds TWO experimental copies of fast9+09c from the SAME clean source the live deploy uses
# (proot-5.1.107.92.zip, as in core-src/f8-proot-fast/deploy/deploy-proot-candidate.sh):
#   base = 01..09c      ek = base + 15 (PTRACE_O_EXITKILL)
# runs the unmodified fast9_regress on both, SIGKILLs each copy's own tracer and counts surviving tracees.
# Run from TERMUX NATIVE. Prerequisites (device-packs/README.md, DP-EXITKILL):
#   <job>/proot-5.1.107.92.zip  copy of the live deploy's clean source zip (deploy-proot-candidate.sh BASE_ZIP)
#   <job>/patches/              core-src/f8-proot-fast/patches/01..09c + device-packs/15-*.patch
#   <job>/fast9_regress.c       core-src/f8-proot-fast/tests/fast9_regress.c (unmodified)
#   <job>/f8x-guard.sh, this script, FREEZE.md (hashed OUTSIDE the job dir first), launch.sh (launch.template.sh)
# Why v4 (2026-12-01, PR #77 review): the zip is the deploy's own source, so the copies match what a deploy of
# patch 15 would build. v3 also built "ek16" with patch 16 (upstream 6c8b9ad, SIGPIPE reset) on the premise that
# the zip lacks it (P7). That premise was wrong: the zip already contains 6c8b9ad, and `patch --batch` silently
# REVERSE-applied 16 ("Assuming -R"), i.e. ek16 removed the reset. Patch 16 and the S16 verdict are withdrawn
# (rounds/OPUS-POST-VERDICT.md P10). Every patch now runs with --forward, so an already-applied patch fails.
# Writes only under <job>. Never touches the live out8/, shard2/, f8desk*, Stable :1, or any process it
# did not start. The kills below are CONSTRUCTION: each targets the tracer this script just started and the
# tracees it identified by unique markers; pid, start time and cmdline go to the log.
set -u
J=${1:?job dir}
F8X_PACK=dp-exitkill
. "$J/f8x-guard.sh"
P=patches
guard_init dp-exitkill-run.sh f8x-guard.sh fast9_regress.c proot-5.1.107.92.zip \
  $P/01-proot-fast-bwrap-compat.patch $P/02-proot-fast2-kompat-lean.patch $P/03-proot-fast5-stat-at-enter.patch \
  $P/04-proot-fast6-statx-at-enter.patch $P/05-proot-fast7-peercred.patch $P/06-proot-fast8-autoshard.patch \
  $P/07-proot-fast9-ioctl-bpf.patch $P/08-proot-fast9-geteventmsg.patch $P/09-proot-fast9-no-close-stop.patch \
  $P/09b-terra-claude-host-fix.patch $P/09c-netlink-socket-identity.patch $P/15-f8x-exitkill.patch

TRIALS=$(freeze_num EK_TRIALS)
TIMEOUT=$(freeze_num CELL_TIMEOUT_S)
ROOTFS=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs
[ -d "$ROOTFS/usr/bin" ] || die 2 "ubuntu rootfs not found"

build() {   # build <name> <patch 15: 0|1>  — same steps as deploy-proot-candidate.sh (fuzz=0), plus --forward
  local d="$J/build-$1" src p
  rm -rf "$d"; mkdir -p "$d/x"
  unzip -q "$J/proot-5.1.107.92.zip" -d "$d/x" || die 6 "unzip $1"
  src=$(find "$d/x" -maxdepth 2 -type d -name 'proot-*' | head -n 1)
  [ -n "$src" ] && [ -d "$src/src" ] || die 6 "no proot-* source in the zip ($1)"
  for p in 01 02 03 04 05 06 07 08 09 09b 09c; do
    patch -d "$src" -p1 --forward --fuzz=0 --batch -s --no-backup-if-mismatch < "$(ls "$J/$P/$p"-*.patch)" || die 6 "patch $p on $1"
  done
  [ "$2" = 1 ] && { patch -d "$src" -p1 --forward --fuzz=0 --batch -s --no-backup-if-mismatch < "$J/$P/15-f8x-exitkill.patch" || die 6 "patch 15 on $1"; }
  # Recorded, not judged: does this source already reset SIGPIPE in the tracee (upstream 6c8b9ad)?
  printf '%s\t%s\n' "$1" "$(grep -c 'signal(SIGPIPE, SIG_DFL);' "$src/src/tracee/event.c")" >> source-sigpipe-reset.tsv
  # Same flags as core-src/f8-proot-fast/build/build8.sh, but a private loader dir inside the job.
  # CPPFLAGS through the environment, with the same escaped quotes as build8.sh (make passes it to a shell).
  run_cell "$TIMEOUT" env CPPFLAGS='-DARG_MAX=131072 -DVERSION=\"5.1.107.92-fast9\"' make -C "$src/src" proot CC=clang OBJCOPY=llvm-objcopy PROOT_WITH_LIBANDROID_SHMEM=true \
    PROOT_UNBUNDLE_LOADER="$d/out/libexec" -j2 > "build-$1.log" 2>&1 || die 6 "build $1 failed (see build-$1.log)"
  mkdir -p "$d/out/bin" "$d/out/libexec"
  cp "$src/src/proot" "$d/out/bin/proot-fast8"; cp "$src/src/loader/loader" "$d/out/libexec/loader"
  sha256sum "$d/out/bin/proot-fast8" "$d/out/libexec/loader" | sed "s#$J/##" >> builds.sha256
  log "built $1 (patch15=$2)"
}

regress() {   # regress <name> -> cell; the unmodified fast9_regress, as in deploy-proot-candidate.sh
  local d="$J/build-$1"
  run_cell "$TIMEOUT" env PROOT_LOADER="$d/out/libexec/loader" "$d/out/bin/proot-fast8" -0 -l -r "$ROOTFS" -w / \
    -b /proc -b /dev -b "$J/bench:/bench" /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C /bench/fast9_regress \
    > "regress-$1.txt" 2>&1
  local rc=$?
  if [ "$rc" -eq 0 ] && grep -q FAST9_REGRESS_OK "regress-$1.txt"; then cell "regress-$1" ok ""; else cell "regress-$1" FAIL "rc=$rc"; fi
}

trials() {   # trials <name>: SIGKILL our own tracer, count surviving non-zombie tracees (unique markers)
  local d="$J/build-$1" i m1 m2 tp alive c a s A
  for i in $(seq 1 "$TRIALS"); do
    gate
    m1="40$RANDOM$i"; m2="41$RANDOM$i"
    PROOT_LOADER="$d/out/libexec/loader" "$d/out/bin/proot-fast8" -0 -l -r "$ROOTFS" -w / -b /proc -b /dev \
      /usr/bin/env -i PATH=/usr/bin:/bin /bin/sh -c "sleep $m1 & sleep $m2 & wait" &
    tp=$!; own "$tp" KILL "trial tracer $1/$i"
    sleep 1
    log "construction: SIGKILL tracer pid=$tp ($1 trial $i)"; kill -KILL "$tp"; wait "$tp" 2>/dev/null; disown_pid "$tp"
    sleep 1
    alive=""
    for c in /proc/[0-9]*; do
      # whole NUL-separated argv (read -d '' would stop at the first NUL and never see the marker).
      # Every process of the trial tree carries a marker in its argv: the `sh -c "... & wait"` parent
      # as well as both sleeps (rounds/OPUS-POST-VERDICT.md P5).
      mapfile -d '' -t A < "$c/cmdline" 2>/dev/null || continue
      case " ${A[*]} " in *" $m1 "*|*" $m2 "*|*"sleep $m1 &"*) ;; *) continue ;; esac
      s=$(awk '/^State:/{print $2}' "$c/status" 2>/dev/null); [ "$s" = Z ] || alive="$alive ${c#/proc/}"
    done
    printf '%s\t%s\t%s\t%s\n' "$1" "$i" "$(echo $alive | wc -w)" "${alive# }" >> exitkill-trials.tsv
    for a in $alive; do
      log "construction: SIGKILL surviving tracee pid=$a cmdline=$(tr '\0' ' ' < /proc/$a/cmdline 2>/dev/null | head -c 120)"
      kill -KILL "$a" 2>/dev/null
    done
  done
}

orphan_check() {   # any process left from this job's builds that lost its tracer but kept seccomp => FAIL hygiene
  local c n=0 t sc
  for c in /proc/[0-9]*; do
    t=$(awk '/^TracerPid:/{print $2}' "$c/status" 2>/dev/null); sc=$(awk '/^Seccomp:/{print $2}' "$c/status" 2>/dev/null)
    [ "$t" = 0 ] && [ "$sc" = 2 ] || continue
    case "$(readlink "$c/exe" 2>/dev/null)" in "$J"/*) n=$((n+1)); log "ORPHAN pid=${c#/proc/} exe=$(readlink "$c/exe")";; esac
  done
  if [ "$n" -eq 0 ]; then cell orphan-check ok ""; else cell orphan-check FAIL "$n orphans"; fi
}

mkdir -p bench
cp fast9_regress.c bench/fast9_regress.c
printf 'build\ttrial\tsurvivors\tpids\n' > exitkill-trials.tsv
printf 'build\tsigpipe_reset_lines_in_event_c\n' > source-sigpipe-reset.tsv
: > builds.sha256
watch_start
gate; build base 0
gate; build ek 1
# Build the regression with the GUEST's gcc, under the base copy (v2: Termux clang made a Bionic binary).
gate
run_cell "$TIMEOUT" env PROOT_LOADER="$J/build-base/out/libexec/loader" "$J/build-base/out/bin/proot-fast8" -0 -l \
  -r "$ROOTFS" -w / -b /proc -b /dev -b "$J/bench:/bench" \
  /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C gcc -O2 -Wall -o /bench/fast9_regress /bench/fast9_regress.c \
  > build-regress.log 2>&1 || die 6 "fast9_regress build in the guest failed (see build-regress.log)"
sha256sum bench/fast9_regress >> builds.sha256
for b in base ek; do gate; regress "$b"; done
trials base
trials ek
sleep 1; orphan_check
watch_stop
python3 - "$J" > exitkill-summary.txt <<'EOF'
import sys, re
J = sys.argv[1]
fz = open(f"{J}/FREEZE.md").read()
num = lambda k: float(re.search(rf"^{k}=([0-9.]+)", fz, re.M).group(1))
cells = dict(l.split("\t")[:2] for l in open(f"{J}/cells.tsv") if l.strip())
rows = [l.rstrip("\n").split("\t") for l in open(f"{J}/exitkill-trials.tsv")][1:]
surv = {b: [int(r[2]) for r in rows if r[0] == b] for b in ("base", "ek")}
print("regress:", {k: v for k, v in cells.items() if k.startswith("regress")})
print("survivors per trial:", surv)
print("source already resets SIGPIPE (recorded, not judged):", open(f"{J}/source-sigpipe-reset.tsv").read().split("\n")[1:3])
n = int(num("EK_TRIALS"))
if cells.get("orphan-check") != "ok":
    d4 = "INVALID (orphaned tracees from this job are still running: clean them up by pid, then a new attempt)"
elif cells.get("regress-base") != "ok":
    d4 = "INVALID (baseline copy fails fast9_regress: the harness, not the patches, is broken)"
elif any(len(surv[b]) < n for b in surv):
    d4 = "INVALID (missing trials)"
elif sum(1 for s in surv["base"] if s >= num("BASE_SURVIVORS_MIN")) < n:
    d4 = "INVALID (red control: baseline tracees did not survive a tracer SIGKILL in every trial)"
else:
    if cells.get("regress-ek") != "ok":
        d4 = "D4 ELIMINATED (patch 15 breaks fast9_regress)"
    elif max(surv["ek"]) > num("EK_SURVIVORS_MAX"):
        d4 = "D4 ELIMINATED (tracees survived a tracer SIGKILL with EXITKILL)"
    else:
        d4 = "D4 PASS (regress ok; 0 survivors in every EXITKILL trial; red control survived)"
print("VERDICT D4:", d4)
EOF
log "$(grep VERDICT exitkill-summary.txt | tr '\n' ' ')"
sha256sum ./*.tsv ./*.txt ./*.log builds.sha256 > sha256sums.txt
log "done"
