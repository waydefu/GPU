#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <linux/openat2.h>
static inline uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static long sc(long n,long a,long b,long c,long d,long e){return syscall(n,a,b,c,d,e);}
int main(int argc,char**argv){
 int n=atoi(argv[1]); const char*path=argv[2]; cpu_set_t s;CPU_ZERO(&s);CPU_SET(0,&s);sched_setaffinity(0,sizeof s,&s);
 struct stat st; char c[4096],link[32]; size_t hl=strlen(path); uint64_t t0,t1; volatile int sink=0;
 for(int i=0;i<20000;i++)fstatat(AT_FDCWD,path,&st,AT_SYMLINK_NOFOLLOW);
 t0=now();for(int i=0;i<n;i++)fstatat(AT_FDCWD,path,&st,AT_SYMLINK_NOFOLLOW);t1=now();
 printf("native fstatat           %7.0f ns\n",(double)(t1-t0)/n);
 // resolve-like: openat O_PATH + readlinkat /proc/self/fd/N + memcmp + fstat(fd) + close
 t0=now();for(int i=0;i<n;i++){int fd=sc(SYS_openat,AT_FDCWD,(long)path,O_PATH|O_CLOEXEC|O_NOFOLLOW,0,0);
   snprintf(link,sizeof link,"/proc/self/fd/%d",fd);long k=sc(SYS_readlinkat,AT_FDCWD,(long)link,(long)c,sizeof c-1,0);
   if((size_t)k!=hl||memcmp(c,path,hl))sink++; sc(SYS_fstat,fd,(long)&st,0,0,0); sc(SYS_close,fd,0,0,0,0);}
 t1=now();printf("resolve-like(4 syscalls) %7.0f ns  (sink=%d)\n",(double)(t1-t0)/n,sink);
 // without readlink validation (open O_PATH + fstat + close) — what a validation-free design would cost
 t0=now();for(int i=0;i<n;i++){int fd=sc(SYS_openat,AT_FDCWD,(long)path,O_PATH|O_CLOEXEC|O_NOFOLLOW,0,0);sc(SYS_fstat,fd,(long)&st,0,0,0);sc(SYS_close,fd,0,0,0,0);}
 t1=now();printf("open+fstat+close (no vfy)%7.0f ns\n",(double)(t1-t0)/n);
 // openat2 RESOLVE_NO_SYMLINKS|NO_MAGICLINKS|NO_XDEV + fstat + close (blocked on device: SIGSYS; x86 reference only)
 struct open_how how={.flags=O_PATH|O_CLOEXEC,.resolve=RESOLVE_NO_SYMLINKS|RESOLVE_NO_MAGICLINKS|RESOLVE_NO_XDEV};
 t0=now();for(int i=0;i<n;i++){int fd=sc(SYS_openat2,AT_FDCWD,(long)path,(long)&how,sizeof how,0);sc(SYS_fstat,fd,(long)&st,0,0,0);sc(SYS_close,fd,0,0,0,0);}
 t1=now();printf("openat2(NO_SYMLINKS)+fstat+close %7.0f ns [x86 ref only; openat2 SIGSYS on device]\n",(double)(t1-t0)/n);
 // stub overhead: indirect call through function pointer to a raw-syscall wrapper vs direct libc syscall()
 long (*volatile fp)(long,long,long,long,long,long)=(void*)sc;
 t0=now();for(int i=0;i<n;i++)fp(SYS_getppid,0,0,0,0,0);t1=now();double a=(double)(t1-t0)/n;
 t0=now();for(int i=0;i<n;i++)syscall(SYS_getppid);t1=now();double b=(double)(t1-t0)/n;
 t0=now();for(int i=0;i<n;i++){asm volatile("syscall"::"a"(SYS_getppid):"rcx","r11","memory");}t1=now();
 printf("getppid: via fnptr wrapper %.1f, libc syscall() %.1f, inline svc %.1f ns  => stub overhead ~%.1f ns\n",a,b,(double)(t1-t0)/n,a-(double)(t1-t0)/n);
 return 0;}
