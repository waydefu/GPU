#!/bin/bash
S=$(dirname "$(readlink -f "$0")"); echo "arm,rep,ms,md5" > $1
for r in $(seq 1 10); do for a in v2d v2r v2r v2d; do
  s=$EPOCHREALTIME; h=$(F8C_SOCK=$S/base/$( [ $a = v2d ] && echo direct || echo relay).sock "$S/f8c" 'seq 1 2000000' | md5sum | cut -c1-8); e=$EPOCHREALTIME
  echo "$a,$r,$(python3 -c "print(round(($e-$s)*1000,1))"),$h" >> $1; done; done
