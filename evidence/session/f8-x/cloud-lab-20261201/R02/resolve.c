#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <stdint.h>
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
#define TAB (1<<16)
static const char* tab[TAB];
static uint64_t h(const char*s){uint64_t x=1469598103934665603ULL;while(*s){x^=(unsigned char)*s++;x*=1099511628211ULL;}return x;}
static int look(const char*s){uint64_t i=h(s)&(TAB-1);while(tab[i]){if(!strcmp(tab[i],s))return 1;i=(i+1)&(TAB-1);}return 0;}
int main(int c,char**v){
  // v[1]=已知路徑清單檔(每行一路徑)
  FILE*f=fopen(v[1],"r");char b[4096];int n=0;char**paths=malloc(sizeof(char*)*20000);
  while(fgets(b,sizeof b,f)){b[strcspn(b,"\n")]=0;char*p=strdup(b);paths[n++]=p;uint64_t i=h(p)&(TAB-1);while(tab[i])i=(i+1)&(TAB-1);tab[i]=p;}
  int R=200000;double t0=now();int hit=0;
  for(int i=0;i<R;i++)hit+=look(paths[i%n]);
  double t1=now();
  double tl=(t1-t0)/R; int M=20000;double t1b=now();
  for(int i=0;i<M;i++){char lnk[4096],pp[64];int fd=open(paths[i%n],O_PATH|O_NOFOLLOW);snprintf(pp,64,"/proc/self/fd/%d",fd);ssize_t k=readlink(pp,lnk,sizeof lnk);(void)k;close(fd);}
  double t2=now();
  printf("n=%d table_lookup_ns=%.1f hit=%d  opath_readlink_close_ns=%.0f\n",n,(t1-t0)/R*0+ (t1-(t1-0)) *0 + 0,hit,0.0);
  printf("table_lookup_ns=%.1f\nresolve_opath_readlink_ns=%.0f\n",tl, (t2-t1b)/M);
}
