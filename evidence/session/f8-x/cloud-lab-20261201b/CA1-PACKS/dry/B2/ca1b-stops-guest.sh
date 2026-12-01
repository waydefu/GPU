#!/bin/bash
# --verbose=5 caller tracer 之下：每條指令前後各一個 stat 標記；runner 事後用 count-stops.py 數介面 tracer 的 sysenter。
J=$1; N=$2; read -r SOCKP < "$J/ca1/sock.path"
for arm in v1 v15 v2; do for i in $(seq 1 "$N"); do
  [ -e /MARK-$arm-$i-begin ]
  case $arm in v1|v15) "$J/ca1/$arm/bin/f8-offload" true >/dev/null 2>&1;; v2) F8C_SOCK=$SOCKP "$J/ca1/v2/f8c3" true >/dev/null 2>&1;; esac
  [ -e /MARK-$arm-$i-end ]
done; done
