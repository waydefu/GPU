set -u
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}; R=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs
export F8FP_ROOT=$R F8FP_BINDS=$(cat $W/job/binds.txt)
FX=/root/fp-fixture; T=/tmp/fp-fixture-tmp
rm -rf $FX $T; mkdir -p $FX/d/sub $T $FX/p; echo hi > $FX/d/file; echo x > $T/t
cd $FX/d && ln -s file rel && ln -s $FX/d/file abs && ln -s $T/t tobind && ln -s $T tobinddir && ln -s /proc/self toproc \
 && ln -s nowhere dangling && ln -s /nowhere dangling-abs && ln -s loop2 loop1 && ln -s loop1 loop2 && ln -s ../ sub/up && ln -s /usr tousr && ln -s /usr/share symshare \
 && ln -s / toroot && ln file hard && mkfifo fifo
mkdir $FX/noexec $FX/ro && echo y > $FX/noexec/f && chmod 600 $FX/noexec && chmod 500 $FX/ro
cd $FX/p && for m in 711 1777 2755; do mkdir d$m; chmod $m d$m; done && mkdir d300 && echo q > d300/x && chmod 300 d300 \
 && mkdir d000 d100 && chmod 000 d000 && chmod 100 d100 && for m in 000 444 4755 2711 0600; do echo z > f$m; chmod $m f$m; done && ln -s d000 l-d000
cd /
sleep 3   # fixtures older than libf8fp's 2 s ctime rule, or the fast path never sees them
PNPM=$(ls -d /root/projects/clinic/node_modules/.pnpm/eslint@*/node_modules/eslint | head -1)
{
for p in / /usr /usr/bin/git /usr/bin/python3 /etc/alternatives/editor /lib /lib/aarch64-linux-gnu/libc.so.6 /root/projects/waydefu-GPU/.git/HEAD \
  /root/projects/clinic/node_modules/eslint /root/projects/clinic/node_modules/eslint/package.json $PNPM/package.json $PNPM/lib/api.js \
  /proc/self /proc/self/exe /dev/null /tmp /tmp/fp-fixture-tmp/t /data/data/com.termux/files/home /sdcard /nonexistent /usr/ /usr/bin/git/ //usr//bin \
  /usr/../etc/hostname $FX/d/../d/file $FX/noexec/f $FX/noexec $FX/ro $R/etc/hostname $FX/d/hard $FX/d/fifo $FX/d/tobinddir/t $FX/d/tousr/bin/git /bin/.. /lib/../etc/hostname /etc/hostname/. /etc/hostname/.. /nonexistent2 /usr/nonexistent /usr/lib/nonexistent/ /storage/nonexistent /storage/self/nonexistent /data/data/com.termux/nonexistent /linkerconfig/nonexistent /mnt/nonexistent /bin/ /lib/ /usr/bin/ /etc/hostname/ /proc/self/ /nonexistent/ /nonexistent/../etc/hostname $FX/d/symshare/.. $FX/d/file/. /usr/./bin; do printf -- '-\t%s\n' "$p"; done
for p in toroot/usr toroot/etc/hostname toroot/nonexistent tousr/nonexistent nonexistent/x sub/nonexistent sub/nonexistent/ sub/up/nonexistent tobinddir/nonexistent .nonexistent file/ sub/up/ tobinddir/ dangling/ loop1/ fifo/ sub/ file rel abs tobind tobinddir dangling dangling-abs loop1 sub/up/file ../d/file . .. hard fifo toproc nonexistent tousr symshare/.. file/. nonexist/../file ./file ../d/file sub/up/..; do printf '%s\t%s\n' $FX/d "$p"; done
for p in d000/ l-d000/ d711/ f444/ d000 d100 d300 d711 d1777 d2755 f000 f444 f4755 f2711 f0600 l-d000 d711/x d300/x; do printf '%s\t%s\n' $FX/p "$p"; done
for p in t . ..; do printf '%s\t%s\n' $T "$p"; done
for p in usr etc/hostname root .; do printf '/\t%s\n' "$p"; done
for p in .git .git/HEAD HANDOFF.md evidence/session; do printf '/root/projects/waydefu-GPU\t%s\n' "$p"; done
printf '%s\tf\n' $FX/noexec
} > /tmp/fp-corpus.txt
echo "corpus $(wc -l < /tmp/fp-corpus.txt)"
rm -f /tmp/fp-stats*.txt
$W/fpdiff /tmp/fp-corpus.txt > /tmp/fp-out-proot.txt 2>&1
F8FP_STATS=/tmp/fp-stats.txt LD_PRELOAD=$W/libf8fp.so $W/fpdiff /tmp/fp-corpus.txt > /tmp/fp-out-fast.txt 2>&1
LD_PRELOAD=$W/mut/mut-nouid.so $W/fpdiff /tmp/fp-corpus.txt > /tmp/fp-out-mut.txt 2>&1
LD_PRELOAD=$W/mut/mut-dots.so $W/fpdiff /tmp/fp-corpus.txt > /tmp/fp-out-mutdots.txt 2>&1
cp /tmp/fp-out-mutdots.txt $W/job/
echo "fpdiff stats(pid hits falls): $(cat /tmp/fp-stats.txt)"
diff /tmp/fp-out-proot.txt /tmp/fp-out-mut.txt > /tmp/fp-diff-mut.txt; echo "R mutant(dots collapsed) diff lines: $(diff /tmp/fp-out-proot.txt /tmp/fp-out-mutdots.txt | grep -c '^[<>]')"
cp /tmp/fp-out-proot.txt /tmp/fp-out-fast.txt /tmp/fp-corpus.txt $W/job/
python3 $W/fpcompare.py /tmp/fp-out-proot.txt /tmp/fp-out-fast.txt "fpdiff fast vs proot" --shared-tmp
python3 $W/fpcompare.py /tmp/fp-out-proot.txt /tmp/fp-out-mut.txt "RED mut-nouid" --expect-diff --shared-tmp
python3 $W/fpcompare.py /tmp/fp-out-proot.txt /tmp/fp-out-mutdots.txt "RED mut-dots" --expect-diff --shared-tmp
for m in mut-noslashdir mut-noenoentparent mut-noenoentleaf; do LD_PRELOAD=$W/mut-open/$m.so $W/fpdiff /tmp/fp-corpus.txt > /tmp/fp-out-$m.txt 2>&1; python3 $W/fpcompare.py /tmp/fp-out-proot.txt /tmp/fp-out-$m.txt "RED $m" --expect-diff --shared-tmp; done
printf "vforktest: "; LD_PRELOAD=$W/libf8fp.so $W/vforktest
cd /root/projects/waydefu-GPU
for o in libf8fp v-O1 v-O0; do printf "$o rev-parse: "; LD_PRELOAD=$W/$o.so git rev-parse --git-dir 2>&1 | head -1; done
git -c core.checkStat=minimal status --porcelain=v2 --branch > /tmp/g1.txt 2>&1; LD_PRELOAD=$W/libf8fp.so F8FP_STATS=/tmp/fp-stats-git.txt git -c core.checkStat=minimal status --porcelain=v2 --branch > /tmp/g2.txt 2>&1
cmp -s /tmp/g1.txt /tmp/g2.txt && echo "git status SAME ($(wc -l < /tmp/g1.txt) lines) stats: $(cat /tmp/fp-stats-git.txt)" || { echo "git status DIFFERS"; diff /tmp/g1.txt /tmp/g2.txt | head -5; }
N='require("/root/projects/clinic/node_modules/eslint"); require("/root/projects/clinic/node_modules/firebase-admin"); const fs=require("fs"); let n=0; for (const f of fs.readdirSync("/usr/lib/python3.12")) { try { fs.statSync("/usr/lib/python3.12/"+f); n++ } catch {} } console.log("node ok", n)'
node -e "$N" > /tmp/n1.txt 2>&1; LD_PRELOAD=$W/libf8fp.so F8FP_STATS=/tmp/fp-stats-node.txt node -e "$N" > /tmp/n2.txt 2>&1
cmp -s /tmp/n1.txt /tmp/n2.txt && echo "node SAME: $(cat /tmp/n1.txt) stats: $(tr '\n' ' ' < /tmp/fp-stats-node.txt)" || { echo "node DIFFERS"; head -3 /tmp/n1.txt /tmp/n2.txt; }
P='import asyncio, json, ssl, email.mime.text, http.client, sqlite3, decimal, urllib.request, os; print("py ok", len(os.listdir("/usr/lib/python3.12")))'
python3 -c "$P" > /tmp/p1.txt 2>&1; LD_PRELOAD=$W/libf8fp.so F8FP_STATS=/tmp/fp-stats-py.txt python3 -c "$P" > /tmp/p2.txt 2>&1
cmp -s /tmp/p1.txt /tmp/p2.txt && echo "python SAME: $(cat /tmp/p1.txt) stats: $(cat /tmp/fp-stats-py.txt)" || { echo "python DIFFERS"; head -3 /tmp/p1.txt /tmp/p2.txt; }
