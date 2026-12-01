#!/bin/bash
# O1: tracer/tracee placement matrix for real upstream PRoot (c0b2d09) on git status, CLOUD-x86_64-VM.
# Variants use guest-side taskset so the tracer and the tracee get different masks.
set -u
F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
P=$F8X/lab/termux-proot/src/proot; R=$F8X/lab/repo; G=/usr/bin/git; T=/usr/bin/taskset
OUT=$F8X/work/OPUS/o1-placement.json
export GIT_OPTIONAL_LOCKS=0
hyperfine -N -w 2 -r ${RUNS:-12} --export-json "$OUT" \
  -n native               "$G -C $R status --porcelain" \
  -n A-unpinned           "$P -r / -l -w $R $G status --porcelain" \
  -n B-all-cpu0           "$T -c 0 $P -r / -l -w $R $G status --porcelain" \
  -n C-tracer0-tracee1    "$T -c 0 $P -r / -l -w $R $T -c 1 $G status --porcelain" \
  -n D-tracer0-tracee01   "$T -c 0 $P -r / -l -w $R $T -c 0,1 $G status --porcelain" \
  -n E-all-cpu0-nopreload "$T -c 0 $P -r / -l -w $R $G -c core.preloadIndex=false status --porcelain" \
  -n F-unpinned-nopreload "$P -r / -l -w $R $G -c core.preloadIndex=false status --porcelain"
