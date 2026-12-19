#!/bin/bash
# Offline test of f8-heavy: own lock dir and fake meminfo, never touches /tmp/f8-heavy.lock or real jobs.
#   H=/path/to/f8-heavy ./f8-heavy.test.sh
H=${H:?set H to the f8-heavy under test}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export F8_HEAVY_LOCK=$T/lock F8_HEAVY_MEMINFO=$T/mem F8_HEAVY_LOG=$T/log/queue.tsv
export F8_HEAVY_CI_ONLY=$T/none.tsv   # the machine's own CI-only table never reaches T1-T13
mem() { echo "MemAvailable: $(($1 * 1024)) kB" >"$T/mem"; }
fail=0
ok() { if [ "$2" = 1 ]; then echo "PASS $1 ($3)"; else echo "FAIL $1 ($3)"; fail=1; fi; }
yes1() { if "$@"; then echo 1; else echo 0; fi; }

mem 20000
s=$SECONDS; "$H" sleep 3 & "$H" sleep 3 & wait; d=$((SECONDS - s))
ok "T1 two jobs run side by side" "$(yes1 [ "$d" -le 5 ])" "elapsed ${d}s, want <=5"

s=$SECONDS; F8_HEAVY_SLOTS=1 "$H" sleep 3 & F8_HEAVY_SLOTS=1 "$H" sleep 3 & wait; d=$((SECONDS - s))
ok "T1-red one slot serialises them" "$(yes1 [ "$d" -ge 6 ])" "elapsed ${d}s, want >=6"

s=$SECONDS; "$H" sleep 3 & "$H" sleep 3 & "$H" sleep 3 & wait; d=$((SECONDS - s))
ok "T2 third job waits for a slot" "$(yes1 [ "$d" -ge 6 ])" "elapsed ${d}s, want >=6"

mem 2900; rm -f "$T/ran"
F8_HEAVY_WAIT=4 "$H" touch "$T/ran" 2>"$T/err"; rc=$?
ok "T3 low RAM refuses with 75" "$(yes1 [ "$rc" = 75 ])" "rc $rc"
ok "T3 refused command did not run" "$(yes1 [ ! -e "$T/ran" ])" "ran file absent"
ok "T3 message names the numbers" "$(yes1 grep -q 'MemAvailable 2900 MB < 3000 MB' "$T/err")" "$(cat "$T/err")"

mem 4000
F8_HEAVY_RAMP=6 "$H" sleep 10 & sleep 1
s=$SECONDS; F8_HEAVY_RAMP=6 "$H" true; d=$((SECONDS - s))
ok "T4 second job waits out the first one's ramp" "$(yes1 [ "$d" -ge 3 ])" "waited ${d}s, want >=3"
wait
F8_HEAVY_RAMP=0 "$H" sleep 4 & sleep 1
s=$SECONDS; F8_HEAVY_RAMP=0 "$H" true; d=$((SECONDS - s))
ok "T4-red no ramp, no wait" "$(yes1 [ "$d" -le 2 ])" "waited ${d}s, want <=2"
wait

mem 20000
"$H" sh -c 'exit 7'; rc=$?
ok "T5 exit code passes through" "$(yes1 [ "$rc" = 7 ])" "rc $rc"
ok "T5 info cleared after the job" "$(yes1 [ ! -s "$T/lock.info" ])" "lock.info empty"

mem 4400
F8_HEAVY_WAIT=1 "$H" echo playwright >/dev/null 2>&1; rc=$?
ok "T6 browser job needs 4500" "$(yes1 [ "$rc" = 75 ])" "rc $rc at 4400 MB"
out=$("$H" echo hi 2>&1); ok "T6 plain job runs at 4400" "$(yes1 [ "$out" = hi ])" "$out"
mem 4500
"$H" echo playwright >/dev/null 2>&1; rc=$?
ok "T6 browser job runs at 4500" "$(yes1 [ "$rc" = 0 ])" "rc $rc"
mem 2000
F8_HEAVY_NEED_MB=500 "$H" echo chromium >/dev/null 2>&1; rc=$?
ok "T6 explicit need overrides the class" "$(yes1 [ "$rc" = 0 ])" "rc $rc at 2000 MB with need 500"

mem 20000
flock "$T/lock" sleep 14 & sleep 1     # stands in for a queued instance of the one-slot version
s=$SECONDS; "$H" true; d=$((SECONDS - s))
ok "T7 old-version holder leaves slot 2 usable" "$(yes1 [ "$d" -le 2 ])" "waited ${d}s"
flock "$T/lock.2" sleep 12 & sleep 1
F8_HEAVY_WAIT=1 "$H" true 2>"$T/err"; rc=$?
ok "T7 both slots held refuses" "$(yes1 [ "$rc" = 75 ])" "rc $rc: $(cat "$T/err")"
wait

"$H" sh -c 'sleep 5 >/dev/null 2>&1 &'
ok "T8 leftover daemon holds no slot" "$(yes1 sh -c "flock -n '$T/lock' true && flock -n '$T/lock.2' true")" "both locks free"

"$H" >/dev/null 2>&1; rc=$?
ok "T9 no command is a usage error" "$(yes1 [ "$rc" = 2 ])" "rc $rc"
lines=$(wc -l <"$F8_HEAVY_LOG" 2>/dev/null || echo 0)
for h in --help -h; do
  out=$("$H" $h 2>&1); rc=$?
  ok "T9b $h prints the header and is not queued" "$(yes1 [ "$rc" = 0 ] && case $out in *"f8-heavy <cmd>"*) true;; *) false;; esac && [ "$(wc -l <"$F8_HEAVY_LOG" 2>/dev/null || echo 0)" = "$lines" ])" "rc $rc"
done

mem 4400; mkdir "$T/pkg"; cd "$T/pkg"
printf '{\n "scripts": {\n  "test:e2e": "playwright test",\n  "test": "vitest run"\n }\n}\n' >package.json
F8_HEAVY_WAIT=1 "$H" pnpm-stub run test:e2e >/dev/null 2>&1; rc=$?
ok "T10 package.json script that starts a browser needs 4500" "$(yes1 [ "$rc" = 75 ])" "rc $rc at 4400 MB"
out=$("$H" echo run test 2>&1); ok "T10-red script without a browser runs at 4400" "$(yes1 [ "$out" = "run test" ])" "$out"
echo 'const b = await chromium.launch()' >brand.mjs; echo 'console.log(1)' >plain.mjs
F8_HEAVY_WAIT=1 "$H" node brand.mjs >/dev/null 2>&1; rc=$?
ok "T11 script file that launches a browser needs 4500" "$(yes1 [ "$rc" = 75 ])" "rc $rc"
out=$("$H" echo plain.mjs 2>&1); ok "T11-red plain script file runs at 4400" "$(yes1 [ "$out" = plain.mjs ])" "$out"
out=$("$H" echo eslint brand.mjs 2>&1); ok "T13 lint target that mentions a browser runs at 4400" "$(yes1 [ "$out" = "eslint brand.mjs" ])" "$out"
F8_HEAVY_WAIT=1 "$H" ./brand.mjs >/dev/null 2>&1; rc=$?; ok "T13 script run as the program still needs 4500" "$(yes1 [ "$rc" = 75 ])" "rc $rc"
cd "$T"

: >"$F8_HEAVY_LOG"; mem 20000; "$H" true; mem 2900; F8_HEAVY_WAIT=1 "$H" true extra 2>/dev/null
ok "T12 log has the admitted line" "$(yes1 grep -qP '^\d+\tadmitted\t\d+\t1500\t20000\t\ttrue$' "$F8_HEAVY_LOG")" "$(sed -n 1p "$F8_HEAVY_LOG")"
ok "T12 log has the refused line with its reason" "$(yes1 grep -qP '^\d+\trefused\t\d+\t1500\t2900\tMemAvailable 2900 MB < 3000 MB.*\ttrue extra$' "$F8_HEAVY_LOG")" "$(sed -n 2p "$F8_HEAVY_LOG")"
mem 20000; F8_HEAVY_LOG=/proc/nope/x "$H" sh -c 'exit 3'; rc=$?
ok "T12 unwritable log does not stop the job" "$(yes1 [ "$rc" = 3 ])" "rc $rc"

# ---- CI-only: a whole run that CI does anyway is refused with 76 (2026-12-15) ----
mem 20000; unset F8_HEAVY_LOCAL F8_HEAVY_CI_FILES
ci="$T/ci-only.tsv"; export F8_HEAVY_CI_ONLY="$ci"
table() { printf '# <owner>/<repo> tokens\nother/repo\ttest:unit\nacme/shop\tverify test:rules test:unit=files vitest=files vitest.mjs=files playwright+test=files pytest=files\nacme/glob\t* verify' >"$ci"; }   # no final newline
table
REALGIT=$(command -v git); REALPY=$(command -v python3); OLDPATH=$PATH
mkdir -p "$T/bin" "$T/shim"   # stand-ins that only print their command line: nothing real is ever run
for p in pnpm npm npx yarn node vitest pytest playwright make; do printf '#!/bin/sh\necho "%s $*"\n' "$p" >"$T/bin/$p"; done
printf '#!/bin/sh\necho git >>"%s/calls"\nexec "%s" "$@"\n' "$T" "$REALGIT" >"$T/shim/git"
printf '#!/bin/sh\necho python3 >>"%s/calls"\nexec "%s" "$@"\n' "$T" "$REALPY" >"$T/shim/python3"
printf '#!/bin/sh\necho "ran $*"\n' >"$T/s.sh"; chmod +x "$T"/bin/* "$T"/shim/* "$T/s.sh"
PATH="$T/bin:$PATH"
mkrepo() { mkdir -p "$T/$1" && git -C "$T/$1" init -q && git -C "$T/$1" remote add origin "$2"; }
mkrepo listed https://github.com/acme/shop.git; mkrepo unlisted https://github.com/acme/blog.git
rc() { "$H" "$@" >/dev/null 2>&1; echo $?; }   # the exit code of f8-heavy <args>
is() { ok "$1" "$(yes1 [ "$2" = "$3" ])" "got $2, want $3"; }
L=$T/listed; cd "$L"; mkdir -p src/dir out "${F8_HEAVY_LOG%/*}"; : >"$F8_HEAVY_LOG"

out=$("$H" pnpm run test:unit 2>"$T/err"); r=$?
is "C1 a =files token with no test file is refused with 76" "$r" 76
is "C1 refused command did not run" "$out" ""
ok "C1 message names the token, the counts and the repository" "$(yes1 grep -q "'test:unit' with 0 test files and 0 directories or patterns named is a whole run that CI does for acme/shop" "$T/err")" "$(sed -n 1p "$T/err")"
ok "C1 message says what to do instead" "$(yes1 grep -q "instead name the test files you changed in this command" "$T/err")" "$(sed -n 2p "$T/err")"
ok "C1 message limits the override" "$(yes1 grep -q "never because CI is slow or the work is not pushed yet" "$T/err")" "$(sed -n 3p "$T/err")"
is "C1 the message is three lines" "$(wc -l <"$T/err")" 3
ok "C1 log has the ci-only line" "$(yes1 grep -qP '^\d+\tci-only\t\d+\t1500\t\ttest:unit in acme/shop, 0 test files, 0 directories or patterns\tpnpm run test:unit$' "$F8_HEAVY_LOG")" "$(tail -n 1 "$F8_HEAVY_LOG")"
is "C1-red the same command in a repository that is not listed runs" "$(cd "$T/unlisted" && "$H" pnpm run test:unit 2>&1)" "pnpm run test:unit"
is "C1-red outside a git repository it runs" "$(cd "$T" && "$H" pnpm run test:unit 2>&1)" "pnpm run test:unit"
is "C1-red without the table it runs" "$(F8_HEAVY_CI_ONLY="$T/none.tsv" "$H" pnpm run test:unit 2>&1)" "pnpm run test:unit"
is "C1-red a command that names no token runs" "$("$H" pnpm run build 2>&1)" "pnpm run build"

"$H" pnpm verify src/a.test.ts >/dev/null 2>"$T/err"; r=$?
is "C2 a whole-run token is refused even with a test file named" "$r" 76
ok "C2 its message says there is no targeted form" "$(yes1 grep -q "'verify' is a whole run that CI does for acme/shop and has no targeted form" "$T/err")" "$(sed -n 1p "$T/err")"
ok "C2 and points at the test runner, not at this command" "$(yes1 grep -q "with the test runner itself" "$T/err")" "$(sed -n 2p "$T/err")"
is "C2 another whole-run token with a test file" "$(rc pnpm test:rules tests/firestore/x.test.ts)" 76
is "C2 --help does not excuse a whole-run token" "$(rc pnpm verify --help)" 76
is "C2 a whole-run token wins over a =files token in one command" "$(rc pnpm test:unit src/a.test.ts verify)" 76
is "C2-red the same test file with a =files token runs" "$(rc pnpm test:unit src/a.test.ts)" 0

for f in a.test.ts b.spec.tsx c.test.mjs d.spec.js:12 e.test.cjs f.spec.jsx tests/test_e.py tests/test_e.py::T::m pkg/e_test.py; do
  is "C3 $f is a test file" "$(rc pnpm test:unit "$f")" 0
done
for f in src/x.ts latest.txt test.ts a.test.txt contest_x.py spec.js a.test.ts.bak; do
  is "C3-red $f is not a test file" "$(rc pnpm test:unit "$f")" 76
done
is "C3 five test files run" "$(rc pnpm test:unit a.test.ts b.test.ts c.test.ts d.test.ts e.test.ts)" 0
is "C3-red six test files are a group run" "$(rc pnpm test:unit a.test.ts b.test.ts c.test.ts d.test.ts e.test.ts f.test.ts)" 76
is "C3 F8_HEAVY_CI_FILES moves the limit" "$(F8_HEAVY_CI_FILES=6 rc pnpm test:unit a.test.ts b.test.ts c.test.ts d.test.ts e.test.ts f.test.ts)" 0

is "C4-red a directory next to a test file is a directory run" "$(rc npx vitest run src/dir src/a.test.ts)" 76
is "C4-red a directory after -- too" "$(rc pnpm test:unit -- src/dir src/a.test.ts)" 76
is "C4-red an absolute directory too" "$(rc pnpm test:unit "$L/src/dir" src/a.test.ts)" 76
is "C4-red a pattern is not a named file" "$(rc pnpm test:unit 'src/*.test.ts')" 76
is "C4-red nor with ?" "$(rc pnpm test:unit 'src/?.test.ts')" 76
is "C4 a directory that is an option's value does not count" "$(rc pnpm test:unit --output out src/a.test.ts)" 0
is "C4 a name that is no directory here does not count" "$(rc pnpm test:unit nosuchdir src/a.test.ts)" 0
is "C4-red an excluded test file is not a named one" "$(rc pnpm test:unit --exclude src/slow.test.ts)" 76
is "C4-red nor in the = form" "$(rc pnpm test:unit --exclude=src/slow.test.ts)" 76
is "C4-red nor after --ignore" "$(rc pytest --ignore tests/test_slow.py)" 76
is "C4-red nor after --deselect" "$(rc pytest --deselect tests/test_slow.py::T)" 76
is "C4-red nor after --grep-invert" "$(rc npx playwright test --grep-invert e2e/a.spec.ts)" 76
is "C4 an excluded file next to a named one" "$(rc pnpm test:unit --exclude src/slow.test.ts src/a.test.ts)" 0
is "C4-red a test file before the token is not its target" "$(rc pnpm src/a.test.ts test:unit)" 76
is "C4-red the bare runner is a whole run" "$(rc npx vitest)" 76
is "C4-red the runner with an option only" "$(rc npx vitest --run)" 76
is "C4-red the runner as the command, by basename" "$(rc node_modules/.bin/vitest run)" 76
is "C4-red the runner as a script of node" "$(rc node node_modules/vitest/vitest.mjs run src/dir)" 76
is "C4 the runner with one test file" "$(rc npx vitest run src/a.test.ts)" 0
for o in --version --help -h --list; do is "C4 $o is not a run" "$(rc npx vitest $o)" 0; done
is "C4 list right after the token is not a run" "$(rc npx vitest list)" 0
is "C4-red list further on is a name filter" "$(rc npx vitest run list)" 76
is "C4-red a+b token: runner then subcommand" "$(rc npx playwright test)" 76
is "C4-red a+b token as the command itself" "$(rc playwright test)" 76
is "C4-red a+b token: the runner by basename" "$(rc npx ./node_modules/.bin/playwright test)" 76
is "C4 a+b token: another subcommand runs" "$("$H" npx playwright install chromium 2>&1)" "npx playwright install chromium"
is "C4 a+b token with one spec file" "$(rc npx playwright test e2e/a.spec.ts)" 0
is "C4 the second half of an a+b token alone is not the token" "$(rc pnpm run test)" 0
is "C4 a longer script name is not the token" "$(rc pnpm run test:unit:watch)" 0
is "C4-red a token matches the basename of the command" "$(rc ./venv/bin/pytest)" 76
is "C4 python test file runs" "$(rc pytest tests/test_a.py)" 0
is "C4 a ? in an option's value is not a pattern" "$(rc npx vitest run src/a.test.ts -t 'is it sorted?')" 0
is "C4 a * in an option's value is not a pattern" "$(rc pnpm test:unit src/a.test.ts --coverage.include 'src/**')" 0
is "C4-red a pattern of test files behind an option still is one" "$(rc pnpm test:unit src/a.test.ts --run 'src/*.test.ts')" 76

is "C5 a package verb: the token is a package name" "$("$H" pnpm add -D vitest 2>&1)" "pnpm add -D vitest"
is "C5 update" "$(rc pnpm update vitest @vitest/coverage-v8)" 0
is "C5 up" "$(rc pnpm up vitest --latest)" 0
is "C5-red exec is not a package verb" "$(rc pnpm exec vitest)" 76
is "C5-red dlx downloads and runs: not a package verb" "$(rc pnpm dlx vitest run)" 76
mkdir -p up
is "C5-red after the token a directory named like a package verb is a directory" "$(rc pnpm test:unit src/a.test.ts up)" 76
is "C5-red corepack in front" "$(rc corepack pnpm exec vitest run src/dir)" 76
is "C5-red nice in front" "$(rc nice -n 10 pnpm verify)" 76
is "C5 a command that starts no run: echo" "$("$H" echo verify 2>&1)" verify
is "C5 a command that starts no run: grep" "$(rc grep -c verify "$ci")" 0
is "C5-red env in front" "$(rc env CI=1 pnpm verify)" 76
is "C5-red timeout in front" "$(rc timeout -k 5 60 pnpm verify)" 76
is "C5-red make starts runs too" "$(rc make verify)" 76

: >"$F8_HEAVY_LOG"
is "C6 F8_HEAVY_LOCAL runs it" "$(F8_HEAVY_LOCAL='CI is down' "$H" pnpm verify 2>&1)" "pnpm verify"
ok "C6 the override and its reason are logged" "$(yes1 grep -qP '^\d+\toverride\t\d+\t1500\t\tlocal: CI is down\tpnpm verify$' "$F8_HEAVY_LOG")" "$(sed -n 1p "$F8_HEAVY_LOG")"
ok "C6 then it is admitted as usual" "$(yes1 grep -qP '^\d+\tadmitted\t\d+\t1500\t20000\t\tpnpm verify$' "$F8_HEAVY_LOG")" "$(sed -n 2p "$F8_HEAVY_LOG")"
is "C6-red an empty F8_HEAVY_LOCAL is no override" "$(F8_HEAVY_LOCAL= rc pnpm verify)" 76

mem 100; s=$SECONDS; r=$(F8_HEAVY_WAIT=30 rc pnpm verify); d=$((SECONDS - s)); mem 20000
is "C7 refused before queueing (low RAM would wait 30 s and give 75)" "$r" 76
ok "C7 refused at once" "$(yes1 [ "$d" -le 3 ])" "took ${d}s"

for u in git@github.com:acme/shop.git ssh://git@github.com:22/acme/shop https://github.com/acme/shop/ /srv/git/acme/shop.git https://github.com/Acme/Shop.git; do
  git remote set-url origin "$u"; is "C8 remote spelled $u is acme/shop" "$(rc pnpm verify)" 76
done
git remote set-url origin https://github.com/acme/shop-fork.git
is "C8-red a repository whose name only starts the same is another repository" "$(rc pnpm verify)" 0
git remote set-url origin https://github.com/acme/shop.git
is "C8 a GIT_DIR from a hook does not pick another repository" "$(GIT_DIR="$T/unlisted/.git" rc pnpm verify)" 76

printf 'ACME/Shop verify   test:unit=files\n' >"$ci"
is "C9 spaces separate the fields, and the table's letter case does not matter" "$(rc pnpm verify)" 76
is "C9 and the tokens after them" "$(rc pnpm test:unit)" 76
printf 'acme/shop\tverify playwright+test=files\r\n' >"$ci"
is "C9 CRLF does not spoil the last token" "$(rc npx playwright test)" 76
is "C9 CRLF: the first token still works" "$(rc pnpm verify)" 76
printf '\xef\xbb\xbfacme/shop\tverify\n' >"$ci"
is "C9 a byte order mark does not hide the first line" "$(rc pnpm verify)" 76
table; mkrepo glob https://github.com/acme/glob.git; cd "$T/glob"; : >hi
is "C9 a '*' token is the character, not a pattern" "$("$H" pnpm hi 'a*b' 2>&1)" "pnpm hi a*b"
is "C9 the table's last line is read without a final newline" "$(rc pnpm verify)" 76
printf 'acme/glob\tverify' >"$ci"
is "C9 a table of one line without a final newline" "$(rc pnpm verify)" 76
table

cd "$T/unlisted"   # wrapped commands: the string's commands, each on its own, in the repository of its directory
is "C10 bash -c: the cd target is the repository" "$(rc bash -c "cd $L && pnpm verify")" 76
is "C10 -lc, and quotes inside the string" "$(rc bash -lc "cd '$L'; pnpm \"test:unit\"")" 76
is "C10 -ce" "$(rc bash -ce "cd $L && pnpm verify")" 76
is "C10 -o pipefail -c, with a pipe" "$(rc bash -o pipefail -c "cd $L && pnpm verify 2>&1 | tail -40")" 76
is "C10 env in front of bash" "$(rc env CI=1 bash -c "cd $L && pnpm verify")" 76
is "C10 timeout in front of bash" "$(rc timeout 60 bash -c "cd $L && pnpm verify")" 76
is "C10 sh -c" "$(rc sh -c "cd $L && pnpm verify")" 76
is "C10 a string of several lines" "$(rc bash -c "cd $L
pnpm verify")" 76
is "C10 a command substitution" "$(rc bash -c "cd $L && echo \$(pnpm verify)")" 76
is "C10 the last cd counts" "$(rc bash -c "cd /tmp && cd $L && pnpm verify")" 76
is "C10 a relative cd" "$(rc bash -c "cd $T && cd listed && pnpm verify")" 76
is "C10 cd with an option" "$(rc bash -c "cd -P $L && pnpm verify")" 76
is "C10 cd ~" "$(HOME="$T" rc bash -c 'cd ~/listed && pnpm verify')" 76
is "C10 a variable in the cd target" "$(R="$L" rc bash -c 'cd "$R" && pnpm verify')" 76
is "C10-red a pattern in the string is not a named file" "$(rc bash -c "cd $L && pnpm test:unit src/*.test.ts")" 76
is "C10-red a directory is looked up in the cd target" "$(rc bash -c "cd $L && pnpm test:unit src/dir src/a.test.ts")" 76
is "C10-red -h of another command excuses nothing" "$(rc bash -c "cd $L && echo -h && pnpm test:unit")" 76
is "C10-red --version of another command neither" "$(rc bash -c "cd $L && pnpm --version && pnpm test:unit")" 76
is "C10-red a test file named by a later command is not this run's" "$(rc bash -c "cd $L && pnpm test:unit; echo src/a.test.ts")" 76
is "C10-red nor one behind a pipe" "$(rc bash -c "cd $L && pnpm test:unit 2>&1 | grep -A20 list-cursor.test.ts")" 76
is "C10 a named test file, then another command with a directory" "$("$H" bash -c "cd $L && pnpm test:unit src/a.test.ts && pnpm exec eslint src" 2>&1)" "pnpm test:unit src/a.test.ts
pnpm exec eslint src"
is "C10 a token inside quoted text is not a command" "$("$H" bash -c "cd $L && pnpm build && echo 'fix verify step'" 2>&1)" "pnpm build
fix verify step"
is "C10 quoted text stays one word behind a launcher" "$("$H" bash -c "cd $L && node -e \"console.log('verify')\"" 2>&1)" "node -e console.log('verify')"
is "C10 a line continued with a backslash is one command" "$(rc bash -c "cd $L && pnpm test:unit \\
  src/a.test.ts")" 0
is "C10-red a group in braces" "$(rc bash -c "cd $L && { pnpm verify 2>&1 | tail -40; }")" 76
is "C10-red behind if" "$(rc bash -c "cd $L && if pnpm verify; then echo ok; fi")" 76
is "C10-red behind !" "$(rc bash -c "cd $L && ! pnpm verify")" 76
is "C10-red in a loop body" "$(rc bash -c "cd $L && while true; do pnpm verify; break; done")" 76
is "C10-red a shell inside the string" "$(rc bash -c "cd $L && bash -c 'pnpm verify'")" 76
is "C10 the cd of an inner shell does not move the outer one" "$(rc bash -c "bash -c 'cd $L'; pnpm verify")" 0
is "C10 pushd counts like cd" "$(rc bash -c "pushd $L && pnpm verify")" 76
is "C10 -C relative to the cd target" "$(rc bash -c "cd $T && pnpm -C listed verify")" 76
is "C10-red an unbalanced quote does not hide the run" "$(rc bash -c "cd $L && pnpm verify 'x")" 76
is "C10 -C names the repository" "$(rc pnpm -C "$L" verify)" 76
is "C10 --dir" "$(rc pnpm --dir "$L" verify)" 76
is "C10 --dir=" "$(rc pnpm --dir="$L" verify)" 76
is "C10 --prefix" "$(rc npm --prefix "$L" run verify)" 76
is "C10 --prefix=" "$(rc npm --prefix="$L" run verify)" 76
is "C10 --cwd" "$(rc yarn --cwd "$L" verify)" 76
is "C10 --cwd=" "$(rc yarn --cwd="$L" verify)" 76
is "C10 the directory given by -C is not a test target" "$(rc pnpm -C "$L" test:unit src/a.test.ts)" 0
cd "$L"
is "C10-red a cd target that is not listed wins over this directory" "$("$H" bash -c "cd $T/unlisted && pnpm verify" 2>&1)" "pnpm verify"
is "C10-red -C to a repository that is not listed" "$(rc pnpm -C "$T/unlisted" verify)" 0
is "C10-red a script file is not a -c string, and bash starts no run" "$("$H" bash "$T/s.sh" verify 2>&1)" "ran verify"

PATH="$T/shim:$PATH"; calls() { wc -l <"$T/calls" 2>/dev/null || echo 0; }
: >"$T/calls"; F8_HEAVY_CI_ONLY="$T/none.tsv" "$H" pnpm verify >/dev/null 2>&1
is "C11 without the table: no git and no python" "$(calls)" 0
: >"$T/calls"; "$H" pnpm run build >/dev/null 2>&1
is "C11 a command that names no token: no git and no python" "$(calls)" 0
: >"$T/calls"; "$H" echo verify >/dev/null 2>&1
is "C11 a token in a command that starts no run: python only, no git" "$(cat "$T/calls")" python3
: >"$T/calls"; rc pnpm verify >/dev/null
is "C11 a judged run: python, then git once" "$(tr '\n' ' ' <"$T/calls")" "python3 git "
printf '#!/bin/sh\nexit 3\n' >"$T/shim/python3"
out=$("$H" pnpm verify 2>"$T/err"); r=$?
is "C12 when the check cannot run the command runs as before" "$out" "pnpm verify"
ok "C12 and says so" "$(yes1 grep -q "the CI-only check could not run (python3 exit 3)" "$T/err")" "$(cat "$T/err")"
PATH=$OLDPATH; cd "$T"; export F8_HEAVY_CI_ONLY="$T/none.tsv"

# Usage record (2026-12-19): one line per finished job, next to the queue log.
U=$T/log/usage.tsv; col() { tail -1 "$U" 2>/dev/null | cut -f"$1"; }
export F8_HEAVY_SAMPLE=1; rm -f "$U"; mem 20000
"$H" sh -c "sleep 1; echo 'MemAvailable: $((12000 * 1024)) kB' >$T/mem; sleep 3; echo 'MemAvailable: $((15000 * 1024)) kB' >$T/mem; sleep 2"
is "U1 one usage line" "$(wc -l <"$U" 2>/dev/null)" 1
is "U1 MemAvailable at admission, lowest seen, drop" "$(col 5) $(col 6) $(col 7)" "20000 12000 8000"
is "U1 exit code, need, other busy slots, command" "$(col 2) $(col 4) $(col 8) $(col 9 | cut -c1-8)" "0 1500 0 sh -c sl"
ok "U1 seconds it ran" "$(yes1 [ "$(col 3)" -ge 5 ])" "$(col 3)s, want >=5"
mem 20000; "$H" sh -c 'exit 7'; r=$?
is "U2 the exit code is kept and recorded" "$r $(col 2)" "7 7"
is "U2-red a job that allocates nothing shows no drop" "$(col 7)" 0
s=$SECONDS; out=$(F8_HEAVY_SAMPLE=5 "$H" sh -c 'sleep 1; echo hi'); d=$((SECONDS - s))   # long enough for the sampler to be asleep
ok "U3 the sampler does not hold the caller's pipe" "$(yes1 [ "$out" = hi -a "$d" -le 3 ])" "'$out' in ${d}s, want hi in <=3"
is "U4 no sample file is left behind" "$(ls "$T"/lock*.min 2>/dev/null | wc -l)" 0
"$H" sleep 6 & sleep 2; "$H" true; wait
is "U5 a job admitted next to a running one says so" "$(tail -2 "$U" | head -1 | cut -f8,9)" "1	true"
n=$(wc -l <"$U"); out=$(F8_HEAVY_USAGE=$T/mem/usage.tsv "$H" echo still 2>&1); r=$?
is "U6 a usage file that cannot be written does not stop the job" "$r $out $(wc -l <"$U")" "0 still $n"
"$H" sleep 5 & sleep 1; timeout 2 "$H" sleep 4 & wait
ok "U7 a killed job leaves its .info behind (the premise)" "$(yes1 [ -s "$T/lock.2.info" -o -s "$T/lock.info" ])" "info: '$(cat "$T"/lock*.info 2>/dev/null)'"
"$H" true
is "U7 and the next job alone does not count it as a busy neighbour" "$(col 8)" 0
is "U7 the killed job's sample file does not pile up: at most one per slot" "$(yes1 [ "$(ls "$T"/lock*.min 2>/dev/null | wc -l)" -le 2 ])" 1
sleep 3
s=$SECONDS; out=$(timeout -s KILL 8 bash -c "trap '' TERM; exec \"$H\" echo ran" 2>&1); r=$?; d=$((SECONDS - s))
ok "U8 a caller that ignores TERM: the job still ends and frees the slot" "$(yes1 [ "$r" = 0 -a "$out" = ran -a "$d" -le 3 ])" "rc $r '$out' in ${d}s, want 0 ran in <=3"
s=$SECONDS; out=$( { F8_HEAVY_SAMPLE=5 "$H" sh -c 'sleep 1; echo viafd3 >&3' 3>&1 >/dev/null; } | cat ); d=$((SECONDS - s))
ok "U9 the sampler does not hold another fd of the caller either" "$(yes1 [ "$out" = viafd3 -a "$d" -le 3 ])" "'$out' in ${d}s, want viafd3 in <=3"
F8_HEAVY_SLOTS=1 F8_HEAVY_SAMPLE=4 "$H" sleep 30 & a=$!; sleep 1; kill -KILL $a 2>/dev/null; wait $a 2>/dev/null
mem 20000; F8_HEAVY_SLOTS=1 "$H" sh -c "sleep 1; echo 'MemAvailable: $((9000 * 1024)) kB' >$T/mem; sleep 5"
is "U10 the sampler of a killed job does not take the next job's lowest value" "$(col 6)" 9000
mem 20000; printf 'sleep 0.5 & sleep 0.5 & wait; echo src\n' >"$T/src.sh"
reap='import os,subprocess
subprocess.Popen(["sleep","0.5"])
try:
    while True: os.wait()
except ChildProcessError: print("reaped")'
u11() { # u11 NAME WANT ARGS... : a command that waits for every child of this shell still ends
  local name=$1 want=$2 s=$SECONDS out r; shift 2
  out=$(timeout -s KILL 8 "$H" "$@" 2>/dev/null); r=$?
  ok "U11 $name does not wait for the sampler" "$(yes1 [ "$r" = 0 -a "$out" = "$want" -a $((SECONDS - s)) -le 3 ])" "rc $r '$out', want 0 '$want' in <=3"
}
u11 wait "" wait; u11 eval ev eval 'sleep 0.5 & wait; echo ev'; u11 source src source "$T/src.sh"; u11 exec reaped exec python3 -c "$reap"
python3 - "$H" "$T" <<'PY'   # U12: f8-heavy killed but not reaped by its parent
import os, subprocess, sys, time
p = subprocess.Popen([sys.argv[1], "sleep", "2"], start_new_session=True); time.sleep(1); p.kill(); time.sleep(4)
def mine(pid):
    try: return open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[3] == str(p.pid)  # its session
    except OSError: return False
open(sys.argv[2] + "/left", "w").write(str(sum(mine(d) for d in os.listdir("/proc") if d.isdigit() and int(d) != p.pid)))
p.wait()
PY
is "U12 the sampler of a killed, unreaped f8-heavy ends" "$(cat "$T/left")" 0
unset F8_HEAVY_SAMPLE

echo "fail=$fail"; exit $fail
