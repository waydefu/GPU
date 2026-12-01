#define _GNU_SOURCE
#include <errno.h>
#include <sched.h>
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>
int main(void) { int st; pid_t c = fork(); if (!c) { int r = unshare(CLONE_NEWUSER); printf("unshare=%d errno=%d\n", r, r ? errno : 0); fflush(stdout); _exit(0); }
 waitpid(c, &st, 0); printf("child: exited=%d sig=%d\n", WIFEXITED(st), WIFSIGNALED(st) ? WTERMSIG(st) : 0); return 0; }
