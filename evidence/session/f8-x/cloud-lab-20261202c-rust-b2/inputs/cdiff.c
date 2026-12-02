// R07 S3：libFuzzer 解析層 harness。包住 R01 f8d 的 handle() 解析段，不改解析邏輯。
// harness v4（2026-12-02，Opus）：v3 再加兩件事——(a) 假 /proc/<peer>/status 的 Name 行（comm）取自 client 訊息第 2 欄（cwd）
//   的前 15 位元組，依核心規則跳脫 \n 與 \\（模擬 prctl(PR_SET_NAME)）；(b) -DFZ_IDENTITY_ORACLE 時，若解析走完而讀取的 T 不是假 status 的
//   真 TracerPid（1234），就 abort()（身分閘被繞過）。
// harness v3（2026-12-02，Opus）：在 R07 v2 之上只加一件事——readlink(/proc/<n>/exe)→回傳 FZ_EXE（f8d6 的允許清單閘）。
// 只做五件事：recvmsg→由 fuzz 資料供應；/proc 讀取→合成 blob；_exit→longjmp；dprintf→空操作；getsockopt(SO_PEERCRED)→假值。
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <errno.h>
#include <poll.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>
#include <sys/signalfd.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
static jmp_buf fz_jb; static const uint8_t *fz_data; static size_t fz_size; static int fz_nenv; static unsigned long fz_reached_end_cnt, fz_calls;
static void fz_exit(int rc){ (void)rc; longjmp(fz_jb,1); }
static int fz_T=-1; static char fz_comm[64];
static void fz_dump(char**av,int k);
static void fz_reached_end(void){ fz_reached_end_cnt++;
#ifdef FZ_IDENTITY_ORACLE
  if(fz_T!=1234){ fprintf(stderr,"FZ IDENTITY BYPASS: parse completed for T=%d (real TracerPid 1234), comm=[%s]\n",fz_T,fz_comm); abort(); }
#endif
}
static void fz_set_comm(const uint8_t*d,size_t n){   // Name 行：client 訊息第 2 欄前 15 位元組（遇 NUL 截止），依核心規則跳脫換行與反斜線
  const uint8_t*p=memchr(d,0,n); size_t k=0,o=0; if(p){ p++; while(p<d+n&&*p&&k<15){ uint8_t ch=*p++; k++; if(ch=='\n'){ fz_comm[o++]='\\'; fz_comm[o++]='n'; } else if(ch=='\\'){ fz_comm[o++]='\\'; fz_comm[o++]='\\'; } else fz_comm[o++]=(char)ch; } }
  if(!o) fz_comm[o++]='x'; fz_comm[o]=0; }
static int fz_dprintf(int c,const char*f,...){ (void)c;(void)f; return 0; }
static ssize_t fz_recvmsg(int c,struct msghdr*m,int fl){ (void)c;(void)fl; size_t cap=m->msg_iov[0].iov_len; size_t n=fz_size<cap?fz_size:cap; if(n) memcpy(m->msg_iov[0].iov_base,fz_data,n); m->msg_controllen=0; m->msg_control=0; return (ssize_t)n; }
static int fz_getsockopt(int s,int l,int o,void*v,socklen_t*len){ (void)s;(void)l;(void)o; struct ucred u={.pid=77,.uid=getuid(),.gid=getgid()}; memcpy(v,&u,sizeof u); *len=sizeof u; return 0; }
static void *fz_allocs[8192]; static int fz_nalloc;
static void *fz_malloc(size_t n){ void*p=malloc(n); if(p&&fz_nalloc<8192) fz_allocs[fz_nalloc++]=p; return p; }
static void *fz_calloc(size_t a,size_t b){ void*p=calloc(a,b); if(p&&fz_nalloc<8192) fz_allocs[fz_nalloc++]=p; return p; }
static void *fz_realloc(void*o,size_t n){ void*p=realloc(o,n); for(int i=0;i<fz_nalloc;i++) if(fz_allocs[i]==o){ fz_allocs[i]=p; return p; } if(p&&fz_nalloc<8192) fz_allocs[fz_nalloc++]=p; return p; }
static void fz_free_all(void){ for(int i=0;i<fz_nalloc;i++) free(fz_allocs[i]); fz_nalloc=0; }
static void fz_free(void*p){ for(int i=0;i<fz_nalloc;i++) if(fz_allocs[i]==p){ fz_allocs[i]=fz_allocs[--fz_nalloc]; break; } free(p); }
static char *slurp(const char *p, size_t *n);
#ifndef FZ_EXE
#define FZ_EXE "/fz/proot"
#endif
static ssize_t fz_readlink(const char*p,char*b,size_t n){ const char*e=FZ_EXE; size_t k=strlen(e); size_t L=strlen(p); if(L<4||strcmp(p+L-4,"/exe")) return -1; if(k>n) k=n; memcpy(b,e,k); return (ssize_t)k; }
#define readlink fz_readlink
#define malloc fz_malloc
#define calloc fz_calloc
#define realloc fz_realloc
#define free fz_free
#define _exit fz_exit
#define dprintf fz_dprintf
#define recvmsg fz_recvmsg
#define getsockopt fz_getsockopt
#define main f8d_orig_main
#include "gen_diff_src.c"
#undef main
#undef malloc
#undef calloc
#undef realloc
#undef free
#undef readlink
static char *slurp(const char *p, size_t *n){
  char tmp[8192]; size_t len=0; char *blob;
  if(strstr(p,"cmdline")){ fz_T=atoi(p+6); static const char c[]="proot\0--a=1\0--b=2\0guestcmd\0"; blob=fz_malloc(1<<16); memcpy(blob,c,sizeof c-1); len=sizeof c-1; }
  else if(strstr(p,"environ")){ blob=fz_malloc(1<<17); len=0; len+=sprintf(blob+len,"PROOT_L2S_DIR=/x/.l2s")+1; for(int i=0;i<fz_nenv;i++) len+=sprintf(blob+len,"V%d=yyyyyyyyyy",i)+1; }
  else if(strstr(p,"status")){ blob=fz_malloc(1<<16); len=sprintf(blob,"Name:\t%s\nUmask:\t0077\nState:\tR (running)\nTgid:\t77\nNgid:\t0\nPid:\t77\nPPid:\t1\nTracerPid:\t1234\n",fz_comm); }
  else return 0;
  (void)tmp; blob[len]=0; *n=len; return blob; }
int LLVMFuzzerTestOneInput(const uint8_t *d,size_t n){
  static int init=0; static int only_small=0; if(!init){ init=1; only_small=getenv("FZ_ONLY_SMALL")!=0; }
  if(n<1) return 0; static const int sel[4]={5,70,400,4000}; fz_nenv=only_small?5:sel[d[0]&3]; fz_data=d+1; fz_size=n-1; fz_calls++; fz_T=-1; fz_set_comm(fz_data,fz_size);
  if(setjmp(fz_jb)==0) handle(0);
  fz_free_all();
  return 0; }
__attribute__((destructor)) static void fz_stats(void){ fprintf(stderr,"FZ_STATS calls=%lu reached_end=%lu\n",fz_calls,fz_reached_end_cnt); }

/* difftest driver: one input file per argument; prints "<file>\tREJECT" or "<file>\tACCEPT\t<sha256 of normalized>".
   Normalized = TE entries, then argv after argv[0] (A[1..g) without --verbose*, guest part), NUL-separated, with a
   0x01 separator between the two lists. Hashing is done by the caller (python) from the hex dump printed here. */
static const char*fz_cur; static int fz_acc;
static void fz_dump(char**av,int k){ fz_acc=1; int nte=1+fz_nenv; printf("%s\tACCEPT\t",fz_cur);
  for(int i=2;i<2+nte;i++){ for(const unsigned char*p=(const unsigned char*)av[i];*p;p++) printf("%02x",*p); printf("00"); }
  printf("01");
  for(int i=2+nte+1;i<k;i++){ for(const unsigned char*p=(const unsigned char*)av[i];*p;p++) printf("%02x",*p); printf("00"); }
  printf("\n"); }
int main(int argc,char**argv){ RELAY=1; for(int a=1;a<argc;a++){ FILE*f=fopen(argv[a],"rb"); if(!f) continue; static uint8_t b[1<<18]; size_t n=fread(b,1,sizeof b,f); fclose(f);
  fz_cur=argv[a]; fz_acc=0; LLVMFuzzerTestOneInput(b,n); if(!fz_acc) printf("%s\tREJECT\n",argv[a]); fflush(stdout);} return 0; }
