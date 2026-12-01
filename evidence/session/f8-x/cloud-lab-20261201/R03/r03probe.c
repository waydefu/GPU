// r03probe.c — R03 mechanism probes (CLOUD-x86_64-VM only)
//  pp  <cpuA> <cpuB>            pipe ping-pong between 2 processes; reports half-RTT ns  (cpu -1 = unbound)
//  ppspin <cpuA> <cpuB>         shared-memory flag ping-pong (no kernel) half-RTT ns  (cache-line transfer floor)
//  pt  <tracerCpu> <traceeCpu> <spin0|1> <n>   PTRACE_SYSCALL lockstep over getppid: ns per syscall (2 stops)
//  sec <nfilterinsn> <n>        native getppid cost with a seccomp BPF filter of N linear-compare insns (all ALLOW)
//  tr  <n>                      tracer-side op costs with a stopped tracee: GETREGSET, process_vm_readv, PTRACE_PEEKUSER
#define _GNU_SOURCE
#include <errno.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <elf.h>
#include <sys/user.h>

static inline uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static void pin(int c){ if(c<0)return; cpu_set_t s;CPU_ZERO(&s);CPU_SET(c,&s); if(sched_setaffinity(0,sizeof s,&s))perror("affinity"); }
static int cmpu(const void*a,const void*b){uint64_t x=*(uint64_t*)a,y=*(uint64_t*)b;return x<y?-1:x>y;}

static void mode_pp(int ca,int cb,int n){
  int p1[2],p2[2]; pipe(p1);pipe(p2);
  pid_t c=fork();
  if(c==0){pin(cb);char b;for(int i=0;i<n+1000;i++){read(p1[0],&b,1);write(p2[1],&b,1);}_exit(0);}
  pin(ca);char b='x';
  for(int i=0;i<1000;i++){write(p1[1],&b,1);read(p2[0],&b,1);}
  uint64_t t0=now();
  for(int i=0;i<n;i++){write(p1[1],&b,1);read(p2[0],&b,1);}
  uint64_t t1=now(); wait(NULL);
  printf("pp cpus=%d,%d n=%d half_rtt_ns=%.0f\n",ca,cb,n,(double)(t1-t0)/n/2);
}
static void mode_ppspin(int ca,int cb,int n){
  volatile uint64_t *f=mmap(0,4096,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
  pid_t c=fork();
  if(c==0){pin(cb);for(int i=0;i<n+1000;i++){while(f[0]!=(uint64_t)(2*i+1));f[8]=2*i+1;}_exit(0);}
  pin(ca);
  for(int i=0;i<1000;i++){f[0]=2*i+1;while(f[8]!=(uint64_t)(2*i+1));}
  // continue indices
  uint64_t t0=now();
  for(int i=1000;i<n+1000;i++){f[0]=2*i+1;while(f[8]!=(uint64_t)(2*i+1));}
  uint64_t t1=now(); wait(NULL);
  printf("ppspin cpus=%d,%d n=%d half_rtt_ns=%.0f\n",ca,cb,n,(double)(t1-t0)/n/2);
}
static void mode_pt(int ctr,int cte,int spin,int n){
  pid_t c=fork();
  if(c==0){pin(cte);ptrace(PTRACE_TRACEME,0,0,0);raise(SIGSTOP);
    for(int i=0;i<n+2000;i++)syscall(SYS_getppid); _exit(0);}
  pin(ctr);
  int st; waitpid(c,&st,0);
  ptrace(PTRACE_SETOPTIONS,c,0,PTRACE_O_EXITKILL);
  uint64_t t0=0; long stops=0; long target=2*2000; // warmup 2000 syscalls
  ptrace(PTRACE_SYSCALL,c,0,0);
  while(1){
    pid_t r;
    if(spin){ do{ r=waitpid(c,&st,WNOHANG);}while(r==0);} else r=waitpid(c,&st,0);
    if(r<0||!WIFSTOPPED(st))break;
    stops++;
    if(stops==target)t0=now();
    ptrace(PTRACE_SYSCALL,c,0,0);
  }
  uint64_t t1=now();
  // stops after warmup includes exit etc. approx
  long meas=stops-target;
  printf("pt tracer=%d tracee=%d spin=%d n=%d ns_per_stop=%.0f ns_per_syscall=%.0f\n",ctr,cte,spin,n,(double)(t1-t0)/meas,(double)(t1-t0)/meas*2);
}
static void mode_sec(int ninsn,int n){
  // linear filter: ninsn compares against distinct syscall numbers (none match getppid) then ALLOW
  struct sock_filter *f=calloc(ninsn*2+4,sizeof *f); int k=0;
  f[k++]=(struct sock_filter)BPF_STMT(BPF_LD|BPF_W|BPF_ABS,0);
  for(int i=0;i<ninsn;i++) f[k++]=(struct sock_filter)BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,1000+i,0,0);
  f[k++]=(struct sock_filter)BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW);
  struct sock_fprog p={k,f};
  prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0);
  if(ninsn>=0&&ninsn!=-1&&prctl(PR_SET_SECCOMP,SECCOMP_MODE_FILTER,&p))perror("seccomp");
  pin(0);
  for(int i=0;i<20000;i++)syscall(SYS_getppid);
  uint64_t t0=now();for(int i=0;i<n;i++)syscall(SYS_getppid);uint64_t t1=now();
  printf("sec insn=%d n=%d ns_per_syscall=%.1f\n",ninsn,n,(double)(t1-t0)/n);
}
static void mode_tr(int n){
  pid_t c=fork();
  if(c==0){ptrace(PTRACE_TRACEME,0,0,0);static char buf[256]="hello";raise(SIGSTOP);for(;;)pause();}
  int st;waitpid(c,&st,0);
  struct user_regs_struct regs; struct iovec iov={&regs,sizeof regs};
  char buf[256];struct iovec lo={buf,256},re={(void*)0x400000,256};
  uint64_t t0=now();for(int i=0;i<n;i++)ptrace(PTRACE_GETREGSET,c,(void*)NT_PRSTATUS,&iov);uint64_t t1=now();
  printf("tr GETREGSET ns=%.0f\n",(double)(t1-t0)/n);
  t0=now();for(int i=0;i<n;i++)process_vm_readv(c,&lo,1,&re,1,0);t1=now();
  printf("tr process_vm_readv(256B) ns=%.0f\n",(double)(t1-t0)/n);
  t0=now();for(int i=0;i<n;i++)ptrace(PTRACE_PEEKUSER,c,(void*)0,0);t1=now();
  printf("tr PEEKUSER ns=%.0f\n",(double)(t1-t0)/n);
  kill(c,SIGKILL);waitpid(c,&st,0);
}
int main(int argc,char**argv){
  if(argc<2)return 1;
  if(!strcmp(argv[1],"pp"))mode_pp(atoi(argv[2]),atoi(argv[3]),atoi(argv[4]));
  else if(!strcmp(argv[1],"ppspin"))mode_ppspin(atoi(argv[2]),atoi(argv[3]),atoi(argv[4]));
  else if(!strcmp(argv[1],"pt"))mode_pt(atoi(argv[2]),atoi(argv[3]),atoi(argv[4]),atoi(argv[5]));
  else if(!strcmp(argv[1],"sec"))mode_sec(atoi(argv[2]),atoi(argv[3]));
  else if(!strcmp(argv[1],"tr"))mode_tr(atoi(argv[2]));
  return 0;
}
