# R02 v2：常駐 exec-server（在 PRoot 內執行；每請求 fork+exec，stdio 以 SCM_RIGHTS 傳遞）
import os,sys,socket,array,struct
path=sys.argv[1]
try: os.unlink(path)
except FileNotFoundError: pass
s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); s.bind(path); s.listen(16); print("ready",flush=True)
while True:
    c,_=s.accept()
    msg,anc,_,_=c.recvmsg(1<<20,socket.CMSG_LEN(12))
    fds=array.array("i")
    for l,t,d in anc:
        if l==socket.SOL_SOCKET and t==socket.SCM_RIGHTS: fds.frombytes(d[:len(d)-len(d)%4])
    parts=msg.split(b"\0")                       # cwd, nargs, args..., nenv, env...
    cwd=parts[0].decode(); na=int(parts[1]); args=[x.decode() for x in parts[2:2+na]]
    ne=int(parts[2+na]); env=dict(x.decode().split("=",1) for x in parts[3+na:3+na+ne] if b"=" in x)
    pid=os.fork()
    if pid==0:
        s.close(); c.close()
        for i,fd in enumerate(fds[:3]): os.dup2(fd,i)
        try: os.chdir(cwd); os.execvpe(args[0],args,env)
        except OSError as e: os._exit(127)
    _,st=os.waitpid(pid,0)
    c.sendall(struct.pack("i",os.waitstatus_to_exitcode(st))); c.close()
