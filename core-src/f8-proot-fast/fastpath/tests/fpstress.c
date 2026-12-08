// fpstress — multithreaded self-check for libf8fp.so (2026-12-01, P1 gate). Every check asks the same question twice:
// through libc (the fast path when preloaded) and as a raw svc from this file (traced: proot answers). Both answers
// must agree. Threads mix stat/lstat, open+read+fstat, opendir/readdir and missing names over a path list; one thread
// keeps changing the cwd and checks relative names; a 1 ms SIGALRM handler stats; others fork and vfork+exec.
// One of the <threads> (P2, 2026-12-08; FPS_NOWRITE: none) writes in a private directory nothing else touches:
// create/write/rename/link (link2symlink's .l2s)/symlink/chmod/truncate/mkdir/rmdir/unlink, each step followed by the
// same libc-vs-raw checks on every name involved and a listing of the directory.
// usage: fpstress <paths file: absolute, non-volatile> <threads> <seconds>     exit 1 on any mismatch
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static long rawsys(long n, long a, long b, long c, long d, long e)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a;
	register long x1 __asm__("x1") = b;
	register long x2 __asm__("x2") = c;
	register long x3 __asm__("x3") = d;
	register long x4 __asm__("x4") = e;
	__asm__ volatile("svc #0" : "+r"(x0), "+r"(x8), "+r"(x1), "+r"(x2), "+r"(x3), "+r"(x4) : : "memory", "cc", "x5");
	return x0;
}
static char **paths; static int npaths;
static volatile int stop;
static unsigned long checks[8], bad;
static char wdir[64] = "/var/tmp/fpstress-wr.XXXXXX";   // rootfs, not a bind: the fast path answers there
static pthread_mutex_t lk = PTHREAD_MUTEX_INITIALIZER;
static void fail(const char *what, const char *p, const char *detail)
{
	pthread_mutex_lock(&lk);
	if (bad++ < 20) fprintf(stderr, "MISMATCH %s %s: %s\n", what, p, detail);
	pthread_mutex_unlock(&lk);
}
static int same_st(const struct stat *a, const struct stat *b)
{
	return a->st_mode == b->st_mode && a->st_ino == b->st_ino && a->st_dev == b->st_dev && a->st_nlink == b->st_nlink
	       && a->st_uid == b->st_uid && a->st_gid == b->st_gid && a->st_size == b->st_size && a->st_rdev == b->st_rdev
	       // times too: git keeps them in its index, and a difference would make it rewrite the index on every switch
	       && a->st_mtim.tv_sec == b->st_mtim.tv_sec && a->st_mtim.tv_nsec == b->st_mtim.tv_nsec
	       && a->st_ctim.tv_sec == b->st_ctim.tv_sec && a->st_ctim.tv_nsec == b->st_ctim.tv_nsec;
}
static void chk_stat(const char *p, int nofollow)
{
	struct stat a, b; int ea = 0;
	memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
	int ra = nofollow ? lstat(p, &a) : stat(p, &a); if (ra) ea = errno;
	long rb = rawsys(SYS_newfstatat, AT_FDCWD, (long)p, (long)&b, nofollow ? AT_SYMLINK_NOFOLLOW : 0, 0);
	char d[200];
	if ((ra ? -ea : 0) != (rb < 0 ? rb : 0)) { snprintf(d, sizeof d, "rc %d/%d vs %ld", ra, ea, rb); fail(nofollow ? "lstat" : "stat", p, d); }
	else if (!ra && !same_st(&a, &b)) { snprintf(d, sizeof d, "mode %o/%o ino %lu/%lu nlink %lu/%lu uid %u/%u size %ld/%ld", a.st_mode, b.st_mode, (unsigned long)a.st_ino, (unsigned long)b.st_ino, (unsigned long)a.st_nlink, (unsigned long)b.st_nlink, a.st_uid, b.st_uid, (long)a.st_size, (long)b.st_size); fail("stat-fields", p, d); }
	__atomic_fetch_add(&checks[0], 1, __ATOMIC_RELAXED);
}
static void chk_open(const char *p)
{
	char x[4096], y[4096]; struct stat a, b; char d[160];
	int fa = open(p, O_RDONLY | O_CLOEXEC), ea = fa < 0 ? errno : 0;
	long fb = rawsys(SYS_openat, AT_FDCWD, (long)p, O_RDONLY | O_CLOEXEC, 0, 0);
	if ((fa < 0 ? -ea : 0) != (fb < 0 ? fb : 0)) { snprintf(d, sizeof d, "rc %d/%d vs %ld", fa, ea, fb); fail("open", p, d); }
	if (fa >= 0 && fb >= 0) {
		if (fstat(fa, &a) || rawsys(SYS_fstat, fb, (long)&b, 0, 0, 0) || !same_st(&a, &b)) fail("fstat", p, "fields differ");
		if (S_ISREG(a.st_mode)) {
			long na = read(fa, x, sizeof x), nb = rawsys(SYS_read, fb, (long)y, sizeof y, 0, 0);
			if (na != nb || (na > 0 && memcmp(x, y, (size_t)na))) fail("read", p, "content differs");
		}
	}
	if (fa >= 0) close(fa);
	if (fb >= 0) rawsys(SYS_close, fb, 0, 0, 0, 0);
	__atomic_fetch_add(&checks[1], 1, __ATOMIC_RELAXED);
}
static int cmps(const void *a, const void *b) { return strcmp(*(char *const *)a, *(char *const *)b); }
static void chk_dir(const char *p)
{
	DIR *dp = opendir(p);
	long fb = rawsys(SYS_openat, AT_FDCWD, (long)p, O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0, 0);
	if (!dp != (fb < 0)) { fail("opendir", p, "one side failed"); if (dp) closedir(dp); if (fb >= 0) rawsys(SYS_close, fb, 0, 0, 0, 0); return; }
	if (!dp) return;
	char *na[4096], *nb[4096]; int ca = 0, cb = 0;
	struct dirent *e;
	while ((e = readdir(dp)) && ca < 4096) na[ca++] = strdup(e->d_name);
	char buf[32768];
	for (;;) {
		long n = rawsys(SYS_getdents64, fb, (long)buf, sizeof buf, 0, 0);
		if (n <= 0) break;
		for (long o = 0; o < n;) { struct dirent64 *d = (struct dirent64 *)(buf + o); if (cb < 4096) nb[cb++] = strdup(d->d_name); o += d->d_reclen; }
	}
	closedir(dp); rawsys(SYS_close, fb, 0, 0, 0, 0);
	qsort(na, ca, sizeof *na, cmps); qsort(nb, cb, sizeof *nb, cmps);
	int ok = ca == cb; for (int i = 0; ok && i < ca; i++) ok = !strcmp(na[i], nb[i]);
	if (!ok) { char d[64]; snprintf(d, sizeof d, "%d vs %d entries", ca, cb); fail("readdir", p, d); }
	for (int i = 0; i < ca; i++) free(na[i]);
	for (int i = 0; i < cb; i++) free(nb[i]);
	__atomic_fetch_add(&checks[2], 1, __ATOMIC_RELAXED);
}
static void *worker(void *arg)
{
	unsigned s = (unsigned)(long)arg * 2654435761u;
	char miss[1100];
	while (!stop) {
		const char *p = paths[rand_r(&s) % npaths];
		switch (rand_r(&s) % 6) {
		case 0: chk_stat(p, 0); break;
		case 1: chk_stat(p, 1); break;
		case 2: chk_open(p); break;
		case 3: chk_dir(p); break;
		case 4: snprintf(miss, sizeof miss, "%s/no-such-%u", p, rand_r(&s) % 7); chk_stat(miss, rand_r(&s) & 1); break;
		case 5: snprintf(miss, sizeof miss, "%s.missing", p); chk_open(miss); break;
		}
	}
	return NULL;
}
static void *cwd_hopper(void *arg)
{
	(void)arg;
	const char *dirs[] = { "/usr", "/usr/lib", "/etc", "/root" };
	const char *rel[] = { "bin", "python3", "hostname", "projects", "nonexistent", "../etc/hostname" };
	unsigned s = 7;
	while (!stop) {
		if (chdir(dirs[rand_r(&s) % 4])) fail("chdir", "?", strerror(errno));
		for (int i = 0; i < 6; i++) chk_stat(rel[i], i & 1);
		__atomic_fetch_add(&checks[3], 1, __ATOMIC_RELAXED);
	}
	return NULL;
}
static void *forker(void *arg)
{
	(void)arg;
	unsigned s = 11;
	while (!stop) {
		pid_t c = rand_r(&s) & 1 ? fork() : vfork();
		if (c == 0) {
			char *av[] = { "/bin/true", NULL };
			execv("/bin/true", av);
			_exit(127);
		}
		int st; if (c > 0 && (waitpid(c, &st, 0) != c || !WIFEXITED(st) || WEXITSTATUS(st))) fail("fork/exec", "/bin/true", "child failed");
		__atomic_fetch_add(&checks[4], 1, __ATOMIC_RELAXED);
		if (c > 0) { pid_t d = fork(); if (d == 0) { struct stat a; _exit(stat("/usr/bin/git", &a) ? 3 : 0); } int st2; waitpid(d, &st2, 0); if (!WIFEXITED(st2) || WEXITSTATUS(st2)) fail("fork-child-stat", "/usr/bin/git", "child stat failed"); }
	}
	return NULL;
}
// every name a step touched: stat, lstat, open (+fstat, read) and the directory listing, libc vs raw
static void wchk(const char *a, const char *b)
{
	char p[128];
	const char *n[2] = { a, b };
	for (int i = 0; i < 2 && n[i]; i++) {
		snprintf(p, sizeof p, "%s/%s", wdir, n[i]);
		chk_stat(p, 0); chk_stat(p, 1); chk_open(p);
	}
	chk_dir(wdir);
}
static void wcall(const char *what, int r)
{
	if (r < 0) fail("write-step", what, strerror(errno));
}
static void *writer(void *arg)
{
	(void)arg;
	char f[128], g[128], h[128], s[128], d[128];
	snprintf(f, sizeof f, "%s/f", wdir); snprintf(g, sizeof g, "%s/g", wdir); snprintf(h, sizeof h, "%s/h", wdir);
	snprintf(s, sizeof s, "%s/s", wdir); snprintf(d, sizeof d, "%s/d", wdir);
	while (!stop) {
		int fd = open(f, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
		wcall("create", fd); wchk("f", NULL);
		if (fd >= 0) { wcall("write", (int)write(fd, "hello write path\n", 17)); close(fd); } wchk("f", NULL);
		wcall("rename", rename(f, g)); wchk("f", "g");
		wcall("link", link(g, h)); wchk("g", "h");
		wcall("symlink", symlink("g", s)); wchk("s", "g");
		wcall("chmod", chmod(g, 0600)); wchk("g", "h");
		wcall("truncate", truncate(h, 5)); wchk("g", "h");
		wcall("rename-linked", rename(h, f)); wchk("h", "f");
		wcall("mkdir", mkdir(d, 0755)); wchk("d", NULL);
		wcall("rmdir", rmdir(d)); wchk("d", NULL);
		wcall("unlink", unlink(f)); wchk("f", "g");
		wcall("unlink", unlink(g)); wcall("unlink", unlink(s)); wchk("g", "s");
		__atomic_fetch_add(&checks[6], 1, __ATOMIC_RELAXED);
	}
	return NULL;
}
static struct stat sig_expect;
static void on_alarm(int sig)
{
	(void)sig;
	struct stat a; int e = errno;
	if (stat("/etc/hostname", &a) || a.st_ino != sig_expect.st_ino) __atomic_fetch_add(&bad, 1, __ATOMIC_RELAXED);
	__atomic_fetch_add(&checks[5], 1, __ATOMIC_RELAXED);
	errno = e;
}
int main(int argc, char **argv)
{
	if (argc != 4) { fprintf(stderr, "usage: fpstress <paths> <threads> <seconds>\n"); return 2; }
	FILE *f = fopen(argv[1], "r"); char line[1100];
	paths = calloc(100000, sizeof *paths);
	// regular files, directories and symlinks only: a blocking open of a FIFO waits for a writer forever (both ways)
	int skipped = 0;
	while (f && fgets(line, sizeof line, f) && npaths < 100000) {
		struct stat ls, fs;
		line[strcspn(line, "\n")] = 0;
		if (line[0] != '/') continue;
		if (rawsys(SYS_newfstatat, AT_FDCWD, (long)line, (long)&ls, AT_SYMLINK_NOFOLLOW, 0) == 0
		    && (S_ISFIFO(ls.st_mode) || S_ISSOCK(ls.st_mode) || S_ISCHR(ls.st_mode) || S_ISBLK(ls.st_mode)
		        || (rawsys(SYS_newfstatat, AT_FDCWD, (long)line, (long)&fs, 0, 0) == 0 && (S_ISFIFO(fs.st_mode) || S_ISSOCK(fs.st_mode) || S_ISCHR(fs.st_mode) || S_ISBLK(fs.st_mode))))) { skipped++; continue; }
		paths[npaths++] = strdup(line);
	}
	fprintf(stderr, "skipped %d special files\n", skipped);
	if (f) fclose(f);
	if (!npaths) { fprintf(stderr, "no paths\n"); return 2; }
	rawsys(SYS_newfstatat, AT_FDCWD, (long)"/etc/hostname", (long)&sig_expect, 0, 0);
	int nt = atoi(argv[2]), secs = atoi(argv[3]);
	int nwrite = !getenv("FPS_NOWRITE") && nt > 1;
	pthread_t t[64], tw;
	if (nwrite) {
		if (!mkdtemp(wdir)) { perror("mkdtemp"); return 2; }
		nt--;                               // the writer is one of the <threads>
		pthread_create(&tw, NULL, writer, NULL);
	}
	for (int i = 0; i < nt && i < 60; i++) pthread_create(&t[i], NULL, worker, (void *)(long)(i + 1));
	// FPS_NOCWD / FPS_NOFORK / FPS_NOALARM switch one component off (bisecting a stall)
	int ncwd = !getenv("FPS_NOCWD"), nfork = !getenv("FPS_NOFORK"), nalarm = !getenv("FPS_NOALARM");
	pthread_t th, tf; if (ncwd) pthread_create(&th, NULL, cwd_hopper, NULL); if (nfork) pthread_create(&tf, NULL, forker, NULL);
	signal(SIGALRM, on_alarm);
	// 100 Hz: a 1 kHz storm only measures proot's signal stops
	struct itimerval it = { { 0, 10000 }, { 0, 10000 } };
	if (nalarm) setitimer(ITIMER_REAL, &it, NULL);
	sleep(secs);
	struct itimerval off = { { 0, 0 }, { 0, 0 } }; setitimer(ITIMER_REAL, &off, NULL);
	stop = 1;
	for (int i = 0; i < nt && i < 60; i++) pthread_join(t[i], NULL);
	if (ncwd) pthread_join(th, NULL);
	if (nfork) pthread_join(tf, NULL);
	if (nwrite) {
		char p[128];
		pthread_join(tw, NULL);
		for (const char *n = "fghsd"; *n; n++) { snprintf(p, sizeof p, "%s/%c", wdir, *n); unlink(p); rmdir(p); }
		if (rmdir(wdir)) fail("cleanup", wdir, strerror(errno));
	}
	printf("fpstress: paths=%d threads=%d secs=%d stat=%lu open=%lu dir=%lu cwd-rounds=%lu fork/exec=%lu signal-stats=%lu write-rounds=%lu mismatches=%lu\n",
	       npaths, nt + nwrite, secs, checks[0], checks[1], checks[2], checks[3], checks[4], checks[5], checks[6], bad);
	return bad ? 1 : 0;
}
