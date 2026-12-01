#!/bin/bash
for cfg in "0 0 0" "0 1 0" "0 1 1" "-1 -1 0"; do ./ptreq $cfg 30000; done
