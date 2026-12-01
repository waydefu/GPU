#!/data/data/com.termux/files/usr/bin/bash
cd /data/data/com.termux/files/home/f8x-f8d6-build-20261202-r2 && clang -O2 -DF8D_TRACER_EXE="\"/data/data/com.termux/files/home/f8x-f8d6-build-20261202-r2/t-native\"" -o t-native test-f8d6-gate.c 2> t-native.build.log && ./t-native > t-native.out; echo "rc=$?" >> t-native.out
