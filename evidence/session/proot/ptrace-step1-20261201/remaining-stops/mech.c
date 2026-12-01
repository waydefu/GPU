// mech.c — can this app sandbox use the faster interception mechanisms, and what does one round trip cost?
// 1 baseline getppid; 2 SECCOMP_RET_TRAP + in-process SIGSYS handler; 3 SECCOMP_RET_USER_NOTIF with a supervisor
// process; 4 unshare(CLONE_NEWUSER). Each filter goes into a forked child (filters cannot be removed).
#define _GNU_SOURCE
#include <errno.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>
#define N 20000
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e6 + t.tv_nsec / 1e3; }
static long filt(unsigned ret, unsigned flags)
{
	struct sock_filter f[] = {
		BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_getppid, 0, 1),
		BPF_STMT(BPF_RET | BPF_K, ret),
		BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
	};
	struct sock_fprog p = { 4, f };
	prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
	return syscall(__NR_seccomp, SECCOMP_SET_MODE_FILTER, flags, &p);
}
static void on_sys(int s, siginfo_t *i, void *c) { (void)s; (void)i; ((ucontext_t *)c)->uc_mcontext.regs[0] = 42; }
static void loop(const char *tag)
{
	long r = syscall(__NR_getppid); double t0 = now();
	for (int k = 0; k < N; k++) syscall(__NR_getppid);
	printf("%s: first=%ld  %.2f us/call\n", tag, r, (now() - t0) / N); fflush(stdout);
}
int main(void)
{
	struct utsname u; uname(&u); printf("kernel %s\n", u.release);
	loop("baseline getppid");
	pid_t c = fork();
	if (!c) {
		struct sigaction sa = { 0 }; sa.sa_sigaction = on_sys; sa.sa_flags = SA_SIGINFO; sigaction(SIGSYS, &sa, 0);
		if (filt(SECCOMP_RET_TRAP, 0)) { printf("RET_TRAP: install failed errno=%d\n", errno); _exit(0); }
		loop("RET_TRAP+SIGSYS"); _exit(0);
	}
	waitpid(c, 0, 0);
	int sp[2]; socketpair(AF_UNIX, SOCK_STREAM, 0, sp);
	c = fork();
	if (!c) {
		long fd = filt(SECCOMP_RET_USER_NOTIF, SECCOMP_FILTER_FLAG_NEW_LISTENER);
		char cm[CMSG_SPACE(sizeof(int))] = { 0 }; char b = fd < 0 ? (char)errno : 0;
		struct iovec io = { &b, 1 }; struct msghdr m = { 0 }; m.msg_iov = &io; m.msg_iovlen = 1;
		if (fd >= 0) { m.msg_control = cm; m.msg_controllen = sizeof cm; struct cmsghdr *h = CMSG_FIRSTHDR(&m);
			h->cmsg_level = SOL_SOCKET; h->cmsg_type = SCM_RIGHTS; h->cmsg_len = CMSG_LEN(sizeof(int)); memcpy(CMSG_DATA(h), &(int){ (int)fd }, sizeof(int)); }
		sendmsg(sp[0], &m, 0);
		if (fd < 0) _exit(0);
		close((int)fd); loop("USER_NOTIF (supervisor process)"); _exit(0);
	}
	{
		char b, cm[CMSG_SPACE(sizeof(int))]; struct iovec io = { &b, 1 }; struct msghdr m = { 0 };
		m.msg_iov = &io; m.msg_iovlen = 1; m.msg_control = cm; m.msg_controllen = sizeof cm;
		recvmsg(sp[1], &m, 0);
		struct cmsghdr *h = CMSG_FIRSTHDR(&m);
		if (!h) printf("USER_NOTIF: install failed errno=%d\n", b);
		else {
			int lfd; memcpy(&lfd, CMSG_DATA(h), sizeof(int));
			for (;;) {
				struct seccomp_notif req = { 0 }; struct seccomp_notif_resp rsp = { 0 };
				if (ioctl(lfd, SECCOMP_IOCTL_NOTIF_RECV, &req)) break;
				rsp.id = req.id; rsp.val = 42; ioctl(lfd, SECCOMP_IOCTL_NOTIF_SEND, &rsp);
			}
		}
		waitpid(c, 0, 0);
	}
	c = fork();
	if (!c) { int r = unshare(CLONE_NEWUSER); printf("unshare(CLONE_NEWUSER) = %d errno=%d\n", r, r ? errno : 0); _exit(0); }
	waitpid(c, 0, 0);
	return 0;
}
