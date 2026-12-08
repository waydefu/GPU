# Claude desktop (Electron) start smoke on a private Xvfb :97 (never :1/:3): rc 124 = still running at the timeout
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
cd /root
Xvfb :97 -screen 0 1024x768x24 -nolock >/dev/null 2>&1 & XPID=$!; sleep 1
for mode in ${MODES:-proot fast}; do
  D=$(mktemp -d /tmp/fp-electron.XXXX); rm -f /tmp/fp-st-e.txt
  if [ $mode = fast ]; then L=$W/libf8fp.so; else L=; fi
  s=$(date +%s%N)
  DISPLAY=:97 LD_PRELOAD=$L F8FP_STATS=/tmp/fp-st-e.txt timeout 12 /usr/bin/claude-desktop --no-sandbox --disable-gpu --disable-dev-shm-usage --ozone-platform=x11 --password-store=basic --user-data-dir=$D >/tmp/fp-e-$mode.log 2>&1; rc=$?
  echo "$mode: rc=$rc $(( ($(date +%s%N)-s)/1000000 )) ms; $(awk '{h+=$2; f+=$3} END {print NR" procs, fast "h", proot "f}' /tmp/fp-st-e.txt 2>/dev/null); crash lines: $(grep -ci 'sigtrap\|segmentation\|core dumped' /tmp/fp-e-$mode.log)"
  rm -rf $D
done
kill $XPID 2>/dev/null; wait $XPID 2>/dev/null
