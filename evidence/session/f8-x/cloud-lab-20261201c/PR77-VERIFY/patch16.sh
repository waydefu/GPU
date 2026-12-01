# patch16.sh <termux-proot git dir> <GPU repo> — is upstream 6c8b9ad in tag v5.1.107.92, and what does patch 16 do there?
set -u; L=$1; G=$2; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
echo "tag v5.1.107.92 src/tracee/event.c sha256: $(git -C "$L" show v5.1.107.92:src/tracee/event.c | sha256sum | cut -d' ' -f1)"
echo "lines containing the reset:"; git -C "$L" show v5.1.107.92:src/tracee/event.c | grep -n 'signal(SIGPIPE, SIG_DFL);'
echo "is 6c8b9ad an ancestor of v5.1.107.92: $(git -C "$L" merge-base --is-ancestor 6c8b9ad v5.1.107.92 && echo yes || echo no)"
cd "$W"; git -C "$L" archive --prefix=s/ v5.1.107.92 | tar x; cd s
for p in 01 02 03 04 05 06 07 08 09- 09b 09c; do patch -p1 --forward --fuzz=0 --batch -s < "$(ls "$G"/core-src/f8-proot-fast/patches/${p}*.patch | head -1)" || echo "FAIL $p"; done
echo "== 16 on tag+01..09c, --batch (as deploy-proot-candidate.sh:117 and dp-exitkill v3):"
patch -p1 --fuzz=0 --batch --dry-run < "$G/evidence/session/f8-x/cloud-lab-20261201c/EXITKILL-V3/16-f8x-sigpipe-reset.patch"; echo "rc=$?"
echo "== same with --forward (dp-exitkill v4):"
patch -p1 --forward --fuzz=0 --batch --dry-run < "$G/evidence/session/f8-x/cloud-lab-20261201c/EXITKILL-V3/16-f8x-sigpipe-reset.patch"; echo "rc=$?"
patch -p1 --forward --fuzz=0 --batch -s < "$G/docs/f8-x-runtime-research-20261201/device-packs/15-f8x-exitkill.patch"; echo "15 applied (forward) rc=$?"
echo "== 16 on tag+01..09c+15, --batch:"
patch -p1 --fuzz=0 --batch --dry-run < "$G/evidence/session/f8-x/cloud-lab-20261201c/EXITKILL-V3/16-f8x-sigpipe-reset.patch"; echo "rc=$?"
