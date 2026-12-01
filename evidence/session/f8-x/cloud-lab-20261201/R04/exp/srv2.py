import http.server,os,sys,json,time,subprocess,glob
OUT=sys.argv[1]; STRACE=int(sys.argv[2]) if len(sys.argv)>2 else 0
HZ=os.sysconf('SC_CLK_TCK')
def snap():
    res={}
    for p in glob.glob('/proc/[0-9]*'):
        try:
            cmd=open(p+'/cmdline','rb').read().replace(b'\0',b' ').decode()
        except: continue
        if 'chrome' not in cmd and 'Xvfb' not in cmd: continue
        pid=int(p.split('/')[-1])
        typ='xvfb' if 'Xvfb' in cmd else ('renderer' if '--type=renderer' in cmd else 'gpu' if '--type=gpu' in cmd else 'util' if '--type=' in cmd else 'browser')
        if 'chrome_crashpad' in cmd or 'zygote' in cmd and '--type=zygote' in cmd: typ='aux'
        for t in glob.glob(p+'/task/*'):
            try:
                comm=open(t+'/comm').read().strip(); st=open(t+'/stat').read().rsplit(')',1)[1].split()
                res[f'{pid}/{t.split("/")[-1]}']=(typ,comm,int(st[11])+int(st[12]))
            except: pass
    return res
def pids(typ):
    out=[]
    for p in glob.glob('/proc/[0-9]*'):
        try: cmd=open(p+'/cmdline','rb').read().replace(b'\0',b' ').decode()
        except: continue
        if 'chrome' in cmd and (('--type='+typ) in cmd if typ else '--type=' not in cmd) and 'crashpad' not in cmd: out.append(p.split('/')[-1])
    return out
state={}
log=[]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        d=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),os.environ.get('PAGE','page.html')),'rb').read()
        self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(d)
    def do_POST(self):
        n=int(self.headers.get('Content-Length') or 0);body=self.rfile.read(n).decode()
        name=self.path[1:]
        state[name]=(time.time(),snap(),body)
        if STRACE and name.startswith('start_'):
            ph=name[6:]
            ps=pids('renderer')+pids('gpu-process')+pids('')
            a=sum([['-p',x] for x in ps],[])
            state['strace_'+ph]=subprocess.Popen(['timeout','-s','INT','8','strace','-c','-f','-o',f'{OUT}.strace.{ph}.txt']+a,stderr=subprocess.DEVNULL)
        self.send_response(200);self.end_headers()
        if name=='quit':
            res={}
            for ph in sorted(k[6:] for k in state if k.startswith('start_') and not k.startswith('strace_')):
                t0,s0,_=state['start_'+ph];t1,s1,b=state['end_'+ph]
                dt=t1-t0;agg={};thr={}
                for k,(typ,comm,tk) in s1.items():
                    d=tk-(s0.get(k,(0,0,0))[2])
                    agg[typ]=agg.get(typ,0)+d
                    key=f'{typ}:{comm}';thr[key]=thr.get(key,0)+d
                res[ph]={'wall_s':dt,'cores_by_proc_type':{k:round(v/HZ/dt,4) for k,v in agg.items()},
                 'cores_by_thread':{k:round(v/HZ/dt,4) for k,v in sorted(thr.items(),key=lambda x:-x[1])[:14]},'client_report':b}
            json.dump(res,open(OUT+'.json','w'),indent=1)
            os._exit(0)
http.server.HTTPServer(('127.0.0.1',int(os.environ.get('PORT','8123'))),H).serve_forever()
