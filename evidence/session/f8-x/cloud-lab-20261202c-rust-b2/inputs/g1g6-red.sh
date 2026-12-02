#!/bin/bash
# g1g6-red.sh <crate dir> <work dir> <allowlist> — red controls for Fable gates G1 and G6 on COPIES of the crate.
# G1: an `unsafe {}` block added to each non-sys module must make the build fail (forbid/deny).
# G6: a copy with every guarded property broken must make build-f8d7.sh report 7 FAIL and exit 5.
CR=$1; W=$2; ALLOW=$3; rm -rf "$W"; mkdir -p "$W"
for m in proto ident daemon main; do
  cp -r "$CR" "$W/g1-$m"; rm -rf "$W/g1-$m/fuzz"
  f="$W/g1-$m/src/$m.rs"
  case $m in main) sed -i 's/^fn main() {$/fn main() { unsafe {}/' "$f" ;; *) printf '\n#[allow(dead_code)]\nfn red_g1() { unsafe {} }\n' >> "$f" ;; esac
  grep -q 'unsafe {}' "$f" || { echo "G1 $m: injection failed"; continue; }
  if (cd "$W/g1-$m" && F8D_TRACER_EXE="$ALLOW" CARGO_TARGET_DIR="$W/t-g1-$m" cargo build --release --locked > "$W/g1-$m.log" 2>&1); then
    echo "G1 $m: BUILT (red control did not turn red)"
  else
    echo "G1 $m: build failed as required: $(grep -m1 -oE 'usage of an .unsafe. block|unsafe_code.*' "$W/g1-$m.log" | head -1)"
  fi
done
cp -r "$CR" "$W/g6"; rm -rf "$W/g6/fuzz"
sed -i 's/^panic = "abort"/panic = "unwind"/; s/libc = { version = "=0.2.191"/libc = { version = "0.2"/' "$W/g6/Cargo.toml"
printf '\n#[allow(dead_code)]\nconst RED_G6: &str = "unsafe";\n' >> "$W/g6/src/proto.rs"
sed 's#RUSTFLAGS="${RUSTFLAGS:-} -C link-arg=-Wl,-z,relro,-z,now"#RUSTFLAGS="${RUSTFLAGS:-}"#' "$W/g6/build-f8d7.sh" > "$W/g6/build-red.sh"
RUSTFLAGS="-C relocation-model=static -C link-arg=-no-pie -C link-arg=-Wl,-z,norelro -C link-arg=-Wl,-z,lazy -C link-arg=-Wl,-z,execstack" \
  CARGO_TARGET_DIR="$W/t-g6" bash "$W/g6/build-red.sh" "$W/f8d7-red" "$ALLOW" > "$W/g6.out" 2>&1; rc=$?
echo "G6 red build-check rc=$rc FAIL lines=$(grep -c '^FAIL' "$W/g6.out") PASS lines=$(grep -c '^PASS' "$W/g6.out")"
grep -E '^(PASS|FAIL)' "$W/g6.out"
