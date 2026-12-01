// selfsig.c: does a handler for a self-sent signal run? (raise, kill(getpid), tgkill)
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/syscall.h>
static volatile int hit[3];
static volatile int which;
static void h(int s){ (void)s; hit[which]++; }
int main(void){
  signal(SIGUSR1, h);
  which=0; raise(SIGUSR1);
  which=1; kill(getpid(), SIGUSR1);
  which=2; syscall(SYS_tgkill, getpid(), syscall(SYS_gettid), SIGUSR1);
  printf("raise=%d kill=%d tgkill=%d\n", hit[0], hit[1], hit[2]);
  return !(hit[0]&&hit[1]&&hit[2]);
}
