# R02 原型 H1：Python zygote（預載 import，fork 每個請求）。僅原型，無安全隔離。
import os,sys,socket,array,signal,struct
PRE=os.environ.get("ZYG_PRELOAD","requests,pydantic").split(",")
for m in PRE:
    if m: __import__(m)
path=sys.argv[1]
try: os.unlink(path)
except FileNotFoundError: pass
s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); s.bind(path); s.listen(16)
signal.signal(signal.SIGCHLD,signal.SIG_IGN) if False else None
print("ready",flush=True)
while True:
    c,_=s.accept()
    msg,anc,_,_=c.recvmsg(65536,socket.CMSG_LEN(3*4))
    fds=array.array("i")
    for lvl,typ,data in anc:
        if lvl==socket.SOL_SOCKET and typ==socket.SCM_RIGHTS: fds.frombytes(data[:len(data)-len(data)%4])
    cwd,code=msg.decode().split("\0",1)
    pid=os.fork()
    if pid==0:
        s.close()
        for i,fd in enumerate(fds[:3]): os.dup2(fd,i)
        os.chdir(cwd)
        rc=0
        try: exec(compile(code,"<zyg>","exec"),{"__name__":"__main__"})
        except SystemExit as e: rc=e.code if isinstance(e.code,int) else 0
        except BaseException: import traceback; traceback.print_exc(); rc=1
        sys.stdout.flush(); os._exit(rc)
    c2=c
    _,st=os.waitpid(pid,0)
    c.sendall(struct.pack("i",os.waitstatus_to_exitcode(st))); c.close()
