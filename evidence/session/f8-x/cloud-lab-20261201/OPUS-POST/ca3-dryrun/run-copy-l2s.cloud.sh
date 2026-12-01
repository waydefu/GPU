#!/bin/bash
exec env -i PATH=/usr/local/bin:/usr/bin:/bin PROOT_L2S_DIR=<job>/l2s <job>/out8/bin/proot-fast8 -r / --link2symlink -w / /usr/bin/env -i HOME=/root LANG=C.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin TERM=dumb "$@"
