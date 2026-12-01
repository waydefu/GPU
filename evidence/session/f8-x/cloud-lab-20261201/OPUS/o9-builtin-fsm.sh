#!/bin/bash
# O9: git 2.55 built-in fsmonitor daemon (Linux/inotify): native and across the PRoot boundary. CLOUD-x86_64-VM.
set -u
F=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
W=$F/work/OPUS/git255; G=$W/inst/bin/git; P=$F/lab/termux-proot/src/proot
R=$W/repo
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1    # isolate from the container's global config
rm -rf "$R"; cp -a $F/lab/repo "$R"
cd "$R"
$G config core.fsmonitor true; $G config core.untrackedCache true
$G fsmonitor--daemon start; sleep 1; $G fsmonitor--daemon status
$G status --porcelain >/dev/null; $G status --porcelain >/dev/null   # prime token
echo "== correctness (daemon running)"
f=$(ls d001/*.c | head -1); echo "// edit" >> "$f"; touch d002/newfile.c
sleep 0.5
echo "native fsm   : $($G status --porcelain | sort | tr '\n' ' ')"
echo "native ref   : $($G -c core.fsmonitor=false status --porcelain | sort | tr '\n' ' ')"
echo "proot(bind) fsm: $($P -r / -b $R:/work/repo -w /work/repo $G status --porcelain 2>&1 | sort | tr '\n' ' ')"
echo "== does the PRoot-side client really use the daemon? (trace2 event)"
GIT_TRACE2_EVENT=$W/trace-proot.json $P -r / -b $R:/work/repo -w /work/repo $G status --porcelain >/dev/null 2>&1
grep -o '"fsm_client[^,]*' $W/trace-proot.json | head -3; grep -c fsmonitor $W/trace-proot.json
GIT_TRACE2_EVENT=$W/trace-native.json $G status --porcelain >/dev/null; grep -o '"fsm_client[^,]*' $W/trace-native.json | head -3
echo "== timing (8.7k files, 2 dirty)"
hyperfine -N -w 3 -r 15 --export-json $W/o9.json \
  -n native-nofsm "$G -C $R -c core.fsmonitor=false status --porcelain" \
  -n native-builtin "$G -C $R status --porcelain" \
  -n proot-bind-nofsm "$P -r / -b $R:/work/repo -w /work/repo $G -c core.fsmonitor=false status --porcelain" \
  -n proot-bind-builtin "$P -r / -b $R:/work/repo -w /work/repo $G status --porcelain"
$G fsmonitor--daemon stop
echo "== red control: daemon stopped, fsmonitor=true still configured"
echo "// edit2" >> "$f"
echo "native (daemon stopped): $($G status --porcelain | sort | tr '\n' ' ')"
