B=$1
for i in 1 2 3 4 5; do F8C_SOCK=/tmp/r01s2b/ttl.sock $B/f8c3 'setsid sleep 301 >/dev/null 2>&1 & echo started' >/dev/null; done; echo sent5
