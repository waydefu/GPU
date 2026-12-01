W=/data/data/com.termux/files/home/build/proot-fastpath
export F8FP_ROOT=/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs F8FP_BINDS=$(cat $W/job/binds.txt) F8FP_STATS=$W/dbg/why-$1.txt LC_ALL=C GIT_OPTIONAL_LOCKS=0
rm -f $W/dbg/why-$1.txt; cd /root; P=$W/dbg/libf8fp-why.so; nm=/root/projects/clinic/node_modules
case $1 in
 node) LD_PRELOAD=$P node -e "require('$nm/eslint'); require('$nm/firebase-admin'); console.log('ok')" ;;
 py) LD_PRELOAD=$P python3 -c "import asyncio, json, ssl, email.mime.text, http.client, sqlite3, decimal, urllib.request; print('ok')" ;;
esac
