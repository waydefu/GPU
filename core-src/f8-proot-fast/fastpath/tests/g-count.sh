# guest: run one workload once; $1 = name[:fast]
W=${F8FP_BUILD_DIR:-/data/data/com.termux/files/home/build/proot-fastpath}
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) GIT_OPTIONAL_LOCKS=0 LC_ALL=C
repo=/root/projects/waydefu-GPU; nm=/root/projects/clinic/node_modules
name=${1%:fast}; [ "$name" != "$1" ] && P=$W/libf8fp.so || P=
cd /root
case $name in
 none) LD_PRELOAD=$P /bin/true ;;
 git_status) LD_PRELOAD=$P git -C $repo -c core.checkStat=minimal status --porcelain | wc -l ;;
 walk_lstat) LD_PRELOAD=$P python3 -c "import os
n=0
for d,ds,fs in os.walk('$repo'):
 ds[:]=[x for x in ds if x!='.git']
 for f in fs: os.lstat(os.path.join(d,f)); n+=1
print(n)" ;;
 py_import) LD_PRELOAD=$P python3 -c "import asyncio, json, ssl, email.mime.text, http.client, sqlite3, decimal, urllib.request; print('ok')" ;;
 node_require) LD_PRELOAD=$P node -e "require('$nm/eslint'); require('$nm/firebase-admin'); console.log('ok')" ;;
 git_grep) LD_PRELOAD=$P git -C $repo grep -c -I proot | wc -l ;;
esac
echo "rc=$? $1"
