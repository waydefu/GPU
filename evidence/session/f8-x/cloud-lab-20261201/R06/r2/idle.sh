M=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/mech/f8x-mechbench
run(){ $M -n 30000 -c 0,1 ptrace-secc sigsys 2>&1 | grep -E "^(ptrace|sigsys)" | awk '{print $1,$5,$6}'; }
echo "--- no burner"; run; run; run
for c in 0 1; do taskset -c $c chrt -i 0 sh -c 'while :; do :; done' & echo $! >> burn.pids; done
sleep 1
echo "--- SCHED_IDLE burners on cpu0,1"; run; run; run
kill $(cat burn.pids); rm -f burn.pids
