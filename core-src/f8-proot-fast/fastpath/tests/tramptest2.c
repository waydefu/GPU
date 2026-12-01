#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
typedef long (*T)(long, long, long, long, long, long, long);
static T t; static const char *R;
static long raw(long n, long a, long b, long c, long d) { register long x8 __asm__("x8") = n; register long x0 __asm__("x0") = a; register long x1 __asm__("x1") = b; register long x2 __asm__("x2") = c; register long x3 __asm__("x3") = d; __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory", "cc"); return x0; }
static void tn(const char *tag) { struct stat a; memset(&a, 0x5a, sizeof a); long r = t(AT_FDCWD, (long)R, (long)&a, 0, 0, 0, SYS_newfstatat); printf("  %-28s r=%ld ok=%d\n", tag, r, r == 0 && a.st_ino < 100000000UL); }
static void tx(const char *tag) { struct statx x; memset(&x, 0, sizeof x); long r = t(AT_FDCWD, (long)R, 0, STATX_BASIC_STATS, (long)&x, 0, SYS_statx); printf("  %-28s r=%ld ok=%d\n", tag, r, r == 0 && x.stx_ino > 0); }
static void tf(const char *tag) { int fd = t(AT_FDCWD, (long)R, O_PATH, 0, 0, 0, SYS_openat); struct stat a; memset(&a, 0x5a, sizeof a); long r = t(fd, (long)&a, 0, 0, 0, 0, SYS_fstat); printf("  %-28s r=%ld ok=%d\n", tag, r, r == 0 && a.st_ino < 100000000UL); t(fd, 0, 0, 0, 0, 0, SYS_close); }
static void traced(void) { struct stat b; raw(SYS_newfstatat, AT_FDCWD, (long)"/", (long)&b, 0); }
int main(int c, char **v)
{
	static const unsigned code[] = { 0xaa0603e8, 0xd4000001, 0xd65f03c0 };
	void *p = mmap((void *)0x10000000, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
	memcpy(p, code, sizeof code); __builtin___clear_cache(p, (char *)p + 12); mprotect(p, 4096, PROT_READ | PROT_EXEC); t = (T)p; R = v[1];
	puts("A"); tn("nfs"); tn("nfs");
	puts("B"); traced(); tn("traced->nfs"); tn("nfs");
	puts("C"); traced(); tx("traced->statx"); tn("nfs");
	puts("D"); traced(); tf("traced->openat+fstat"); tn("nfs");
	puts("E"); traced(); raw(SYS_getpid, 0, 0, 0, 0); tn("traced,getpid->nfs");
	puts("F"); { struct stat b; raw(SYS_newfstatat, AT_FDCWD, (long)"/etc/hostname", (long)&b, 0); } tn("traced(file)->nfs");
	puts("G"); raw(SYS_getuid, 0, 0, 0, 0); tn("getuid(traced)->nfs");
	puts("H"); { struct stat b; raw(SYS_fstat, 1, (long)&b, 0, 0); } tn("fstat(traced)->nfs");
	return 0;
}
