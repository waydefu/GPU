import os,socket,random,array,subprocess,sys,time,struct
D=os.path.dirname(os.path.abspath(__file__)); sock='/tmp/r01s2b/fzp.sock'
random.seed(int(sys.argv[1]) if len(sys.argv)>1 else 1)
def start_dummy(nenv):
    env={'PROOT_L2S_DIR':'/x/.l2s'}; 
    for i in range(nenv): env['V%d'%i]='y'*10
    return subprocess.Popen(['/bin/bash','-c','exec -a proot %s/dummy --a=1 guestcmd'%D],env=env)
def msg(T,cwd,script,genv,elen=None):
    el=len(genv) if elen is None else elen
    return b'\0'.join([str(T).encode(),cwd,script,str(el).encode(),genv])
def send(m,fds=True):
    s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); s.connect(sock)
    r,w=os.pipe(); 
    anc=[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[w,w]))] if fds else []
    s.sendmsg([m],anc); s.settimeout(0.5)
    try: s.recv(100)
    except Exception: pass
    s.close(); os.close(r); os.close(w)
def mutate(b):
    b=bytearray(b)
    for _ in range(random.randint(0,6)):
        op=random.random(); 
        if b and op<0.4: b[random.randrange(len(b))]=random.randrange(256)
        elif op<0.6: del b[random.randrange(len(b)+1):][:random.randint(0,50)]
        elif op<0.8: b[random.randrange(len(b)+1):0]=os.urandom(random.randint(1,200))
        else: b+=b'\0'*random.randint(1,5)
    return bytes(b)
cases=[]
small=start_dummy(5); big=start_dummy(int(sys.argv[2]) if len(sys.argv)>2 else 400)
time.sleep(0.3)
base=lambda T:msg(T,b'/tmp',b'echo hi',b'A=1\0B=2\0')
n=0
for T in (small.pid,big.pid):
    send(base(T)); n+=1
for i in range(int(sys.argv[3]) if len(sys.argv)>3 else 2000):
    T=random.choice([small.pid,big.pid,random.randrange(1,40000)])
    b=base(T)
    if random.random()<0.5: b=mutate(b)
    if random.random()<0.15: b=msg(T,b'/tmp',b'x',b'A=1\0',elen=random.choice([0,1,10**6,2**31,2**63-1]))
    send(b,fds=random.random()<0.9); n+=1
small.kill(); big.kill(); print('sent',n)
