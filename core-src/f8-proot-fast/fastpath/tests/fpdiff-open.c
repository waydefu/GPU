// fpdiff-open — differential check for the read-only open/fopen/opendir/fstat intercepts of libf8fp.so (2026-12-01).
// Run once with LD_PRELOAD=libf8fp.so and once without, under the same proot-fp: outputs must be identical
// (compare with fpcompare.py). Same corpus format as fpdiff.c: one "cwd<TAB>path" per line, cwd "-" = keep.
// usage: fpdiff-open <corpus>
// Not covered on purpose: O_WRONLY/O_RDWR/O_CREAT opens, fopen write modes, content of /proc and /tmp listings
// (volatile; only rc/errno are printed for them), times (fpcompare ignores them anyway).
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
extern int __open_2(const char *, int);
extern int __openat_2(int, const char *, int);

enum { C_OPEN, C_OPEN64, C_OPENAT, C_OPENAT64, C_OPEN2, C_OPENAT2, C_HOLE, C_FOPEN, C_OPENDIR, C_READDIR, C_READDIR64,
       C_READDIR_R, C_READDIR64_R, C_TELLDIR, C_SEEKDIR, C_REWINDDIR, C_DIRFD, C_CLOSEDIR, C_FDOPENDIR, C_FSTAT,
       C_FSTAT64, C_PIPE_FSTAT, C_N };
static const char *cname[C_N] = { "open", "open64", "openat", "openat64", "__open_2", "__openat_2", "lowest-fd",
	"fopen", "opendir", "readdir", "readdir64", "readdir_r", "readdir64_r", "telldir", "seekdir", "rewinddir",
	"dirfd", "closedir", "fdopendir", "fstat", "fstat64", "pipe-fstat" };
static long cnt[C_N];

static int volatile_path;	// /proc and /tmp content changes between two runs: print rc/errno only

static uint64_t fnv(int fd)
{
	unsigned char b[4096];
	uint64_t h = 1469598103934665603ULL;
	ssize_t n = read(fd, b, sizeof b);
	for (ssize_t i = 0; i < n; i++) h = (h ^ b[i]) * 1099511628211ULL;
	return n < 0 ? 0xdead0000ULL + errno : h;
}

static void pfstat(int fd, int use64)
{
	struct stat s;
	struct stat64 s6;
	int r;
	cnt[use64 ? C_FSTAT64 : C_FSTAT]++;
	if (use64) { r = fstat64(fd, &s6); s.st_mode = s6.st_mode; s.st_uid = s6.st_uid; s.st_gid = s6.st_gid;
		s.st_size = s6.st_size; s.st_nlink = s6.st_nlink; s.st_ino = s6.st_ino; }
	else r = fstat(fd, &s);
	if (r) { printf(" fstat%s rc=-1 errno=%d", use64 ? "64" : "", errno); return; }
	printf(" fstat%s mode=%o uid=%u gid=%u size=%ld nlink=%lu ino=%lu", use64 ? "64" : "", s.st_mode, s.st_uid,
	       s.st_gid, (long)s.st_size, (unsigned long)s.st_nlink, (unsigned long)s.st_ino);
}

static void report(const char *tag, int fd, int e)
{
	struct stat s;
	if (fd < 0) { printf("  %s rc=-1 errno=%d\n", tag, e); return; }
	printf("  %s rc=0 fd=%d getfl=%#x getfd=%d", tag, fd, fcntl(fd, F_GETFL), fcntl(fd, F_GETFD));
	pfstat(fd, 0); pfstat(fd, 1);
	if (!fstat(fd, &s) && S_ISREG(s.st_mode) && !volatile_path) printf(" hash=%016llx", (unsigned long long)fnv(fd));
	printf("\n");
	close(fd);
}

static int cmpn(const void *a, const void *b) { return strcmp(*(char *const *)a, *(char *const *)b); }

// list a directory through every readdir flavour; d is consumed (closedir)
static void dirtests(DIR *d)
{
	struct dirent *e;
	struct dirent64 *e6;
	struct dirent rr, *res;
	struct dirent64 rr6, *res6;
	struct stat s;
	char **names = NULL, **ents = NULL;
	unsigned char *types = NULL;
	unsigned long *inos = NULL;
	int n = 0, cap = 0, n6 = 0, nr = 0, nr6 = 0, fd;
	long pos = 0;

	while ((e = readdir(d))) {
		cnt[C_READDIR]++;
		if (n == cap) { cap = cap ? cap * 2 : 64; names = realloc(names, cap * sizeof *names);
			types = realloc(types, cap); inos = realloc(inos, cap * sizeof *inos); }
		names[n] = strdup(e->d_name); types[n] = e->d_type; inos[n] = e->d_ino;
		if (n == 2) { pos = telldir(d); cnt[C_TELLDIR]++; }
		n++;
	}
	if (!volatile_path) {
		printf("  entries=%d\n", n);   /* main agent: a /tmp count moves with other sessions too */
		ents = calloc(n + 1, sizeof *ents);
		for (int i = 0; i < n; i++) { ents[i] = malloc(strlen(names[i]) + 64);
			sprintf(ents[i], "%s type=%d ino=%lu", names[i], types[i], inos[i]); }
		qsort(ents, n, sizeof *ents, cmpn);
		for (int i = 0; i < n; i++) printf("  ent %s\n", ents[i]);
	}
	if (n >= 5) {	// re-read: telldir after 3rd entry, read 2 more, seekdir back, expect the 4th again
		rewinddir(d); cnt[C_REWINDDIR]++;
		for (int i = 0; i < 3; i++) { readdir(d); cnt[C_READDIR]++; }
		pos = telldir(d); cnt[C_TELLDIR]++;
		readdir(d); readdir(d); cnt[C_READDIR] += 2;
		seekdir(d, pos); cnt[C_SEEKDIR]++;
		e = readdir(d); cnt[C_READDIR]++;
		printf("  seek-4th same=%d\n", e && !strcmp(e->d_name, names[3]));
	} else printf("  seek-4th n/a\n");
	rewinddir(d); cnt[C_REWINDDIR]++;
	e = readdir(d); cnt[C_READDIR]++;
	printf("  rewind-first=%s\n", e && !volatile_path ? e->d_name : e ? "(vol)" : "(none)");
	fd = dirfd(d); cnt[C_DIRFD]++;
	printf("  dirfd>=0=%d", fd >= 0);
	if (fd >= 0 && !fstat(fd, &s)) printf(" mode=%o uid=%u gid=%u nlink=%lu ino=%lu size=%ld", s.st_mode, s.st_uid, s.st_gid,
	       (unsigned long)s.st_nlink, (unsigned long)s.st_ino, (long)s.st_size);
	printf("\n");
	rewinddir(d); cnt[C_REWINDDIR]++;
	while ((e6 = readdir64(d))) { cnt[C_READDIR64]++; n6++; }
	if (!volatile_path) printf("  readdir64 entries=%d\n", n6);
	rewinddir(d); cnt[C_REWINDDIR]++;
	while (!readdir_r(d, &rr, &res) && res) { cnt[C_READDIR_R]++; nr++; }
	if (!volatile_path) printf("  readdir_r entries=%d\n", nr);
	rewinddir(d); cnt[C_REWINDDIR]++;
	while (!readdir64_r(d, &rr6, &res6) && res6) { cnt[C_READDIR64_R]++; nr6++; }
	if (!volatile_path) printf("  readdir64_r entries=%d\n", nr6);
	cnt[C_CLOSEDIR]++;
	printf("  closedir rc=%d\n", closedir(d));
	for (int i = 0; i < n; i++) free(names[i]);
	if (ents) { for (int i = 0; i < n; i++) free(ents[i]); free(ents); }
	free(names); free(types); free(inos);
}

static int is_fifo(int dirfd, const char *path)
{
	struct stat s;
	return !fstatat(dirfd, path, &s, 0) && S_ISFIFO(s.st_mode);
}

static void one(int dfd, const char *path)
{
	static const int fl[] = { 0, O_CLOEXEC, O_DIRECTORY, O_NOFOLLOW, O_NONBLOCK, O_NOCTTY,
	                          O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK | O_NOCTTY, O_DIRECTORY | O_CLOEXEC | O_NONBLOCK };
	int fifo = is_fifo(dfd, path), fd, e, a, b, c;
	struct stat s;
	char tag[64];

	// 1. every allowed flag combination through every intercepted entry point
	for (unsigned i = 0; i < sizeof fl / sizeof *fl; i++) {
		int f = O_RDONLY | fl[i];
		if (fifo && !(f & O_NONBLOCK)) continue;	// would block
		for (int fn = 0; fn < 6; fn++) {
			if (dfd != AT_FDCWD && (fn == C_OPEN || fn == C_OPEN64 || fn == C_OPEN2)) continue;	// no dirfd form
			errno = 0;
			switch (fn) {
			case C_OPEN: fd = open(path, f); break;
			case C_OPEN64: fd = open64(path, f); break;
			case C_OPENAT: fd = openat(dfd, path, f); break;
			case C_OPENAT64: fd = openat64(dfd, path, f); break;
			case C_OPEN2: fd = __open_2(path, f); break;
			default: fd = __openat_2(dfd, path, f); break;
			}
			e = errno; cnt[fn]++;
			snprintf(tag, sizeof tag, "%s[%#x]", cname[fn], f);
			report(tag, fd, e);
		}
	}

	// 2. lowest-free-fd: dup three, close the middle, the next open must reuse the hole
	a = dup(0); b = dup(0); c = dup(0); close(b);
	errno = 0;
	fd = openat(dfd, path, O_RDONLY | (fifo ? O_NONBLOCK : 0)); e = errno; cnt[C_OPENAT]++; cnt[C_HOLE]++;
	if (fd < 0) printf("  lowest-fd rc=-1 errno=%d\n", e); else printf("  lowest-fd hole=%d\n", fd == b);
	if (fd >= 0) close(fd);
	close(a); close(c);

	// 5. fdopendir on a directory fd / a plain fd / -1 / a write-only fd
	errno = 0;
	fd = openat(dfd, path, O_RDONLY | O_DIRECTORY); e = errno; cnt[C_OPENAT]++;
	printf("  fdopendir-open rc=%d errno=%d\n", fd, fd < 0 ? e : 0);
	if (fd >= 0) {
		DIR *d; errno = 0; d = fdopendir(fd); cnt[C_FDOPENDIR]++;
		if (!d) { printf("  fdopendir rc=NULL errno=%d\n", errno); close(fd); }
		else { printf("  fdopendir rc=ok getfd=%d\n", fcntl(dirfd(d), F_GETFD)); dirtests(d); }   /* main agent: glibc marks it close-on-exec */
	}
	if (!fifo && !stat(path, &s) && S_ISREG(s.st_mode) && dfd == AT_FDCWD) {	// only meaningful for a regular file
		DIR *d;
		fd = open(path, O_RDONLY); cnt[C_OPEN]++;
		if (fd >= 0) { errno = 0; d = fdopendir(fd); cnt[C_FDOPENDIR]++;
			printf("  fdopendir(file) %s errno=%d\n", d ? "non-NULL" : "NULL", d ? 0 : errno);
			if (d) closedir(d); else close(fd); }
		if (!access(path, W_OK)) {
			fd = open(path, O_WRONLY); cnt[C_OPEN]++;
			if (fd >= 0) { errno = 0; d = fdopendir(fd); cnt[C_FDOPENDIR]++;
				printf("  fdopendir(wronly) %s errno=%d\n", d ? "non-NULL" : "NULL", d ? 0 : errno);
				if (d) closedir(d); else close(fd); }
		}
	}
}

static void cwdonly(const char *path)
{
	static const char *modes[] = { "r", "re", "rb" };
	int fifo = is_fifo(AT_FDCWD, path);
	DIR *d;

	// 3. fopen (a FIFO would block it)
	for (int i = 0; i < 3 && !fifo; i++) {
		char line[256]; FILE *f; errno = 0;
		f = fopen(path, modes[i]); cnt[C_FOPEN]++;
		if (!f) { printf("  fopen[%s] NULL errno=%d\n", modes[i], errno); continue; }
		printf("  fopen[%s] getfd=%d", modes[i], fcntl(fileno(f), F_GETFD));
		if (!volatile_path && fgets(line, sizeof line, f)) {
			uint64_t h = 1469598103934665603ULL;
			for (char *p = line; *p; p++) h = (h ^ (unsigned char)*p) * 1099511628211ULL;
			printf(" line1=%016llx", (unsigned long long)h);
		}
		printf("\n"); fclose(f);
		errno = 0; f = fopen64(path, modes[i]); cnt[C_FOPEN]++;
		printf("  fopen64[%s] %s errno=%d\n", modes[i], f ? "ok" : "NULL", f ? 0 : errno);
		if (f) fclose(f);
	}
	// 4. opendir
	errno = 0; d = opendir(path); cnt[C_OPENDIR]++;
	if (!d) printf("  opendir rc=NULL errno=%d\n", errno);
	else { printf("  opendir rc=ok\n"); dirtests(d); }
	// 6. fstat on a pipe (uid/gid/mode must be the caller's)
	{ int p[2]; struct stat s;
	  if (!pipe(p)) { cnt[C_PIPE_FSTAT]++;
		if (!fstat(p[0], &s)) printf("  pipe-fstat mode=%o uid=%u gid=%u nlink=%lu\n", s.st_mode, s.st_uid, s.st_gid, (unsigned long)s.st_nlink);
		close(p[0]); close(p[1]); } }
}

int main(int argc, char **argv)
{
	char line[8192], cwd[4096];
	FILE *f;

	if (argc != 2 || !(f = fopen(argv[1], "r"))) { fprintf(stderr, "usage: fpdiff-open <corpus>\n"); return 2; }
	setvbuf(stdout, NULL, _IOFBF, 1 << 16);
	while (fgets(line, sizeof line, f)) {
		char *tab = strchr(line, '\t'), *path;
		line[strcspn(line, "\n")] = 0;
		if (!tab) continue;
		*tab = 0; path = tab + 1;
		if (strcmp(line, "-") && chdir(line) != 0) { printf("chdir %s errno=%d\n", line, errno); continue; }
		if (!getcwd(cwd, sizeof cwd)) strcpy(cwd, "?");
		printf("[%s] %s\n", cwd, path);
		volatile_path = !strncmp(path, "/proc", 5) || !strcmp(path, "/tmp") || !strncmp(path, "/tmp/", 5) ||
			(path[0] != '/' && (!strncmp(cwd, "/proc", 5) || !strncmp(cwd, "/tmp", 4)));
		/* main agent: relative paths into /tmp or /proc from "/" ("tmp", "proc/self") */
		if (path[0] != '/' && !strcmp(cwd, "/") && (!strncmp(path, "tmp", 3) || !strncmp(path, "proc", 4))) volatile_path = 1;
		one(AT_FDCWD, path);
		cwdonly(path);
		int d = open(".", O_RDONLY | O_DIRECTORY);
		if (d >= 0) { printf(" dirfd(.)\n"); one(d, path); close(d); }
	}
	fflush(stdout);
	fprintf(stderr, "call counts:");
	for (int i = 0; i < C_N; i++) fprintf(stderr, " %s=%ld", cname[i], cnt[i]);
	fprintf(stderr, "\n");
	return 0;
}
