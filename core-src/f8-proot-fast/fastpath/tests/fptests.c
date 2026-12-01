// fptests <case> <dir> — regression cases from the 2026-12-01 review of libf8fp. Each prints one result line; run it
// with and without LD_PRELOAD=libf8fp.so under the same proot-fp: the lines must be identical (and the "sig" case
// must report 0 failures). <dir> is a fresh scratch directory inside the rootfs (not a bind).
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static void put(const char *p, const char *s) { FILE *f = fopen(p, "w"); if (f) { fputs(s, f); fclose(f); } }
static void st(const char *tag, const char *p)
{
	struct stat s;
	if (stat(p, &s)) printf("%s:%s errno=%d ", tag, p, errno);
	else printf("%s:%s size=%ld mode=%o uid=%u ", tag, p, (long)s.st_size, s.st_mode, s.st_uid);
}
static void age(void) { struct timespec t = { 3, 0 }; nanosleep(&t, NULL); }   // older than libf8fp's 2 s ctime rule

// M1: a signal handler's own syscalls must keep going through proot
static volatile long fails, sigs;
static void on_alarm(int s)
{
	(void)s;
	char b[64];
	int fd = open("/etc/hostname", O_RDONLY);        // guest path: fails or reads the wrong file if untranslated
	sigs++;
	if (fd < 0 || read(fd, b, sizeof b) <= 0) fails++;
	if (fd >= 0) close(fd);
}
static int t_sig(void)
{
	struct sigaction sa = { 0 };
	struct itimerval it = { { 0, 200 }, { 0, 200 } };
	struct stat s;
	sa.sa_handler = on_alarm;
	sigaction(SIGALRM, &sa, NULL);
	setitimer(ITIMER_REAL, &it, NULL);
	while (sigs < 3000) stat("/usr", &s);
	setitimer(ITIMER_REAL, &(struct itimerval){ 0 }, NULL);
	printf("sig: signals>=3000 handler_failures=%ld\n", fails);
	return 0;
}

// M2: chroot, then the same guest path names another file
static int t_chroot(const char *d)
{
	char j[512], p[600];
	snprintf(j, sizeof j, "%s/jail", d); mkdir(j, 0755);
	snprintf(p, sizeof p, "%s/etc", j); mkdir(p, 0755);
	snprintf(p, sizeof p, "%s/etc/hostname", j); put(p, "jailed\n");
	age();
	st("before", "/etc/hostname");
	if (chroot(j)) { printf("chroot errno=%d\n", errno); return 0; }
	st("after", "/etc/hostname");
	pid_t c = fork();                                     // a child inherits proot's chroot
	if (c == 0) { st("child", "/etc/hostname"); printf("\n"); fflush(stdout); _exit(0); }
	waitpid(c, NULL, 0);
	return 0;
}
static int t_sys_chroot(const char *d)
{
	char j[512], p[600];
	snprintf(j, sizeof j, "%s/jail2", d); mkdir(j, 0755);
	snprintf(p, sizeof p, "%s/etc", j); mkdir(p, 0755);
	snprintf(p, sizeof p, "%s/etc/hostname", j); put(p, "jail2\n");
	age();
	if (syscall(SYS_chroot, j)) { printf("chroot errno=%d\n", errno); return 0; }
	st("syscall-chroot", "/etc/hostname"); printf("\n");
	return 0;
}

// M2: an emulated bind mount
static int t_mount(const char *d)
{
	char s[512], t[512], p[600];
	snprintf(s, sizeof s, "%s/src", d); mkdir(s, 0755);
	snprintf(t, sizeof t, "%s/dst", d); mkdir(t, 0755);
	snprintf(p, sizeof p, "%s/marker", s); put(p, "from-src-12\n");
	snprintf(p, sizeof p, "%s/marker", t); put(p, "dst\n");
	age();
	snprintf(p, sizeof p, "%s/marker", t);
	st("before", p);
	if (mount(s, t, NULL, MS_BIND, NULL)) printf("mount errno=%d ", errno);
	st("after", p); printf("\n");
	return 0;
}

// M3: the cwd renamed by another process; proot keeps resolving the old name
static int t_renamecwd(const char *d)
{
	char a[512], b[512], p[600];
	snprintf(a, sizeof a, "%s/A", d); snprintf(b, sizeof b, "%s/B", d);
	mkdir(a, 0755);
	snprintf(p, sizeof p, "%s/x", a); put(p, "1");
	snprintf(p, sizeof p, "%s/only", a); put(p, "o");
	age();
	if (chdir(a)) return 1;
	pid_t c = fork();
	if (c == 0) { rename(a, b); mkdir(a, 0755); snprintf(p, sizeof p, "%s/x", a); put(p, "22"); _exit(0); }
	waitpid(c, NULL, 0);
	age();
	st("rel", "x"); st("rel", "only"); printf("\n");
	return 0;
}

// m3: ids changed through syscall(2)
static int t_setresuid(const char *d)
{
	char p[600];
	snprintf(p, sizeof p, "%s/mine", d); put(p, "m");
	age();
	st("before", p);
	if (syscall(SYS_setresuid, 1000, 1000, 1000)) printf("setresuid errno=%d ", errno);
	st("after", p); printf("\n");
	return 0;
}

// m1: stat from a handler running on a small alternate signal stack must not write below it
static char *alt;
static volatile int done;
static void on_alt(int s) { (void)s; struct stat x; stat("/usr/lib", &x); done = 1; }
static int t_altstack(void)
{
	const size_t sz = 16384, guard = 32768;
	char *m = malloc(guard + sz);
	memset(m, 0xA5, guard + sz);
	alt = m + guard;
	stack_t ss = { .ss_sp = alt, .ss_size = sz, .ss_flags = 0 };
	sigaltstack(&ss, NULL);
	struct sigaction sa = { 0 };
	sa.sa_handler = on_alt; sa.sa_flags = SA_ONSTACK;
	sigaction(SIGALRM, &sa, NULL);
	// a timer signal: self-sent kill/raise are not delivered under proot on this box (live fast8 too)
	setitimer(ITIMER_REAL, &(struct itimerval){ { 0, 0 }, { 0, 20000 } }, NULL);
	for (int i = 0; i < 2000 && !done; i++) { struct timespec w = { 0, 1000000 }; nanosleep(&w, NULL); }
	size_t bad = 0;
	for (size_t i = 0; i < guard; i++) bad += (unsigned char)m[i] != 0xA5;
	printf("altstack: handler_ran=%d bytes_written_below_altstack=%zu\n", done, bad);
	return 0;
}


// M2 (re-check): a bind mount by ANOTHER process of the same proot instance (proot shares the binding table)
static int t_othermount(const char *d)
{
	char s[512], t[512], p[600];
	snprintf(s, sizeof s, "%s/src", d); mkdir(s, 0755);
	snprintf(t, sizeof t, "%s/dst", d); mkdir(t, 0755);
	snprintf(p, sizeof p, "%s/marker", s); put(p, "from-src-12\n");
	snprintf(p, sizeof p, "%s/marker", t); put(p, "dst\n");
	age();
	snprintf(p, sizeof p, "%s/marker", t);
	st("before", p);
	pid_t c = fork();
	if (c == 0) { if (mount(s, t, NULL, MS_BIND, NULL)) printf("mount errno=%d ", errno); _exit(0); }
	waitpid(c, NULL, 0);
	st("after-child-mount", p); printf("\n");
	return 0;
}

// N2: a dirfd on a directory whose host path is longer than libf8fp's buffers
static int t_dirfdlong(const char *d)
{
	char p[2048];
	size_t l = (size_t)snprintf(p, sizeof p, "%s", d);
	while (l < 1000) { l += (size_t)snprintf(p + l, sizeof p - l, "/%s", "dddddddddddddddddddddddddddddddddddddddd"); mkdir(p, 0755); }
	age();
	int fd = open(p, O_RDONLY | O_DIRECTORY);
	struct stat s, self, parent;
	char up[2100];
	snprintf(up, sizeof up, "%s/..", p);
	stat(p, &self); stat(up, &parent);            // long paths: these go through proot either way
	int dot = fstatat(fd, ".", &s, 0) == 0 && s.st_ino == self.st_ino;
	int dotdot = fstatat(fd, "..", &s, 0) == 0 && s.st_ino == parent.st_ino;
	int x = fstatat(fd, "x", &s, 0) != 0 && errno == ENOENT;
	printf("dirfdlong: dot_is_self=%d dotdot_is_parent=%d x_enoent=%d\n", dot, dotdot, x);
	return 0;
}

// N1: the program maps over the trampoline page (MAP_FIXED) and stats afterwards
static int t_mapfixed(void)
{
	void *a = mmap((void *)0x28f8f00000UL, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
	struct stat s;
	int r = stat("/usr", &s);
	printf("mapfixed: mmap=%s stat=%d\n", a == MAP_FAILED ? "fail" : "ok", r);
	return 0;
}

// m2 (known limit, EXPECTED to differ): proot widens a 000 directory for a traced call and restores it only at
// this process's next stop; 3 s later a fast stat sees the widened mode, proot's own stat restores first
static int t_m2(const char *d)
{
	char p[512], x[600];
	snprintf(p, sizeof p, "%s/d000", d); mkdir(p, 0755);
	snprintf(x, sizeof x, "%s/x", p); put(x, "x");
	chmod(p, 0000);
	age();
	int fd = open(x, O_RDONLY);
	if (fd >= 0) close(fd);
	age();
	unsigned long pg[512] = { 0 };
	int used = 0;
	if (pread(900, pg, sizeof pg, 0) == (ssize_t)sizeof pg)
		for (int i = 0; i < 254; i++) used += pg[3 + 2 * i] != 0;
	unsigned native = 0;
	if (getenv("FPT_DEBUG")) {   // native mode through the trampoline (no stop), before the real stat
		typedef long (*T)(long, long, long, long, long, long, long);
		static const unsigned code[] = { 0xaa0603e8, 0xd4000001, 0xd65f03c0 };
		void *tp = (void *)0x28f8f00000UL;
		if (mmap(tp, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == tp) {
			memcpy(tp, code, sizeof code); __builtin___clear_cache(tp, (char *)tp + 12); mprotect(tp, 4096, PROT_READ | PROT_EXEC);
		}
		char hp[700]; struct stat ns;
		snprintf(hp, sizeof hp, "%s%s", "/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs", p);
		if (((T)tp)(AT_FDCWD, (long)hp, (long)&ns, 0, 0, 0, SYS_newfstatat) == 0) native = ns.st_mode;
	}
	struct stat s;
	stat(p, &s);
	printf("m2: d000 mode=%o\n", s.st_mode);
	if (getenv("FPT_DEBUG")) fprintf(stderr, "m2 debug: widened slots in use=%d seq=%lu native mode just before stat=%o\n", used, pg[2], native);
	chmod(p, 0755);
	return 0;
}

// M2 (2nd re-check): a mount by a process WITHOUT the preload (empty environment), and by one whose cwd is in a bind
static int t_othermount2(const char *d, int how)
{
	char s[512], t[512], p[600];
	snprintf(s, sizeof s, "%s/src", d); mkdir(s, 0755);
	snprintf(t, sizeof t, "%s/dst", d); mkdir(t, 0755);
	snprintf(p, sizeof p, "%s/marker", s); put(p, "from-src-12\n");
	snprintf(p, sizeof p, "%s/marker", t); put(p, "dst\n");
	age();
	snprintf(p, sizeof p, "%s/marker", t);
	st("before", p);
	pid_t c = fork();
	if (c == 0) {
		if (how == 0) { char *argv[] = { "mount", "--bind", s, t, NULL }, *envp[] = { NULL }; execve("/usr/bin/mount", argv, envp); _exit(127); }
		if (chdir("/data/data/com.termux/files/home")) _exit(126);
		if (mount(s, t, NULL, MS_BIND, NULL)) printf("mount errno=%d ", errno);
		_exit(0);
	}
	int stt = 0;
	waitpid(c, &stt, 0);
	st(how == 0 ? "after-noenv-mount" : "after-bindcwd-mount", p); printf("child=%d\n", WEXITSTATUS(stt));
	return 0;
}

// 3rd re-check: the guest tries to truncate/write proot-fp's binding counter (sealed memfd on the tracer's fd 900+;
// the file of the 71796b1 design next to the rootfs), then a child mounts and we stat again. proot must survive.
#include <dirent.h>
static int t_tamper(const char *d)
{
	char s[512], p[600], lk[128], src[512], dst[512];
	int tpid = 0, memfd_found = 0, trunc_e = 0, write_e = 0, files = 0;
	FILE *f = fopen("/proc/self/status", "r");
	while (f && fgets(s, sizeof s, f)) if (!strncmp(s, "TracerPid:", 10)) tpid = atoi(s + 10);
	if (f) fclose(f);
	for (int i = 900; i < 901; i++) {               // proot-fp hands the counter to every tracee as fd 900
		snprintf(p, sizeof p, "/proc/self/fd/%d", i);
		ssize_t k = readlink(p, lk, sizeof lk - 1);
		if (k <= 0) continue;
		lk[k] = 0;
		if (strcmp(lk, "/memfd:f8fp-gen (deleted)")) continue;
		memfd_found = 1;
		trunc_e = ftruncate(i, 0) ? errno : 0;     // the inherited fd itself
		write_e = pwrite(i, "\0\0\0\0\0\0\0\0", 8, 0) < 0 ? errno : 0;
		void *m = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, i, 0);
		if (m != MAP_FAILED) { *(volatile long *)m = 0; write_e = -1; munmap(m, 4096); }   // must not be possible
	}
	DIR *dir = opendir("/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu");
	struct dirent *e;
	while (dir && (e = readdir(dir))) if (!strncmp(e->d_name, ".f8fp-gen-", 10)) {
		snprintf(p, sizeof p, "/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/%s", e->d_name);
		files += truncate(p, 0) == 0;
	}
	if (dir) closedir(dir);
	snprintf(src, sizeof src, "%s/src", d); mkdir(src, 0755);
	snprintf(dst, sizeof dst, "%s/dst", d); mkdir(dst, 0755);
	snprintf(p, sizeof p, "%s/marker", src); put(p, "from-src-12\n");
	snprintf(p, sizeof p, "%s/marker", dst); put(p, "dst\n");
	age();
	printf("tamper: memfd_found=%d trunc_errno=%d write_errno=%d files_truncated=%d ", memfd_found, trunc_e, write_e, files);
	snprintf(p, sizeof p, "%s/marker", dst);
	st("before", p);
	pid_t c = fork();
	if (c == 0) { if (mount(src, dst, NULL, MS_BIND, NULL)) printf("mount errno=%d ", errno); _exit(0); }
	waitpid(c, NULL, 0);
	st("after", p);
	f = fopen("/proc/self/status", "r"); int tp2 = 0;
	while (f && fgets(s, sizeof s, f)) if (!strncmp(s, "TracerPid:", 10)) tp2 = atoi(s + 10);
	if (f) fclose(f);
	printf("still_traced=%d\n", tp2 == tpid && tp2 > 0);
	return 0;
}

// fd 900 (proot-fp's counter) must survive a program closing every fd before exec (Python's subprocess does)
static int t_keepfd(void)
{
	int had = fcntl(900, F_GETFD) >= 0;
	int r = close_range(3, ~0U, 0);
	int kept = fcntl(900, F_GETFD) >= 0;
	int c = close(900);                              // Chromium's style: one close() per fd it finds
	int kept2 = fcntl(900, F_GETFD) >= 0;
	printf("keepfd: had=%d close_range=%d kept=%d close=%d kept_after_close=%d\n", had, r, kept, c, kept2);
	return 0;
}

int main(int argc, char **argv)
{
	setvbuf(stdout, NULL, _IONBF, 0);
	if (argc < 2) return 2;
	if (!strcmp(argv[1], "sig")) return t_sig();
	if (!strcmp(argv[1], "altstack")) return t_altstack();
	if (!strcmp(argv[1], "mapfixed")) return t_mapfixed();
	if (!strcmp(argv[1], "keepfd")) return t_keepfd();
	if (argc < 3) return 2;
	if (!strcmp(argv[1], "chroot")) return t_chroot(argv[2]);
	if (!strcmp(argv[1], "syschroot")) return t_sys_chroot(argv[2]);
	if (!strcmp(argv[1], "mount")) return t_mount(argv[2]);
	if (!strcmp(argv[1], "renamecwd")) return t_renamecwd(argv[2]);
	if (!strcmp(argv[1], "setresuid")) return t_setresuid(argv[2]);
	if (!strcmp(argv[1], "othermount")) return t_othermount(argv[2]);
	if (!strcmp(argv[1], "othermount-noenv")) return t_othermount2(argv[2], 0);
	if (!strcmp(argv[1], "othermount-bindcwd")) return t_othermount2(argv[2], 1);
	if (!strcmp(argv[1], "dirfdlong")) return t_dirfdlong(argv[2]);
	if (!strcmp(argv[1], "m2")) return t_m2(argv[2]);
	if (!strcmp(argv[1], "tamper")) return t_tamper(argv[2]);
	return 2;
}
