#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
int main(int argc,char**argv){
  int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX};
  strncpy(a.sun_path,argv[1],sizeof a.sun_path-1);
  if(connect(s,(void*)&a,sizeof a)){perror("connect");return 111;}
  char cwd[4096]; getcwd(cwd,sizeof cwd); char buf[65536]; int n=snprintf(buf,sizeof buf,"%s%c%s",cwd,0,argv[2]);
  struct iovec iov={buf,n}; char cb[CMSG_SPACE(3*sizeof(int))]; memset(cb,0,sizeof cb);
  struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=cb,.msg_controllen=sizeof cb};
  struct cmsghdr*c=CMSG_FIRSTHDR(&m); c->cmsg_level=SOL_SOCKET;c->cmsg_type=SCM_RIGHTS;c->cmsg_len=CMSG_LEN(3*sizeof(int));
  int fds[3]={0,1,2}; memcpy(CMSG_DATA(c),fds,sizeof fds);
  if(sendmsg(s,&m,0)<0){perror("sendmsg");return 112;}
  int rc=0; if(read(s,&rc,4)!=4) return 113; return rc;
}
