// syscall(SYS_clone, CLONE_VM|CLONE_VFORK) through the interposed syscall(2): parent must resume intact
#define _GNU_SOURCE
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
int main(void)
{
	volatile long canary = 0x1234567;
	long pid = syscall(SYS_clone, CLONE_VM | CLONE_VFORK | SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) syscall(SYS_exit, 7);
	int st = 0;
	waitpid((pid_t)pid, &st, 0);
	long e = syscall(SYS_getppid) > 0 && syscall(99999) == -1;   // ENOSYS path through fp_sys_err
	printf("%s pid>0=%d exit=%d canary=%#lx enosys=%ld\n", (pid > 0 && WEXITSTATUS(st) == 7 && canary == 0x1234567 && e) ? "VFORK_OK" : "VFORK_FAIL", pid > 0, WEXITSTATUS(st), (long)canary, e);
	return 0;
}
