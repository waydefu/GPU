#!/data/data/com.termux/files/usr/bin/bash
# build-f8d6.sh <out> <tracer-exe-allowlist> [host-env]
# ET-03 release build of f8d6 with hardening flags, then verifies the binary with readelf and writes
# <out>.hardening.txt. Exits non-zero if any check fails (fail closed: do not install a binary that fails).
#   <tracer-exe-allowlist>  colon-separated ABSOLUTE, CANONICAL paths (readlink -f) of the PRoot tracer
#                           executables allowed to call the daemon, e.g. the live out8/bin/proot-fast8.
#   [host-env]              host-side env binary (default: Termux's /data/data/com.termux/files/usr/bin/env)
# CC defaults to clang (Termux). Nothing is installed or started; this only builds and checks.
set -eu -o pipefail   # pipefail + the PASS count below: a truncated report must not exit 0 (PR #81 review)
OUT=${1:?out}; ALLOW=${2:?tracer exe allowlist}; HOSTENV=${3:-/data/data/com.termux/files/usr/bin/env}
CC=${CC:-clang}
SRC="$(cd "$(dirname "$0")" && pwd)/f8d6.c"
case "$HOSTENV" in /*) [ -x "$HOSTENV" ] || { echo "host env not executable: $HOSTENV"; exit 2; } ;; *) echo "host env not absolute: $HOSTENV"; exit 2 ;; esac
case "$ALLOW" in :*|*:|*::*) echo "empty allowlist entry: $ALLOW"; exit 2 ;; esac
IFS=: read -r -a E <<< "$ALLOW"
for e in "${E[@]}"; do
  case "$e" in /*) ;; *) echo "allowlist entry not absolute: $e"; exit 2 ;; esac
  [ -f "$e" ] && [ -x "$e" ] || { echo "allowlist entry is not an executable file here: $e"; exit 2; }
  [ "$(readlink -f "$e")" = "$e" ] || { echo "allowlist entry not canonical: $e (use: readlink -f)"; exit 2; }
done
FLAGS=(-O2 -Wall -Wextra -fstack-protector-strong -D_FORTIFY_SOURCE=2 -fPIE -pie -Wl,-z,relro,-z,now)
"$CC" "${FLAGS[@]}" -DF8D_HOST_ENV="\"$HOSTENV\"" -DF8D_TRACER_EXE="\"$ALLOW\"" -o "$OUT" "$SRC" 2> "$OUT.build.log" || { cat "$OUT.build.log"; exit 4; }
RE=$(command -v readelf || command -v llvm-readelf || true)
[ -n "$RE" ] || { echo "no readelf/llvm-readelf: cannot verify, refusing"; exit 3; }
h=$("$RE" -hW "$OUT"); l=$("$RE" -lW "$OUT"); d=$("$RE" -dW "$OUT"); s=$("$RE" -sW --dyn-syms "$OUT")
check() { if [ "$2" = 1 ]; then echo "PASS  $1"; else echo "FAIL  $1"; fi; }
{
  echo "f8d6 hardening check: $OUT"
  echo "cc: $("$CC" --version | head -n 1)"
  echo "flags: ${FLAGS[*]}"
  echo "allowlist: $ALLOW"
  echo "sha256: $(sha256sum "$OUT" | cut -d' ' -f1)"
  echo "warnings: $(grep -c 'warning:' "$OUT.build.log" || true)"
  check "PIE (ELF type DYN)"                 "$(grep -q 'DYN (' <<< "$h" && echo 1 || echo 0)"
  check "RELRO (GNU_RELRO segment)"          "$(grep -q 'GNU_RELRO' <<< "$l" && echo 1 || echo 0)"
  check "BIND_NOW (full RELRO)"              "$(grep -Eq 'BIND_NOW|FLAGS_1.*NOW' <<< "$d" && echo 1 || echo 0)"
  check "stack protector (__stack_chk_fail)" "$(grep -q '__stack_chk_fail' <<< "$s" && echo 1 || echo 0)"
  check "FORTIFY (__*_chk other than stack)" "$(grep -Eo '__[A-Za-z0-9_]+_chk\b' <<< "$s" | grep -vq '^__stack_chk' && echo 1 || echo 0)"
  check "non-executable stack (GNU_STACK RW)" "$(grep 'GNU_STACK' <<< "$l" | grep -vq 'RWE' && echo 1 || echo 0)"
  echo "fortified symbols: $(grep -Eo '__[A-Za-z0-9_]+_chk\b' <<< "$s" | grep -v '^__stack_chk' | sort -u | tr '\n' ' ')"
} | tee "$OUT.hardening.txt"
# Gate on the report itself: exactly 6 PASS lines and no FAIL line (a missing or truncated report fails closed).
[ "$(grep -c '^PASS' "$OUT.hardening.txt" || true)" = 6 ] && ! grep -q '^FAIL' "$OUT.hardening.txt" || { echo "hardening gate: FAIL"; exit 5; }
exit 0
