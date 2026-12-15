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
ok "T12 log has the admitted line" "$(yes1 grep -qP '^\d+\tadmitted\t0\t1500\t20000\t\ttrue$' "$F8_HEAVY_LOG")" "$(sed -n 1p "$F8_HEAVY_LOG")"
ok "T12 log has the refused line with its reason" "$(yes1 grep -qP '^\d+\trefused\t\d+\t1500\t2900\tMemAvailable 2900 MB < 3000 MB.*\ttrue extra$' "$F8_HEAVY_LOG")" "$(sed -n 2p "$F8_HEAVY_LOG")"
mem 20000; F8_HEAVY_LOG=/proc/nope/x "$H" sh -c 'exit 3'; rc=$?
ok "T12 unwritable log does not stop the job" "$(yes1 [ "$rc" = 3 ])" "rc $rc"

# ---- CI-only: a whole run that CI does anyway is refused with 76 (2026-12-15) ----
mem 20000; unset F8_HEAVY_LOCAL F8_HEAVY_CI_FILES
ci="$T/ci-only.tsv"; export F8_HEAVY_CI_ONLY="$ci"
table() { printf '# <owner>/<repo> tokens\nother/repo\ttest:unit\nacme/shop\tverify test:rules test:unit=files vitest=files playwright+test=files pytest=files\nacme/glob\t* verify' >"$ci"; }   # no final newline
table
mkrepo() { mkdir -p "$T/$1" && git -C "$T/$1" init -q && git -C "$T/$1" remote add origin "$2"; }
mkrepo listed https://github.com/acme/shop.git; mkrepo unlisted https://github.com/acme/blog.git
rc() { "$H" "$@" >/dev/null 2>&1; echo $?; }   # the exit code of f8-heavy <args>
is() { ok "$1" "$(yes1 [ "$2" = "$3" ])" "got $2, want $3"; }
cd "$T/listed"; mkdir -p src/dir out; : >"$F8_HEAVY_LOG"

out=$("$H" echo run test:unit 2>"$T/err"); r=$?
is "C1 a =files token with no test file is refused with 76" "$r" 76
is "C1 refused command did not run" "$out" ""
ok "C1 message names the token, the counts and the repository" "$(yes1 grep -q "'test:unit' with 0 test files and 0 directories named is a whole run that CI does for acme/shop" "$T/err")" "$(sed -n 1p "$T/err")"
ok "C1 message says what to do instead" "$(yes1 grep -q "instead name the test files you changed in this command" "$T/err")" "$(sed -n 2p "$T/err")"
ok "C1 message limits the override" "$(yes1 grep -q "never because CI is slow or the work is not pushed yet" "$T/err")" "$(sed -n 3p "$T/err")"
ok "C1 log has the ci-only line" "$(yes1 grep -qP '^\d+\tci-only\t\d+\t1500\t\ttest:unit in acme/shop, 0 test files, 0 directories\techo run test:unit$' "$F8_HEAVY_LOG")" "$(tail -n 1 "$F8_HEAVY_LOG")"
is "C1-red the same command in a repository that is not listed runs" "$(cd "$T/unlisted" && "$H" echo run test:unit 2>&1)" "run test:unit"
is "C1-red outside a git repository it runs" "$(cd "$T" && "$H" echo run test:unit 2>&1)" "run test:unit"
is "C1-red without the table it runs" "$(F8_HEAVY_CI_ONLY="$T/none.tsv" "$H" echo run test:unit 2>&1)" "run test:unit"
is "C1-red a command that names no token runs" "$("$H" echo run build 2>&1)" "run build"

"$H" echo verify src/a.test.ts >/dev/null 2>"$T/err"; r=$?
is "C2 a whole-run token is refused even with a test file named" "$r" 76
ok "C2 its message says there is no targeted form" "$(yes1 grep -q "'verify' is a whole run that CI does for acme/shop and has no targeted form" "$T/err")" "$(sed -n 1p "$T/err")"
ok "C2 and points at the test runner, not at this command" "$(yes1 grep -q "with the test runner itself" "$T/err")" "$(sed -n 2p "$T/err")"
is "C2 another whole-run token with a test file" "$(rc echo test:rules tests/firestore/x.test.ts)" 76
is "C2 --help does not excuse a whole-run token" "$(rc echo verify --help)" 76
is "C2-red the same test file with a =files token runs" "$(rc echo test:unit src/a.test.ts)" 0

for f in a.test.ts b.spec.tsx c.test.mjs d.spec.js:12 e.test.cjs f.spec.jsx tests/test_e.py tests/test_e.py::T::m pkg/e_test.py; do
  is "C3 $f is a test file" "$(rc echo test:unit "$f")" 0
done
for f in src/x.ts latest.txt test.ts a.test.txt contest_x.py spec.js a.test.ts.bak; do
  is "C3-red $f is not a test file" "$(rc echo test:unit "$f")" 76
done
is "C3 five test files run" "$(rc echo test:unit a.test.ts b.test.ts c.test.ts d.test.ts e.test.ts)" 0
is "C3-red six test files are a group run" "$(rc echo test:unit a.test.ts b.test.ts c.test.ts d.test.ts e.test.ts f.test.ts)" 76
is "C3 F8_HEAVY_CI_FILES moves the limit" "$(F8_HEAVY_CI_FILES=6 rc echo test:unit a.test.ts b.test.ts c.test.ts d.test.ts e.test.ts f.test.ts)" 0

is "C4-red a directory next to a test file is a directory run" "$(rc echo npx vitest run src/dir src/a.test.ts)" 76
is "C4-red a directory after -- too" "$(rc echo test:unit -- src/dir src/a.test.ts)" 76
is "C4-red an absolute directory too" "$(rc echo test:unit "$T/listed/src/dir" src/a.test.ts)" 76
is "C4 a directory that is an option's value does not count" "$(rc echo test:unit --output out src/a.test.ts)" 0
is "C4 a name that is no directory here does not count" "$(rc echo test:unit nosuchdir src/a.test.ts)" 0
is "C4-red an excluded test file is not a named one" "$(rc echo test:unit --exclude src/slow.test.ts)" 76
is "C4-red nor in the = form" "$(rc echo test:unit --exclude=src/slow.test.ts)" 76
is "C4 an excluded file next to a named one" "$(rc echo test:unit --exclude src/slow.test.ts src/a.test.ts)" 0
is "C4-red a test file before the token is not its target" "$(rc echo src/a.test.ts test:unit)" 76
is "C4-red the bare runner is a whole run" "$(rc echo npx vitest)" 76
is "C4-red the runner with an option only" "$(rc echo npx vitest --run)" 76
is "C4-red the runner by basename" "$(rc echo node_modules/.bin/vitest run)" 76
is "C4 the runner with one test file" "$(rc echo npx vitest run src/a.test.ts)" 0
is "C4 --version is not a run" "$(rc echo npx vitest --version)" 0
is "C4-red a+b token: runner then subcommand" "$(rc echo npx playwright test)" 76
is "C4 a+b token: another subcommand runs" "$("$H" echo npx playwright install chromium 2>&1)" "npx playwright install chromium"
is "C4 a+b token with one spec file" "$(rc echo npx playwright test e2e/a.spec.ts)" 0
is "C4 the second half of an a+b token alone is not the token" "$(rc echo run test)" 0
is "C4 a longer script name is not the token" "$(rc echo run test:unit:watch)" 0
is "C4-red a token matches the basename of a path" "$(rc echo ./venv/bin/pytest)" 76
is "C4 python test file runs" "$(rc echo pytest tests/test_a.py)" 0

: >"$F8_HEAVY_LOG"
is "C5 F8_HEAVY_LOCAL runs it" "$(F8_HEAVY_LOCAL='CI is down' "$H" echo verify 2>&1)" verify
ok "C5 the override and its reason are logged" "$(yes1 grep -qP '^\d+\toverride\t\d+\t1500\t\tlocal: CI is down\techo verify$' "$F8_HEAVY_LOG")" "$(sed -n 1p "$F8_HEAVY_LOG")"
ok "C5 then it is admitted as usual" "$(yes1 grep -qP '^\d+\tadmitted\t\d+\t1500\t20000\t\techo verify$' "$F8_HEAVY_LOG")" "$(sed -n 2p "$F8_HEAVY_LOG")"
is "C5-red an empty F8_HEAVY_LOCAL is no override" "$(F8_HEAVY_LOCAL= rc echo verify)" 76

mem 100; s=$SECONDS; r=$(F8_HEAVY_WAIT=30 rc echo verify); d=$((SECONDS - s)); mem 20000
is "C6 refused before queueing (low RAM would wait 30 s and give 75)" "$r" 76
ok "C6 refused at once" "$(yes1 [ "$d" -le 3 ])" "took ${d}s"

for u in git@github.com:acme/shop.git ssh://git@github.com/acme/shop https://github.com/acme/shop/ /srv/git/acme/shop.git https://github.com/Acme/Shop.git; do
  git remote set-url origin "$u"; is "C7 remote spelled $u is acme/shop" "$(rc echo verify)" 76
done
git remote set-url origin https://github.com/acme/shop-fork.git
is "C7-red a repository whose name only starts the same is another repository" "$(rc echo verify)" 0
git remote set-url origin https://github.com/acme/shop.git

printf 'acme/shop verify   test:unit=files\n' >"$ci"
is "C8 spaces instead of a tab still separate the fields" "$(rc echo verify)" 76
is "C8 and the tokens after them" "$(rc echo test:unit)" 76
printf 'acme/shop\tverify playwright+test=files\r\n' >"$ci"
is "C8 CRLF does not spoil the last token" "$(rc echo npx playwright test)" 76
is "C8 CRLF: the first token still works" "$(rc echo verify)" 76
table; mkrepo glob https://github.com/acme/glob.git; cd "$T/glob"; : >hi
is "C8 a '*' token is not expanded to the files here" "$("$H" echo hi 2>&1)" hi
is "C8 the table's last line is read without a final newline" "$(rc echo verify)" 76

cd "$T/unlisted"
is "C9 bash -c: the repository is the cd target, the words are the string's" "$(rc bash -c "cd $T/listed && echo verify")" 76
is "C9 bash -lc and quotes inside the string" "$(rc bash -lc "cd '$T/listed'; echo \"test:unit\"")" 76
is "C9 a later command in the string counts" "$(rc bash -c "cd $T/listed && echo test:unit src/a.test.ts && echo verify")" 76
is "C9 a string of several lines" "$(rc bash -c "cd $T/listed
echo verify")" 76
is "C9 bash -c with a named test file runs" "$("$H" bash -c "cd $T/listed && echo test:unit src/a.test.ts" 2>&1)" "test:unit src/a.test.ts"
is "C9 -C names the repository" "$(rc echo pnpm -C "$T/listed" verify)" 76
is "C9 --dir= names the repository" "$(rc echo pnpm --dir="$T/listed" verify)" 76
is "C9 a directory given by -C is not a test target" "$(rc echo pnpm -C "$T/listed" test:unit src/a.test.ts)" 0
cd "$T/listed"
is "C9-red a cd target that is not listed wins over this directory" "$("$H" bash -c "cd $T/unlisted && echo verify" 2>&1)" verify
is "C9-red -C to a repository that is not listed" "$(rc echo pnpm -C "$T/unlisted" verify)" 0
cd "$T"; export F8_HEAVY_CI_ONLY="$T/none.tsv"

echo "fail=$fail"; exit $fail
