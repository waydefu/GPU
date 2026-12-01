#!/bin/bash
# T3: does git's default hard-link object creation produce PRoot link2symlink (.l2s) artefacts, and does core.createObject=rename remove them? (cloud x86_64)
set -eu
LAB=$(cd "$(dirname "$0")" && pwd)
P=$LAB/termux-proot/src/proot
G=/usr/bin/git
for mode in link rename; do
  W=$LAB/t3-$mode; rm -rf "$W"; mkdir -p "$W"
  for i in $(seq 1 300); do echo "obj $mode $i" > "$W/f$i.txt"; done
  $P -r / -l -w "$W" /bin/sh -c "$G init -q && $G config core.createObject $mode && $G -c user.email=x@y -c user.name=f8x add -A && $G -c user.email=x@y -c user.name=f8x commit -qm t3" 
  n_l2s=$(find "$W" -name '.l2s.*' | wc -l)
  n_obj=$(find "$W/.git/objects" -type f -path '*/objects/??/*' | wc -l)
  n_lnk=$(find "$W/.git/objects" -type l | wc -l)
  fsck=$($P -r / -l -w "$W" $G fsck --strict 2>&1 | wc -l)
  echo "mode=$mode loose_object_files=$n_obj symlinks_in_objects=$n_lnk l2s_files=$n_l2s fsck_output_lines=$fsck"
done
