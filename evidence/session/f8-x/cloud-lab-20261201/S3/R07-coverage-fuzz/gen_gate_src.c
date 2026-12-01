// CA-1 原型（R01）：事件驅動派送 daemon。Termux 側常駐、位於所有 proot 之外。
// 以 unix socket 收 (T=呼叫者 tracer pid, cwd, guest environ, script)+SCM_RIGHTS(stdout,stderr)，
// 直接 fork 新 tracer，輸出直通呼叫者 fd（無檔案中轉、無 tail 輪詢、無 FIFO 輪詢）；rc 以訊息回傳。
// client 斷線 → 殺該指令的 process group（孤兒防護）。
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <errno.h>
#include <poll.h>
#include <sys/signalfd.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
static char *slurp_unused_orig(const char *p, size_t *n){ int fd=open(p,O_RDONLY); if(fd<0) return 0; size_t cap=1<<16,len=0; char*b=malloc(cap); ssize_t r; while((r=read(fd,b+len,cap-len-1))>0){len+=r; if(len+1>=cap){cap*=2;b=realloc(b,cap);}} close(fd); b[len]=0; *n=len; return b; }
static int split0(char *b,size_t n,char ***out){ int c=0; for(size_t i=0;i<n;i++) if(!b[i]) c++; char **v=calloc(c+2,sizeof*v); int k=0; size_t s=0; for(size_t i=0;i<n;i++) if(!b[i]){ v[k++]=b+s; s=i+1;} v[k]=0; *out=v; return k; }
static void handle(int c){
  char buf[1<<17]; char cb[CMSG_SPACE(2*sizeof(int))];
  struct iovec iov={buf,sizeof buf-1}; struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=cb,.msg_controllen=sizeof cb};
  ssize_t n=recvmsg(c,&m,0); if(n<=0) _exit(1); buf[n]=0;
  int fds[2]={-1,-1}; for(struct cmsghdr*h=CMSG_FIRSTHDR(&m);h;h=CMSG_NXTHDR(&m,h)) if(h->cmsg_level==SOL_SOCKET&&h->cmsg_type==SCM_RIGHTS) memcpy(fds,CMSG_DATA(h),sizeof fds);
  // 格式：T\0cwd\0script\0envlen\0<environ blob>
  { char*q=buf; for(int f=0;f<4;f++){ q=memchr(q,0,buf+n-q); if(!q){dprintf(c,"rc 125\n");_exit(0);} q++; } }
  char *p=buf; int T=atoi(p); p+=strlen(p)+1; char*cwd=p; p+=strlen(p)+1; char*script=p; p+=strlen(p)+1; size_t elen=strtoul(p,0,10); p+=strlen(p)+1; char*genv=p; if(p>buf+n||elen>(size_t)(buf+n-p)){dprintf(c,"rc 125\n");_exit(0);} 
  struct ucred uc; socklen_t ul=sizeof uc; if(getsockopt(c,SOL_SOCKET,SO_PEERCRED,&uc,&ul)||uc.uid!=getuid()){dprintf(c,"rc 125\n");_exit(0);} 
  {char sp[64]; snprintf(sp,sizeof sp,"/proc/%d/status",uc.pid); size_t sn; char*sb=slurp(sp,&sn); char*tp=sb?strstr(sb,"TracerPid:"):0; if(!tp||atoi(tp+10)!=T||T<=0){dprintf(c,"rc 125\n");_exit(0);} }
  char path[64]; size_t an,en; snprintf(path,sizeof path,"/proc/%d/cmdline",T); char*ab=slurp(path,&an); snprintf(path,sizeof path,"/proc/%d/environ",T); char*eb=slurp(path,&en);
  if(!ab||!eb){ dprintf(c,"rc 125\n"); _exit(0);}  // 呼叫者 tracer 不見了：client 會改走 in-place
  char **A,**TE; int na=split0(ab,an,&A); int nt=split0(eb,en,&TE);
  int g=0; for(int i=1;i<na;i++) if(A[i][0]!='-'){g=i;break;} if(g<2){dprintf(c,"rc 125\n"); _exit(0);}
  const char*l2s=0; for(char**e=TE;*e;e++) if(!strncmp(*e,"PROOT_L2S_DIR=",14)) l2s=*e+14; if(!l2s){dprintf(c,"rc 125\n"); _exit(0);}
  char root[4096]; snprintf(root,sizeof root,"%s",l2s); char*s=strrchr(root,'/'); if(s) *s=0;
  // guest environ（client 傳來，\0 分隔）
  char **GE; int ng=split0(genv,elen,&GE);
  // argv = env -i TE... TA... /usr/bin/env -i GE... /bin/bash -c '<cd; exec "$@">' cwd /bin/bash -c script
  char **av=calloc((size_t)nt+na+ng+64,sizeof*av); int k=0;
  av[k++]="/usr/bin/env"; av[k++]="-i"; for(char**e=TE;*e;e++) av[k++]=*e; for(int i=0;i<g;i++) av[k++]=A[i];
  av[k++]="/usr/bin/env"; av[k++]="-i"; for(int i=0;i<ng;i++) av[k++]=GE[i];
  av[k++]="/bin/bash"; av[k++]="-c"; av[k++]="cd -- \"$0\" 2>/dev/null || cd /root; shift; exec \"$@\""; av[k++]=cwd; av[k++]="x"; av[k++]="/bin/bash"; av[k++]="-c"; av[k++]=script; av[k]=0;
fz_reached_end(); _exit(0);
  pid_t ch=fork();
  if(ch==0){ setsid(); int nul=open("/dev/null",O_RDONLY); dup2(nul,0); if(fds[0]>=0) dup2(fds[0],1); if(fds[1]>=0) dup2(fds[1],2); close(c); if(chdir(root)) _exit(126); execv("/usr/bin/env",av); _exit(127); }
  if(fds[0]>=0) close(fds[0]); if(fds[1]>=0) close(fds[1]);
  dprintf(c,"pid %d\n",ch);
  // 事件驅動：同時等「子行程結束」與「client 斷線」。用 poll + SIGCHLD 管道太重；這裡 poll(socket,100ms)＋waitpid(WNOHANG) 的粗版，
  // 斷線以 POLLHUP/POLLRDHUP 即時觸發，子行程結束以 SIGCHLD 中斷 poll（EINTR）。
  sigset_t bl,em; sigemptyset(&bl); sigaddset(&bl,SIGCHLD); sigprocmask(SIG_BLOCK,&bl,&em); int st=0; for(;;){ if(waitpid(ch,&st,WNOHANG)==ch) break; struct pollfd pf={c,POLLRDHUP,0}; int r=ppoll(&pf,1,0,&em); if(waitpid(ch,&st,WNOHANG)==ch) break; if(r>0&&(pf.revents&(POLLRDHUP|POLLHUP|POLLERR))){ kill(-ch,SIGTERM); waitpid(ch,&st,0); _exit(0);} }
  int rc=WIFEXITED(st)?WEXITSTATUS(st):128+WTERMSIG(st); dprintf(c,"rc %d\n",rc); _exit(0);
}
static void chld(int s){(void)s;}
int main(int argc,char**argv){
  const char*sp=argc>1?argv[1]:"ctl.sock"; unlink(sp);
  int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strncpy(a.sun_path,sp,sizeof a.sun_path-1);
  if(bind(s,(void*)&a,sizeof a)||listen(s,64)){perror("bind");return 1;}
  struct sigaction sa={.sa_handler=chld}; sigemptyset(&sa.sa_mask); sigaction(SIGCHLD,&sa,0);
  signal(SIGPIPE,SIG_IGN);
  for(;;){ int c=accept(s,0,0); if(c<0){ if(errno==EINTR){ while(waitpid(-1,0,WNOHANG)>0); continue;} continue;} if(fork()==0){ close(s); handle(c);} close(c); while(waitpid(-1,0,WNOHANG)>0); }
}
