#!/bin/bash
for cfg in "0 0 0" "0 1 0" "0 1 1" "-1 -1 0"; do ./ptdecomp $cfg 20000; done
