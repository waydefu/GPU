#!/bin/bash
# DP-FCNG A2 auto-start (user 2026-12-02: 「好，自動監看」): wait until the hottest CPU zone (excl. cpu-hw-trip) stays < 65 °C
# for 60 s (sample every 10 s; give up after 90 min), then burst-probe preflight 2 (both peaks < 85 °C), then fill FREEZE
# (hash recorded OUTSIDE the job), then launch. Runs from a Claude Bash call; the runner itself runs natively via termux-bg-run.
set -u
T=/data/data/com.termux/files/home; A1=$T/f8x-dp-fcng-20261202-A1; J=$T/f8x-dp-fcng-20261202-A2; OUT=$1
cd $J || exit 9
log() { echo "$(date '+%F %T') $*" | tee -a autostart.log; }
cpumax() { python3 -c '
import glob
v=[]
for z in glob.glob("/sys/class/thermal/thermal_zone*"):
    try:
        t=open(z+"/type").read().strip()
        if t.startswith("cpu") and not t.startswith("cpu-hw-trip"): v.append(int(open(z+"/temp").read()))
    except (OSError,ValueError): pass
print(max(v)/1000 if v else 999)'; }
ok=0; n=0
while :; do c=$(cpumax); n=$((n+1)); if python3 -c "import sys;sys.exit(0 if float('$c')<65 else 1)"; then ok=$((ok+1)); else ok=0; fi
  log "cpu_max=$c consecutive_ok=$ok"; [ $ok -ge 6 ] && break
  [ $n -ge 540 ] && { log "GIVE UP: not cool for 60 s within 90 min; A2 not started"; exit 3; }; sleep 10; done
log "cool: preflight"; python3 /root/projects/waydefu-GPU/docs/f8-x-runtime-research-20261201/device-packs/burst-probe.py preflight 2 > preflight.txt 2>&1
P=$(python3 -c 'import json;print(" ".join(str(json.loads(l)["peak"]) for l in open("preflight.txt") if l.startswith("{")))'); log "preflight peaks: $P"
python3 -c "import sys;p=[float(x) for x in '$P'.split()];sys.exit(0 if len(p)==2 and max(p)<85 else 1)" || { log "PREFLIGHT FAIL: A2 not started"; exit 4; }
bash $T/f8x-runs-20261201/snap.sh 2>/dev/null > snap-start.txt
python3 - "$A1" "$J" "$P" <<'PY'
import sys; A1,J,P=sys.argv[1:4]; p=P.split()
t=open(A1+'/FREEZE.template.md').read()
def rep(a,b):
    global t; assert a in t, a; t=t.replace(a,b,1)
rep('未重現後選「直接做 DP-FCNG 計時」。','未重現後選「直接做 DP-FCNG 計時」。A1 因溫度中止（INVALID，基礎設施）後，使用者：「開 A2」「好，自動監看」（等熱點連續 60 s < 65 °C 再預檢、開跑）。')
rep('數值：72.9／70.2 °C，`preflight.txt`','數值：%s／%s °C，`preflight.txt`；開跑前熱點連續 60 s < 65 °C，`autostart.log`' % (p[0],p[1]))
rep('本次 attempt 編號：A1\n','本次 attempt 編號：A2（A1 於 16:23:01 因 CPU 91.5 °C 中止，INVALID，判決保留；A1 的準備紀錄在 A1 job）\n')
rep('- rootfs 來源：','- **A2 的 rootfs 是 A1 rootfs 的 `cp -a` 複本**（A1 準備完成後的狀態；逐檔 sha256 與 A1 相同；A1 計時只新增了 chroot-ng 的 `.l2s/.lock`，已刪除）。chroot-ng、`out8` 也從 A1 複製，雜湊相同；`run-A.sh`／`run-B.sh` 只把 job 路徑換成 A2。以下是 A1 的準備紀錄：\n- rootfs 來源：')
open(J+'/FREEZE.template.md','w').write(t)
PY
bash /root/projects/waydefu-GPU/docs/f8-x-runtime-research-20261201/device-packs/ca1/ca1-freeze-fill.sh $J $J/FREEZE.template.md > /dev/null
FS=$(sha256sum FREEZE.md | cut -d' ' -f1); echo "$FS  FREEZE.md (DP-FCNG A2)" > "$OUT"; log "FREEZE $FS (recorded outside the job: $OUT)"
OLD=7c87683eb26fdd47387cb74363cce867f56c5cf18cc13437aed61005d15128e4
sed -e "s#\$J/m5b-repro#\$J/evtools#g" -e "s#$A1#$J#g" -e "s#$OLD#$FS#" $A1/launch.sh > launch.sh; chmod +x launch.sh
grep -q "$A1" launch.sh && { log "launch.sh still names A1: refusing"; exit 5; }
printf '%s user: 開 A2 / 好，自動監看; preflight %s C\n' "$(date '+%F %T')" "$P" > RUN-NOTE.txt
log "launch"; termux-bg-run --timeout 3600 --tail 20 $J/launch.sh; log "termux-bg-run rc=$?"
