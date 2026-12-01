// R06 r07-cross: USER_NOTIF supervisor pool (N threads) vs M forked tracees (shared listener). newfstatat via syscall(). x86_64 only.
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <time.h>
#include <sys/syscall.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <stddef.h>
#include <linux/seccomp.h>
#include <linux/filter.h>
#include <linux/audit.h>
static int lfd; static volatile int stop;
static void* worker(void*a){
  struct seccomp_notif_sizes sz; syscall(SYS_seccomp,SECCOMP_GET_NOTIF_SIZES,0,&sz);
  struct seccomp_notif*rq=calloc(1,sz.seccomp_notif); struct seccomp_notif_resp*rs=calloc(1,sz.seccomp_notif_resp);
  while(!stop){ memset(rq,0,sz.seccomp_notif);
    if(ioctl(lfd,SECCOMP_IOCTL_NOTIF_RECV,rq)<0){ if(errno==EINTR)continue; break;}
    memset(rs,0,sz.seccomp_notif_resp); rs->id=rq->id; rs->flags=SECCOMP_USER_NOTIF_FLAG_CONTINUE;
    ioctl(lfd,SECCOMP_IOCTL_NOTIF_SEND,rs);} return 0;}
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
int main(int argc,char**argv){
  int N=atoi(argv[1]),M=atoi(argv[2]),K=atoi(argv[3]); int notify=argc>4?atoi(argv[4]):1;
  prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0);
  if(notify){
  struct sock_filter f[]={ BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,nr)),
    BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,__NR_newfstatat,0,1), BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_USER_NOTIF), BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW)};
  struct sock_fprog p={4,f}; lfd=syscall(SYS_seccomp,SECCOMP_SET_MODE_FILTER,SECCOMP_FILTER_FLAG_NEW_LISTENER,&p);
  if(lfd<0){perror("seccomp");return 1;}
  pthread_t th[16]; for(int i=0;i<N;i++)pthread_create(&th[i],0,worker,0);
  }
  char path[]="/usr/bin/true"; struct stat st; double t0=now();
  for(int m=0;m<M;m++){ if(!fork()){ double a=now(); for(int i=0;i<K;i++) syscall(__NR_newfstatat,AT_FDCWD,path,&st,0); double b=now(); printf("  tracee %d: %.2f us/op\n",m,(b-a)/K/1e3); fflush(stdout); _exit(0);} }
  int s; while(wait(&s)>0); double t1=now();
  printf("N=%d M=%d K=%d notify=%d wall=%.1f ms  aggregate=%.2f us/op (wall/(M*K))\n",N,M,K,notify,(t1-t0)/1e6,(t1-t0)/(double)(M*K)/1e3);
  fflush(stdout); _exit(0);}
