W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt)
cd /root
run() { name=$1; shift; "$@" > /tmp/c1.txt 2>&1; r1=$?; LD_PRELOAD=$W/libf8fp.so "$@" > /tmp/c2.txt 2>&1; r2=$?; if [ $r1 = $r2 ] && cmp -s /tmp/c1.txt /tmp/c2.txt; then echo "SAME $name rc=$r1"; else echo "DIFF $name rc=$r1/$r2"; diff /tmp/c1.txt /tmp/c2.txt | head -4; fi; }
run node-version node --version
run npm-version npm --version
run pip-version python3 -m pip --version
run apt-policy apt-cache policy git
run dpkg-list sh -c 'dpkg -l | wc -l'
run git-log git -C /root/projects/waydefu-GPU log --oneline -5
run find-count sh -c 'find /usr/lib/python3.12 -name "*.py" | wc -l'
run ls-la sh -c 'ls -la /root/projects/clinic/node_modules | md5sum'
run tsc-version node /root/projects/clinic/node_modules/typescript/bin/tsc --version
D=/tmp/fp-shot; mkdir -p $D
LD_PRELOAD="$W/libf8fp.so /root/build/electron-probe/nopci/libnopci.so" SHOT_URL="file:///usr/share/doc/git/README.md" node --input-type=module -e '
import { createRequire } from "module"; const { chromium } = createRequire("/root/projects/world-unbound/package.json")("playwright");
const b = await chromium.launch(); const p = await b.newPage(); await p.goto("data:text/html,<h1>fastpath</h1>"); await p.screenshot({ path: "/tmp/fp-shot/a.png" }); await b.close(); console.log("chromium ok")' 2>&1 | tail -2
ls -la /tmp/fp-shot/a.png 2>&1 | cut -c1-60
python3 $W/perf.py 5 $W/job/perf-fp2.json
