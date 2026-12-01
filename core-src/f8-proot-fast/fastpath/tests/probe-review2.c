// probe-review2 — the three behaviours opus confirmed (review 2): fork while another thread opens (no extra inherited
// fd beyond the one being opened), fdopendir(O_PATH) = EBADF, open() acts on a pending cancel
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
static volatile int stop;
static void *opener(void *a) { (void)a; while (!stop) { int fd = open("/usr/bin/bash", O_RDONLY); if (fd >= 0) close(fd); } return NULL; }
static int count_noncloexec(void) { int n = 0; for (int fd = 3; fd < 64; fd++) { int f = fcntl(fd, F_GETFD); if (f >= 0 && !(f & FD_CLOEXEC)) n++; } return n; }
static int canceled = 1;
static void *victim(void *a) { (void)a; pthread_testcancel(); pthread_setcancelstate(PTHREAD_CANCEL_DISABLE, NULL); return NULL; }
static void *victim2(void *a)
{
	(void)a;
	pthread_setcancelstate(PTHREAD_CANCEL_DISABLE, NULL);
	pthread_cancel(pthread_self());                       // pending until re-enabled
	pthread_setcancelstate(PTHREAD_CANCEL_ENABLE, NULL);
	int fd = open("/etc/hostname", O_RDONLY);             // must act on the pending cancel
	canceled = 0;
	if (fd >= 0) close(fd);
	return NULL;
}
int main(void)
{
	pthread_t t; int base = count_noncloexec(), worst = 0;
	pthread_create(&t, NULL, opener, NULL);
	for (int i = 0; i < 3000; i++) {
		int p[2]; if (pipe(p)) return 1;
		pid_t c = fork();
		if (!c) { char n = (char)(count_noncloexec() - 2 - base); _exit(write(p[1], &n, 1) == 1 ? 0 : 1); }
		close(p[1]); char n = 0; if (read(p[0], &n, 1) == 1 && n > worst) worst = n; close(p[0]); waitpid(c, NULL, 0);
	}
	stop = 1; pthread_join(t, NULL);
	printf("fork-while-open: more than the one file being opened inherited: %d\n", worst > 1);
	int fd = open("/usr/share", O_PATH | O_DIRECTORY); errno = 0; DIR *d = fdopendir(fd);
	printf("fdopendir(O_PATH): %s errno=%d\n", d ? "DIR" : "NULL", d ? 0 : errno);
	(void)victim;
	pthread_create(&t, NULL, victim2, NULL); void *r; pthread_join(t, &r);
	printf("open with pending cancel: canceled=%d\n", r == PTHREAD_CANCELED && canceled);
	return 0;
}
