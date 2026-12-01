// fpdiff — differential check for libf8fp.so (2026-12-01). Prints every field of stat/lstat/fstatat/statx (also
// through syscall(2), as libuv calls it) for a path corpus, from several working directories and directory fds.
// Run it once with LD_PRELOAD=libf8fp.so and once without, under the same proot-fp: the outputs must be identical.
// usage: fpdiff <corpus file: one "cwd<TAB>path" per line, cwd "-" = keep>
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

static void pst(const char *tag, int r, const struct stat *s)
{
	if (r) { printf("  %s rc=-1 errno=%d\n", tag, errno); return; }
	printf("  %s mode=%o ino=%lu dev=%lu nlink=%lu uid=%u gid=%u rdev=%lu size=%ld blk=%ld/%ld a=%ld.%ld m=%ld.%ld c=%ld.%ld\n",
	       tag, s->st_mode, (unsigned long)s->st_ino, (unsigned long)s->st_dev, (unsigned long)s->st_nlink, s->st_uid,
	       s->st_gid, (unsigned long)s->st_rdev, (long)s->st_size, (long)s->st_blksize, (long)s->st_blocks,
	       (long)s->st_atim.tv_sec, s->st_atim.tv_nsec, (long)s->st_mtim.tv_sec, s->st_mtim.tv_nsec,
	       (long)s->st_ctim.tv_sec, s->st_ctim.tv_nsec);
}

static void psx(const char *tag, int r, const struct statx *x)
{
	if (r) { printf("  %s rc=-1 errno=%d\n", tag, errno); return; }
	printf("  %s mask=%#x attr=%#llx/%#llx mode=%o ino=%llu nlink=%u uid=%u gid=%u size=%llu blk=%llu dev=%u:%u rdev=%u:%u m=%lld.%u c=%lld.%u b=%lld.%u\n",
	       tag, x->stx_mask, (unsigned long long)x->stx_attributes, (unsigned long long)x->stx_attributes_mask,
	       x->stx_mode, (unsigned long long)x->stx_ino, x->stx_nlink, x->stx_uid, x->stx_gid,
	       (unsigned long long)x->stx_size, (unsigned long long)x->stx_blocks, x->stx_dev_major, x->stx_dev_minor,
	       x->stx_rdev_major, x->stx_rdev_minor, (long long)x->stx_mtime.tv_sec, x->stx_mtime.tv_nsec,
	       (long long)x->stx_ctime.tv_sec, x->stx_ctime.tv_nsec, (long long)x->stx_btime.tv_sec, x->stx_btime.tv_nsec);
}

static void one(int dirfd, const char *path)
{
	struct stat s;
	struct statx x;
	int r;
	const unsigned m = STATX_BASIC_STATS | STATX_BTIME;

	if (dirfd == AT_FDCWD) {
		memset(&s, 0, sizeof s); errno = 0; r = stat(path, &s); pst("stat", r, &s);
		memset(&s, 0, sizeof s); errno = 0; r = lstat(path, &s); pst("lstat", r, &s);
	}
	memset(&s, 0, sizeof s); errno = 0; r = fstatat(dirfd, path, &s, 0); pst("fstatat", r, &s);
	memset(&s, 0, sizeof s); errno = 0; r = fstatat(dirfd, path, &s, AT_SYMLINK_NOFOLLOW); pst("fstatat-nf", r, &s);
	memset(&x, 0, sizeof x); errno = 0; r = statx(dirfd, path, 0, m, &x); psx("statx", r, &x);
	memset(&x, 0, sizeof x); errno = 0; r = statx(dirfd, path, AT_SYMLINK_NOFOLLOW, m, &x); psx("statx-nf", r, &x);
	memset(&x, 0, sizeof x); errno = 0; r = (int)syscall(SYS_statx, dirfd, path, AT_SYMLINK_NOFOLLOW, m, &x); psx("sys-statx-nf", r, &x);
	memset(&s, 0, sizeof s); errno = 0; r = (int)syscall(SYS_newfstatat, dirfd, path, &s, 0); pst("sys-fstatat", r, &s);
}

int main(int argc, char **argv)
{
	char line[8192], cwd[4096];
	FILE *f;

	if (argc != 2 || !(f = fopen(argv[1], "r"))) { fprintf(stderr, "usage: fpdiff <corpus>\n"); return 2; }
	setvbuf(stdout, NULL, _IOFBF, 1 << 16);
	while (fgets(line, sizeof line, f)) {
		char *tab = strchr(line, '\t'), *path;
		line[strcspn(line, "\n")] = 0;
		if (!tab) continue;
		*tab = 0; path = tab + 1;
		if (strcmp(line, "-") && chdir(line) != 0) { printf("chdir %s errno=%d\n", line, errno); continue; }
		printf("[%s] %s\n", getcwd(cwd, sizeof cwd) ? cwd : "?", path);
		one(AT_FDCWD, path);
		// the same path relative to an fd on the cwd
		int d = open(".", O_RDONLY | O_DIRECTORY);
		if (d >= 0) { printf(" dirfd(.)\n"); one(d, path); close(d); }
	}
	return 0;
}
