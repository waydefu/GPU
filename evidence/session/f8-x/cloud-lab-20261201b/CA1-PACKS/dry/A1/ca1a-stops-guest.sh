#!/bin/bash
A=$1; N=$2
for arm in v1p v1i; do for i in $(seq 1 "$N"); do
  [ -e /MARK-$arm-$i-begin ]; "$A/$arm/bin/f8-offload" true >/dev/null 2>&1; [ -e /MARK-$arm-$i-end ]
done; done
