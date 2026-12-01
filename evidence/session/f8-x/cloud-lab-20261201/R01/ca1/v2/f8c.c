// CA-1 原型 client：在 guest 內只做一次 exec；失敗一律 in-place 執行（行為同現行 f8-offload 的 here()）。
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
extern char **environ;
static void here(const char*sc){ execl("/bin/bash","bash","-c",sc,(char*)0); _exit(127); }
int main(int argc,char**argv){
  if(argc!=2){fprintf(stderr,"f8c: need exactly one script\n");return 2;}
  const char*sc=argv[1]; const char*sock=getenv("F8C_SOCK"); if(!sock) sock="ctl.sock";
  if(getenv("CLAUDE_PROJECT_DIR")||getenv("F8_NO_OFFLOAD")) here(sc);
  int T=0; FILE*f=fopen("/proc/self/status","r"); char l[256]; while(f&&fgets(l,sizeof l,f)) if(!strncmp(l,"TracerPid:",10)) T=atoi(l+10); if(f) fclose(f);
  if(!T) here(sc);
  int s=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strncpy(a.sun_path,sock,sizeof a.sun_path-1);
  if(connect(s,(void*)&a,sizeof a)) here(sc);
  char cwd[4096]; if(!getcwd(cwd,sizeof cwd)) strcpy(cwd,"/");
  static char buf[1<<17]; int n=0; n+=sprintf(buf+n,"%d",T)+1; n+=sprintf(buf+n,"%s",cwd)+1; n+=sprintf(buf+n,"%s",sc)+1;
  char *eb=buf+n+32; size_t el=0; for(char**e=environ;*e;e++){ size_t k=strlen(*e)+1; if(eb+el+k>buf+sizeof buf-1) here(sc); memcpy(eb+el,*e,k); el+=k; }
  n+=sprintf(buf+n,"%zu",el)+1; memmove(buf+n,eb,el); n+=el;
  struct iovec iov={buf,n}; char cb[CMSG_SPACE(2*sizeof(int))]; memset(cb,0,sizeof cb);
  struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=cb,.msg_controllen=sizeof cb};
  struct cmsghdr*c=CMSG_FIRSTHDR(&m); c->cmsg_level=SOL_SOCKET; c->cmsg_type=SCM_RIGHTS; c->cmsg_len=CMSG_LEN(2*sizeof(int)); int fds[2]={1,2}; memcpy(CMSG_DATA(c),fds,sizeof fds);
  if(sendmsg(s,&m,0)<0) here(sc);
  // 讀 "pid N\n" 與 "rc N\n"；若 daemon 回 rc 125（尚未啟動任何東西）→ in-place
  char r[128]; int len=0; int started=0;
  for(;;){ ssize_t k=read(s,r+len,sizeof r-1-len); if(k<=0){ if(started){fprintf(stderr,"f8c: lost daemon\n"); return 125;} here(sc);} len+=k; r[len]=0;
    char*nl; while((nl=memchr(r,'\n',len))){ *nl=0; if(!strncmp(r,"pid ",4)) started=1; else if(!strncmp(r,"rc ",3)){ int rc=atoi(r+3); if(rc==125&&!started) here(sc); return rc; } int rem=len-(nl-r)-1; memmove(r,nl+1,rem); len=rem; } }
}
