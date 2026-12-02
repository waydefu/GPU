// S2b（R01）：f8d2.c 依 Haiku H3S2-1..8、11 修正。模式 direct／relay。
// 編譯期選項：-DF8D_FAULT_FORK（fork 回 -1，故障注入）、-DF8D_PREFIX_BUG（還原修正前的 fork 後不檢查，僅紅色對照）、
//            -DF8D_TEST_KILLGUARD（kill 目標為 -1/0/1 時記錄並 abort，而不是真的送訊號）、-DF8D_RED_CONTROL（不送 SIGQUIT）、
//            -DF8D_TEST_DELAY_US=N（fork 後、送 pid 前延遲，供「fork 後 daemon 被殺」測試）、-DF8D_TEST_EXEC="path"（以替身取代 env/proot，供 relay 路徑 fuzz）、
//            -DFUZZ（解析完成即 _exit，同 f8d-fixed 的 harness 位置）。
// 用法：f8d4 <sock> <direct|relay> [max_active=32] [resident_ttl_s=0(不限)] [root_override]
// f8d4＝f8d3 加『預設不限常駐時間』（2026-12-01 使用者裁決）。
// f8d6＝f8d4 加 ET-03 剩餘硬化（2026-12-02；f8d5 已撤回，故跳號）：
//   (1) 身分閘加 /proc/<T>/exe 允許清單（編譯期 -DF8D_TRACER_EXE="\"/abs/a:/abs/b\""，必填；比對 readlink 結果全字串）；
//   (2) 讀完 T 的 cmdline／environ／exe 後再驗一次 peer 的 TracerPid 仍為 T（防 pid 重用）；
//   (3) 准入加記憶體閘：MemAvailable < F8D_MEM_MIN_KB（預設 1500 MiB）或讀不到 → fork 前回 rc 125（client 原地執行）；
//   (4) 恢復 recvmsg 後的 buf[n]=0（f8d4 時被誤併進註解；現行解析有長度界限，未造成越界，但恢復 S3 fuzz 過的不變式）；
//   (5) 發行建置旗標與 readelf 驗證見 build-f8d6.sh。其餘行為與 f8d4 相同。
//   修正（2026-12-02，手機審查，PR #81）：TracerPid 改為錨定行首解析（"\nTracerPid:"），否則 peer 可把 comm 設成
//   「TracerPid:<pid>」偽造；exe 允許清單在讀完 T 的 cmdline／environ 後與 TracerPid 一起重驗。
// 測試用編譯期選項另有：-DF8D_MEMINFO="\"path\""（以假 meminfo 測記憶體閘）。
// 裝置建置：-DF8D_HOST_ENV=\"/data/data/com.termux/files/usr/bin/env\"（宿主側 env；guest 側仍是 /usr/bin/env）
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <errno.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#ifndef F8D_HOST_ENV
#define F8D_HOST_ENV "/usr/bin/env"
#endif
#ifndef F8D_TRACER_EXE
#error "f8d6 needs -DF8D_TRACER_EXE=\"/abs/path/proot[:/abs/path/proot2]\" (allowlist of tracer executables)"
#endif
#ifndef F8D_MEM_MIN_KB
#define F8D_MEM_MIN_KB (1500L*1024)        // AGENTS.md / f8-workstation 記憶體下限；與 f8x-guard 的 1500 MB（kB/1024）同單位
#endif
#ifndef F8D_MEMINFO
#define F8D_MEMINFO "/proc/meminfo"
#endif
static int RELAY=0, MAX_ACTIVE=32, RES_TTL=0;   // 2026-12-01 使用者裁決：常駐不限時間（0＝停用 TTL）；並行上限仍為 32
static const char *ROOT_OVERRIDE=0;
static volatile sig_atomic_t live=0;
// 所有 kill 經過這裡：目標 -1/0/1 永不送出（H3S2-1）。測試建置改為記錄並 abort。
static int safe_kill(pid_t pid,int sig){
  if(pid==-1||pid==0||pid==1){
#ifdef F8D_TEST_KILLGUARD
    dprintf(2,"KILLGUARD abort: kill(%d,%d) refused\n",(int)pid,sig); abort();
#else
    dprintf(2,"f8d: refusing kill(%d,%d)\n",(int)pid,sig); return -1;
#endif
  }
  return kill(pid,sig);
}
static char *slurp_unused_orig(const char *p, size_t *n){ int fd=open(p,O_RDONLY); if(fd<0) return 0; size_t cap=1<<16,len=0; char*b=malloc(cap); ssize_t r; while((r=read(fd,b+len,cap-len-1))>0){len+=r; if(len+1>=cap){cap*=2;b=realloc(b,cap);}} close(fd); b[len]=0; *n=len; return b; }
static int split0(char *b,size_t n,char ***out){ int c=0; for(size_t i=0;i<n;i++) if(!b[i]) c++; char **v=calloc(c+2,sizeof*v); int k=0; size_t s=0; for(size_t i=0;i<n;i++) if(!b[i]){ v[k++]=b+s; s=i+1;} v[k]=0; *out=v; return k; }
static void wr_all(int fd,const char*b,ssize_t n,int*dead){ while(n>0&&!*dead){ ssize_t w=write(fd,b,n); if(w>0){b+=w;n-=w;continue;} if(w<0&&errno==EINTR) continue; if(w<0&&errno==EAGAIN){ struct pollfd pf={fd,POLLOUT,0}; poll(&pf,1,1000); continue;} *dead=1; } }
static int parse_rc(const char*b,int n){   // 嚴格：換行前全為十進位數字、1..3 位、值 0..255；否則 -1
  const char*nl=memchr(b,'\n',n); if(!nl) return -1; int len=nl-b; if(len<1||len>3) return -1; int v=0; for(int i=0;i<len;i++){ if(b[i]<'0'||b[i]>'9') return -1; v=v*10+(b[i]-'0'); } return v<=255?v:-1; }
static int exe_allowed(const char*ex){   // 允許清單：冒號分隔的絕對路徑，與 readlink 結果逐字比對（含「 (deleted)」者必不符）
  const char*l=F8D_TRACER_EXE; size_t n=strlen(ex);
  while(*l){ const char*e=strchr(l,':'); size_t k=e?(size_t)(e-l):strlen(l); if(k==n&&!memcmp(l,ex,n)) return 1; if(!e) break; l=e+1; }
  return 0; }
static int peer_tracer(pid_t peer){   // peer 的 TracerPid；讀不到回 -1
  char sp[64]; snprintf(sp,sizeof sp,"/proc/%d/status",(int)peer); size_t sn; char*sb=slurp(sp,&sn); char*tp=sb?strstr(sb,"\nTracerPid:"):0; int t=tp?atoi(tp+11):-1; free(sb); return t; }   // 錨定行首：Name 行（comm）可由 peer 自設成「TracerPid:<pid>」（2026-12-02 手機實證）
static int tracer_exe_ok(pid_t T){   // /proc/<T>/exe 在允許清單內
  char ep[64], ex[4096]; snprintf(ep,sizeof ep,"/proc/%d/exe",(int)T); ssize_t xl=readlink(ep,ex,sizeof ex-1); if(xl<=0) return 0; ex[xl]=0; return exe_allowed(ex); }
static int mem_ok(void){   // MemAvailable（kB）≥ 下限；讀不到或格式不符 → 0（fail closed）
  char b[4096]; int fd=open(F8D_MEMINFO,O_RDONLY|O_CLOEXEC); if(fd<0) return 0; ssize_t r=read(fd,b,sizeof b-1); close(fd); if(r<=0) return 0; b[r]=0;
  char*p=strstr(b,"MemAvailable:"); if(!p) return 0; long kb=strtol(p+13,0,10); return kb>=F8D_MEM_MIN_KB; }
static void closefds(int*f){ if(f[0]>=0) close(f[0]); if(f[1]>=0&&f[1]!=f[0]) close(f[1]); }
#define REJ do{ closefds(fds); dprintf(c,"rc 125\n"); _exit(0);}while(0)
static void handle(int c){
  // H3S2-7：先驗 SO_PEERCRED（同 uid），再 recvmsg／解析
  struct ucred uc; socklen_t ul=sizeof uc; int fds[2]={-1,-1};
  if(getsockopt(c,SOL_SOCKET,SO_PEERCRED,&uc,&ul)||uc.uid!=getuid()){ dprintf(c,"rc 125\n"); _exit(0); }
  char buf[1<<17]; char cb[CMSG_SPACE(2*sizeof(int))];
  struct iovec iov={buf,sizeof buf-1}; struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=cb,.msg_controllen=sizeof cb};
  ssize_t n=recvmsg(c,&m,MSG_CMSG_CLOEXEC); if(n<=0) _exit(1); buf[n]=0;   // MSG_CMSG_CLOEXEC：收到的 client fd 不得跨 exec 洩漏進 tracee（否則背景工作會持有 client 的管道）
  for(struct cmsghdr*h=CMSG_FIRSTHDR(&m);h;h=CMSG_NXTHDR(&m,h)) if(h->cmsg_level==SOL_SOCKET&&h->cmsg_type==SCM_RIGHTS&&h->cmsg_len>=CMSG_LEN(2*sizeof(int))) memcpy(fds,CMSG_DATA(h),sizeof fds);
  { char*q=buf; for(int f=0;f<4;f++){ q=memchr(q,0,buf+n-q); if(!q) REJ; q++; } }
  char *p=buf; int T=atoi(p); p+=strlen(p)+1; char*cwd=p; p+=strlen(p)+1; char*script=p; p+=strlen(p)+1; size_t elen=strtoul(p,0,10); p+=strlen(p)+1; char*genv=p;
  if(p>buf+n||elen>(size_t)(buf+n-p)) REJ;
#ifndef F8D_TEST_NOGATE
  if(T<=0||peer_tracer(uc.pid)!=T) REJ;
  if(!tracer_exe_ok(T)) REJ;   // ET-03：tracer 必須是允許清單內的執行檔
#endif
  char path[64]; size_t an,en; snprintf(path,sizeof path,"/proc/%d/cmdline",T); char*ab=slurp(path,&an); snprintf(path,sizeof path,"/proc/%d/environ",T); char*eb=slurp(path,&en);
  if(!ab||!eb) REJ;
#ifndef F8D_TEST_NOGATE
  if(!tracer_exe_ok(T)||peer_tracer(uc.pid)!=T) REJ;   // 讀完 T 的資料後再驗一次 exe 與 TracerPid：T 若已結束、pid 被重用，這裡會不符
#endif
  char **A,**TE; int na=split0(ab,an,&A); int nt=split0(eb,en,&TE);
  int g=0; for(int i=1;i<na;i++) if(A[i][0]!='-'){g=i;break;} if(g<2) REJ;
  const char*l2s=0; for(char**e=TE;*e;e++) if(!strncmp(*e,"PROOT_L2S_DIR=",14)) l2s=*e+14; if(!l2s) REJ;
  char root[4096]; snprintf(root,sizeof root,"%s",ROOT_OVERRIDE?ROOT_OVERRIDE:l2s); if(!ROOT_OVERRIDE){ char*s=strrchr(root,'/'); if(s) *s=0; }
  char **GE; int ng=split0(genv,elen,&GE);
  char **av=calloc((size_t)nt+na+ng+64,sizeof*av); int k=0;
  av[k++]=F8D_HOST_ENV; av[k++]="-i"; for(char**e=TE;*e;e++) av[k++]=*e;
  for(int i=0;i<g;i++){ if(!strncmp(A[i],"--verbose",9)) continue; av[k++]=A[i]; }
  av[k++]="/usr/bin/env"; av[k++]="-i"; for(int i=0;i<ng;i++) av[k++]=GE[i];
  av[k++]="/bin/bash"; av[k++]="-c";
  av[k++]= RELAY ? "cd -- \"$1\" 2>/dev/null || cd /root; /bin/bash -c \"$2\" 3>&-; r=$?; echo $r >&3; exit $r"
                 : "cd -- \"$0\" 2>/dev/null || cd /root; shift; exec \"$@\"";
  if(RELAY){ av[k++]="x"; av[k++]=cwd; av[k++]=script; }
  else { av[k++]=cwd; av[k++]="x"; av[k++]="/bin/bash"; av[k++]="-c"; av[k++]=script; }
  av[k]=0;
fz_reached_end(); _exit(0);
  int po[2]={-1,-1},pe[2]={-1,-1},pr[2]={-1,-1}; int same=0;
  if(RELAY){ struct stat a,b; same=(fds[0]>=0&&fds[1]>=0&&!fstat(fds[0],&a)&&!fstat(fds[1],&b)&&a.st_dev==b.st_dev&&a.st_ino==b.st_ino);
    if(pipe2(po,O_CLOEXEC)||pipe2(pr,O_CLOEXEC)||(!same&&pipe2(pe,O_CLOEXEC))) REJ; }
#if defined(F8D_FAULT_FORK)
  pid_t ch=-1; errno=EAGAIN;
#else
  pid_t ch=fork();
#endif
#ifdef F8D_TEST_BADKILL
  if(ch<0){ safe_kill(ch,SIGQUIT); }   // 守衛自測：模擬『ch=-1 時走到清理 kill』，必須 abort 而不是送訊號
#endif
#ifndef F8D_PREFIX_BUG
  if(ch<0){ dprintf(2,"f8d: fork failed: %s\n",strerror(errno)); closefds(fds); dprintf(c,"rc 125\n"); _exit(0); }   // H3S2-1：尚未啟動任何東西
#endif
  if(ch==0){ setsid(); signal(SIGPIPE,SIG_DFL);   // H3S2-3：guest 不繼承 SIG_IGN
    sigset_t es; sigemptyset(&es); sigprocmask(SIG_SETMASK,&es,0);
    int nul=open("/dev/null",O_RDONLY); dup2(nul,0);
    if(RELAY){ if(fds[0]>=0) close(fds[0]); if(fds[1]>=0&&fds[1]!=fds[0]) close(fds[1]);   // relay：client 的 fd 只留在 handle；必須在 dup2 到 1/2/3 之前關（收到的 fd 號碼可能剛好是 3）
      dup2(po[1],1); dup2(same?po[1]:pe[1],2); dup2(pr[1],3); }
    else { if(fds[0]>=0) dup2(fds[0],1); if(fds[1]>=0) dup2(fds[1],2); }
    close(c); if(chdir(root)) _exit(126);
#ifdef F8D_TEST_EXEC
    { char *tav[]={(char*)F8D_TEST_EXEC,script,0}; execv(F8D_TEST_EXEC,tav); _exit(127); }
#else
    execv(F8D_HOST_ENV,av); _exit(127);
#endif
  }
#ifdef F8D_TEST_DELAY_US
  usleep(F8D_TEST_DELAY_US);
#endif
  dprintf(c,"pid %d\n",(int)ch);
  sigset_t bl,em; sigemptyset(&bl); sigaddset(&bl,SIGCHLD); sigprocmask(SIG_BLOCK,&bl,&em);
  int st=0;
#ifdef F8D_RED_CONTROL
  const int NOQUIT=1;
#else
  const int NOQUIT=0;
#endif
  if(!RELAY){
    closefds(fds);
    for(;;){ if(waitpid(ch,&st,WNOHANG)==ch) break; struct pollfd pf={c,POLLRDHUP,0}; int r=ppoll(&pf,1,0,&em); if(waitpid(ch,&st,WNOHANG)==ch) break;
      if(r>0&&(pf.revents&(POLLRDHUP|POLLHUP|POLLERR))){ if(!NOQUIT) safe_kill(ch,SIGQUIT); safe_kill(-ch,SIGTERM); waitpid(ch,&st,0); _exit(0);} }
    dprintf(c,"rc %d\n",WIFEXITED(st)?WEXITSTATUS(st):128+WTERMSIG(st)); _exit(0);
  }
  // ---- relay ----
  close(po[1]); close(pr[1]); if(!same) close(pe[1]);
  fcntl(po[0],F_SETFL,O_NONBLOCK); if(!same) fcntl(pe[0],F_SETFL,O_NONBLOCK); fcntl(pr[0],F_SETFL,O_NONBLOCK);
  int rc_open=1, o_open=1, e_open=!same, rc=-1, rc_from_pipe=0, dead_o=0, dead_e=0, forward=1, reaped=0, sock_open=1;
  char rb[64]; int rl=0; char data[65536]; time_t t_rc=0;
  for(;;){
    struct pollfd pf[4]; int np=0, io=-1,ie=-1,ir=-1,is=-1;
    if(o_open){io=np; pf[np++]=(struct pollfd){po[0],POLLIN,0};}
    if(e_open){ie=np; pf[np++]=(struct pollfd){pe[0],POLLIN,0};}
    if(rc<0&&rc_open){ir=np; pf[np++]=(struct pollfd){pr[0],POLLIN,0};}
    if(sock_open&&rc<0){is=np; pf[np++]=(struct pollfd){c,POLLRDHUP,0};}
    if(!reaped&&waitpid(ch,&st,WNOHANG)==ch) reaped=1;
    if(rc>=0&&t_rc==0) t_rc=time(0);
    if(reaped&&!o_open&&!e_open&&rc>=0) break;
    if(rc>=0&&RES_TTL>0&&time(0)-t_rc>RES_TTL){ if(!NOQUIT) safe_kill(ch,SIGQUIT); break; }   // 常駐上限
    if(reaped&&rc<0&&rc_open){   // H3S2-6：proot 已退出，先把 rc 管道讀完；只有管道 EOF 且無 rc 才當「未知」
      for(;;){ ssize_t kk=read(pr[0],rb+rl,sizeof rb-1-rl); if(kk>0){ rl+=kk; rb[rl]=0; if(memchr(rb,'\n',rl)){ rc=parse_rc(rb,rl); rc_from_pipe=(rc>=0); if(rc<0) rc_open=0; break; } if(rl>=(int)sizeof rb-1) break; continue; } if(kk==0) rc_open=0; break; }
      if(rc<0){ rc=WIFEXITED(st)?WEXITSTATUS(st):128+WTERMSIG(st); rc_from_pipe=0; }
      goto drain; }
    if(reaped&&rc<0&&!rc_open){ rc=WIFEXITED(st)?WEXITSTATUS(st):128+WTERMSIG(st); rc_from_pipe=0; goto drain; }
    if(np==0){ if(!reaped){ ppoll(0,0,0,&em); continue; } break; }
    struct timespec to={RES_TTL>0&&rc>=0?1:3600,0};
    int r=ppoll(pf,np,&to,&em); if(r<0&&errno!=EINTR) break;
    if(io>=0&&(pf[io].revents&(POLLIN|POLLHUP|POLLERR))){ ssize_t kk=read(po[0],data,sizeof data); if(kk>0){ if(forward) wr_all(fds[0],data,kk,&dead_o); } else if(kk==0||(kk<0&&errno!=EAGAIN&&errno!=EINTR)) o_open=0; }
    if(ie>=0&&(pf[ie].revents&(POLLIN|POLLHUP|POLLERR))){ ssize_t kk=read(pe[0],data,sizeof data); if(kk>0){ if(forward) wr_all(fds[1],data,kk,&dead_e); } else if(kk==0||(kk<0&&errno!=EAGAIN&&errno!=EINTR)) e_open=0; }
    if(ir>=0&&(pf[ir].revents&(POLLIN|POLLHUP))){
      ssize_t kk=read(pr[0],rb+rl,sizeof rb-1-rl);
      if(kk>0){ rl+=kk; rb[rl]=0; if(memchr(rb,'\n',rl)){ rc=parse_rc(rb,rl); if(rc>=0){ rc_from_pipe=1; goto drain; } rc_open=0; } else if(rl>=(int)sizeof rb-1){ rc_open=0; } }   // 滿而無換行：視為壞資料，不當 EOF，改走程序狀態
      else if(kk==0) rc_open=0; }
    if(is>=0&&(pf[is].revents&(POLLRDHUP|POLLHUP|POLLERR))&&rc<0){   // rc 前 client 斷線：清理
      if(!NOQUIT) safe_kill(ch,SIGQUIT);
      safe_kill(-ch,SIGTERM);
      for(int i=0;i<40&&!reaped;i++){ if(waitpid(ch,&st,WNOHANG)==ch) reaped=1; else usleep(50000); }
      if(!reaped){ safe_kill(ch,SIGKILL); waitpid(ch,&st,0);} _exit(0); }
    continue;
  drain:
    for(int pass=0;pass<2;pass++){
      for(;;){ ssize_t kk=read(po[0],data,sizeof data); if(kk>0){ if(forward) wr_all(fds[0],data,kk,&dead_o); continue;} if(kk==0) o_open=0; break; }
      if(!same) for(;;){ ssize_t kk=read(pe[0],data,sizeof data); if(kk>0){ if(forward) wr_all(fds[1],data,kk,&dead_e); continue;} if(kk==0) e_open=0; break; } }
    dprintf(c,"%s %d\n",rc_from_pipe?"rc":"rcx",rc); forward=0; closefds(fds); close(c); sock_open=0; close(pr[0]); rc_open=0;
  }
  _exit(0);
}
static void noop(int s){(void)s;}
static void chld(int s){ (void)s; int e=errno; while(waitpid(-1,0,WNOHANG)>0) live--; errno=e; }
int main(int argc,char**argv){
  if(argc<3){ fprintf(stderr,"usage: f8d6 <sock> <direct|relay> [max_active] [ttl_s]\n"); return 2; }
  const char*sp=argv[1]; RELAY=!strcmp(argv[2],"relay"); if(argc>3) MAX_ACTIVE=atoi(argv[3]); if(argc>4) RES_TTL=atoi(argv[4]); if(argc>5) ROOT_OVERRIDE=argv[5];
  struct sockaddr_un a={.sun_family=AF_UNIX};
  if(strlen(sp)>=sizeof a.sun_path){ fprintf(stderr,"f8d6: socket path too long (%zu >= %zu): %s\n",strlen(sp),sizeof a.sun_path,sp); return 2; }   // H3S2-5
  strcpy(a.sun_path,sp); unlink(sp);
  int s=socket(AF_UNIX,SOCK_STREAM,0);
  if(bind(s,(void*)&a,sizeof a)||listen(s,64)){perror("bind");return 1;}
  struct sigaction sa={.sa_handler=chld,.sa_flags=SA_RESTART}; sigemptyset(&sa.sa_mask); sigaction(SIGCHLD,&sa,0); signal(SIGPIPE,SIG_IGN);
  sigset_t chb,cho; sigemptyset(&chb); sigaddset(&chb,SIGCHLD);
  for(;;){ int c=accept(s,0,0); if(c<0) continue;
    sigprocmask(SIG_BLOCK,&chb,&cho);                                    // live 的增減不可與 SIGCHLD 處理函式交錯（否則計數漂移）
    if(live>=MAX_ACTIVE){ int lv=live; sigprocmask(SIG_SETMASK,&cho,0); dprintf(2,"f8d6: reject (cap) live=%d max=%d\n",lv,MAX_ACTIVE); dprintf(c,"rc 125\n"); close(c); continue; }   // H3S2-2：超過上限，啟動前拒絕
    if(!mem_ok()){ sigprocmask(SIG_SETMASK,&cho,0); dprintf(2,"f8d6: reject (MemAvailable < %ld kB or unreadable)\n",(long)F8D_MEM_MIN_KB); dprintf(c,"rc 125\n"); close(c); continue; }   // ET-03 准入：記憶體閘在 fork 前
    live++; pid_t h=fork(); if(h<0){ live--; sigprocmask(SIG_SETMASK,&cho,0); dprintf(c,"rc 125\n"); close(c); continue; }
    if(h>0) sigprocmask(SIG_SETMASK,&cho,0);
    if(h==0){ sigprocmask(SIG_SETMASK,&cho,0); struct sigaction nsa={.sa_handler=noop}; sigemptyset(&nsa.sa_mask); sigaction(SIGCHLD,&nsa,0); close(s); handle(c); } close(c); }
}
