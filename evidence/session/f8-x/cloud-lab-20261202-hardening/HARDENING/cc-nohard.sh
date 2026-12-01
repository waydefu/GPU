#!/bin/bash
a=(); for x in "$@"; do case "$x" in -fstack-protector-strong|-D_FORTIFY_SOURCE=2|-fPIE|-pie|-Wl,-z,relro,-z,now) ;; *) a+=("$x");; esac; done
exec gcc "${a[@]}" -fno-stack-protector -U_FORTIFY_SOURCE -no-pie -fno-pie -Wl,-z,norelro -Wl,-z,lazy -Wl,-z,execstack
