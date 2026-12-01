#!/bin/bash
# ET-08 語意差異清單（guest 內執行，在 caller tracer 之下）。usage: ca1b-semantic.sh <J> <arm> <out.tsv> <setsid_n> <nb_ms_max>
# arm：v1 v1b v15 v2 v2x。輸出列：arm<TAB>test<TAB>class<TAB>status<TAB>detail；class G＝門檻（v2 必須 PASS）、R＝只記錄（不判 FAIL）。
J=$1; arm=$2; OUT=$3; SN=${4:-5}; NB=${5:-1200}; NW=${6:-30}; TTL=${7:-0}
M=$J/ca1b/tmp-$arm; mkdir -p "$M"
SOCK=$J/ca1/sock.path; [ -s "$SOCK" ] && read -r SOCKP < "$SOCK"
pfx() { case $arm in
  v1|v1b|v15) "$J/ca1/$arm/bin/f8-offload" "$@";;
  v2) F8C_SOCK=${F8C_SOCK:-$SOCKP} "$J/ca1/v2/f8c3" "$@";;
  v2x) F8C_SOCK=${F8C_SOCK:-$SOCKP} "$J/ca1/v2/f8c3x" "$@";;
esac; }
pfxx() { case $arm in
  v1|v1b|v15) exec "$J/ca1/$arm/bin/f8-offload" "$@";;
  v2) F8C_SOCK=$SOCKP exec "$J/ca1/v2/f8c3" "$@";;
  v2x) F8C_SOCK=$SOCKP exec "$J/ca1/v2/f8c3x" "$@";;
esac; }
row() { local d=${4//$'\n'/ }; d=${d//$'\t'/ }; printf '%s\t%s\t%s\t%s\t%s\n' "$arm" "$1" "$2" "$3" "$d" >> "$OUT"; }
eq() { [ "$1" = "$2" ] && row "$3" G PASS "" || row "$3" G FAIL "got='$1' want='$2'"; }
alive_p() { [ -r /proc/$1/stat ] || return 1; local st; st=$(sed -E 's/^[0-9]+ \(.*\) (.) .*/\1/' /proc/$1/stat); [ "$st" != Z ] && [ "$st" != X ]; }
# --- exit code ---
pfx 'exit 0'; eq $? 0 rc0; pfx 'exit 7'; eq $? 7 rc7; pfx 'no_such_cmd_zz' 2>/dev/null; eq $? 127 rc127
pfx 'kill -9 $$'; a=$?; bash -c 'kill -9 $$'; b=$?; eq "$a" "$b" kill-self-rc
# --- 位元一致（30 萬行；合流與單獨）---
a=$(pfx 'seq 1 300000; seq 1 3 >&2' 2>&1 | md5sum); b=$(bash -c 'seq 1 300000; seq 1 3 >&2' 2>&1 | md5sum); eq "$a" "$b" md5-merged-300k
a=$(pfx 'seq 1 300000' | md5sum); b=$(seq 1 300000 | md5sum); eq "$a" "$b" md5-stdout-300k
# --- 環境／cwd／stdin／獨立 tracer ---
a=$(FOO=bar pfx 'echo $FOO'); eq "$a" bar env
d=$(cd /usr && pwd); a=$(cd /usr && pfx pwd); eq "$a" "$d" cwd
a=$(pfx 'readlink /proc/self/fd/0'); eq "$a" /dev/null stdin-devnull
mine=$(awk '/^TracerPid/{print $2}' /proc/self/status); th=$(pfx 'awk "/^TracerPid/{print \$2}" /proc/self/status')
{ [ -n "$th" ] && [ "$th" != 0 ] && [ "$th" != "$mine" ]; } && row own-tracer G PASS "$mine vs $th" || row own-tracer G FAIL "$mine vs $th"
# --- in-place 開關 ---
th=$(CLAUDE_PROJECT_DIR=/x pfx 'awk "/^TracerPid/{print \$2}" /proc/self/status'); eq "$th" "$mine" claude-project-dir-inplace
th=$(F8_NO_OFFLOAD=1 pfx 'awk "/^TracerPid/{print \$2}" /proc/self/status'); eq "$th" "$mine" f8-no-offload-inplace
# --- daemon 不在 → 退回（輸出正確且只執行一次）---
: > "$M/fb.ctr"
case $arm in v1|v1b|v15) a=$(F8_OFFLOAD_SHARD=/nonexistent pfx "echo run >> $M/fb.ctr; echo fb");; v2|v2x) a=$(F8C_SOCK=/nonexistent/none pfx "echo run >> $M/fb.ctr; echo fb");; esac
{ [ "$a" = fb ] && [ "$(wc -l < "$M/fb.ctr")" = 1 ]; } && row daemon-absent-fallback G PASS "" || row daemon-absent-fallback G FAIL "out='$a' runs=$(wc -l < "$M/fb.ctr")"
# --- 背景工作 ---
s=$EPOCHREALTIME; { pfx '(sleep 2 >/dev/null 2>&1 &) ; (sleep 2) &'; echo "client-returned $EPOCHREALTIME rc=$?" >> $M/dbg.txt; } | cat > /dev/null; e=$EPOCHREALTIME; echo "start $s end $e" >> $M/dbg.txt; t=$(python3 -c "print(int(($e-$s)*1000))")
[ "$t" -lt "$NB" ] && row cmd-bg-nonblocking-reader G PASS "${t}ms" || row cmd-bg-nonblocking-reader G FAIL "${t}ms>=${NB}ms"
rm -f "$M/sigpipe.ok"; pfx "(sleep 1; echo late; echo ok > $M/sigpipe.ok) &" | cat > /dev/null; sleep 2.5
[ -e "$M/sigpipe.ok" ] && row bg-no-sigpipe G PASS "" || row bg-no-sigpipe G FAIL "bg job did not survive writing after reader left"
pfx '(sleep 1; echo late) & echo started' > "$M/late.out" 2>&1; sleep 2.5; row late-output-after-rc R RECORD "[$(tr '\n' ' ' < "$M/late.out")]"
# --- 管線語意 ---
for s in 'seq 1 1000000 | head -1' 'yes | head -1'; do a=$(pfx "$s" 2>&1; echo "rc=$?"); b=$(bash -c "$s" 2>&1; echo "rc=$?"); [ "$a" = "$b" ] && row "pipe:$s" G PASS "" || row "pipe:$s" G FAIL "native='$b' got='$a'"; done
# --- 無重複執行：計數檔剛好 1 行 ---
: > "$M/once.ctr"; pfx "echo x >> $M/once.ctr; true"; [ "$(wc -l < "$M/once.ctr")" = 1 ] && row exactly-once G PASS "" || row exactly-once G FAIL "runs=$(wc -l < "$M/once.ctr")"
# --- client 被 SIGKILL：一般子行程與 setsid 離群子行程；v1/v1.5 只記錄（現役行為），v2 必須 0 存活 ---
cls=G; case $arm in v1|v1b|v15) cls=R;; esac
rm -f "$M/p1"; ( pfxx "echo \$\$ > $M/p1; sleep 300" ) & cp=$!; sleep 1.5; kill -9 $cp 2>/dev/null; sleep 1.5; p=$(cat "$M/p1" 2>/dev/null)
if [ -z "$p" ]; then row cleanup-ordinary-child "$cls" INVALID "child never started"; elif alive_p "$p"; then kill -9 "$p" 2>/dev/null; [ "$cls" = G ] && row cleanup-ordinary-child G FAIL "survived" || row cleanup-ordinary-child R RECORD "survived"; else row cleanup-ordinary-child "$cls" $([ "$cls" = G ] && echo PASS || echo RECORD) "dead"; fi
alive=0; inv=0
for i in $(seq 1 "$SN"); do rm -f "$M/s$i"; ( pfxx "setsid bash -c 'echo \$\$ > $M/s$i; exec sleep 300' & sleep 300" ) & cp=$!; sleep 1.5; kill -9 $cp 2>/dev/null; sleep 1.5
  p=$(cat "$M/s$i" 2>/dev/null); if [ -z "$p" ]; then inv=$((inv+1)); elif alive_p "$p"; then alive=$((alive+1)); kill -9 "$p" 2>/dev/null; fi; done
if [ "$inv" -gt 0 ]; then row cleanup-setsid-child "$cls" INVALID "$inv/$SN never started"; elif [ "$cls" = G ]; then [ "$alive" = 0 ] && row cleanup-setsid-child G PASS "0/$SN alive" || row cleanup-setsid-child G FAIL "$alive/$SN alive"; else row cleanup-setsid-child R RECORD "$alive/$SN alive"; fi
# --- Claude Code 逾時：對 client 的行程群組送 TERM ---
rm -f "$M/pg1"; setsid bash -c "$(declare -f pfxx alive_p); arm=$arm; J=$J; SOCKP=$SOCKP; pfxx 'echo \$\$ > $M/pg1; sleep 300'" > /dev/null 2>&1 & pg=$!; sleep 1.5
kill -TERM -- -"$pg" 2>/dev/null; sleep 2; p=$(cat "$M/pg1" 2>/dev/null)
if [ -z "$p" ]; then row group-term-timeout G INVALID "child never started"; elif alive_p "$p"; then kill -9 "$p" 2>/dev/null; row group-term-timeout G FAIL "child survived TERM to the client's process group"; else row group-term-timeout G PASS "dead"; fi
# --- 2026-12-01 使用者裁決：常駐不限時間 → `nohup server &` 在 rc 後必須持續存活（RESIDENT_TTL_S>0 時降為記錄項）---
rm -f "$M/nohup.pid"; pfx "nohup bash -c 'echo \$\$ > $M/nohup.pid; exec sleep 600' >/dev/null 2>&1 & echo started" > /dev/null; sleep 1.5; p=$(cat "$M/nohup.pid" 2>/dev/null)
nc=G; [ "$TTL" != 0 ] && nc=R
if [ -z "$p" ]; then row nohup-survives-rc "$nc" INVALID "server never started"
else sleep "$NW"; if alive_p "$p"; then kill -9 "$p" 2>/dev/null; row nohup-survives-rc "$nc" $([ "$nc" = G ] && echo PASS || echo RECORD) "alive ${NW}s after rc"
  else row nohup-survives-rc "$nc" $([ "$nc" = G ] && echo FAIL || echo RECORD) "died within ${NW}s after rc"; fi; fi
