#!/data/data/com.termux/files/usr/bin/bash
cd /data/data/com.termux/files/home/f8-ptrace-gpu
unset LD_PRELOAD
./vk_tax_bionic "$LABEL" 3000 > "run-01/$LABEL.out" 2>&1
echo $? > "run-01/$LABEL.rc"
