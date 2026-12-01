#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>
#include <sched.h>
#include <sys/prctl.h>
#include <sys/epoll.h>
static inline uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static int cmp(const void*a,const void*b){uint64_t x=*(uint64_t*)a,y=*(uint64_t*)b;return x<y?-1:x>y;}
int main(int argc,char**argv){
 long slack=atol(argv[1]); int req_us=atoi(argv[2]); int n=atoi(argv[3]);
 cpu_set_t s;CPU_ZERO(&s);CPU_SET(1,&s);sched_setaffinity(0,sizeof s,&s);
 if(slack>0)prctl(PR_SET_TIMERSLACK,slack);
 printf("timerslack_ns=%ld (current %d) req=%dus ",slack,(int)prctl(PR_GET_TIMERSLACK),req_us);
 uint64_t*v=malloc(8*n);int ep=epoll_create1(0);
 for(int i=0;i<n;i++){uint64_t a=now();struct epoll_event e;
   if(req_us>=1000)epoll_wait(ep,&e,1,req_us/1000); else {struct timespec t={0,req_us*1000};nanosleep(&t,0);}
   v[i]=now()-a;}
 qsort(v,n,8,cmp);printf("actual p50=%luns p95=%luns max=%luns overshoot_p50=%ldns\n",v[n/2],v[n*95/100],v[n-1],(long)v[n/2]-req_us*1000);}
