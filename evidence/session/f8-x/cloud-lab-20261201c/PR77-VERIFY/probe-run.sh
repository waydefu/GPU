echo "probe: $(sed -n 's/^\(SigBlk\|SigIgn\):[[:space:]]*/\1=/p' /proc/self/status | tr '\n' ' ')"
seq 1 1000000 | head -1; echo "PIPESTATUS=${PIPESTATUS[*]}"
