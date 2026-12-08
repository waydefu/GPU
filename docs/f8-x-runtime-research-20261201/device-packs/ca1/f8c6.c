// f8c6 = f8c5 + F8C_FP（快速通道 P2 S2，2026-12-08）：環境 F8C_FP 恰為 "1" 時第 0 欄送 "<T>+fp"，請 f8d7 改用 fp tracer。
//   只有一個位元，不能指定路徑；F8C_* 照舊不轉進指令環境。其餘與 f8c5 相同。
// f8c5 = f8c4 + F8C_FALLBACK（見 here()）。以下為 f8c4 原註解。
// S2b client：H3S2-4（只有「確定尚未啟動」才 in-place；其餘未知狀態回 125 並報錯，不重跑）、H3S2-5（路徑過長拒絕）。
// f8c4＝f8c3 加 MSG_NOSIGNAL（2026-12-02，雲端重跑 f8d6 時發現）：daemon 在 accept 後、讀請求前就拒絕（記憶體閘、
//   並行上限）時，會回「rc 125」並立刻關閉連線。client 若在關閉之後才 sendmsg，f8c3 會被 SIGPIPE 殺掉（rc 141），
//   指令完全沒有執行（雲端 40 次中 37 次）。改用 MSG_NOSIGNAL 後 sendmsg 回 EPIPE，走既有的「送不出去 → daemon 沒收到 → 原地執行」。
// 2026-12-02：逐欄長度檢查取代無界 sprintf（見下方註解）。
// 測試用編譯期選項：-DF8C_TEST_DELAY_SEND_US=N（connect 後延遲再送，讓競爭必然發生）、-DF8C_TEST_SIGNAL_SEND（不加
//   MSG_NOSIGNAL，即 f8c3 行為，只作應紅對照）、-DF8C_TEST_BREAK_RC（沿用 f8c3 的語意應紅對照）。
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/socket.h>
#include <sys/un.h>
extern char **environ;
// f8c5（2026-12-02，D1 部署設計審查）：F8C_FALLBACK 設定時，所有「確定尚未啟動」的路徑改為 exec 該程式並帶同一份腳本
// （部署時是 f8-offload，它再走 v1 shard），不在介面 tracer 上原地執行。daemon 啟動後的行為與 f8c4 完全相同。
static const char*why="pre";   // hand-back reason, logged by f8-offload (D1 duplicate-execution reconciliation)
static void here(const char*sc){ const char*fb=getenv("F8C_FALLBACK");
  if(fb&&*fb){ setenv("F8D7_SKIP",why,1); execl(fb,fb,sc,(char*)0); }   // exec 失敗才落到原地執行
  execl("/bin/bash","bash","-c",sc,(char*)0); _exit(127); }
int main(int argc,char**argv){
  if(argc!=2){fprintf(stderr,"f8c: need exactly one script\n");return 2;}
  const char*sc=argv[1]; const char*sock=getenv("F8C_SOCK"); if(!sock) sock="ctl.sock";
  if(getenv("CLAUDE_PROJECT_DIR")||getenv("F8_NO_OFFLOAD")) here(sc);
  int T=0; FILE*f=fopen("/proc/self/status","r"); char l[256]; while(f&&fgets(l,sizeof l,f)) if(!strncmp(l,"TracerPid:",10)) T=atoi(l+10); if(f) fclose(f);
  if(!T) here(sc);
  struct sockaddr_un a={.sun_family=AF_UNIX};
  if(strlen(sock)>=sizeof a.sun_path){ fprintf(stderr,"f8c: socket path too long, running in place\n"); why="sock"; here(sc); }
  strcpy(a.sun_path,sock);
  int s=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0);
  if(connect(s,(void*)&a,sizeof a)){ why="conn"; here(sc); }                 // 連不上：確定沒有任何東西啟動
  char cwd[4096]; if(!getcwd(cwd,sizeof cwd)) strcpy(cwd,"/");
  // 2026-12-02（Fable 審查）：原本以無界 sprintf 寫入 128 KiB 緩衝，腳本約 13 萬位元組即溢位（ASan 實證）。
  // 改為逐欄檢查長度；放不下就在原地執行（daemon 尚未收到任何東西，不會重複執行）。
  static char buf[1<<17]; int n=0;
  { const char*fp=getenv("F8C_FP"); char tb[16]; int tl=snprintf(tb,sizeof tb,"%d%s",T,fp&&!strcmp(fp,"1")?"+fp":""); size_t cl=strlen(cwd), sl=strlen(sc);
    if(tl<0||(size_t)tl+1+cl+1+sl+1+32>sizeof buf-1){ why="big"; here(sc); }   // 32：留給 elen 欄位
    memcpy(buf+n,tb,(size_t)tl+1); n+=tl+1; memcpy(buf+n,cwd,cl+1); n+=(int)cl+1; memcpy(buf+n,sc,sl+1); n+=(int)sl+1; }
  char *eb=buf+n+32; size_t el=0; for(char**e=environ;*e;e++){ if(!strncmp(*e,"F8C_",4)) continue;   // f8c5: client settings are not the command's environment
    size_t k=strlen(*e)+1; if(eb+el+k>buf+sizeof buf-1){ why="big"; here(sc); } memcpy(eb+el,*e,k); el+=k; }
  n+=sprintf(buf+n,"%zu",el)+1; memmove(buf+n,eb,el); n+=el;
  struct iovec iov={buf,n}; char cb[CMSG_SPACE(2*sizeof(int))]; memset(cb,0,sizeof cb);
  struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=cb,.msg_controllen=sizeof cb};
  struct cmsghdr*c=CMSG_FIRSTHDR(&m); c->cmsg_level=SOL_SOCKET; c->cmsg_type=SCM_RIGHTS; c->cmsg_len=CMSG_LEN(2*sizeof(int)); int fds[2]={1,2}; memcpy(CMSG_DATA(c),fds,sizeof fds);
#ifdef F8C_TEST_DELAY_SEND_US
  usleep(F8C_TEST_DELAY_SEND_US);
#endif
#ifdef F8C_TEST_SIGNAL_SEND
  const int sflags=0;
#else
  const int sflags=MSG_NOSIGNAL;   // daemon 已拒絕並關閉時，回 EPIPE 而不是 SIGPIPE
#endif
  if(sendmsg(s,&m,sflags)<0){ why="send"; here(sc); }                         // 送不出去：daemon 沒收到，確定沒有任何東西啟動
  char r[128]; int len=0, started=0;
  for(;;){ ssize_t k=read(s,r+len,sizeof r-1-len);
    if(k<=0){ fprintf(stderr,"f8c: daemon closed the connection %s; NOT re-running the command (status unknown)\n",started?"after start":"before reporting a status"); return 125; }
    len+=k; r[len]=0; char*nl;
    while((nl=memchr(r,'\n',len))){ *nl=0;
      if(!strncmp(r,"pid ",4)) started=1;
      else if(!strncmp(r,"rc ",3)||!strncmp(r,"rcx ",4)){ int x=!strncmp(r,"rcx ",4); int rc=atoi(r+(x?4:3));
        if(x) fprintf(stderr,"f8c: exit status derived from the tracer (rc pipe gave none)\n");
        if(rc==125&&!started&&!x){ why="125"; here(sc); }                    // daemon 明確回報「尚未啟動」（閘門拒絕／上限／fork 失敗）
#ifdef F8C_TEST_BREAK_RC
        return rc==0?1:rc;      // 應紅對照：語意測試必須抓到 rc 0 被改成 1
#else
        return rc;
#endif
      }
      int rem=len-(nl-r)-1; memmove(r,nl+1,rem); len=rem; r[len]=0; }
    if(len>=(int)sizeof r-1){ fprintf(stderr,"f8c: protocol error\n"); return 125; } }
}
