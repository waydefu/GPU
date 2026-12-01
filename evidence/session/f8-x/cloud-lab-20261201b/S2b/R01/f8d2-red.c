// S1/S2（R01）：f8d-fixed.c 的延伸。modes：direct（fd 直通，同前）／relay（daemon 持管道讀端，主程序結束後排空→回報 rc→之後丟棄）。
// 安全閘沿用修正版：SO_PEERCRED→TracerPid；欄位 NUL 邊界；elen 邊界；argv 以實際項數配置。
// 清理：client 斷線（rc 前）→ 對該請求的 tracer 送 SIGQUIT（上游 PRoot 會殺所有 tracee，含 setsid 離群者），再補 SIGTERM 到群組。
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
static int RELAY=0, NOQUIT=0;
// ---- 紅色對照改裝：原 f8d2 邏輯不變，只加（1）fork 故障注入（2）kill 守衛（目標 -1/0/1 → 記錄並 abort，不送訊號） ----
static int safe_kill(pid_t pid,int sig){ if(pid==-1||pid==0||pid==1){ dprintf(2,"KILLGUARD abort: kill(%d,%d) refused\n",(int)pid,sig); abort(); } return kill(pid,sig); }

static char *slurp(const char *p, size_t *n){ int fd=open(p,O_RDONLY); if(fd<0) return 0; size_t cap=1<<16,len=0; char*b=malloc(cap); ssize_t r; while((r=read(fd,b+len,cap-len-1))>0){len+=r; if(len+1>=cap){cap*=2;b=realloc(b,cap);}} close(fd); b[len]=0; *n=len; return b; }
static int split0(char *b,size_t n,char ***out){ int c=0; for(size_t i=0;i<n;i++) if(!b[i]) c++; char **v=calloc(c+2,sizeof*v); int k=0; size_t s=0; for(size_t i=0;i<n;i++) if(!b[i]){ v[k++]=b+s; s=i+1;} v[k]=0; *out=v; return k; }
static void wr_all(int fd,const char*b,ssize_t n,int*dead){ while(n>0&&!*dead){ ssize_t w=write(fd,b,n); if(w>0){b+=w;n-=w;continue;} if(w<0&&errno==EINTR) continue; if(w<0&&errno==EAGAIN){ struct pollfd pf={fd,POLLOUT,0}; poll(&pf,1,1000); continue;} *dead=1; } }
#define REJ do{dprintf(c,"rc 125\n");_exit(0);}while(0)
static void handle(int c){
  char buf[1<<17]; char cb[CMSG_SPACE(2*sizeof(int))];
  struct iovec iov={buf,sizeof buf-1}; struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=cb,.msg_controllen=sizeof cb};
  ssize_t n=recvmsg(c,&m,0); if(n<=0) _exit(1); buf[n]=0;
  int fds[2]={-1,-1}; for(struct cmsghdr*h=CMSG_FIRSTHDR(&m);h;h=CMSG_NXTHDR(&m,h)) if(h->cmsg_level==SOL_SOCKET&&h->cmsg_type==SCM_RIGHTS&&h->cmsg_len>=CMSG_LEN(2*sizeof(int))) memcpy(fds,CMSG_DATA(h),sizeof fds);
  { char*q=buf; for(int f=0;f<4;f++){ q=memchr(q,0,buf+n-q); if(!q) REJ; q++; } }
  char *p=buf; int T=atoi(p); p+=strlen(p)+1; char*cwd=p; p+=strlen(p)+1; char*script=p; p+=strlen(p)+1; size_t elen=strtoul(p,0,10); p+=strlen(p)+1; char*genv=p;
  if(p>buf+n||elen>(size_t)(buf+n-p)) REJ;
  struct ucred uc; socklen_t ul=sizeof uc; if(getsockopt(c,SOL_SOCKET,SO_PEERCRED,&uc,&ul)||uc.uid!=getuid()) REJ;
  { char sp[64]; snprintf(sp,sizeof sp,"/proc/%d/status",uc.pid); size_t sn; char*sb=slurp(sp,&sn); char*tp=sb?strstr(sb,"TracerPid:"):0; if(!tp||atoi(tp+10)!=T||T<=0) REJ; }
  char path[64]; size_t an,en; snprintf(path,sizeof path,"/proc/%d/cmdline",T); char*ab=slurp(path,&an); snprintf(path,sizeof path,"/proc/%d/environ",T); char*eb=slurp(path,&en);
  if(!ab||!eb) REJ;
  char **A,**TE; int na=split0(ab,an,&A); int nt=split0(eb,en,&TE);
  int g=0; for(int i=1;i<na;i++) if(A[i][0]!='-'){g=i;break;} if(g<2) REJ;
  const char*l2s=0; for(char**e=TE;*e;e++) if(!strncmp(*e,"PROOT_L2S_DIR=",14)) l2s=*e+14; if(!l2s) REJ;
  char root[4096]; snprintf(root,sizeof root,"%s",l2s); char*s=strrchr(root,'/'); if(s) *s=0;
  char **GE; int ng=split0(genv,elen,&GE);
  char **av=calloc((size_t)nt+na+ng+64,sizeof*av); int k=0;
  av[k++]="/usr/bin/env"; av[k++]="-i"; for(char**e=TE;*e;e++) av[k++]=*e;
  for(int i=0;i<g;i++){ if(!strncmp(A[i],"--verbose",9)) continue; av[k++]=A[i]; }   // 量測用：新 tracer 不繼承 verbose
  av[k++]="/usr/bin/env"; av[k++]="-i"; for(int i=0;i<ng;i++) av[k++]=GE[i];
  av[k++]="/bin/bash"; av[k++]="-c";
  // relay 模式：主程序 rc 由 fd 3 回報（bg 工作不持有 fd 3）；direct 模式沿用 exec 形式
  av[k++]= RELAY ? "cd -- \"$1\" 2>/dev/null || cd /root; /bin/bash -c \"$2\" 3>&-; r=$?; echo $r >&3; exit $r"
                 : "cd -- \"$0\" 2>/dev/null || cd /root; shift; exec \"$@\"";
  if(RELAY){ av[k++]="x"; av[k++]=cwd; av[k++]=script; }
  else { av[k++]=cwd; av[k++]="x"; av[k++]="/bin/bash"; av[k++]="-c"; av[k++]=script; }
  av[k]=0;
#ifdef FUZZ
  _exit(0);
#endif
  int po[2]={-1,-1},pe[2]={-1,-1},pr[2]={-1,-1}; int same=0;
  if(RELAY){ struct stat a,b; same=(fds[0]>=0&&fds[1]>=0&&!fstat(fds[0],&a)&&!fstat(fds[1],&b)&&a.st_dev==b.st_dev&&a.st_ino==b.st_ino);
    if(pipe2(po,O_CLOEXEC)||pipe2(pr,O_CLOEXEC)||(!same&&pipe2(pe,O_CLOEXEC))) _exit(1); }
  pid_t ch=-1; errno=EAGAIN; /* 故障注入 */
  if(ch==0){ setsid(); int nul=open("/dev/null",O_RDONLY); dup2(nul,0);
    if(RELAY){ dup2(po[1],1); dup2(same?po[1]:pe[1],2); dup2(pr[1],3); }
    else { if(fds[0]>=0) dup2(fds[0],1); if(fds[1]>=0) dup2(fds[1],2); }
    close(c); if(chdir(root)) _exit(126); execv("/usr/bin/env",av); _exit(127); }
  dprintf(c,"pid %d\n",ch);
  sigset_t bl,em; sigemptyset(&bl); sigaddset(&bl,SIGCHLD); sigprocmask(SIG_BLOCK,&bl,&em);
  int st=0;
  if(!RELAY){
    if(fds[0]>=0) close(fds[0]); if(fds[1]>=0) close(fds[1]);
    for(;;){ if(waitpid(ch,&st,WNOHANG)==ch) break; struct pollfd pf={c,POLLRDHUP,0}; int r=ppoll(&pf,1,0,&em); if(waitpid(ch,&st,WNOHANG)==ch) break;
      if(r>0&&(pf.revents&(POLLRDHUP|POLLHUP|POLLERR))){ if(!NOQUIT) safe_kill(ch,SIGQUIT); safe_kill(-ch,SIGTERM); waitpid(ch,&st,0); _exit(0);} }
    dprintf(c,"rc %d\n",WIFEXITED(st)?WEXITSTATUS(st):128+WTERMSIG(st)); _exit(0);
  }
  // ---- relay ----
  close(po[1]); close(pr[1]); if(!same) close(pe[1]);
  fcntl(po[0],F_SETFL,O_NONBLOCK); if(!same) fcntl(pe[0],F_SETFL,O_NONBLOCK);
  int rc_open=1, o_open=1,e_open=!same, rc=-1, dead_o=0, dead_e=0, forward=1, reaped=0, sock_open=1;
  char rb[16]; int rl=0; char data[65536];
  for(;;){
    struct pollfd pf[4]; int np=0, io=-1,ie=-1,ir=-1,is=-1;
    if(o_open){io=np; pf[np++]=(struct pollfd){po[0],POLLIN,0};}
    if(e_open){ie=np; pf[np++]=(struct pollfd){pe[0],POLLIN,0};}
    if(rc<0&&rc_open){ir=np; pf[np++]=(struct pollfd){pr[0],POLLIN,0};}
    if(sock_open&&rc<0){is=np; pf[np++]=(struct pollfd){c,POLLRDHUP,0};}
    if(!reaped&&waitpid(ch,&st,WNOHANG)==ch) reaped=1;
    if(reaped&&!o_open&&!e_open&&rc>=0) break;
    if(reaped&&rc<0){ rc=WIFEXITED(st)?WEXITSTATUS(st):128+WTERMSIG(st); goto drain; }
    if(np==0){ if(!reaped){ ppoll(0,0,0,&em); continue; } break; }
    int r=ppoll(pf,np,0,&em); if(r<0&&errno!=EINTR) break;
    if(io>=0&&(pf[io].revents&(POLLIN|POLLHUP|POLLERR))){ ssize_t k=read(po[0],data,sizeof data); if(k>0){ if(forward) wr_all(fds[0],data,k,&dead_o); } else if(k==0||(k<0&&errno!=EAGAIN&&errno!=EINTR)) o_open=0; }
    if(ie>=0&&(pf[ie].revents&(POLLIN|POLLHUP|POLLERR))){ ssize_t k=read(pe[0],data,sizeof data); if(k>0){ if(forward) wr_all(fds[1],data,k,&dead_e); } else if(k==0||(k<0&&errno!=EAGAIN&&errno!=EINTR)) e_open=0; }
    if(ir>=0&&(pf[ir].revents&(POLLIN|POLLHUP))){ ssize_t k=read(pr[0],rb+rl,sizeof rb-1-rl); if(k>0){ rl+=k; rb[rl]=0; if(strchr(rb,'\n')){ rc=atoi(rb); goto drain; } } else if(k==0){ rc_open=0; } }
    if(is>=0&&(pf[is].revents&(POLLRDHUP|POLLHUP|POLLERR))&&rc<0){   // client 在 rc 前斷線：清理
      if(!NOQUIT) safe_kill(ch,SIGQUIT); safe_kill(-ch,SIGTERM);
      for(int i=0;i<40&&!reaped;i++){ if(waitpid(ch,&st,WNOHANG)==ch) reaped=1; else usleep(50000); }
      if(!reaped){ safe_kill(ch,SIGKILL); waitpid(ch,&st,0);} _exit(0); }
    continue;
  drain:
    // 主程序結束：非阻塞排空既有資料→回報 rc→之後丟棄（不關讀端，背景工作不會收 SIGPIPE）
    for(int pass=0;pass<2;pass++){
      for(;;){ ssize_t k=read(po[0],data,sizeof data); if(k>0){ if(forward) wr_all(fds[0],data,k,&dead_o); continue;} if(k==0) o_open=0; break; }
      if(!same) for(;;){ ssize_t k=read(pe[0],data,sizeof data); if(k>0){ if(forward) wr_all(fds[1],data,k,&dead_e); continue;} if(k==0) e_open=0; break; } }
    dprintf(c,"rc %d\n",rc); forward=0; close(fds[0]); if(fds[1]!=fds[0]) close(fds[1]); close(c); sock_open=0; close(pr[0]);
  }
  _exit(0);
}
static void chld(int s){(void)s;}
int main(int argc,char**argv){
  const char*sp=argc>1?argv[1]:"ctl.sock"; if(argc>2&&!strcmp(argv[2],"relay")) RELAY=1; if(getenv("F8D_NO_QUIT")) NOQUIT=1; unlink(sp);
  int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strncpy(a.sun_path,sp,sizeof a.sun_path-1);
  if(bind(s,(void*)&a,sizeof a)||listen(s,64)){perror("bind");return 1;}
  struct sigaction sa={.sa_handler=chld}; sigemptyset(&sa.sa_mask); sigaction(SIGCHLD,&sa,0); signal(SIGPIPE,SIG_IGN);
  for(;;){ int c=accept(s,0,0); if(c<0){ while(waitpid(-1,0,WNOHANG)>0); continue;} if(fork()==0){ close(s); handle(c);} close(c); while(waitpid(-1,0,WNOHANG)>0); }
}
