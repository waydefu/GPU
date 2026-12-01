#!/bin/bash
cd /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02
for i in 1 2 3; do
 for m in default malloc; do
  if [ $m = malloc ]; then export PYTHONMALLOC=malloc; else unset PYTHONMALLOC; fi
  echo -n "PYTHONMALLOC=$m "; /usr/bin/python3.13 jb.py
 done
done
unset PYTHONMALLOC
hyperfine -N -w 3 -r 25 --export-json r07-startup.json \
 -n native-py        "/usr/bin/python3.13 -c pass" \
 -n proot-py         "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -r / -l /usr/bin/python3.13 -c pass" \
 -n proot-py-ISE     "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -r / -l /usr/bin/python3.13 -I -S -E -c pass" \
 -n proot-py-ISE-nopyc "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -r / -l /usr/bin/python3.13 -I -S -E -B -c pass" \
 -n proot-c-dyn      "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -r / -l /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/t-dyn" \
 -n native-c-dyn     "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/t-dyn"
