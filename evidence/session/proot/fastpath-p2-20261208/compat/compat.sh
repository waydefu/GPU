#!/bin/bash
# P2 compatibility list (design §3 "相容性"): each item runs through the candidate f8-offload under the integration
# test daemon, in arm A (fp on, no bash-enabled) and arm B (bash-enabled), order A B A, each in a freshly built work
# dir at the same path. Compared: stdout+stderr, rc, and a manifest of the files the item left (sha256 of content;
# volatile files named per item are left out). A1 != A2 -> item unstable (reported, not judged). Stable and B != A -> FAIL.
# env: OFF (candidate f8-offload), RUN (F8D7_RUN), CLIENT (f8c6), FPDIR (fp install dir). Output in $OUT.
set -u
: "${OFF:?}" "${RUN:?}" "${CLIENT:?}" "${FPDIR:?}"
OUT=${OUT:-/tmp/claude-0/s/976370437709/scratchpad/compat/out}; W=/root/p2-compat/w
mkdir -p "$OUT" && rm -rf /root/p2-compat && mkdir -p /root/p2-compat || exit 2
C=/root/p2-compat/cfg; mkdir -p "$C/d7" "$C/fpA" "$C/fpB"; touch "$C/d7/enabled"
echo "$FPDIR" > "$C/fpA/enabled"; echo "$FPDIR" > "$C/fpB/enabled"; touch "$C/fpB/bash-enabled"
TB=/data/data/com.termux/files/usr/bin
G='export GIT_AUTHOR_DATE=@1700000000 GIT_COMMITTER_DATE=@1700000000 GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t;'

setup() {  # $1 item: fresh work dir at $W
  rm -rf "$W"; mkdir -p "$W/d/sub"; cd "$W" || exit 2
  printf 'foo one\nbar\n' > d/a.txt; printf 'x foo\n' > d/sub/b.txt; printf 'none\n' > d/c.md
  case $1 in
    git) (eval "$G"; git init -q -b main repo && cd repo && echo a > a && echo wt2/ > .gitignore && git add -A && git commit -qm m1) ;;
    pnpm) mkdir dep; echo '{"name":"dep","version":"1.0.0","main":"index.js"}' > dep/package.json; echo 'module.exports=42' > dep/index.js
          echo '{"name":"p","version":"1.0.0","dependencies":{"dep":"file:./dep"}}' > package.json ;;
    cargo) mkdir -p cr/src; printf '[package]\nname = "cr"\nversion = "0.1.0"\nedition = "2021"\n' > cr/Cargo.toml
           echo 'fn main() { println!("{}", (1..=10).sum::<u32>()); }' > cr/src/main.rs ;;
    make) printf 'out.txt: in.txt\n\ttr a-z A-Z < in.txt > out.txt\n' > Makefile; echo hello > in.txt ;;
  esac
}
declare -A CMD VOL
CMD[git]="$G cd repo && git status --porcelain && echo x >> a && git commit -qam m2 && git checkout -q -b br && git worktree add -q wt2 main 2>&1; git log --all --format='%H %s' | sort; git -C wt2 status --porcelain; git worktree list | sed 's/ .*//' | wc -l"
VOL[git]='/\.git/'
CMD[rg]="rg -n --sort path foo d"
CMD[grep]="grep -rn foo d | sort"
CMD[find]="find d -name '*.txt' | sort"
CMD[python3]="python3 -c 'import json,os,sqlite3,hashlib,subprocess; open(\"p.out\",\"w\").write(json.dumps(sorted(os.listdir(\"d\")))); print(subprocess.run([\"ls\",\"d\"],capture_output=True,text=True).stdout)'; cat p.out"
CMD[node]="node -e 'const fs=require(\"fs\");fs.writeFileSync(\"n.out\",JSON.stringify(fs.readdirSync(\"d\").sort()));console.log(require(\"child_process\").execSync(\"ls d\").toString())'; cat n.out; npm --version"
CMD[pnpm]="pnpm install --offline --store-dir ./.pnpm-store --reporter=silent 2>&1; echo rc=\$?; node -e 'console.log(require(\"dep\"))'; cat pnpm-lock.yaml"
VOL[pnpm]='/\.pnpm-store/|/node_modules/\.pnpm-workspace-state-v1\.json$|/node_modules/\.modules\.yaml$|/node_modules/\.pnpm/lock\.yaml$'
CMD[cargo]="cd cr && CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER=$TB/clang CARGO_TARGET_DIR=../target cargo build --offline -q 2>&1; echo rc=\$?; ../target/debug/cr"
VOL[cargo]='/target/|/Cargo\.lock$'
CMD[make]="make -s && cat out.txt"
CMD[tarzstd]="tar --sort=name --mtime=@0 --owner=0 --group=0 -cf - d | zstd -q -19 > d.tar.zst && zstd -dc d.tar.zst | tar -tvf -"
CMD[apt]="apt list --installed 2>/dev/null | sha256sum"
CMD[bionic]="$TB/adb version | head -1; $TB/termux-info >/dev/null 2>&1; echo info=\$?; $TB/ls d"
CMD[termuxbgrun]="termux-bg-run --help 2>&1 | head -5"
CMD[probe]="grep -c libf8fp /proc/self/maps; printenv LD_PRELOAD | grep -c libf8fp"
VOL[probe]='.'

manifest() { cd "$W" && find . \( -type f -o -type l \) -print | sort | grep -Ev "${VOL[$1]:-^$}" | while IFS= read -r f; do
  if [ -L "$f" ]; then echo "L $f -> $(readlink "$f")"; else echo "F $f $(sha256sum < "$f" | cut -c1-16)"; fi; done; }
runone() {  # item arm tag
  setup "$1"; local fpc=$C/fpA; [ "$2" = B ] && fpc=$C/fpB
  env -u CLAUDE_PROJECT_DIR -u F8_NO_OFFLOAD F8D7_RUN="$RUN" F8D7_CONF="$C/d7" F8D7_CLIENT="$CLIENT" F8D7_SELF="$OFF" F8FP_CONF="$fpc" \
    timeout 600 "$OFF" "cd $W && ${CMD[$1]}" > "$OUT/$1.$3.out" 2>&1; echo "rc=$?" >> "$OUT/$1.$3.out"
  manifest "$1" > "$OUT/$1.$3.man"
}
fail=0
for it in ${ITEMS:-probe git rg grep find python3 node pnpm cargo make tarzstd apt bionic termuxbgrun}; do
  runone "$it" A A1; runone "$it" B B; runone "$it" A A2
  a="$OUT/$it.A1" b="$OUT/$it.B" a2="$OUT/$it.A2"
  if [ "$it" = probe ]; then v="probe A=$(head -2 "$a.out" | tr '\n' ,) B=$(head -2 "$b.out" | tr '\n' ,)"
  elif ! cmp -s "$a.out" "$a2.out" || ! cmp -s "$a.man" "$a2.man"; then v="UNSTABLE $it (A1 != A2; not judged)"
  elif cmp -s "$a.out" "$b.out" && cmp -s "$a.man" "$b.man"; then v="SAME $it"
  else v="FAIL $it"; fail=1; fi
  echo "$v $(tail -1 "$b.out")" | tee -a "$OUT/summary.txt"
done
echo "not-under-proot-fp log lines: $(grep -c 'not under proot-fp' "$C/fpB/log" 2>/dev/null || echo 0)" | tee -a "$OUT/summary.txt"
rm -rf /root/p2-compat; exit $fail
