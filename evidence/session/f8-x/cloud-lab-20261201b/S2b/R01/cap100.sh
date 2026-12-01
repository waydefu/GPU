B=$1
A='(sleep 301 >/dev/null 2>&1 &); echo started'; Bs='setsid sleep 301 >/dev/null 2>&1 & echo started'
for i in $(seq 1 100); do if [ $((i%2)) = 1 ]; then sc=$A; else sc=$Bs; fi; F8C_SOCK=/tmp/r01s2b/cap128.sock $B/f8c3 "$sc" >/dev/null; done; echo done100
