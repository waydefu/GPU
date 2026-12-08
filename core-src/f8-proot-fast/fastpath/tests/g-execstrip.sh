#!/bin/bash
# g-execstrip.sh — acceptance of patch 17 (proot-fp drops libf8fp.so from LD_PRELOAD when the new program does not run
# under glibc's ld.so). Run from inside the proot guest, without arguments: builds the fixtures under
# $F8FP_BUILD_DIR/execstrip (default ~/build/proot-fastpath-p2), starts one proot-fp instance from that build and one
# from ~/build/proot-fastpath/out (no patch 17: red control, only read and run) through termux-bg-run, and compares what
# each target sees. A third instance from $F8FP_EXECSTRIP_V1 (default ~/build/proot-fastpath-p17v1: build-fp.sh with the
# first patch 17, 9c576c5) is the red control of its two fixes: NULL envp (it failed with EFAULT) and a 128 KiB
# variable that is not LD_PRELOAD (ENOMEM). Exits 1 on any unexpected result. `--guest <fixture dir> <result file>` is
# the part run inside them.
set -u
TX=/data/data/com.termux/files/usr/bin

if [ "${1:-}" = --guest ]; then
	FX=$2; F8=$FX/libf8fp.so; DUM=$FX/libdummy.so
	exec > "$3" 2>&1
	T=$(awk '/^TracerPid:/ {print $2}' /proc/self/status); echo "tracer $(readlink /proc/$T/exe)"
	# one line per case: <set>/<target> rc=<rc> <LD_PRELOAD=... | unset | -> [big=<length of BIG=...>] [LINKERR] [execve: <error>]
	run() {
		local name=$1 pl=$2 out rc v; shift 2
		out=$(LD_PRELOAD="$pl" "$@" 2>&1 | tr '\0' '\n'; exit "${PIPESTATUS[0]}"); rc=$?
		case $name in */bionic-ls) v=- ;; *) v=$(printf '%s\n' "$out" | grep -a -m1 '^LD_PRELOAD=' || echo unset) ;; esac
		printf '%s rc=%s %s%s%s\n' "$name" "$rc" "$v" "$(printf '%s\n' "$out" | awk '/^BIG=/ {printf " big=%d", length($0); exit}')" \
			"$(grep -q 'CANNOT LINK' <<<"$out" && echo ' LINKERR')$(grep -a -m1 '^execve: ' <<<"$out" | sed 's/^/ /')"
	}
	for set in A:"$F8:$DUM" B:"$DUM" C:"$F8" D:"$DUM $F8"; do
		s=${set%%:*} pl=${set#?:}
		run "$s/glibc-env" "$pl" /usr/bin/env
		run "$s/glibc-python" "$pl" python3 -c 'import os; "LD_PRELOAD" in os.environ and print("LD_PRELOAD=" + os.environ["LD_PRELOAD"])'
		run "$s/bionic-env" "$pl" $TX/env
		run "$s/bionic-printenv" "$pl" $TX/printenv
		run "$s/bionic-cat" "$pl" $TX/cat /proc/self/environ
		run "$s/system-env" "$pl" /system/bin/env
		run "$s/bionic-ls" "$pl" $TX/ls /
		run "$s/static" "$pl" "$FX/execstrip-env-static"
		run "$s/sh-glibc" "$pl" "$FX/sh-glibc"
		run "$s/sh-bionic" "$pl" "$FX/sh-bionic"
	done
	# LD_PRELOAD is the only variable: nothing is left after the strip (envp becomes empty)
	run E/glibc-env "" /usr/bin/env -i LD_PRELOAD="$F8" /usr/bin/env
	run E/bionic-env "" /usr/bin/env -i LD_PRELOAD="$F8" $TX/env
	# execve with envp NULL (the kernel takes it as empty), and with a 128 KiB variable before LD_PRELOAD
	for t in glibc-env:/usr/bin/env bionic-env:$TX/env; do
		run N/${t%%:*} "$F8:$DUM" "$FX/execstrip-env-static" exec-null "${t#*:}"
		run G/${t%%:*} "" /usr/bin/env EXECSTRIP_LD_PRELOAD="$F8:$DUM" "$FX/execstrip-env-static" exec-big "${t#*:}"
	done
	echo end
	exit 0
fi

HERE=$(cd "$(dirname "$0")" && pwd)
P2=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath-p2}
OLD=/data/data/com.termux/files/home/build/proot-fastpath
V1=${F8FP_EXECSTRIP_V1:-/data/data/com.termux/files/home/build/proot-fastpath-p17v1}
FX=$P2/execstrip; J=$FX/job
[ -x "$P2/out/bin/proot-fp" ] && [ -x "$OLD/out/bin/proot-fp" ] && [ -x "$V1/out/bin/proot-fp" ] || { echo "missing proot-fp build" >&2; exit 1; }
mkdir -p "$J"
# fixtures under /data: bionic's linker only accepts preloads below its permitted paths
gcc -O2 -shared -fPIC -o "$FX/libf8fp.so" "$HERE/../libf8fp.c" || exit 1
echo 'int f8_execstrip_dummy;' | gcc -shared -fPIC -x c -o "$FX/libdummy.so" - || exit 1
gcc -O2 -static -o "$FX/execstrip-env-static" "$HERE/execstrip-env.c" || exit 1
body='[ -n "${LD_PRELOAD+x}" ] && echo "LD_PRELOAD=$LD_PRELOAD"; exit 0'
printf '#!/bin/bash\n%s\n' "$body" > "$FX/sh-glibc"; printf '#!%s/bash\n%s\n' "$TX" "$body" > "$FX/sh-bionic"
cp "$0" "$FX/g-execstrip.sh"; chmod +x "$FX/sh-glibc" "$FX/sh-bionic" "$FX/g-execstrip.sh"
# runners with the current tracer's argv/env; gen-runners.py writes run-fp.sh for the build without patch 17
env -u F8FP_BUILD_DIR python3 "$HERE/gen-runners.py" "$J" > /dev/null || exit 1
sed "s#$OLD/out/bin/proot-fp#$P2/out/bin/proot-fp#" "$J/run-fp.sh" > "$J/run-p2.sh"; chmod +x "$J/run-p2.sh"
sed "s#$OLD/out/bin/proot-fp#$V1/out/bin/proot-fp#" "$J/run-fp.sh" > "$J/run-v1.sh"; chmod +x "$J/run-v1.sh"
grep -q "$P2/out/bin/proot-fp" "$J/run-p2.sh" && grep -q "$V1/out/bin/proot-fp" "$J/run-v1.sh" || { echo "runners not retargeted" >&2; exit 1; }
for b in p2 fp v1; do
	rm -f "$FX/result-$b.txt"
	printf '#!%s/bash\nexec %s/run-%s.sh %s/g-execstrip.sh --guest %s %s/result-%s.txt\n' "$TX" "$J" "$b" "$FX" "$FX" "$FX" "$b" > "$J/n-$b.sh"
	chmod +x "$J/n-$b.sh"
	/usr/local/bin/termux-bg-run --timeout 300 --tail 5 "$J/n-$b.sh" > "$FX/bg-$b.log" 2>&1
done

fail=0
check() {	# check <item> <result file> <case> <expected rest of line>
	local got; got=$(grep -m1 "^$3 " "$2" | cut -d' ' -f2-)
	if [ "$got" = "$4" ]; then echo "PASS [$1] $3: $got"; else echo "FAIL [$1] $3: got '$got' want '$4'"; fail=1; fi
}
R=$FX/result-p2.txt; F8=$FX/libf8fp.so; DUM=$FX/libdummy.so
[ "$(head -1 "$R")" = "tracer $P2/out/bin/proot-fp" ] && tail -1 "$R" | grep -qx end \
	|| { echo "FAIL p2 instance did not run as expected:"; cat "$R" "$FX/bg-p2.log"; exit 1; }
other="bionic-env bionic-printenv bionic-cat system-env static sh-bionic"
for t in glibc-env glibc-python; do check 1 "$R" A/$t "rc=0 LD_PRELOAD=$F8:$DUM"; done
for t in bionic-env bionic-printenv bionic-cat system-env; do check 2 "$R" A/$t "rc=0 LD_PRELOAD=$DUM"; done
check 2 "$R" A/bionic-ls "rc=0 -"
check 3 "$R" A/static "rc=0 LD_PRELOAD=$DUM"
check 4 "$R" A/sh-glibc "rc=0 LD_PRELOAD=$F8:$DUM"
check 4 "$R" A/sh-bionic "rc=0 LD_PRELOAD=$DUM"
for t in glibc-env glibc-python sh-glibc $other; do check 5 "$R" B/$t "rc=0 LD_PRELOAD=$DUM"; done
check 5 "$R" B/bionic-ls "rc=0 -"
# extra: the variable goes away when only libf8fp.so was in it; space-separated lists; envp left empty
for t in glibc-env glibc-python sh-glibc; do check x "$R" C/$t "rc=0 LD_PRELOAD=$F8"; check x "$R" D/$t "rc=0 LD_PRELOAD=$DUM $F8"; done
for t in $other; do check x "$R" C/$t "rc=0 unset"; check x "$R" D/$t "rc=0 LD_PRELOAD=$DUM"; done
check x "$R" E/glibc-env "rc=0 LD_PRELOAD=$F8"
check x "$R" E/bionic-env "rc=0 unset"
for t in glibc-env bionic-env; do check null "$R" N/$t "rc=0 unset"; done
check big "$R" G/glibc-env "rc=0 LD_PRELOAD=$F8:$DUM big=131071"
check big "$R" G/bionic-env "rc=0 LD_PRELOAD=$DUM big=131071"

# red control: without patch 17 every non-glibc target must see libf8fp.so or fail to start
R=$FX/result-fp.txt
[ "$(head -1 "$R")" = "tracer $OLD/out/bin/proot-fp" ] && tail -1 "$R" | grep -qx end \
	|| { echo "FAIL red-control instance did not run as expected:"; cat "$R" "$FX/bg-fp.log"; exit 1; }
check 6 "$R" A/glibc-env "rc=0 LD_PRELOAD=$F8:$DUM"	# the instance itself works
for t in $other bionic-ls; do
	l=$(grep -m1 "^A/$t " "$R")
	case $l in *libf8fp.so*|*LINKERR*) echo "PASS [6] red $l" ;; *) echo "FAIL [6] red control not red: '$l'"; fail=1 ;; esac
done
# red controls of the two fixes: the first patch 17 (it strips, A/bionic-env) fails both execs on a bionic target
R=$FX/result-v1.txt
[ "$(head -1 "$R")" = "tracer $V1/out/bin/proot-fp" ] && tail -1 "$R" | grep -qx end \
	|| { echo "FAIL v1 instance did not run as expected:"; cat "$R" "$FX/bg-v1.log"; exit 1; }
check v1 "$R" A/bionic-env "rc=0 LD_PRELOAD=$DUM"
for c in N/bionic-env G/bionic-env; do
	l=$(grep -m1 "^$c " "$R")
	case $l in *" rc=0 "*|"") echo "FAIL [v1] red control not red: '$l'"; fail=1 ;; *) echo "PASS [v1] red $l" ;; esac
done
[ $fail = 0 ] && echo "EXECSTRIP PASS" || echo "EXECSTRIP FAIL"
exit $fail
