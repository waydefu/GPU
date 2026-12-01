#!/bin/bash
# usage: run.sh mode n ; 
P=$1; mode=$2; n=$3; d=$(mktemp -d -p .); git init -q $d; cd $d; git config user.email a@b; git config user.name n; git config core.createObject $mode
for i in $(seq $n); do echo $i$RANDOM$RANDOM>f$i; done
s=$(date +%s%N); $P -l -r / -w $PWD sh -c 'git add . && git commit -qm x'; e=$(date +%s%N); echo "$mode $(( (e-s)/1000000 )) ms"
