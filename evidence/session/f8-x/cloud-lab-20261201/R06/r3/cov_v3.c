#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <dirent.h>
#include <unistd.h>
static unsigned long c[28];
enum{XSTAT,LXSTAT,FXSTAT,FXSTATAT,STAT64,LSTAT64,FSTATAT64,FOPEN64,OPEN,OPEN64,OPENAT,OPENAT64,STAT,LSTAT,FSTATAT,STATX,OPENDIR,ACCESS,READLINK,FOPEN,EXECVE};
static const char*nm[]={"__xstat","__lxstat","__fxstat","__fxstatat","stat64","lstat64","fstatat64","fopen64","open","open64","openat","openat64","stat","lstat","fstatat","statx","opendir","access","readlink","fopen","execve"};
static void out(void){char b[512];int n=0;for(int i=0;i<21;i++)n+=snprintf(b+n,sizeof b-n,"%s=%lu ",nm[i],c[i]);b[n++]='\n';int fd=open(getenv("COV_OUT"),O_WRONLY|O_APPEND|O_CREAT,0644);write(fd,b,n);close(fd);}
__attribute__((constructor)) static void init(void){atexit(out);}
#define REAL(T,name,...) static T(*r)(__VA_ARGS__);if(!r)r=dlsym(RTLD_NEXT,name)
int open(const char*p,int fl,...){REAL(int,"open",const char*,int,...);c[OPEN]++;mode_t m=0;if(fl&(O_CREAT|O_TMPFILE)){va_list a;va_start(a,fl);m=va_arg(a,mode_t);va_end(a);}return r(p,fl,m);}
int open64(const char*p,int fl,...){REAL(int,"open64",const char*,int,...);c[OPEN64]++;mode_t m=0;if(fl&(O_CREAT|O_TMPFILE)){va_list a;va_start(a,fl);m=va_arg(a,mode_t);va_end(a);}return r(p,fl,m);}
int openat(int d,const char*p,int fl,...){REAL(int,"openat",int,const char*,int,...);c[OPENAT]++;mode_t m=0;if(fl&(O_CREAT|O_TMPFILE)){va_list a;va_start(a,fl);m=va_arg(a,mode_t);va_end(a);}return r(d,p,fl,m);}
int openat64(int d,const char*p,int fl,...){REAL(int,"openat64",int,const char*,int,...);c[OPENAT64]++;mode_t m=0;if(fl&(O_CREAT|O_TMPFILE)){va_list a;va_start(a,fl);m=va_arg(a,mode_t);va_end(a);}return r(d,p,fl,m);}
int stat(const char*p,struct stat*s){REAL(int,"stat",const char*,struct stat*);c[STAT]++;return r(p,s);}
int lstat(const char*p,struct stat*s){REAL(int,"lstat",const char*,struct stat*);c[LSTAT]++;return r(p,s);}
int fstatat(int d,const char*p,struct stat*s,int f){REAL(int,"fstatat",int,const char*,struct stat*,int);c[FSTATAT]++;return r(d,p,s,f);}
int statx(int d,const char*p,int f,unsigned m,struct statx*s){REAL(int,"statx",int,const char*,int,unsigned,struct statx*);c[STATX]++;return r(d,p,f,m,s);}
DIR*opendir(const char*p){REAL(DIR*,"opendir",const char*);c[OPENDIR]++;return r(p);}
int access(const char*p,int m){REAL(int,"access",const char*,int);c[ACCESS]++;return r(p,m);}
ssize_t readlink(const char*p,char*b,size_t n){REAL(ssize_t,"readlink",const char*,char*,size_t);c[READLINK]++;return r(p,b,n);}
FILE*fopen(const char*p,const char*m){REAL(FILE*,"fopen",const char*,const char*);c[FOPEN]++;return r(p,m);}

int stat64(const char*p,struct stat64*s){REAL(int,"stat64",const char*,struct stat64*);c[STAT64]++;return r(p,s);}
int lstat64(const char*p,struct stat64*s){REAL(int,"lstat64",const char*,struct stat64*);c[LSTAT64]++;return r(p,s);}
int fstatat64(int d,const char*p,struct stat64*s,int f){REAL(int,"fstatat64",int,const char*,struct stat64*,int);c[FSTATAT64]++;return r(d,p,s,f);}
FILE*fopen64(const char*p,const char*m){REAL(FILE*,"fopen64",const char*,const char*);c[FOPEN64]++;return r(p,m);}

int __xstat(int v,const char*p,struct stat*s){REAL(int,"__xstat",int,const char*,struct stat*);c[XSTAT]++;return r(v,p,s);}
int __lxstat(int v,const char*p,struct stat*s){REAL(int,"__lxstat",int,const char*,struct stat*);c[LXSTAT]++;return r(v,p,s);}
int __fxstat(int v,int fd,struct stat*s){REAL(int,"__fxstat",int,int,struct stat*);c[FXSTAT]++;return r(v,fd,s);}
int __fxstatat(int v,int d,const char*p,struct stat*s,int f){REAL(int,"__fxstatat",int,int,const char*,struct stat*,int);c[FXSTATAT]++;return r(v,d,p,s,f);}
int __xstat64(int v,const char*p,struct stat64*s){REAL(int,"__xstat64",int,const char*,struct stat64*);c[XSTAT]++;return r(v,p,s);}
int __lxstat64(int v,const char*p,struct stat64*s){REAL(int,"__lxstat64",int,const char*,struct stat64*);c[LXSTAT]++;return r(v,p,s);}
int __fxstat64(int v,int fd,struct stat64*s){REAL(int,"__fxstat64",int,int,struct stat64*);c[FXSTAT]++;return r(v,fd,s);}
int __fxstatat64(int v,int d,const char*p,struct stat64*s,int f){REAL(int,"__fxstatat64",int,int,const char*,struct stat64*,int);c[FXSTATAT]++;return r(v,d,p,s,f);}
