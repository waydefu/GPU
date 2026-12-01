#!/usr/bin/env python3
# R02 原型 H3：inotify 驅動的 fsmonitor 常駐程式（v2 hook 協定的後端）。原型：無鎖外持久化。
import os,sys,ctypes,struct,socket,select,time
repo=os.path.realpath(sys.argv[1]); sock=sys.argv[2]
libc=ctypes.CDLL("libc.so.6",use_errno=True)
IN_MODIFY=2;IN_ATTRIB=4;IN_CLOSE_WRITE=8;IN_MOVED_FROM=0x40;IN_MOVED_TO=0x80;IN_CREATE=0x100;IN_DELETE=0x200;IN_DELETE_SELF=0x400;IN_MOVE_SELF=0x800;IN_Q_OVERFLOW=0x4000;IN_IGNORED=0x8000;IN_ISDIR=0x40000000
MASK=IN_MODIFY|IN_ATTRIB|IN_CLOSE_WRITE|IN_MOVED_FROM|IN_MOVED_TO|IN_CREATE|IN_DELETE|IN_DELETE_SELF|IN_MOVE_SELF
fd=libc.inotify_init1(os.O_NONBLOCK)
wd2dir={}
def watch(d):
    w=libc.inotify_add_watch(fd,d.encode(),MASK)
    if w>=0: wd2dir[w]=d
epoch=str(int(time.time()*1000)); gen=0; log=[]   # (gen, relpath)
def rel(p): 
    r=os.path.relpath(p,repo); return "" if r=="." else r
def addtree(d):
    for root,dirs,_ in os.walk(d):
        if root==repo and ".git" in dirs: dirs.remove(".git")
        watch(root)
addtree(repo)
def drain():
    global gen,epoch
    while True:
        try: buf=os.read(fd,65536)
        except BlockingIOError: return
        i=0
        while i<len(buf):
            w,mask,_,ln=struct.unpack_from("iIII",buf,i); name=buf[i+16:i+16+ln].split(b"\0")[0].decode(errors="surrogateescape"); i+=16+ln
            if mask&IN_Q_OVERFLOW: epoch=str(int(time.time()*1000))+"o"; gen=0; log.clear(); continue
            d=wd2dir.get(w)
            if d is None: continue
            p=os.path.join(d,name) if name else d
            gen+=1; log.append((gen,rel(p)))
            if mask&IN_ISDIR and mask&(IN_CREATE|IN_MOVED_TO): addtree(p); gen+=1; log.append((gen,rel(p)+"/"))  # 目錄內既有內容視為全變
s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
try: os.unlink(sock)
except FileNotFoundError: pass
s.bind(sock); s.listen(8); print("ready",len(wd2dir),"watches",flush=True)
while True:
    c,_=s.accept(); tok=c.recv(4096).decode()
    drain()
    try: e,g=tok.split("@"); g=int(g)
    except Exception: e,g="",0
    if e!=epoch: out=f"{epoch}@{gen}\0/\0"       # 未知 token：全部視為已變
    else:
        ch=sorted({p for gg,p in log if gg>g})
        out=f"{epoch}@{gen}\0"+"".join(p+"\0" for p in ch)
        if any(p.endswith("/") for p in ch): out=f"{epoch}@{gen}\0/\0"
    c.sendall(out.encode()); c.close()
