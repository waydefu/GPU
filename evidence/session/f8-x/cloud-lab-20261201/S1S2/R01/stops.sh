#!/bin/bash
# 在「呼叫者 tracer（--verbose=5）」之內：每條指令前後各插一個可辨識的 stat（[ -e /MARK ]），事後數兩標記之間的 sysenter。
S=$(dirname "$(readlink -f "$0")")
for arm in v1 v15 v2d v2r inplace; do for i in 1 2 3 4 5 6 7 8; do
  [ -e /MARK-$arm-$i-begin ]
  case $arm in v1) "$S/bin1/f8-offload" true;; v15) "$S/bin15/f8-offload" true;; v2d) F8C_SOCK=$S/base/direct.sock "$S/f8c" true;; v2r) F8C_SOCK=$S/base/relay.sock "$S/f8c" true;; inplace) /bin/bash -c true;; esac
  [ -e /MARK-$arm-$i-end ]
done; done
