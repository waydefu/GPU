// mini daemon: accept, recvmsg (payload + up to 2 fds), reply "pid 1\nrc 0\n", close. Single-threaded.
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
int main(int c,char**v){ unlink(v[1]); int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strcpy(a.sun_path,v[1]); bind(s,(void*)&a,sizeof a); listen(s,64);
  static char buf[1<<17]; for(;;){ int k=accept(s,0,0); if(k<0)continue; char cb[CMSG_SPACE(2*sizeof(int))]; struct iovec iov={buf,sizeof buf}; struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=cb,.msg_controllen=sizeof cb};
    ssize_t n=recvmsg(k,&m,0); int nf=0; for(struct cmsghdr*h=CMSG_FIRSTHDR(&m);h;h=CMSG_NXTHDR(&m,h)) if(h->cmsg_type==SCM_RIGHTS){ nf=(h->cmsg_len-CMSG_LEN(0))/sizeof(int); int*f=(int*)CMSG_DATA(h); for(int i=0;i<nf;i++){ close(f[i]); } }
    char r[64]; int rl=snprintf(r,sizeof r,"pid 1\nrc %d\n", (n>0&&nf==2)?0:9); if(write(k,r,rl)<0){} close(k);} }
