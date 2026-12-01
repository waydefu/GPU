#!/bin/bash
# O9 correction (CLOUD-x86_64-VM): with core.fsmonitor=true, does `git status` after
# `fsmonitor--daemon stop` fall back to a full scan, or re-spawn the daemon? No timing.
set -u
F=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
G=$F/work/OPUS/git255/inst/bin/git; X=$F/work/OPUS/o9-respawn
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
rm -rf "$X"; mkdir -p "$X"; cd "$X"; $G init -q r; cd r
echo a > a; $G add a; $G -c user.email=a@b -c user.name=a commit -qm a
$G config core.fsmonitor true
$G --version
$G fsmonitor--daemon start; sleep 1; echo "after start : $($G fsmonitor--daemon status 2>&1 | sed "s#$X#<X>#")"
$G fsmonitor--daemon stop;  sleep 1; echo "after stop  : $($G fsmonitor--daemon status 2>&1 | sed "s#$X#<X>#")"
echo b >> a
echo "status      : $($G status --porcelain)"
sleep 1; echo "after status: $($G fsmonitor--daemon status 2>&1 | sed "s#$X#<X>#")"
echo "leftover in .git: $(ls .git | grep -i fsmonitor)"
# red control: same sequence with core.fsmonitor unset must NOT spawn a daemon
$G fsmonitor--daemon stop >/dev/null 2>&1; sleep 1; $G config --unset core.fsmonitor
echo c >> a; $G status --porcelain >/dev/null; sleep 1
echo "red (fsmonitor unset) after status: $($G fsmonitor--daemon status 2>&1 | sed "s#$X#<X>#")"
