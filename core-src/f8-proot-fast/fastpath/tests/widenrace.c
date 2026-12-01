// widenrace: thread A makes proot widen a mode-600 directory (raw stat of a name inside it: proot adds u+x for the
// traversal and restores at A's next stop); thread B stats the directory itself through libc for N seconds.
#define _GNU_SOURCE
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <fcntl.h>
#include <unistd.h>
static long rawsys(long n, long a, long b, long c, long d)
{ register long x8 __asm__("x8") = n; register long x0 __asm__("x0") = a; register long x1 __asm__("x1") = b; register long x2 __asm__("x2") = c; register long x3 __asm__("x3") = d;
  __asm__ volatile("svc #0" : "+r"(x0), "+r"(x8), "+r"(x1), "+r"(x2), "+r"(x3) : : "memory", "cc", "x4", "x5"); return x0; }
static volatile int stop; static const char *dir, *inside;
static void *a(void *x) { (void)x; struct stat s; unsigned long n = 0; while (!stop) { rawsys(SYS_newfstatat, AT_FDCWD, (long)inside, (long)&s, 0); n++; } printf("A raw traversals %lu\n", n); return 0; }
int main(int c, char **v)
{
	dir = v[1]; inside = v[2]; int secs = atoi(v[3]);
	pthread_t t; pthread_create(&t, 0, a, 0);
	unsigned long n = 0, wide = 0; struct stat s;
	for (time_t end = time(0) + secs; time(0) < end; n++) if (stat(dir, &s) == 0 && (s.st_mode & 0100)) wide++;
	stop = 1; pthread_join(t, 0);
	printf("B libc stats %lu, saw u+x (the widened mode) %lu\n", n, wide);
	return wide ? 1 : 0;
}
