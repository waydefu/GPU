#!/bin/bash
# usage: cov.sh name cmd...   (cwd = repo). Count syscalls (strace) vs libc-PLT-interposed calls (LD_PRELOAD cov.so). No timing.
W=$(dirname $(readlink -f $0)); name=$1; shift
rm -f $W/cov.$name.txt
COV_OUT=$W/cov.$name.txt LD_PRELOAD=$W/cov.so "$@" >/dev/null 2>&1
strace -f -o $W/st.$name.txt "$@" >/dev/null 2>&1
echo "== $name"; echo -n "PLT-interposed: "; cat $W/cov.$name.txt | tr -s ' ' '\n' | grep -v '=0$' | tr '\n' ' '; echo
echo -n "kernel syscalls (strace -f): "; sed -E 's/^[0-9]+ +//; s/^([a-z_0-9]+)\(.*/\1/' $W/st.$name.txt | grep -E '^(openat|open|newfstatat|statx|fstat|readlink|readlinkat|faccessat|faccessat2|getdents64|execve|getcwd|chdir|access|lstat|stat)$' | sort | uniq -c | sort -rn | tr '\n' ' '; echo
echo -n "total syscalls: "; grep -c '(' $W/st.$name.txt
