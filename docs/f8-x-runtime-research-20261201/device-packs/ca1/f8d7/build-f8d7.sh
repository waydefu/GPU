#!/data/data/com.termux/files/usr/bin/bash
# build-f8d7.sh <out> <tracer-exe-allowlist>
# Release build of the Rust daemon f8d7 (ADR D1, option B2) plus a frozen 7-item check list (Fable gate G6),
# written to <out>.hardening.txt. Exits non-zero unless exactly 7 PASS and no FAIL (fail closed).
#   <tracer-exe-allowlist>  colon-separated ABSOLUTE, CANONICAL paths of the PRoot tracer executables allowed to
#                           call the daemon. On the phone use the value read with `readlink /proc/<TracerPid>/exe`.
# Optional env F8D_FP_DIR (fast-path P2 S1): an installed outfp-* directory, ABSOLUTE and CANONICAL, holding an
#   executable bin/proot-fp and libexec/loader; compiled in so a "T+fp" request runs that tracer. Unset or empty =
#   the daemon has no fp tracer (same behaviour as before P2).
# Needs cargo/rustc. The only crate (libc =0.2.191) is pinned with its checksum in Cargo.lock: run
# `cargo fetch --locked` once with network, then this script builds with --locked (no other download).
# Nothing is installed or started.
set -eu -o pipefail
OUT=${1:?out}; ALLOW=${2:?tracer exe allowlist}
CRATE="$(cd "$(dirname "$0")" && pwd)"
case "$ALLOW" in :*|*:|*::*) echo "empty allowlist entry: $ALLOW"; exit 2 ;; esac
IFS=: read -r -a E <<< "$ALLOW"
for e in "${E[@]}"; do
  case "$e" in /*) ;; *) echo "allowlist entry not absolute: $e"; exit 2 ;; esac
  [ -f "$e" ] && [ -x "$e" ] || { echo "allowlist entry is not an executable file here: $e"; exit 2; }
  [ "$(readlink -f "$e")" = "$e" ] || { echo "allowlist entry not canonical: $e (use: readlink -f)"; exit 2; }
done
FP=${F8D_FP_DIR:-}; unset F8D_FP_DIR   # never reaches cargo empty or unchecked
if [ -n "$FP" ]; then
  case "$FP" in /*) ;; *) echo "F8D_FP_DIR not absolute: $FP"; exit 2 ;; esac
  [ "$(readlink -f "$FP")" = "$FP" ] || { echo "F8D_FP_DIR not canonical: $FP (use: readlink -f)"; exit 2; }
  for f in bin/proot-fp libexec/loader; do
    [ -f "$FP/$f" ] && [ -x "$FP/$f" ] || { echo "F8D_FP_DIR has no executable $f: $FP"; exit 2; }
  done
fi
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$OUT.cargo-target}
( cd "$CRATE" && if [ -n "$FP" ]; then export F8D_FP_DIR="$FP"; fi; F8D_TRACER_EXE="$ALLOW" RUSTFLAGS="${RUSTFLAGS:-} -C link-arg=-Wl,-z,relro,-z,now" \
    cargo build --release --locked ) > "$OUT.build.log" 2>&1 || { cat "$OUT.build.log"; exit 4; }
cp "$CARGO_TARGET_DIR/release/f8d7" "$OUT"
RE=$(command -v readelf || command -v llvm-readelf || true)
[ -n "$RE" ] || { echo "no readelf/llvm-readelf: cannot verify, refusing"; exit 3; }
h=$("$RE" -hW "$OUT"); l=$("$RE" -lW "$OUT"); d=$("$RE" -dW "$OUT")
toml=$(cat "$CRATE/Cargo.toml"); lock=$(cat "$CRATE/Cargo.lock")
# G1: no `unsafe` outside src/sys.rs (comments excluded). The compiler also enforces it (forbid/deny).
unsafe_outside=$(grep -n '\bunsafe\b' "$CRATE"/src/*.rs | grep -v '^[^:]*/sys\.rs:' | grep -vE '^[^:]*:[0-9]+:\s*//' || true)
check() { if [ "$2" = 1 ]; then echo "PASS  $1"; else echo "FAIL  $1"; fi; }
{
  echo "f8d7 build check: $OUT"
  echo "rustc: $(rustc -V)"; echo "cargo: $(cargo -V)"
  echo "allowlist: $ALLOW"
  echo "fp_dir: ${FP:-none}"
  echo "sha256: $(sha256sum "$OUT" | cut -d' ' -f1)"
  echo "warnings: $(grep -c '^warning' "$OUT.build.log" || true)"
  check "PIE (ELF type DYN)"                  "$(grep -q 'DYN (' <<< "$h" && echo 1 || echo 0)"
  check "RELRO (GNU_RELRO segment)"           "$(grep -q 'GNU_RELRO' <<< "$l" && echo 1 || echo 0)"
  check "BIND_NOW (full RELRO)"               "$(grep -Eq 'BIND_NOW|FLAGS_1.*NOW' <<< "$d" && echo 1 || echo 0)"
  check "non-executable stack (GNU_STACK RW)" "$(grep 'GNU_STACK' <<< "$l" | grep -vq 'RWE' && echo 1 || echo 0)"
  check "release profile: panic=abort, overflow-checks" "$(grep -q '^panic = "abort"' <<< "$toml" && grep -q '^overflow-checks = true' <<< "$toml" && echo 1 || echo 0)"
  check "libc pinned =0.2.191 with checksum in Cargo.lock" "$(grep -q 'libc = { version = "=0.2.191"' <<< "$toml" && grep -A3 'name = "libc"' <<< "$lock" | grep -q '^checksum = ' && grep -A1 'name = "libc"' <<< "$lock" | grep -q 'version = "0.2.191"' && echo 1 || echo 0)"
  check "no unsafe outside src/sys.rs"        "$([ -z "$unsafe_outside" ] && echo 1 || echo 0)"
  [ -z "$unsafe_outside" ] || echo "unsafe outside sys.rs: $unsafe_outside"
} | tee "$OUT.hardening.txt"
[ "$(grep -c '^PASS' "$OUT.hardening.txt" || true)" = 7 ] && ! grep -q '^FAIL' "$OUT.hardening.txt" || { echo "build gate: FAIL"; exit 5; }
exit 0
