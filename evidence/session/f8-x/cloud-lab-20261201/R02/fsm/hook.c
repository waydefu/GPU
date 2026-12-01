#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/un.h>
int main(int argc,char**argv){ // git: hook <version> <token>
  const char*sk=getenv("F8X_FSM_SOCK"); if(!sk){ fwrite("x@0\0/\0",1,6,stdout); return 0; } int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX};
  strncpy(a.sun_path,sk,sizeof a.sun_path-1);
  if(connect(s,(void*)&a,sizeof a)){ fwrite("x@0\0/\0",1,6,stdout); return 0; } // 後端不在：全部重掃（安全回退）
  const char*t=argc>2?argv[2]:""; write(s,t,strlen(t)); char b[1<<20]; ssize_t n; while((n=read(s,b,sizeof b))>0) fwrite(b,1,n,stdout); return 0; }
