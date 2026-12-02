#!/bin/bash
# mk.sh <R> <proot> <loader> <scenario> <rounds> — build one DP-FCNG cloud dry-run job (CLOUD stand-ins only)
R=$1; P=$2; LD=$3; S=$4; N=$5; DP=/home/user/GPU/docs/f8-x-runtime-research-20261201/device-packs; J=$R/$S
mkdir -p $J/out8/bin $J/rootfs/{usr/bin,bin,lib,lib64,etc,proc,dev,work,tmp,root,.l2s} $J/fcng
cp $DP/{f8x-guard.sh,dp-fcng-run.sh,dp-fcng-guest.sh,dp-fcng-judge.py} $J/; cp $P $J/out8/bin/proot-fast8; cp /bin/true $J/fcng/fake-chroot-ng
sed -i 's#^\[ "$(sha256sum out8/bin/proot-fast8 | cut -d. . -f1)" = 4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660 \] \\#true \\#' $J/dp-fcng-run.sh
pr() { echo "env -i PATH=/usr/bin:/bin HOME=/root LC_ALL=C PROOT_LOADER=$LD PROOT_L2S_DIR=$J/rootfs/.l2s $J/out8/bin/proot-fast8 -0 --link2symlink -r $J/rootfs $1 -b /bin -b /lib -b /lib64 -b /etc -b /proc -b /dev -b $J/work:/work -w /work"; }
A="exec $(pr '-b /usr') \"\$@\""
case $S in
  aa) Bw="$A" ;;
  mismatch) Bw="exec $(pr '-b /usr/share:/usr') \"\$@\"" ;;
  compatred) Bw="exec $(pr '-b /usr') /bin/sh -c 'ulimit -f 0; exec \"\$@\"' sh \"\$@\"" ;;
  nested) A="exec env -i PATH=/usr/bin:/bin HOME=/root LC_ALL=C PROOT_LOADER=$LD PROOT_L2S_DIR=$J/rootfs/.l2s $J/out8/bin/proot-fast8 -0 --link2symlink -r / $(pr '-b /usr' | sed 's/^env -i [^ ]* [^ ]* [^ ]* [^ ]* [^ ]* //') \"\$@\""; Bw="exec $(pr '-b /usr') \"\$@\"" ;;
esac
printf '#!/bin/bash\n# CLOUD DRY RUN stand-in for run-A.sh (proot-fast8 copy%s)\n%s\n' "$([ $S = nested ] && echo ', nested inside itself: positive control')" "$A" > $J/run-A.sh
printf '#!/bin/bash\n# CLOUD DRY RUN stand-in for run-B.sh (scenario %s; on the phone this is fake-chroot-ng)\n%s\n' "$S" "$Bw" > $J/run-B.sh
chmod +x $J/run-A.sh $J/run-B.sh; diff -u $DP/dp-fcng-run.sh $J/dp-fcng-run.sh > $J/dryrun-runner.diff
cd $J && sed -e "s#^FCNG_BIN=.*#FCNG_BIN=fcng/fake-chroot-ng#" -e "s/^日期：/日期：2026-12-02（雲端乾跑 $S，替身，不是 fake-chroot-ng）/" -e "s/^FCNG_ROUNDS=6 /FCNG_ROUNDS=$N /" -e "s/^FCNG_ROUNDS_MIN=6 /FCNG_ROUNDS_MIN=$N /" -e '/^INPUT_SHA256=/d' $DP/dp-fcng-FREEZE.template.md > FREEZE.md
sha256sum dp-fcng-run.sh dp-fcng-guest.sh dp-fcng-judge.py f8x-guard.sh run-A.sh run-B.sh out8/bin/proot-fast8 fcng/fake-chroot-ng | sed 's/^/INPUT_SHA256=/' >> FREEZE.md
diff $DP/dp-fcng-FREEZE.template.md FREEZE.md > dry-overrides.txt; sha256sum FREEZE.md | cut -d' ' -f1 > ../$S.FREEZE.sha256
