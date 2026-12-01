// test-f8d6-gate.c — red/green check for the f8d6 identity-gate parsers (PR #81 review, 2026-12-02).
// Build (Termux or Linux):  cc -O2 -DF8D_TRACER_EXE="\"$(readlink -f /proc/self/exe)\"" -o t test-f8d6-gate.c && ./t
// Includes f8d6.c unchanged (main renamed). Sets this process's comm to "TracerPid:12345" (prctl PR_SET_NAME), then:
//   green: f8d6's peer_tracer(getpid()) must return the REAL TracerPid (line-anchored parse), never 12345;
//   red  : the old unanchored strstr("TracerPid:") parse must return 12345 (proves the spoof is live here);
//   exe  : tracer_exe_ok(getpid()) is 1 when the allowlist holds this binary's canonical path, and
//          tracer_exe_ok(getppid()) is 0 (the parent shell is not on the allowlist: red control).
// Exit 0 only if all three hold. Nothing is started, nothing is signalled.
#define main f8d6_main
#include "f8d6.c"
#undef main
#include <sys/prctl.h>
static int old_parse(pid_t p){ char sp[64]; snprintf(sp,sizeof sp,"/proc/%d/status",(int)p); size_t n; char*s=slurp(sp,&n); char*t=s?strstr(s,"TracerPid:"):0; int v=t?atoi(t+10):-1; free(s); return v; }
static int real_tracer(void){ FILE*f=fopen("/proc/self/status","r"); char l[512]; int v=-1; while(f&&fgets(l,sizeof l,f)) if(!strncmp(l,"TracerPid:",10)){ v=atoi(l+10); break; } if(f) fclose(f); return v; }
int main(void){
  prctl(PR_SET_NAME,"TracerPid:12345",0,0,0);
  int real=real_tracer(), green=peer_tracer(getpid()), red=old_parse(getpid()), exe=tracer_exe_ok(getpid()), exe_red=tracer_exe_ok(getppid());
  printf("real=%d new_parse=%d old_parse=%d exe_allowed=%d parent_exe_allowed=%d\n",real,green,red,exe,exe_red);
  int ok = green==real && green!=12345 && red==12345 && exe==1 && exe_red==0;
  printf("%s\n", ok ? "PASS" : "FAIL"); return ok?0:1; }
