// libf8fp.so — LD_PRELOAD fast path for stat-family calls under proot-fp (2026-12-01, isolated prototype).
// Why: under proot every stat/lstat/statx costs a ptrace round trip (~60 µs vs ~0.2 µs native).
// How: translate the guest path to the host path ourselves, open it O_PATH natively and keep the result ONLY if the
// kernel resolved it to exactly that host path (readlink of /proc/self/fd/N): then no symlink and no bind was
// crossed, so proot would have resolved it the same way. Then apply proot's rewrites (fake_id0: host uid/gid -> the
// process's fake saved ids). Everything proot treats specially goes the old way, unchanged: errors, "." or ".."
// after a name (proot walks them physically), symlinks on the way, binds (/proc, /tmp, ...), link2symlink files,
// empty paths and odd flags, objects proot's fake root is widening (patch 13) or that lack owner permissions, a cwd that proot and the
// kernel no longer agree on, signal alternate stacks, any process that changed its ids or root, any proot instance
// whose binding table changed (proot-fp counts that, patch 12), and any process that remapped the trampoline page.
// Our own syscalls are made from a trampoline mapped at FP_TRAMP; proot-fp's seccomp filter lets exactly the calls
// from that address through without a stop (patch 10), and proot-fp keeps the kernel cwd on the host path of the
// guest cwd (patch 11). With any other proot those calls are traced like the rest, the init probe sees a guest
// path, and the fast path stays off.
// Config (environment): F8FP_ROOT = host path of the rootfs, F8FP_BINDS = guest bind prefixes, ':'-separated.
// F8FP_STATS=<file> appends "pid hits falls ..." at exit (tests).
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/sysmacros.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
_Static_assert(sizeof(struct stat) == sizeof(struct stat64), "aarch64 stat layout");

#define FP_TRAMP 0x28f8f00000UL /* must match patch 10 (it allows the instruction after the svc: FP_TRAMP + 8); between
                                 proot's loader at 0x2000000000/0x3000000000 and the libraries near the 39-bit top */
#define PMAX 1024             /* longer paths take the slow path; keeps the stack use small */

static long raw6(long n, long a, long b, long c, long d, long e, long f)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a;
	register long x1 __asm__("x1") = b;
	register long x2 __asm__("x2") = c;
	register long x3 __asm__("x3") = d;
	register long x4 __asm__("x4") = e;
	register long x5 __asm__("x5") = f;
	// all in/out: proot rewrites the syscall registers of a call it answers itself (x8 becomes -1), so nothing may
	// be assumed to survive the svc (a stale "x8 still holds n" fed the next call's number once)
	__asm__ volatile("svc #0" : "+r"(x0), "+r"(x8), "+r"(x1), "+r"(x2), "+r"(x3), "+r"(x4), "+r"(x5) : : "memory", "cc");
	return x0;
}
// a call through the trampoline: "mov x8, x6; svc #0; ret", syscall number as the 7th argument (x6)
typedef long (*tramp_fn)(long, long, long, long, long, long, long);
static tramp_fn tramp;
#define FP(n, a, b, c, d, e) tramp((long)(a), (long)(b), (long)(c), (long)(d), (long)(e), 0, (long)(n))
static long ret_errno(long r) { if (r < 0 && r > -4096) { errno = (int)-r; return -1; } return r; }

static volatile int on;
static char root[PMAX];
static size_t rootlen;
static char binds[64][256];
static int nbinds;
static uid_t huid, fake_suid;
static gid_t hgid, fake_sgid;
static unsigned long hits, falls;
static const char *stats_file;
// proot's guest cwd as of the last chdir we saw (seqlock: odd = being written)
static char gcwd[PMAX];
static volatile unsigned gcwd_seq, gcwd_wlock, gcwd_bad;
// a child forked while another thread held the writer lock would inherit it held: reset it in the child
static void gcwd_after_fork(void) { gcwd_wlock = 0; if (gcwd_seq & 1) { gcwd_seq++; gcwd_bad = 1; } }
// proot keeps one binding table per proot instance, shared by all its processes: a mount by any of them, even one
// without this preload, changes what the others resolve. proot-fp counts every binding change in a file next to the
// sealed memfd "f8fp-gen" every guest process inherits as fd 900 (patch 12); we map it read-only and stop at the first change.
static const volatile unsigned long *bind_gen;

static unsigned long whyc[2000];
static int WHY(int k) { __atomic_fetch_add(&whyc[k], 1, __ATOMIC_RELAXED); return -1; }
static void dump_stats(void)
{
	{ FILE *g = fopen(stats_file, "a"); if (g) { for (int k = 0; k < 2000; k++) if (whyc[k]) fprintf(g, "why %d %lu\n", k, whyc[k]); fclose(g); } }
	FILE *f = fopen(stats_file, "a");
	if (f) { fprintf(f, "%d %lu %lu on=%d huid=%u hgid=%u fsuid=%u fsgid=%u\n", getpid(), hits, falls, on, huid, hgid, fake_suid, fake_sgid); fclose(f); }
}

static void off(void) { on = 0; }
// fd 900 is the counter we inherited; programs that close every fd before exec (Python's subprocess, Chromium)
// would take it from their children, so close/close_range/closefrom keep it, until the program dup()s its own file
// onto 900
static volatile int gen_fd_ours;
static int bindings_changed(void) { return !bind_gen || __atomic_load_n(bind_gen, __ATOMIC_ACQUIRE) != 0; }
// patch 13: the objects proot's fake root is widening right now: bind_gen[1] = widenings that found no slot,
// bind_gen[2] = sequence of widenings/restorations, then 254 pairs {dev, ino}. A result is kept only if its object
// is not listed, nothing overflowed, and the sequence did not move during the lookup.
#define FP_SLOTS 254
static unsigned long chmod_seq(void) { return __atomic_load_n(&bind_gen[2], __ATOMIC_ACQUIRE); }
static int widened(unsigned long dev, unsigned long ino, unsigned long s0)
{
	__atomic_thread_fence(__ATOMIC_ACQUIRE);
	if (__atomic_load_n(&bind_gen[1], __ATOMIC_ACQUIRE) != 0) return 1;
	for (int i = 0; i < FP_SLOTS; i++)
		if (__atomic_load_n(&bind_gen[3 + 2 * i], __ATOMIC_ACQUIRE) == dev && __atomic_load_n(&bind_gen[4 + 2 * i], __ATOMIC_RELAXED) == ino) return 1;
	__atomic_thread_fence(__ATOMIC_ACQUIRE);
	return chmod_seq() != s0;
}

// guest cwd through proot (traced): proot answers /proc/self/cwd from its own record
static void refresh_gcwd(void)
{
	char b[PMAX];
	long n = raw6(SYS_readlinkat, AT_FDCWD, (long)"/proc/self/cwd", (long)b, sizeof(b) - 1, 0, 0);
	// writers: chdir/fchdir only. trylock: a writer already inside (another thread, or this one interrupted by a
	// signal handler that chdirs) leaves the cache marked bad, which only sends relative paths to proot
	if (__atomic_exchange_n(&gcwd_wlock, 1, __ATOMIC_ACQUIRE)) { __atomic_store_n(&gcwd_bad, 1, __ATOMIC_RELEASE); return; }
	__atomic_add_fetch(&gcwd_seq, 1, __ATOMIC_SEQ_CST);
	if (n > 0 && n < (long)sizeof(b) - 1 && b[0] == '/') { memcpy(gcwd, b, (size_t)n); gcwd[n] = 0; __atomic_store_n(&gcwd_bad, 0, __ATOMIC_RELEASE); }
	else gcwd[0] = 0;
	__atomic_add_fetch(&gcwd_seq, 1, __ATOMIC_SEQ_CST);
	__atomic_store_n(&gcwd_wlock, 0, __ATOMIC_RELEASE);
}

static int map_tramp(void)
{
	static const unsigned int code[] = { 0xaa0603e8 /* mov x8, x6 */, 0xd4000001 /* svc #0 */, 0xd65f03c0 /* ret */ };
	long a = raw6(SYS_mmap, FP_TRAMP, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
	void *p = (void *)a;
	if (a < 0 && a > -4096) return -1;
	if (a != (long)FP_TRAMP) { raw6(SYS_munmap, a, 4096, 0, 0, 0, 0); return -1; }
	memcpy(p, code, sizeof(code));
	__builtin___clear_cache((char *)p, (char *)p + sizeof(code));
	if (raw6(SYS_mprotect, a, 4096, PROT_READ | PROT_EXEC, 0, 0, 0) != 0) return -1;
	tramp = (tramp_fn)p;
	return 0;
}

__attribute__((constructor)) static void fp_init(void)
{
	const char *r = getenv("F8FP_ROOT"), *b = getenv("F8FP_BINDS");
	char g[PMAX], h[PMAX];
	struct stat st, sr;
	uid_t ru, eu;
	gid_t rg, eg;
	long m, n;

	stats_file = getenv("F8FP_STATS");
	if (stats_file) atexit(dump_stats);
	if (!r || r[0] != '/' || strlen(r) >= sizeof(root) - 1 || !b || !*b) return;
	strcpy(root, r);
	rootlen = strlen(root);
	while (rootlen > 1 && root[rootlen - 1] == '/') root[--rootlen] = 0;
	for (const char *p = b; *p;) {           // an incomplete bind list would hide a bind: refuse it whole
		const char *e = strchr(p, ':');
		size_t l = e ? (size_t)(e - p) : strlen(p);
		while (l > 1 && p[l - 1] == '/') l--;
		if (l < 2 || l >= sizeof(binds[0]) || p[0] != '/' || nbinds >= 64) return;
		memcpy(binds[nbinds], p, l); binds[nbinds++][l] = 0;
		if (!e) break;
		p = e + 1;
	}
	if (map_tramp() != 0) return;
	// bypass probe: the same readlink once through proot (guest cwd) and once from the trampoline. Only proot-fp
	// lets the latter through untranslated, and then it names the kernel cwd, a host path (or the "/" proot-fp
	// parks it on), which differs from the guest cwd; under any other proot both come back equal: stay off.
	m = raw6(SYS_readlinkat, AT_FDCWD, (long)"/proc/self/cwd", (long)g, sizeof(g) - 1, 0, 0);
	n = FP(SYS_readlinkat, AT_FDCWD, "/proc/self/cwd", h, sizeof(h) - 1, 0);
	if (m <= 0 || n <= 0 || m >= (long)sizeof(g) - 1 || n >= (long)sizeof(h) - 1 || h[0] != '/'
	    || (m == n && memcmp(g, h, (size_t)n) == 0)) return;
	// F8FP_ROOT must be the root proot gives this process (wrong config, or a chroot inherited from a parent)
	if (raw6(SYS_newfstatat, AT_FDCWD, (long)"/", (long)&sr, 0, 0, 0) != 0
	    || FP(SYS_newfstatat, AT_FDCWD, root, &st, 0, 0) != 0 || !S_ISDIR(st.st_mode)
	    || st.st_dev != sr.st_dev || st.st_ino != sr.st_ino) return;
	// fake_id0 reports objects of proot's (= our real) uid/gid as the process's fake saved ids
	if (getresuid(&ru, &eu, &fake_suid) != 0 || getresgid(&rg, &eg, &fake_sgid) != 0) return;
	{   // proot-fp's binding-change counter: the sealed memfd "f8fp-gen" every guest process inherits as fd 900
		char lk[64];
		long k = FP(SYS_readlinkat, AT_FDCWD, "/proc/self/fd/900", lk, sizeof(lk) - 1, 0), ga;
		if (k <= 0 || k >= (long)sizeof(lk) - 1) return;     // not inherited (other proot, or closed): stay off
		lk[k] = 0;
		if (strcmp(lk, "/memfd:f8fp-gen (deleted)") != 0) return;
		ga = raw6(SYS_mmap, 0, 4096, PROT_READ, MAP_SHARED, 900, 0);
		if (ga < 0 && ga > -4096) return;
		bind_gen = (const volatile unsigned long *)ga;
		gen_fd_ours = 1;
		if (bindings_changed()) return;                       // F8FP_BINDS no longer describes proot's table
	}
	huid = (uid_t)FP(SYS_getuid, 0, 0, 0, 0, 0);
	hgid = (gid_t)FP(SYS_getgid, 0, 0, 0, 0, 0);
	refresh_gcwd();
	pthread_atfork(NULL, NULL, gcwd_after_fork);
	on = 1;
}

// glibc entry points that change what proot reports or resolves
#define NEXT(name) static __typeof__(&name) real; if (!real) real = (__typeof__(&name))dlsym(RTLD_NEXT, #name); if (!real) { errno = ENOSYS; return -1; }
int setuid(uid_t a) { NEXT(setuid); off(); return real(a); }
int setgid(gid_t a) { NEXT(setgid); off(); return real(a); }
int seteuid(uid_t a) { NEXT(seteuid); off(); return real(a); }
int setegid(gid_t a) { NEXT(setegid); off(); return real(a); }
int setreuid(uid_t a, uid_t b) { NEXT(setreuid); off(); return real(a, b); }
int setregid(gid_t a, gid_t b) { NEXT(setregid); off(); return real(a, b); }
int setresuid(uid_t a, uid_t b, uid_t c) { NEXT(setresuid); off(); return real(a, b, c); }
int setresgid(gid_t a, gid_t b, gid_t c) { NEXT(setresgid); off(); return real(a, b, c); }
int setfsuid(uid_t a) { NEXT(setfsuid); off(); return real(a); }
int setfsgid(gid_t a) { NEXT(setfsgid); off(); return real(a); }
int chroot(const char *p) { NEXT(chroot); off(); return real(p); }
int mount(const char *s, const char *t, const char *f, unsigned long fl, const void *d) { NEXT(mount); off(); return real(s, t, f, fl, d); }
int umount(const char *t) { NEXT(umount); off(); return real(t); }
int umount2(const char *t, int fl) { NEXT(umount2); off(); return real(t, fl); }
int unshare(int fl) { NEXT(unshare); off(); return real(fl); }
int setns(int fd, int t) { NEXT(setns); off(); return real(fd, t); }
int chdir(const char *p) { NEXT(chdir); int r = real(p); refresh_gcwd(); return r; }
// a mapping call that touches the trampoline page: the trampoline may be gone, so stop using it (raw syscalls, as
// glibc's own wrappers are; dlsym here could recurse through malloc)
static int hits_tramp(unsigned long a, unsigned long len) { return a < FP_TRAMP + 4096 && a + len > FP_TRAMP; }
void *mmap(void *a, size_t len, int prot, int fl, int fd, off_t pos)
{
	if ((fl & MAP_FIXED) && hits_tramp((unsigned long)a, len)) off();
	return (void *)ret_errno(raw6(SYS_mmap, (long)a, (long)len, prot, fl, fd, pos));
}
void *mmap64(void *a, size_t len, int prot, int fl, int fd, off_t pos) { return mmap(a, len, prot, fl, fd, pos); }
int munmap(void *a, size_t len) { if (hits_tramp((unsigned long)a, len)) off(); return (int)ret_errno(raw6(SYS_munmap, (long)a, (long)len, 0, 0, 0, 0)); }
int mprotect(void *a, size_t len, int prot) { if (hits_tramp((unsigned long)a, len)) off(); return (int)ret_errno(raw6(SYS_mprotect, (long)a, (long)len, prot, 0, 0, 0)); }
void *mremap(void *a, size_t old, size_t len, int fl, ...)
{
	va_list ap;
	void *na = NULL;
	if (fl & MREMAP_FIXED) { va_start(ap, fl); na = va_arg(ap, void *); va_end(ap); }
	if (hits_tramp((unsigned long)a, old) || ((fl & MREMAP_FIXED) && hits_tramp((unsigned long)na, len))) off();
	return (void *)ret_errno(raw6(SYS_mremap, (long)a, (long)old, (long)len, fl, (long)na, 0));
}
int fchdir(int fd) { NEXT(fchdir); int r = real(fd); refresh_gcwd(); return r; }

#ifndef CLOSE_RANGE_UNSHARE
#define CLOSE_RANGE_UNSHARE 2
#endif
static long keep_close_range(unsigned int lo, unsigned int hi, int flags)
{
	long r = 0;
	if (!gen_fd_ours || lo > 900 || hi < 900) return raw6(SYS_close_range, lo, hi, flags, 0, 0, 0);
	if (lo < 900) r = raw6(SYS_close_range, lo, 899, flags, 0, 0, 0);
	if (r == 0 && hi > 900) r = raw6(SYS_close_range, 901, hi, flags & ~CLOSE_RANGE_UNSHARE, 0, 0, 0);
	return r;
}
int close_range(unsigned int lo, unsigned int hi, int flags) { return (int)ret_errno(keep_close_range(lo, hi, flags)); }
void closefrom(int lo) { if (lo < 0) lo = 0; keep_close_range((unsigned int)lo, ~0U, 0); }
// Chromium closes every fd it does not hand to a child one by one: fd 900 is not the program's, keep it
int close(int fd) { NEXT(close); if (fd == 900 && gen_fd_ours) return 0; return real(fd); }
int dup2(int a, int b) { NEXT(dup2); if (b == 900) gen_fd_ours = 0; return real(a, b); }
int dup3(int a, int b, int fl) { NEXT(dup3); if (b == 900) gen_fd_ours = 0; return real(a, b, fl); }

// guest path of a host path under root; NULL when it is not under root
static const char *guest_of(const char *host, long n)
{
	if ((size_t)n < rootlen || memcmp(host, root, rootlen) != 0) return NULL;
	if ((size_t)n == rootlen) return "/";
	return host[rootlen] == '/' ? host + rootlen : NULL;
}

// Joins base (a canonical guest dir, or "" for an absolute path) and path into a normalised guest path. proot
// resolves "." and ".." physically, after the symlinks before them and only through directories, so a "." or ".."
// after a name goes to proot; leading ones apply to the canonical base and are popped here. Also refuses names
// proot treats specially: 255+ bytes (proot: ENAMETOOLONG) and link2symlink's ".l2s".
static int join_normalize(const char *base, const char *path, char *out, size_t cap)
{
	size_t o = strlen(base);
	int named = 0;
	if (o >= cap) return -1;
	memcpy(out, base, o + 1);
	if (o == 1) o = 0;                                     // base "/"
	for (const char *p = path; *p;) {
		while (*p == '/') p++;
		const char *s = p;
		while (*p && *p != '/') p++;
		size_t l = (size_t)(p - s);
		if (l == 0) continue;
		int dot = l == 1 && s[0] == '.', dotdot = l == 2 && s[0] == '.' && s[1] == '.';
		if ((dot || dotdot) && (named || path[0] == '/')) return -1;
		if (dot) continue;
		if (dotdot) { while (o > 0 && out[--o] != '/'); out[o] = 0; continue; }
		if (l >= 255 || (l >= 4 && memcmp(s, ".l2s", 4) == 0) || o + 1 + l + 1 > cap) return -1;
		out[o++] = '/'; memcpy(out + o, s, l); o += l; out[o] = 0;
		named = 1;
	}
	if (o == 0) { out[0] = '/'; out[1] = 0; }
	return 0;
}

static int on_altstack(void)
{
	stack_t ss;
	return raw6(SYS_sigaltstack, 0, (long)&ss, 0, 0, 0, 0) != 0 || (ss.ss_flags & SS_ONSTACK);
}

// O_PATH fd on the host object proot would reach for (dirfd, path), or -1: take the slow path
static int resolve(int dirfd, const char *path, int nofollow)
{
	char ng[PMAX], h[PMAX], c[PMAX], link[32];
	size_t pl;
	long n;
	int fd;

	if (!on || !path || !path[0] || bindings_changed() || on_altstack()) return WHY(300);
	pl = strlen(path);
	if (pl >= PMAX || (pl > 1 && path[pl - 1] == '/')) return WHY(302);   // trailing slash: proot's own rules
	if (path[0] == '/') {
		if (join_normalize("", path, ng, sizeof(ng)) < 0) return WHY(304);
	} else {
		const char *base;
		if (dirfd == AT_FDCWD) strcpy(link, "/proc/self/cwd");
		else snprintf(link, sizeof(link), "/proc/self/fd/%d", dirfd);
		n = FP(SYS_readlinkat, AT_FDCWD, link, c, sizeof(c) - 1, 0);
		if (n <= 0 || n >= (long)sizeof(c) - 1) return WHY(310);   // maybe truncated: it would name an ancestor
		c[n] = 0;
		if (!(base = guest_of(c, n))) return WHY(312);              // cwd/dirfd outside the rootfs (a bind, or parked)
		if (dirfd == AT_FDCWD) {
			// proot resolves relative paths from its own record of the cwd, which stops matching the kernel's when
			// the cwd is renamed by someone else or a chdir went past us: then leave it to proot
			unsigned s1 = __atomic_load_n(&gcwd_seq, __ATOMIC_ACQUIRE);
			int same = !(s1 & 1) && !__atomic_load_n(&gcwd_bad, __ATOMIC_ACQUIRE) && strcmp(gcwd, base) == 0;
			__atomic_thread_fence(__ATOMIC_ACQUIRE);
			unsigned s2 = __atomic_load_n(&gcwd_seq, __ATOMIC_RELAXED);
			if (!same || s1 != s2) return WHY(320);
		}
		if (join_normalize(base, path, ng, sizeof(ng)) < 0) return WHY(322);
	}
	for (int i = 0; i < nbinds; i++) {
		size_t bl = strlen(binds[i]);
		if (strncmp(ng, binds[i], bl) == 0 && (ng[bl] == 0 || ng[bl] == '/')) return WHY(326);
	}
	if (snprintf(h, sizeof(h), "%s%s", root, strcmp(ng, "/") ? ng : "") >= (int)sizeof(h)) return WHY(328);
	fd = (int)FP(SYS_openat, AT_FDCWD, h, O_PATH | O_CLOEXEC | (nofollow ? O_NOFOLLOW : 0), 0, 0);
	if (fd < 0) return WHY(fd == -ENOENT ? 1000 : fd == -ENOTDIR ? 1001 : fd == -ELOOP ? 1002 : 1003);
	snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
	n = FP(SYS_readlinkat, AT_FDCWD, link, c, sizeof(c) - 1, 0);
	if (n <= 0 || n >= (long)sizeof(c) - 1 || (size_t)n != strlen(h) || memcmp(c, h, (size_t)n) != 0) { FP(SYS_close, fd, 0, 0, 0, 0); return WHY(333); }
	return fd;
}

// Results proot would not give the same way. A symlink into link2symlink's store stands for a hard link. An object
// of ours that lacks the owner bits proot's fake root adds (u+rw, dirs u+rwx): proot's stat and statx disagree on
// it; let proot give it. (A widening proot has in progress is caught by widened(), patch 13.)
static int slow_mode(int fd, unsigned mode, uid_t uid)
{
	if (S_ISLNK(mode)) {
		char t[PMAX];
		long n = FP(SYS_readlinkat, fd, "", t, sizeof(t) - 1, 0);
		if (n <= 0 || n >= (long)sizeof(t) - 1) return (WHY(1100), 1);
		t[n] = 0;
		if (strstr(t, ".l2s")) return (WHY(1101), 1);
	}
	if (uid == huid) {
		unsigned need = S_ISDIR(mode) ? S_IRWXU : (S_IRUSR | S_IWUSR);
		if ((mode & need) != need) return (WHY(S_ISDIR(mode) ? 1102 : 1103), 1);
	}
	return 0;
}

int fstatat(int dirfd, const char *path, struct stat *st, int flags)
{
	int fd;
	unsigned long s0;
	if (on && !(flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT)) && (s0 = chmod_seq(), 1)
	    && (fd = resolve(dirfd, path, flags & AT_SYMLINK_NOFOLLOW)) >= 0) {
		long r = FP(SYS_fstat, fd, st, 0, 0, 0);
		if (r == 0 && slow_mode(fd, st->st_mode, st->st_uid)) r = 1;
		FP(SYS_close, fd, 0, 0, 0, 0);
		if (r == 0 && widened(st->st_dev, st->st_ino, s0)) r = 1;
		if (r == 0) {
			if (st->st_uid == huid) st->st_uid = fake_suid;
			if (st->st_gid == hgid) st->st_gid = fake_sgid;
			__atomic_fetch_add(&hits, 1, __ATOMIC_RELAXED);
			return 0;
		}
	}
	if (on) __atomic_fetch_add(&falls, 1, __ATOMIC_RELAXED);
	return (int)ret_errno(raw6(SYS_newfstatat, dirfd, (long)path, (long)st, flags, 0, 0));
}
// aarch64: struct stat64 has the same layout as struct stat
int fstatat64(int dirfd, const char *path, struct stat64 *st, int flags) { return fstatat(dirfd, path, (struct stat *)st, flags); }
int stat(const char *path, struct stat *st) { return fstatat(AT_FDCWD, path, st, 0); }
int stat64(const char *path, struct stat64 *st) { return fstatat(AT_FDCWD, path, (struct stat *)st, 0); }
int lstat(const char *path, struct stat *st) { return fstatat(AT_FDCWD, path, st, AT_SYMLINK_NOFOLLOW); }
int lstat64(const char *path, struct stat64 *st) { return fstatat(AT_FDCWD, path, (struct stat *)st, AT_SYMLINK_NOFOLLOW); }

int statx(int dirfd, const char *path, int flags, unsigned int mask, struct statx *stx)
{
	int fd;
	unsigned long s0;
	if (on && !(flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT | AT_STATX_SYNC_AS_STAT)) && (s0 = chmod_seq(), 1)
	    && (fd = resolve(dirfd, path, flags & AT_SYMLINK_NOFOLLOW)) >= 0) {
		const unsigned need = STATX_TYPE | STATX_MODE | STATX_UID | STATX_INO;   // what slow_mode()/widened() look at
		long r = FP(SYS_statx, fd, "", AT_EMPTY_PATH | (flags & AT_STATX_SYNC_AS_STAT), mask, stx);
		if (r == 0 && (((stx->stx_mask & need) != need && (WHY(1105), 1)) || slow_mode(fd, stx->stx_mode, stx->stx_uid))) r = 1;
		FP(SYS_close, fd, 0, 0, 0, 0);
		if (r == 0 && widened(makedev(stx->stx_dev_major, stx->stx_dev_minor), stx->stx_ino, s0)) r = (WHY(1104), 1);
		if (r == 0) {
			// fake_id0 rewrites only the fields the caller got, and (sic) compares stx_gid with the uid
			if ((stx->stx_mask & STATX_UID) && stx->stx_uid == huid) stx->stx_uid = fake_suid;
			if ((stx->stx_mask & STATX_GID) && stx->stx_gid == huid) stx->stx_gid = fake_sgid;
			__atomic_fetch_add(&hits, 1, __ATOMIC_RELAXED);
			return 0;
		}
	}
	if (on) __atomic_fetch_add(&falls, 1, __ATOMIC_RELAXED);
	return (int)ret_errno(raw6(SYS_statx, dirfd, (long)path, flags, mask, (long)stx, 0));
}

// syscall(2). Plain asm like glibc's: everything not listed goes straight to svc without touching the stack, so
// clone(CLONE_VM|CLONE_VFORK) through syscall(2) stays safe. statx/newfstatat (libuv) take the fast path; the calls
// that change ids, root, mounts or the cwd go through fp_sys_special first.
long fp_sys_statx(long n, long dirfd, long path, long flags, long mask, long buf)
{
	(void)n;
	return statx((int)dirfd, (const char *)path, (int)flags, (unsigned int)mask, (struct statx *)buf);
}
long fp_sys_newfstatat(long n, long dirfd, long path, long st, long flags)
{
	(void)n;
	return fstatat((int)dirfd, (const char *)path, (struct stat *)st, (int)flags);
}
long fp_sys_err(long r) { errno = (int)-r; return -1; }
long fp_sys_special(long n, long a, long b, long c, long d, long e, long f)
{
	long r;
	if (n == SYS_chdir || n == SYS_fchdir) {
		r = raw6(n, a, b, c, d, e, f);
		refresh_gcwd();
		return ret_errno(r);
	}
	// chroot/unshare/setns change only this process (proot gives a chroot its own fs, voids the others); a mount
	// also changes proot's shared binding table, which proot-fp's counter reports to every process
	if (n >= SYS_setregid && n <= SYS_setfsgid) off();
	else if (n == SYS_mmap) { if ((d & MAP_FIXED) && hits_tramp((unsigned long)a, (unsigned long)b)) off(); }
	else if (n == SYS_munmap || n == SYS_mprotect || n == SYS_pkey_mprotect) { if (hits_tramp((unsigned long)a, (unsigned long)b)) off(); }
	else if (n == SYS_close_range) return ret_errno(keep_close_range((unsigned int)a, (unsigned int)b, (int)c));
	else if (n == SYS_dup3) { if (b == 900) gen_fd_ours = 0; }
	else if (n == SYS_mremap) { if (hits_tramp((unsigned long)a, (unsigned long)b) || ((d & MREMAP_FIXED) && hits_tramp((unsigned long)e, (unsigned long)c))) off(); }
	else off();
	return ret_errno(raw6(n, a, b, c, d, e, f));
}
_Static_assert(SYS_statx == 291 && SYS_newfstatat == 79 && SYS_chdir == 49 && SYS_fchdir == 50 && SYS_chroot == 51
	       && SYS_mount == 40 && SYS_umount2 == 39 && SYS_pivot_root == 41 && SYS_unshare == 97 && SYS_setns == 268
	       && SYS_setregid == 143 && SYS_setfsgid == 152 && SYS_getresuid == 148 && SYS_getresgid == 150
	       && SYS_open_tree == 428 && SYS_move_mount == 429 && SYS_fsmount == 432 && SYS_mount_setattr == 442
	       && SYS_mmap == 222 && SYS_munmap == 215 && SYS_mremap == 216 && SYS_mprotect == 226 && SYS_pkey_mprotect == 288
	       && SYS_close_range == 436 && SYS_dup3 == 24,
	       "aarch64 numbers in the stub below");
#define SPECIAL(nr) "\tcmp x0, #" #nr "\n\tb.eq fp_sys_special\n"
__asm__(".text\n.globl syscall\n.type syscall, %function\n.p2align 2\nsyscall:\n"
	"\tcmp x0, #291\n\tb.eq fp_sys_statx\n"
	"\tcmp x0, #79\n\tb.eq fp_sys_newfstatat\n"
	SPECIAL(49) SPECIAL(50) SPECIAL(51) SPECIAL(40) SPECIAL(39) SPECIAL(41) SPECIAL(97) SPECIAL(268)
	SPECIAL(143) SPECIAL(144) SPECIAL(145) SPECIAL(146) SPECIAL(147) SPECIAL(149) SPECIAL(151) SPECIAL(152)
	SPECIAL(428) SPECIAL(429) SPECIAL(432) SPECIAL(442) SPECIAL(222) SPECIAL(215) SPECIAL(216) SPECIAL(226) SPECIAL(288) SPECIAL(436) SPECIAL(24)
	"\tmov x8, x0\n\tmov x0, x1\n\tmov x1, x2\n\tmov x2, x3\n\tmov x3, x4\n\tmov x4, x5\n\tmov x5, x6\n"
	"\tsvc #0\n\tcmn x0, #4095\n\tb.cs fp_sys_err\n\tret\n"
	".size syscall, .-syscall\n");
