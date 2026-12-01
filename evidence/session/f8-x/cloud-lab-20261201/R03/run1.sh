#!/bin/bash
# E1: wake/switch floors. 5 repetitions interleaved.
P=./r03probe
for rep in 1 2 3 4 5; do
 $P pp 0 0 100000; $P pp 0 1 100000; $P pp -1 -1 100000
 $P ppspin 0 1 200000
 $P pt 0 0 0 30000; $P pt 0 1 0 30000; $P pt 0 1 1 30000; $P pt -1 -1 0 30000
done
