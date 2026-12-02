#!/bin/sh
# dp-fcng-guest.sh <mode> — runs INSIDE the guest under either runtime (A = proot-fast8 copy, B = fake-chroot-ng).
# Prints KEY=VALUE lines only; OUT= is a content checksum that must be equal under A and B.
# Modes: compat, W2 (exec loop), W3 (stat walk), W4 (read), W5 (git, only if git exists in the rootfs).
set -u
LC_ALL=C; export LC_ALL
case "${1:-}" in
compat)
  # rc of the command itself (not of the formatting pipeline: the first version reported tr's rc, always 0)
  chk() { name=$1; shift; out=$("$@" 2>&1); rc=$?; out=$(printf '%s' "$out" | head -c 200 | tr '\n\t' '  '); echo "C_$name=rc$rc:$out"; }
  chk uname uname -sm
  chk id_u id -u
  chk sh_c sh -c 'echo ok'
  chk ls_root sh -c 'ls / | sort | tr "\n" " "'
  chk proc_self sh -c 'test -r /proc/self/status && echo readable'
  chk pipe sh -c 'seq 1 100000 | head -1; echo "ps=$?"'
  chk symlink sh -c 'cd /work && rm -f l1 && ln -s guest.sh l1 && readlink l1 && rm -f l1'
  chk rename sh -c 'cd /work && echo a > r1 && mv r1 r2 && cat r2 && rm -f r2'
  chk hardlink sh -c 'cd /work && echo a > h1 && ln h1 h2 && cat h2 && rm -f h1 h2'
  chk apt sh -c 'command -v apt >/dev/null && apt --version | head -1 || echo absent'
  chk git sh -c 'command -v git >/dev/null && git --version || echo absent'
  chk python3 sh -c 'command -v python3 >/dev/null && python3 -c "print(6*7)" || echo absent'
  chk node sh -c 'command -v node >/dev/null && node -e "console.log(6*7)" || echo absent'
  # chroot-ng's STATUS.md lists gcc, Go and cgo as verified on-device; check them when the rootfs has them
  chk gcc sh -c 'command -v gcc >/dev/null || { echo absent; exit 0; }; cd /work && printf "int main(void){return 42;}\n" > t.c && gcc -o t t.c && { ./t; echo "rc=$?"; }; rm -f t t.c'
  chk go sh -c 'command -v go >/dev/null && go version || echo absent'
  ;;
W2) i=0; while [ "$i" -lt 300 ]; do /bin/true; i=$((i+1)); done; echo "OUT=$i" ;;
W3) echo "OUT=$(find /usr 2>/dev/null | wc -l)" ;;   # no -xdev: the two runtimes may report device ids differently
W4) echo "OUT=$(find /usr/share -type f 2>/dev/null | sort | head -n 3000 | tr '\n' '\0' | xargs -0 cat 2>/dev/null | wc -c)" ;;
W5)
  if ! command -v git >/dev/null; then echo "OUT=nogit"; exit 0; fi
  d=/work/git-$$; rm -rf "$d"; mkdir -p "$d" && cd "$d" || exit 3
  g() { git -c core.createObject=rename -c user.name=f8x -c user.email=f8x@invalid -c init.defaultBranch=main "$@"; }
  g init -q . && i=0
  while [ "$i" -lt 200 ]; do echo "file $i" > "f$i"; i=$((i+1)); done
  g add -A && t=$(g write-tree)
  i=0; while [ "$i" -lt 20 ]; do g status --porcelain > /dev/null; i=$((i+1)); done
  cd /work && rm -rf "$d"
  echo "OUT=$t" ;;
*) echo "usage: $0 compat|W2|W3|W4|W5" >&2; exit 2 ;;
esac
