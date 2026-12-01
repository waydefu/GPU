// R06 round2: stat-table interposer. modes via STC_MODE: rec (record to STC_FILE), rep (replay from table), pass (passthrough)
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
typedef struct { uint32_t plen; int32_t rc; int32_t err; struct stat64 st; } rec_t;
static int mode; static int rfd=-1;
#define HS (1<<16)
static rec_t *tab[HS]; static unsigned long hits, miss;
static unsigned long h(const char*s,size_t n){unsigned long x=1469598103934665603UL;for(size_t i=0;i<n;i++){x^=(unsigned char)s[i];x*=1099511628211UL;}return x;}
static int (*r_l)(const char*,struct stat64*); static int (*r_s)(const char*,struct stat64*);
static void ins(rec_t*r){unsigned long i=h((char*)(r+1),r->plen)&(HS-1);while(tab[i])i=(i+1)&(HS-1);tab[i]=r;}
static rec_t* look(const char*p){size_t n=strlen(p);unsigned long i=h(p,n)&(HS-1);while(tab[i]){if(tab[i]->plen==n&&!memcmp((char*)(tab[i]+1),p,n))return tab[i];i=(i+1)&(HS-1);}return 0;}
__attribute__((constructor)) static void init(void){
  r_l=dlsym(RTLD_NEXT,"lstat64"); r_s=dlsym(RTLD_NEXT,"stat64");
  char*m=getenv("STC_MODE"); mode=!m?0:!strcmp(m,"rec")?1:!strcmp(m,"rep")?2:0;
  if(mode==1) rfd=open(getenv("STC_FILE"),O_WRONLY|O_APPEND|O_CREAT,0644);
  if(mode==2){ int fd=open(getenv("STC_FILE"),O_RDONLY); struct stat64 s; fstat(fd,&s); char*b=mmap(0,s.st_size,PROT_READ,MAP_PRIVATE,fd,0); size_t o=0;
    while(o<(size_t)s.st_size){rec_t*r=(rec_t*)(b+o); ins(r); o+=sizeof(rec_t)+r->plen;} }
}
static int do_(const char*p,struct stat64*s,int is_l){
  int (*f)(const char*,struct stat64*)=is_l?r_l:r_s;
  if(mode==2&&p[0]!='/'){ rec_t*r=look(p); if(r){hits++; if(r->rc==0){*s=r->st;return 0;} errno=r->err; return -1;} miss++; }
  int rc=f(p,s); int e=errno;
  if(mode==1&&is_l&&p[0]!='/'){rec_t r={strlen(p),rc,rc?e:0}; if(!rc)r.st=*s; char buf[sizeof r+4096]; if(r.plen<4096){memcpy(buf,&r,sizeof r);memcpy(buf+sizeof r,p,r.plen);if(write(rfd,buf,sizeof r+r.plen)<0){}}}
  errno=e; return rc;}
int lstat64(const char*p,struct stat64*s){return do_(p,s,1);}
int stat64(const char*p,struct stat64*s){return do_(p,s,0);}
__attribute__((destructor)) static void fin(void){ if(mode==2&&getenv("STC_V"))fprintf(stderr,"hits=%lu miss=%lu\n",hits,miss);}
