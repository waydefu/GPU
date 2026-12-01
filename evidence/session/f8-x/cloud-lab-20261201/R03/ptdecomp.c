// ptdecomp.c — non-root, ftrace-free decomposition of one PTRACE_SYSCALL syscall round (2 stops) using a shared
// monotonic timebase (CLOCK_MONOTONIC; on arm64 = arch timer, cross-core coherent). Portable to the phone.
// usage: ptdecomp <tracerCpu> <traceeCpu> <spin 0|1> <n>
#define _GNU_SOURCE
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static inline uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static void pin(int c){ if(c<0)return; cpu_set_t s;CPU_ZERO(&s);CPU_SET(c,&s); sched_setaffinity(0,sizeof s,&s);}
static int cmpd(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return x<y?-1:x>y;}
static void rep(const char*nm,double*v,int n){qsort(v,n,sizeof(double),cmpd);double s=0;for(int i=0;i<n;i++)s+=v[i];
 printf("  %-34s p50=%7.0f p95=%7.0f mean=%7.0f ns\n",nm,v[n/2],v[n*95/100],s/n);}
int main(int argc,char**argv){
 int ctr=atoi(argv[1]),cte=atoi(argv[2]),spin=atoi(argv[3]),n=atoi(argv[4]);
 uint64_t *sh=mmap(0,4096*64,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
 // sh[2*i]=tracee ts before syscall, sh[2*i+1]=tracee ts after
 pid_t c=fork();
 if(c==0){pin(cte);ptrace(PTRACE_TRACEME,0,0,0);raise(SIGSTOP);
  for(int i=0;i<n+200;i++){uint64_t a=now();syscall(SYS_getppid);uint64_t b=now();sh[(i%1024)*2]=a;sh[(i%1024)*2+1]=b;
   // tracer consumes per-iter via lockstep; write index is i
   }
  _exit(0);}
 pin(ctr);int st;waitpid(c,&st,0);ptrace(PTRACE_SETOPTIONS,c,0,PTRACE_O_EXITKILL);
 // We need per-iteration tracee ts; tracer reads them after exit-stop of iteration i+1 entry. Simplify: collect all and index by iter.
 // Tracer-side arrays
 double *Ln=malloc(8*n),*Gap=malloc(8*n),*Rw=malloc(8*n),*D1=malloc(8*n),*D2=malloc(8*n),*Cc=malloc(8*n);
 uint64_t *ta=malloc(8*(n+200)),*tb=malloc(8*(n+200)),*A1=malloc(8*(n+200)),*B1=malloc(8*(n+200)),*C1=malloc(8*(n+200)),*A2=malloc(8*(n+200)),*B2=malloc(8*(n+200)),*C2=malloc(8*(n+200));
 // tracee ts are in a ring of 1024; copy out right after each iteration's exit stop resumes? Tracee overwrites later; read at A1 of next iter.
 // simpler: tracer reads sh slot of previous iteration at each entry stop (tracee already wrote it since it passed that point).
 ptrace(PTRACE_SYSCALL,c,0,0);
 int it=0; int first=1;
 // Skip the stops belonging to raise/ptrace setup until we see getppid entries: use syscall nr via regs? Cheap: count stops. Stop pattern per getppid = 2 stops.
 // The tracee executes clock_gettime via vdso (no syscall), so stops come only from getppid + exit_group.
 for(it=0;it<n+200;it++){
  pid_t r;
  // entry stop
  if(spin){do{r=waitpid(c,&st,WNOHANG);}while(r==0);}else r=waitpid(c,&st,0);
  A1[it]=now(); if(r<0||!WIFSTOPPED(st))break;
  if(it>0){ // tracee ts for it-1 is complete
   int s=(it-1)%1024; ta[it-1]=sh[s*2]; tb[it-1]=sh[s*2+1]; }
  B1[it]=now(); ptrace(PTRACE_SYSCALL,c,0,0); C1[it]=now();
  if(spin){do{r=waitpid(c,&st,WNOHANG);}while(r==0);}else r=waitpid(c,&st,0);
  A2[it]=now(); if(r<0||!WIFSTOPPED(st))break;
  B2[it]=now(); ptrace(PTRACE_SYSCALL,c,0,0); C2[it]=now();
 }
 int m=0;
 for(int i=10;i<it-1&&m<n;i++){ // use iter i, tracee ts ta[i],tb[i] (available since we read at it+1)
  if(!ta[i])continue;
  Ln[m]=(double)A1[i]-ta[i];          // tracee->tracer notify (entry stop): syscall entry + ptrace_stop + wake tracer
  D1[m]=(double)B1[i]-A1[i];          // tracer dwell after entry wake
  Cc[m]=(double)C1[i]-B1[i];          // PTRACE_SYSCALL call duration (includes wake of tracee)
  Gap[m]=(double)A2[i]-B1[i];         // resume -> exit-stop observed by tracer (tracee wake + body + stop + tracer wake)
  D2[m]=(double)B2[i]-A2[i];
  Rw[m]=(double)tb[i]-B2[i];          // final resume -> tracee running again (userspace return)
  m++; }
 printf("ptdecomp tracer=%d tracee=%d spin=%d samples=%d (CLOUD-x86_64-VM unless run on phone)\n",ctr,cte,spin,m);
 rep("L1 tracee-before-svc -> tracer A1",Ln,m);
 rep("D1 tracer dwell (A1->B1)",D1,m);
 rep("C1 PTRACE_SYSCALL() call (B1->C1)",Cc,m);
 rep("G  resume->exit-stop seen (B1->A2)",Gap,m);
 rep("D2 tracer dwell (A2->B2)",D2,m);
 rep("R  final resume->tracee after svc",Rw,m);
 return 0;}
