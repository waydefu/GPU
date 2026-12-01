#!/data/data/com.termux/files/usr/bin/bash
# run by TermuxService (outside every proot): bench.py native <reps> <out>
cd /data/data/com.termux/files/home/f8-bench-ptrace0 && exec /data/data/com.termux/files/usr/bin/python3 bench.py native "$1" "$2"
