#!/data/data/com.termux/files/usr/bin/bash
# DP-FCNG prep 3 (before FREEZE, before any timed data): apk ran under arm A, so its hardlinks are PRoot link2symlink
# entries = symlinks to ABSOLUTE host paths in <rootfs>/.l2s. chroot-ng resolves absolute link targets inside the guest
# root, so under B they dangle (prep2: gcc "not found"). Make the rootfs runtime-neutral: replace each such symlink by a
# regular-file copy of its target (names, modes, contents unchanged; only the shared-inode property is lost), then empty .l2s.
set -u
J=/data/data/com.termux/files/home/f8x-dp-fcng-20261202-A1; cd "$J" || exit 9
n=0; : > l2s-converted.txt
while IFS= read -r -d '' f; do t=$(readlink "$f"); case "$t" in "$J/rootfs/.l2s/"*) ;; *) continue;; esac
  [ -f "$t" ] || { echo "MISSING target $t for $f"; exit 4; }
  cp -p "$t" "$f.l2scp" && mv -f "$f.l2scp" "$f" && n=$((n+1)) && echo "${f#$J/rootfs} <- ${t#$J/rootfs}" >> l2s-converted.txt
done < <(find rootfs -type l -print0)
echo "converted=$n"
left=$(find rootfs -type l -lname "$J/rootfs/.l2s/*" | wc -l); echo "proot-l2s symlinks left=$left"
ls -A rootfs/.l2s > l2s-store-before-clean.txt; rm -f rootfs/.l2s/.l2s.*; echo "l2s store now: $(ls -A rootfs/.l2s | wc -l) entries"
for a in A B; do echo "== $a: git/gcc"; ./run-$a.sh /bin/sh -c 'git --version; cd /work && printf "int main(void){return 42;}\n" > t$$.c && gcc -o t$$ t$$.c && ./t$$; echo "rc=$?"; rm -f t$$ t$$.c'; done
