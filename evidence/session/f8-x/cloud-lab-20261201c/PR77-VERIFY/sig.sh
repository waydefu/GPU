st() { sed -n 's/^\(Sig\(Blk\|Ign\)\):\s*/\1=/p' /proc/self/status | tr '\n' ' '; }
echo "A) blocked PIPE via python, then bash:"
python3 -I -c 'import os,signal; signal.pthread_sigmask(signal.SIG_BLOCK,[signal.SIGPIPE]); signal.signal(signal.SIGPIPE,signal.SIG_DFL); os.execv("/bin/bash",["bash","-c","sed -n \"s/^SigBlk:\\s*/SigBlk=/p;s/^SigIgn:\\s*/SigIgn=/p\" /proc/self/status | tr \"\\n\" \" \"; echo; seq 1 1000000 | head -1; echo PIPESTATUS=${PIPESTATUS[*]}"])' 2>&1
echo "B) python execv without resetting SIGPIPE (trap of fix (a) as written):"
python3 -I -c 'import os,signal; signal.pthread_sigmask(signal.SIG_SETMASK,[]); os.execv("/bin/sed",["sed","-n","s/^SigIgn:\\s*/SigIgn=/p;s/^SigBlk:\\s*/SigBlk=/p","/proc/self/status"])'
echo "C) python execv with SIGPIPE+SIGXFSZ reset to SIG_DFL:"
python3 -I -c 'import os,signal; signal.pthread_sigmask(signal.SIG_SETMASK,[]); signal.signal(signal.SIGPIPE,signal.SIG_DFL); signal.signal(signal.SIGXFSZ,signal.SIG_DFL); os.execv("/bin/sed",["sed","-n","s/^SigIgn:\\s*/SigIgn=/p;s/^SigBlk:\\s*/SigBlk=/p","/proc/self/status"])'
echo "D) env --default-signal=PIPE from a PIPE-blocked+ignored parent:"
env --version | head -1
python3 -I -c 'import os,signal; signal.pthread_sigmask(signal.SIG_BLOCK,[signal.SIGPIPE]); os.execv("/usr/bin/env",["env","--default-signal=PIPE","sed","-n","s/^SigIgn:\\s*/SigIgn=/p;s/^SigBlk:\\s*/SigBlk=/p","/proc/self/status"])'
echo "E) default, unblocked:"; bash -c 'seq 1 1000000 | head -1; echo PIPESTATUS=${PIPESTATUS[*]}'
echo "F) reading own status: rtk grep vs gawk vs sed"
/root/.cargo/bin/rtk grep SigIgn /proc/self/status 2>&1 | head -2
command -v gawk >/dev/null && gawk '/SigIgn/' /proc/self/status
sed -n '/SigIgn/p' /proc/self/status
