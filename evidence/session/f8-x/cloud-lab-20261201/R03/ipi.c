// ipi.c — pure IPI round-trip probe via membarrier(PRIVATE_EXPEDITED): the kernel IPIs every CPU currently running a thread of this mm and waits for ack.
// No task wakeup, no idle exit when the other thread is spinning on its CPU. usage: ipi <callerCpu> <spinCpu|-1> <n>
#define _GNU_SOURCE
#include <linux/membarrier.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
static volatile int stop;
static int spincpu;
static void pin(int c){cpu_set_t s;CPU_ZERO(&s);CPU_SET(c,&s);sched_setaffinity(0,sizeof s,&s);}
static void*spinner(void*a){pin(spincpu);while(!stop)asm volatile("");return 0;}
static inline uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static int cmp(const void*a,const void*b){uint64_t x=*(uint64_t*)a,y=*(uint64_t*)b;return x<y?-1:x>y;}
int main(int argc,char**argv){
 int cc=atoi(argv[1]);spincpu=atoi(argv[2]);int n=atoi(argv[3]);
 if(syscall(SYS_membarrier,MEMBARRIER_CMD_REGISTER_PRIVATE_EXPEDITED,0,0)){perror("register");return 1;}
 pin(cc);pthread_t t;if(spincpu>=0)pthread_create(&t,0,spinner,0);usleep(100000);
 uint64_t*v=malloc(8*n);
 for(int i=0;i<2000;i++)syscall(SYS_membarrier,MEMBARRIER_CMD_PRIVATE_EXPEDITED,0,0);
 for(int i=0;i<n;i++){uint64_t a=now();syscall(SYS_membarrier,MEMBARRIER_CMD_PRIVATE_EXPEDITED,0,0);v[i]=now()-a;}
 stop=1;qsort(v,n,8,cmp);
 printf("ipi caller=%d spinner=%d n=%d p50=%luns p95=%luns p99=%luns\n",cc,spincpu,n,v[n/2],v[n*95/100],v[n*99/100]);return 0;}
