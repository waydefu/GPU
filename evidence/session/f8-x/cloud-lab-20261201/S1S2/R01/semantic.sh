#!/bin/bash
# 在呼叫者 tracer 內執行：對 4 臂跑同一份語意清單。usage: semantic.sh <arm>  （arm: v1 v15 v2d v2r）
S=$(dirname "$(readlink -f "$0")"); arm=$1; M=$S/tmp-$arm; mkdir -p $M
pfxx(){ case $arm in v1) exec "$S/bin1/f8-offload" "$@";; v15) exec "$S/bin15/f8-offload" "$@";; v2d) F8C_SOCK=$S/base/direct.sock exec "$S/f8c" "$@";; v2r) F8C_SOCK=$S/base/relay.sock exec "$S/f8c" "$@";; nq) F8C_SOCK=$S/base/noquit.sock exec "$S/f8c" "$@";; esac; }
pfx(){ case $arm in nq) F8C_SOCK=$S/base/noquit.sock "$S/f8c" "$@";; v1) "$S/bin1/f8-offload" "$@";; v15) "$S/bin15/f8-offload" "$@";; v2d) F8C_SOCK=$S/base/direct.sock "$S/f8c" "$@";; v2r) F8C_SOCK=$S/base/relay.sock "$S/f8c" "$@";; esac; }
ok(){ if [ "$1" = "$2" ]; then echo "PASS $arm $3"; else echo "FAIL $arm $3 (got '$1' want '$2')"; fi; }
pfx 'exit 0'; ok $? 0 rc0; pfx 'exit 7'; ok $? 7 rc7; pfx 'no_such_cmd_zz' 2>/dev/null; ok $? 127 rc127
pfx 'kill -9 $$'; r=$?; echo "INFO $arm kill-9-self rc=$r (原生 bash 為 137)"
a=$(pfx 'seq 1 300000; seq 1 3 >&2' 2>&1 | md5sum); b=$(bash -c 'seq 1 300000; seq 1 3 >&2' 2>&1 | md5sum); ok "$a" "$b" "30萬行 stdout+stderr 合流 md5"
a=$(pfx 'seq 1 300000' | md5sum); b=$(seq 1 300000 | md5sum); ok "$a" "$b" "30萬行 stdout md5"
a=$(FOO=bar pfx 'echo $FOO'); ok "$a" bar env; cd /opt/node22/bin; a=$(pfx pwd); ok "$a" /opt/node22/bin cwd; cd /
a=$(pfx 'readlink /proc/self/fd/0'); ok "$a" /dev/null "stdin=/dev/null"
mine=$(grep TracerPid /proc/self/status | awk '{print $2}'); theirs=$(pfx 'grep TracerPid /proc/self/status' | awk '{print $2}'); [ "$mine" != "$theirs" ] && [ "$theirs" != 0 ] && echo "PASS $arm 獨立 tracer ($mine vs $theirs)" || echo "FAIL $arm 獨立 tracer ($mine vs $theirs)"
# 背景工作：cmd & 不阻塞讀端
s=$EPOCHREALTIME; pfx '(sleep 2) &' | cat; e=$EPOCHREALTIME; t=$(python3 -c "print(int(($e-$s)*1000))"); [ $t -lt 1200 ] && echo "PASS $arm cmd& 不阻塞讀端 (${t} ms)" || echo "FAIL $arm cmd& 阻塞讀端 (${t} ms)"
# 背景工作不收 SIGPIPE：讀端已走，bg 於 1 s 後寫 stdout，之後再寫標記檔
rm -f $M/sigpipe.ok 2>/dev/null; pfx "(sleep 1; echo late; echo ok > $M/sigpipe.ok) &" | cat >/dev/null; sleep 2.5; [ -e $M/sigpipe.ok ] && echo "PASS $arm 背景工作未收 SIGPIPE" || echo "FAIL $arm 背景工作被 SIGPIPE/中止"
# client 被 SIGKILL：非 setsid 子行程
rm -f $M/p1; ( pfxx "echo \$\$ > $M/p1; sleep 300" ) & cp=$!; sleep 1.0; kill -9 $cp; sleep 1.5; p=$(cat $M/p1 2>/dev/null); [ -n "$p" ] && [ ! -d /proc/$p ] && echo "PASS $arm client SIGKILL 後一般子行程已清除" || echo "FAIL $arm 一般子行程仍存活 ($p)"; [ -d /proc/$p ] && kill $p
# setsid 離群子行程 n=5
alive=0; for i in 1 2 3 4 5; do rm -f $M/ps$i; ( pfxx "setsid bash -c 'echo \$\$ > $M/ps$i; exec sleep 300' & sleep 300" ) & cp=$!; sleep 1.2; kill -9 $cp; sleep 1.5; p=$(cat $M/ps$i 2>/dev/null); if [ -n "$p" ] && [ -d /proc/$p ]; then alive=$((alive+1)); kill $p; fi; done; [ $alive = 0 ] && echo "PASS $arm setsid 子行程 SIGKILL-client 後 0 存活 (n=5)" || echo "FAIL $arm setsid 子行程存活 $alive/5"
# 後備
case $arm in v1|v15) a=$(F8_OFFLOAD_SHARD=/nonexistent pfx 'echo fb');; v2d|v2r) a=$(F8C_SOCK=/nonexistent pfx 'echo fb');; esac; ok "$a" fb "daemon 不在→in-place"
