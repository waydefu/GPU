// ptreq.c — per-request ptrace timing after each stop (wait_task_inactive test). usage: ptreq tracerCpu traceeCpu spin n
#define _GNU_SOURCE
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/user.h>
#include <sys/wait.h>
#include <elf.h>
#include <time.h>
#include <unistd.h>
static inline uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static void pin(int c){ if(c<0)return; cpu_set_t s;CPU_ZERO(&s);CPU_SET(c,&s); sched_setaffinity(0,sizeof s,&s);}
static int cmpd(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return x<y?-1:x>y;}
static void rep(const char*nm,double*v,int n){qsort(v,n,sizeof(double),cmpd);double s=0;for(int i=0;i<n;i++)s+=v[i];
 printf("  %-26s p50=%7.0f p95=%7.0f p99=%8.0f p99.9=%9.0f max=%9.0f mean=%7.0f\n",nm,v[n/2],v[n*95/100],v[n*99/100],v[(long)n*999/1000],v[n-1],s/n);}
int main(int argc,char**argv){
 int ctr=atoi(argv[1]),cte=atoi(argv[2]),spin=atoi(argv[3]),n=atoi(argv[4]);
 pid_t c=fork();
 if(c==0){pin(cte);ptrace(PTRACE_TRACEME,0,0,0);raise(SIGSTOP);for(int i=0;i<n+100;i++)syscall(SYS_getppid);_exit(0);}
 pin(ctr);int st;waitpid(c,&st,0);ptrace(PTRACE_SETOPTIONS,c,0,PTRACE_O_EXITKILL);
 struct user_regs_struct r;struct iovec iov={&r,sizeof r};
 double *q1=malloc(8*n),*q2=malloc(8*n),*q3=malloc(8*n),*cn=malloc(8*n);int m=0;
 ptrace(PTRACE_SYSCALL,c,0,0);
 for(int i=0;i<n+100;i++){
  pid_t w; // entry stop
  if(spin){do{w=waitpid(c,&st,WNOHANG);}while(w==0);}else w=waitpid(c,&st,0);
  if(w<0||!WIFSTOPPED(st))break;
  uint64_t a=now();ptrace(PTRACE_GETREGSET,c,(void*)NT_PRSTATUS,&iov);uint64_t b=now();
  ptrace(PTRACE_GETREGSET,c,(void*)NT_PRSTATUS,&iov);uint64_t d=now();
  ptrace(PTRACE_PEEKUSER,c,(void*)0,0);uint64_t e=now();
  ptrace(PTRACE_SYSCALL,c,0,0);uint64_t f=now();
  if(i>=100&&m<n){q1[m]=b-a;q2[m]=d-b;q3[m]=e-d;cn[m]=f-e;m++;}
  if(spin){do{w=waitpid(c,&st,WNOHANG);}while(w==0);}else w=waitpid(c,&st,0);
  if(w<0||!WIFSTOPPED(st))break;
  ptrace(PTRACE_SYSCALL,c,0,0);
 }
 printf("ptreq tracer=%d tracee=%d spin=%d samples=%d\n",ctr,cte,spin,m);
 rep("1st request GETREGSET",q1,m);rep("2nd request GETREGSET",q2,m);rep("3rd request PEEKUSER",q3,m);rep("resume PTRACE_SYSCALL",cn,m);
}
