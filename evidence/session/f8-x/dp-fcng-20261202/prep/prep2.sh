#!/data/data/com.termux/files/usr/bin/bash
# DP-FCNG prep 2: extract Alpine into the job, install git + gcc (user: 「裝 git 和 gcc」) through arm A, pre-install acceptance.
set -u
J=/data/data/com.termux/files/home/f8x-dp-fcng-20261202-A1; cd "$J" || exit 9
mkdir -p rootfs work tmp rootfs/.l2s
echo "== extract"; tar -xzf alpine.tar.gz -C rootfs --no-same-owner 2> extract.err; echo "tar_rc=$? stderr_lines=$(wc -l < extract.err)"; cat rootfs/etc/alpine-release
printf 'nameserver 8.8.8.8\nnameserver 8.8.4.4\n' > rootfs/etc/resolv.conf
echo "== acceptance: B /bin/true"; ./run-B.sh /bin/true; echo "B_true_rc=$?"
echo "== acceptance: A /bin/true"; ./run-A.sh /bin/true; echo "A_true_rc=$?"
echo "== apk add git gcc musl-dev (arm A)"; ./run-A.sh /sbin/apk add --no-progress git gcc musl-dev > apk-add.log 2>&1; echo "apk_rc=$?"; tail -3 apk-add.log
./run-A.sh /sbin/apk info -v 2>/dev/null | sed -n '/^git-[0-9]/p;/^gcc-[0-9]/p;/^musl-dev-/p;/^musl-[0-9]/p;/^binutils-/p'
echo "l2s entries after apk: $(ls -A rootfs/.l2s | wc -l)"
for a in A B; do echo "== $a: git/gcc"; ./run-$a.sh /bin/sh -c 'git --version; cd /work && printf "int main(void){return 42;}\n" > t$$.c && gcc -o t$$ t$$.c && ./t$$; echo "rc=$?"; rm -f t$$ t$$.c'; done
echo "== done"
