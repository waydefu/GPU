#!/bin/bash
for k in -1 0 50 200 600; do for r in 1 2 3; do ./r03probe sec $k 300000; done; done
./r03probe tr 100000; ./r03probe tr 100000
