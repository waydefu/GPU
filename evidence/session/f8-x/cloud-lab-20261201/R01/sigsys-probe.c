// R01: 以 ptrace 觀察 SIGSYS 的 si_syscall，定位 app seccomp 擋下的 syscall。
// 用法: sigsys-probe [-d NR] -- cmd args...   (-d 僅供雲端紅色對照：在子行程自設 filter，對 NR 回 SIGSYS)
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <signal.h>
#include <sys/ptrace.h>
#include <sys/wait.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <linux/seccomp.h>
#include <linux/filter.h>
#include <linux/audit.h>
#include <stddef.h>
int main(int argc,char**argv){
  int deny=-1,i=1;
  if(argc>2&&!strcmp(argv[1],"-d")){deny=atoi(argv[2]);i=3;}
  if(i<argc&&!strcmp(argv[i],"--"))i++;
  if(i>=argc){fprintf(stderr,"usage\n");return 2;}
  pid_t p=fork();
  if(!p){
    ptrace(PTRACE_TRACEME,0,0,0);
    if(deny>=0){
      struct sock_filter f[]={
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,nr)),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,deny,0,1),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_TRAP),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW)};
      struct sock_fprog pr={4,f};
      prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0);
      if(prctl(PR_SET_SECCOMP,SECCOMP_MODE_FILTER,&pr)){perror("seccomp");_exit(99);}
    }
    raise(SIGSTOP);
    execvp(argv[i],argv+i); perror("exec"); _exit(127);
  }
  int st; waitpid(p,&st,0);
  ptrace(PTRACE_SETOPTIONS,p,0,PTRACE_O_EXITKILL|PTRACE_O_TRACESYSGOOD);
  ptrace(PTRACE_CONT,p,0,0);
  int sig_to_deliver=0;
  for(;;){
    pid_t w=waitpid(p,&st,0); if(w<0)break;
    if(WIFEXITED(st)){printf("exit=%d\n",WEXITSTATUS(st));return 0;}
    if(WIFSIGNALED(st)){printf("killed by signal %d (%s)  [未被 tracer 先攔到 SIGSYS 的 signal-delivery-stop]\n",WTERMSIG(st),strsignal(WTERMSIG(st)));return 1;}
    if(WIFSTOPPED(st)){
      int s=WSTOPSIG(st); siginfo_t si;
      if(s==SIGSYS){ ptrace(PTRACE_GETSIGINFO,p,0,&si);
        printf("SIGSYS: si_syscall=%d si_call_addr=%p si_arch=0x%x si_code=%d\n",si.si_syscall,si.si_call_addr,si.si_arch,si.si_code);}
      ptrace(PTRACE_CONT,p,0,(s==SIGTRAP||s==SIGSTOP)?0:s);
    }
  }
  return 0;
}
