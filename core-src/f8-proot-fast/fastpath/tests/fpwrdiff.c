// fpwrdiff — write-then-read differential check (P2 design §3 item 2, 2026-12-08). Runs one fixed sequence of
// create/write/rename/unlink/link (link2symlink's .l2s)/symlink/chmod/truncate/mkdir/rmdir/utimensat in <dir> (made
// fresh, removed at the end) and after every step prints what stat, lstat and open (+fstat, content) say for every
// name of the sequence, and the directory listing. Run once with LD_PRELOAD=libf8fp.so and once without under the
// same proot-fp: the two outputs must be identical (g-wrdiff.sh).
// What differs between two runs by nature is printed as a relation: an inode as its order of first appearance; a
// time as "moved since this name's previous line" (m+ / m= ; a 20 ms pause before every step puts each step on a
// later coarse clock tick in both runs), as "the fixed value" after utimensat (m=fixed), and per line as equality of
// the whole answer, times included, with the raw syscall's answer at the same moment (raw=same: proot's own answer).
// usage: fpwrdiff <dir>
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static long rawsys(long n, long a, long b, long c, long d)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a;
	register long x1 __asm__("x1") = b;
	register long x2 __asm__("x2") = c;
	register long x3 __asm__("x3") = d;
	__asm__ volatile("svc #0" : "+r"(x0), "+r"(x8), "+r"(x1), "+r"(x2), "+r"(x3) : : "memory", "cc");
	return x0;
}
static const char *D;
static const char *names[] = { "f", "g", "h", "k", "s", "t", "d", "d/x", "e", "e/x" };
#define NN (sizeof names / sizeof *names)
static struct timespec prev[NN][3][2];   // [name][stat, lstat, fstat][m, c]
static int seen[NN][3];
static ino_t inos[64]; static int ninos;
static int ino_no(ino_t i)
{
	for (int k = 0; k < ninos; k++) if (inos[k] == i) return k;
	if (ninos < 64) inos[ninos] = i;
	return ninos++;
}
static const char *moved(int n, int kind, int which, struct timespec t)
{
	struct timespec *p = &prev[n][kind][which];
	const char *r = !seen[n][kind] ? "*" : (p->tv_sec != t.tv_sec || p->tv_nsec != t.tv_nsec) ? "+" : "=";
	*p = t;
	return r;
}
static int same_st(const struct stat *a, const struct stat *b)
{
	return a->st_mode == b->st_mode && a->st_ino == b->st_ino && a->st_dev == b->st_dev && a->st_nlink == b->st_nlink
	       && a->st_uid == b->st_uid && a->st_gid == b->st_gid && a->st_size == b->st_size
	       && a->st_mtim.tv_sec == b->st_mtim.tv_sec && a->st_mtim.tv_nsec == b->st_mtim.tv_nsec
	       && a->st_ctim.tv_sec == b->st_ctim.tv_sec && a->st_ctim.tv_nsec == b->st_ctim.tv_nsec;
}
static void fields(int n, int kind, const struct stat *s, const struct stat *raw)
{
	int fixed = s->st_mtim.tv_sec == 1000000000 && s->st_mtim.tv_nsec == 500000000;
	printf(" mode=%o nlink=%lu size=%ld uid=%u gid=%u ino#%d m%s c%s raw=%s", s->st_mode, (unsigned long)s->st_nlink,
	       (long)s->st_size, s->st_uid, s->st_gid, ino_no(s->st_ino), fixed ? "=fixed" : moved(n, kind, 0, s->st_mtim),
	       moved(n, kind, 1, s->st_ctim), raw == NULL ? "-" : same_st(s, raw) ? "same" : "DIFF");
	seen[n][kind] = 1;
}
static void report(const char *step)
{
	char p[512];
	printf("[%s]\n", step);
	for (size_t n = 0; n < NN; n++) {
		snprintf(p, sizeof p, "%s/%s", D, names[n]);
		for (int kind = 0; kind < 2; kind++) {
			struct stat s, r;
			int rc = kind ? lstat(p, &s) : stat(p, &s), e = errno;
			long rr = rawsys(SYS_newfstatat, AT_FDCWD, (long)p, (long)&r, kind ? AT_SYMLINK_NOFOLLOW : 0);
			printf("  %s %s", names[n], kind ? "lstat" : "stat");
			if (rc) { printf(" errno=%d raw=%s\n", e, rr == -e ? "same" : "DIFF"); seen[n][kind] = 0; continue; }
			fields(n, kind, &s, rr == 0 ? &r : NULL);
			printf("\n");
		}
		int fd = open(p, O_RDONLY | O_CLOEXEC);
		printf("  %s open", names[n]);
		if (fd < 0) { printf(" errno=%d\n", errno); seen[n][2] = 0; continue; }
		struct stat s; char buf[64]; long k;
		if (fstat(fd, &s)) printf(" fstat-errno=%d", errno); else fields(n, 2, &s, NULL);
		k = read(fd, buf, sizeof buf);
		if (k < 0) printf(" read-errno=%d", errno); else { printf(" data="); for (long i = 0; i < k; i++) printf("%02x", (unsigned char)buf[i]); }
		printf("\n");
		close(fd);
	}
	char *ls[64]; int c = 0;
	DIR *dp = opendir(D);
	struct dirent *de;
	while (dp && (de = readdir(dp)) && c < 64) ls[c++] = strdup(de->d_name);
	if (dp) closedir(dp);
	for (int i = 1; i < c; i++) for (int j = i; j > 0 && strcmp(ls[j - 1], ls[j]) > 0; j--) { char *t = ls[j]; ls[j] = ls[j - 1]; ls[j - 1] = t; }
	printf("  ls:"); for (int i = 0; i < c; i++) { printf(" %s", ls[i]); free(ls[i]); } printf("\n");
}
static void step(const char *what, int rc)
{
	if (rc < 0) printf("STEP %s failed: errno=%d\n", what, errno);
	report(what);
	struct timespec ts = { 0, 20 * 1000 * 1000 };
	nanosleep(&ts, NULL);
}
static char *P(const char *n) { static char b[4][512]; static int i; i = (i + 1) % 4; snprintf(b[i], sizeof b[i], "%s/%s", D, n); return b[i]; }
static int put(const char *n, const char *data, int flags)
{
	int fd = open(P(n), O_WRONLY | O_CREAT | O_CLOEXEC | flags, 0644);
	if (fd < 0) return -1;
	int r = write(fd, data, strlen(data)) == (long)strlen(data) ? 0 : -1;
	close(fd);
	return r;
}
int main(int argc, char **argv)
{
	if (argc != 2) { fprintf(stderr, "usage: fpwrdiff <dir>\n"); return 2; }
	D = argv[1];
	if (mkdir(D, 0755)) { perror(D); return 2; }
	setvbuf(stdout, NULL, _IOLBF, 0);
	step("start", 0);
	step("create f", put("f", "abc", O_TRUNC));
	step("append f", put("f", "defgh", O_APPEND));
	step("rename f g", rename(P("f"), P("g")));
	step("link g h", link(P("g"), P("h")));
	step("link h k", link(P("h"), P("k")));
	step("symlink s->g", symlink("g", P("s")));
	step("symlink t->nowhere", symlink("nowhere", P("t")));
	step("chmod g 600", chmod(P("g"), 0600));
	step("truncate h 2", truncate(P("h"), 2));
	step("write k", put("k", "XY", 0));
	step("rename h f", rename(P("h"), P("f")));
	step("unlink k", unlink(P("k")));
	step("mkdir d", mkdir(P("d"), 0755));
	step("create d/x", put("d/x", "inner", O_TRUNC));
	step("rename d e", rename(P("d"), P("e")));
	struct timespec fix[2] = { { 1000000000, 500000000 }, { 1000000000, 500000000 } };
	step("utimensat g", utimensat(AT_FDCWD, P("g"), fix, 0));
	step("chmod e 700", chmod(P("e"), 0700));
	step("unlink e/x", unlink(P("e/x")));
	step("rmdir e", rmdir(P("e")));
	step("unlink f", unlink(P("f")));
	step("unlink g", unlink(P("g")));
	step("unlink s t", unlink(P("s")) | unlink(P("t")));
	if (rmdir(D)) { perror("rmdir"); return 1; }
	return 0;
}
