#!/bin/bash
F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x
cd $F8X/work/R05; P=$F8X/lab/termux-proot/src/proot
rm -rf cot; mkdir cot; cd cot
mk(){ d=$1; mkdir -p $d; (cd $d; git init -q; git config user.email a@b; git config user.name a; git config core.createObject $2; for i in $(seq 1 500); do mkdir -p g$((i%25)); echo "c $i $RANDOM$RANDOM" > g$((i%25))/f$i.txt; done); }
now(){ date +%s.%N; }
echo "mode,run,where,ms" > ../co-time.csv
for r in 1 2 3 4 5 6 7 8; do
 for order in "link rename" "rename link"; do
  [ $((r%2)) = 0 ] && order=$(echo $order | awk '{print $2,$1}')
  for m in $order; do
   d=r${r}_$m; mk $d $m; s=$(now); $P -r / -l -w $PWD/$d sh -c 'git add . && git commit -qm x' >/dev/null 2>&1; e=$(now)
   echo "$m,$r,proot,$(echo "($e-$s)*1000"|bc)" >> ../co-time.csv
   echo "$m $(find $d -name '.l2s*'|wc -l)" >> ../co-l2s.txt
  done
  break
 done
done
for r in 1 2 3 4 5 6; do for m in link rename; do d=n${r}_$m; mk $d $m; s=$(now); (cd $d; git add . && git commit -qm x) >/dev/null 2>&1; e=$(now); echo "$m,$r,native,$(echo "($e-$s)*1000"|bc)" >> ../co-time.csv; done; done
