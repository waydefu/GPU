// load generator: K threads, each one connection, request-response lines. usage: lg sock K N payload_bytes
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>
#include <time.h>
#include <sys/socket.h>
#include <sys/un.h>
static const char*SOCK; static int N, PB; static long long *lat[64]; static int KK;
static long long now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000LL+t.tv_nsec;}
static int cmp(const void*a,const void*b){long long x=*(long long*)a,y=*(long long*)b;return x<y?-1:x>y;}
static void*th(void*p){ long k=(long)p; int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strcpy(a.sun_path,SOCK);
  if(connect(s,(void*)&a,sizeof a)){perror("connect");exit(1);}
  char *pay; if(PB>=0){pay=malloc(PB+1); memset(pay,'x',PB); pay[PB]=0;} else {pay=malloc(-PB*40+16); int o=0; for(int q=0;q<-PB;q++) o+=sprintf(pay+o,"%s",""); pay[0]=0;}
  int MK=PB<0?-PB:0; char *many=0; if(MK){many=malloc(MK*40+16); int o=0; for(int q=0;q<MK;q++) o+=sprintf(many+o,"%s\"k%d\":\"vvvvvvvv\"",q?",":"",q); }
  char *req=malloc((PB>0?PB:MK*40)+512), *rsp=malloc(1<<16); lat[k]=malloc(sizeof(long long)*N);
  for(int i=-500;i<N;i++){ int n=MK? snprintf(req,MK*40+512,"{\"jsonrpc\":\"2.0\",\"id\":%d,\"method\":\"tools/call\",\"params\":{\"name\":\"echo\",\"arguments\":{%s,\"b\":1,\"c\":[1,2,3],\"d\":{\"e\":true}}}}\n",i+1000,many) : snprintf(req,PB+256,"{\"jsonrpc\":\"2.0\",\"id\":%d,\"method\":\"tools/call\",\"params\":{\"name\":\"echo\",\"arguments\":{\"a\":\"%s\",\"b\":1,\"c\":[1,2,3],\"d\":{\"e\":true}}}}\n",i+1000,pay);
    long long t0=now(); for(int o=0;o<n;){ssize_t w=write(s,req+o,n-o); if(w<=0)exit(2); o+=w;}
    int len=0; for(;;){ssize_t r=read(s,rsp+len,(1<<16)-len); if(r<=0)exit(3); len+=r; if(rsp[len-1]=='\n')break;}
    long long t1=now(); if(i>=0) lat[k][i]=t1-t0; }
  return 0; }
int main(int c,char**v){ SOCK=v[1]; KK=atoi(v[2]); N=atoi(v[3]); PB=atoi(v[4]); pthread_t t[64]; long long T0=now();
  for(long k=0;k<KK;k++)pthread_create(&t[k],0,th,(void*)k); for(int k=0;k<KK;k++)pthread_join(t[k],0); long long T1=now();
  long long*all=malloc(sizeof(long long)*N*KK); for(int k=0;k<KK;k++)memcpy(all+(long)k*N,lat[k],sizeof(long long)*N); qsort(all,N*KK,sizeof(long long),cmp); long M=(long)N*KK;
  printf("K=%d N=%d pay=%d  p50=%.1fus p95=%.1fus p99=%.1fus max=%.1fus  tput=%.0f req/s\n",KK,N,PB,all[M/2]/1e3,all[M*95/100]/1e3,all[M*99/100]/1e3,all[M-1]/1e3,M/((T1-T0)/1e9));
  return 0; }
