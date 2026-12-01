#!/bin/bash
cd "$(dirname "$0")/src-pn"
echo "lock acquired $(date -u +%T)"; rustc --version; cargo --version
python3 - <<'P'
import resource,subprocess,time
t=time.time(); r=subprocess.run(['cargo','build','--release','-j','4'],capture_output=True,text=True)
print(r.stdout[-300:],r.stderr[-1200:]); print('rc',r.returncode,'wall %.1fs'%(time.time()-t),'maxRSS_children_MB',resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss//1024)
P
ls -l target/release/proot | awk '{print $5}'; sha256sum target/release/proot
echo "--- cargo tree"; cargo tree --prefix none 2>/dev/null | sort -u
echo "end $(date -u +%T)"
