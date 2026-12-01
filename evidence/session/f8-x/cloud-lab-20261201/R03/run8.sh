#!/bin/bash
P=$(find /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/repo -type f -not -path '*/.git/*' | awk -F/ 'NF>=13' | head -1); echo "path=$P"
for r in 1 2 3; do ./resolvebench 300000 "$P"; done
