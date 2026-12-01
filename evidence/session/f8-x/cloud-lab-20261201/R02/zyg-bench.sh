#!/bin/bash
hyperfine -N -w 2 -r 20 --export-json zyg.json \
 -n native-fresh  "python3 -c 'import requests,pydantic'" \
 -n native-zygote "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/zyg/zc /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/zyg/sock 'import requests,pydantic'" \
 -n proot-fresh   "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -r / -l -w /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02 python3 -c 'import requests,pydantic'" \
 -n proot-zygote  "/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/lab/termux-proot/src/proot -r / -l -w /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02 /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/zyg/zc /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R02/zyg/sock 'import requests,pydantic'"
