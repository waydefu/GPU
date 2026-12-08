W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
cd /root
for m in take rw none setuid; do
  rm -f /tmp/fp-tb.txt
  out=$(TBLOCK=$m F8FP_STATS=/tmp/fp-tb.txt LD_PRELOAD=${LIB:-$W/libf8fp.so} $W/tblockmain 2>&1); rc=$?
  echo "  $1 TBLOCK=$m: rc=$rc $out | $(cut -d" " -f4,9 /tmp/fp-tb.txt 2>/dev/null)"
done; rm -f /tmp/fp-tb.txt
