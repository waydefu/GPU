# guest: same commands without and with the preload; outputs must match
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) LC_ALL=C GIT_OPTIONAL_LOCKS=0
repo=/root/projects/waydefu-GPU; nm=/root/projects/clinic/node_modules
run() {
  ls -la $repo/docs | sha256sum | cut -c1-12
  find $repo -path $repo/.git -prune -o -print | sort | sha256sum | cut -c1-12
  git -C $repo -c core.checkStat=minimal status --porcelain | sha256sum | cut -c1-12
  git -C $repo grep -c -I proot | sha256sum | cut -c1-12
  python3 -c "import os; print(sum(len(f) for _,_,f in os.walk('$repo')))"
  python3 -c "import asyncio, json, ssl, sqlite3, decimal, urllib.request; print('py ok')"
  node -e "require('$nm/eslint'); console.log('node ok')"
  cat /etc/os-release | head -1; head -c 100 $repo/README.md | sha256sum | cut -c1-12
  tar -cf - -C $repo docs 2>/dev/null | wc -c
}
cd /root
echo "== plain"; run > /tmp/fp-smoke-plain.txt 2>&1; cat /tmp/fp-smoke-plain.txt
echo "== fast"; rm -f $W/dbg/smoke-stats.txt; F8FP_STATS=$W/dbg/smoke-stats.txt LD_PRELOAD=$W/libf8fp.so bash -c "$(declare -f run); repo=$repo nm=$nm; run" > /tmp/fp-smoke-fast.txt 2>&1; cat /tmp/fp-smoke-fast.txt
cmp /tmp/fp-smoke-plain.txt /tmp/fp-smoke-fast.txt && echo SAME || echo DIFFERENT
awk '{h+=$2; f+=$3; if ($4!="on=1") off++} END {print "procs", NR, "hits", h, "falls", f, "off", off+0}' $W/dbg/smoke-stats.txt
