#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
extern char**environ;
int main(int argc,char**argv){
  int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strncpy(a.sun_path,argv[1],sizeof a.sun_path-1);
  if(connect(s,(void*)&a,sizeof a)){perror("connect");return 111;}
  static char buf[1<<20]; int n=0; char cwd[4096]; if(!getcwd(cwd,sizeof cwd))return 1;
  n+=snprintf(buf+n,sizeof buf-n,"%s",cwd)+1; n+=snprintf(buf+n,sizeof buf-n,"%d",argc-2)+1;
  for(int i=2;i<argc;i++) n+=snprintf(buf+n,sizeof buf-n,"%s",argv[i])+1;
  int ne=0; while(environ[ne])ne++; n+=snprintf(buf+n,sizeof buf-n,"%d",ne)+1;
  for(int i=0;i<ne;i++) n+=snprintf(buf+n,sizeof buf-n,"%s",environ[i])+1;
  struct iovec iov={buf,n}; char cb[CMSG_SPACE(12)]; memset(cb,0,sizeof cb);
  struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=cb,.msg_controllen=sizeof cb};
  struct cmsghdr*c=CMSG_FIRSTHDR(&m); c->cmsg_level=SOL_SOCKET;c->cmsg_type=SCM_RIGHTS;c->cmsg_len=CMSG_LEN(12);
  int fds[3]={0,1,2}; memcpy(CMSG_DATA(c),fds,12);
  if(sendmsg(s,&m,0)<0){perror("sendmsg");return 112;}
  int rc=0; if(read(s,&rc,4)!=4) return 113; return rc; }
