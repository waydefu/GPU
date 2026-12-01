// stat 迴圈微基準：depth-6 路徑 newfstatat；-p N 先 fork N 個行程（同一個 proot 下的 N 個 tracee）；印每次 syscall 平均 ns（各行程中位）。
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/wait.h>
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
int main(int c,char**v){ long n=100000; int p=1; const char*path="/usr/lib/x86_64-linux-gnu/../../share/doc/../../lib/x86_64-linux-gnu/libc.so.6";
  for(int i=1;i<c;i++){ if(!strcmp(v[i],"-n"))n=atol(v[++i]); else if(!strcmp(v[i],"-p"))p=atoi(v[++i]); else if(!strcmp(v[i],"-f"))path=v[++i]; }
  int pf[2]; pipe(pf); double t0=now();
  for(int k=0;k<p;k++) if(!fork()){ struct stat st; double a=now(); for(long i=0;i<n;i++) if(fstatat(AT_FDCWD,path,&st,0)){perror("stat");_exit(2);} double ns=(now()-a)/n; if(write(pf[1],&ns,sizeof ns)<0)_exit(3); _exit(0);}
  close(pf[1]); for(int k=0;k<p;k++){int s; wait(&s); if(!WIFEXITED(s)||WEXITSTATUS(s)){fprintf(stderr,"child fail\n");return 1;}}
  double tot=now()-t0, ns[64]; int m=0; while(m<p && read(pf[0],&ns[m],sizeof(double))==sizeof(double)) m++;
  double mean=0; for(int i=0;i<m;i++)mean+=ns[i]; mean=m?mean/m:0;
  printf("statloop p=%d n=%ld mean_ns_per_op=%.0f wall_ms=%.1f agg_ns_per_op=%.0f\n",p,n,mean,tot/1e6,tot/(n*(double)p)); return 0; }
