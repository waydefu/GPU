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
// Slice 2 (same day): read-only opens (open/openat/fortify variants, fopen "r"), directory streams (opendir/fdopendir
// and every DIR function, since glibc's own open and fstat inside opendir cannot be interposed) and fstat, under the
// same resolve() validation; see fast_open(), fstat() and the DIR section for what each still leaves to proot.
// Config (environment): F8FP_ROOT = host path of the rootfs, F8FP_BINDS = guest bind prefixes, ':'-separated.
// F8FP_STATS=<file> appends "pid hits falls ..." at exit (tests).
#define _GNU_SOURCE
#include <dirent.h>
#include <gnu/libc-version.h>
#include <dlfcn.h>
#include <errno.h>
#include <stddef.h>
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
#include <sys/uio.h>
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
static int init_gate;                     // tests: which fp_init check stopped it (99 = on)
// proot's guest cwd as of the last chdir we saw (seqlock: odd = being written)
static char gcwd[PMAX];
static volatile unsigned gcwd_seq, gcwd_wlock, gcwd_bad;
// a child forked while another thread held the writer lock would inherit it held: reset it in the child
static void gcwd_after_fork(void) { gcwd_wlock = 0; if (gcwd_seq & 1) { gcwd_seq++; gcwd_bad = 1; } }
// proot keeps one binding table per proot instance, shared by all its processes: a mount by any of them, even one
// without this preload, changes what the others resolve. proot-fp counts every binding change in a file next to the
// sealed memfd "f8fp-gen" every guest process inherits as fd 900 (patch 12); we map it read-only and stop at the first change.
static const volatile unsigned long *bind_gen;

static void dump_stats(void)
{
	FILE *f = fopen(stats_file, "a");
	if (f) { fprintf(f, "%d %lu %lu on=%d huid=%u hgid=%u fsuid=%u fsgid=%u gate=%d gen=%ld\n", getpid(), hits, falls, on, huid, hgid, fake_suid, fake_sgid, init_gate, bind_gen ? (long)bind_gen[0] : -1L); fclose(f); }
}

// sticky: an off() from a constructor that ran before fp_init (an interposed setuid, chroot, mprotect...) keeps it off
static volatile int offed;
static void off(void) { offed = 1; on = 0; }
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
	if (a == -EEXIST) {
		// proot-fp's loader maps it before the program runs (patch 14), so that no allocator can take the address
		// first: use it if it holds exactly our code (read without faulting, whatever is mapped there)
		unsigned int have[3] = { 0 };
		struct iovec l = { have, sizeof(have) }, r = { (void *)FP_TRAMP, sizeof(have) };
		if (raw6(SYS_process_vm_readv, raw6(SYS_getpid, 0, 0, 0, 0, 0, 0), (long)&l, 1, (long)&r, 1, 0) != (long)sizeof(have)
		    || memcmp(have, code, sizeof(have)) != 0) return -1;
		// and executable, not writable (were the loader's mprotect to fail, it would have to have unmapped it)
		if (raw6(SYS_mprotect, FP_TRAMP, 4096, PROT_READ | PROT_EXEC, 0, 0, 0) != 0) return -1;
		tramp = (tramp_fn)FP_TRAMP;
		return 0;
	}
	if (a < 0 && a > -4096) return -1;
	if (a != (long)FP_TRAMP) { raw6(SYS_munmap, a, 4096, 0, 0, 0, 0); return -1; }
	memcpy(p, code, sizeof(code));
	__builtin___clear_cache((char *)p, (char *)p + sizeof(code));
	if (raw6(SYS_mprotect, a, 4096, PROT_READ | PROT_EXEC, 0, 0, 0) != 0) { raw6(SYS_munmap, a, 4096, 0, 0, 0, 0); return -1; }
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

	// F8FP_STRIP_PRELOAD: preloaded for this one program (f8-git puts LD_PRELOAD on the git command line only): drop it
	// from the environment before main, so the programs it starts (textconv, gpg, a Termux tool that bionic's linker
	// would refuse to start with a glibc preload) run without it
	if (getenv("F8FP_STRIP_PRELOAD")) { unsetenv("LD_PRELOAD"); unsetenv("F8FP_STRIP_PRELOAD"); }
	stats_file = getenv("F8FP_STATS");
	if (stats_file) atexit(dump_stats);
	if (!r || r[0] != '/' || strlen(r) >= sizeof(root) - 1 || !b || !*b) return (void)(init_gate = 1);
	strcpy(root, r);
	rootlen = strlen(root);
	while (rootlen > 1 && root[rootlen - 1] == '/') root[--rootlen] = 0;
	for (const char *p = b; *p;) {           // an incomplete bind list would hide a bind: refuse it whole
		const char *e = strchr(p, ':');
		size_t l = e ? (size_t)(e - p) : strlen(p);
		while (l > 1 && p[l - 1] == '/') l--;
		if (l < 2 || l >= sizeof(binds[0]) || p[0] != '/' || nbinds >= 64) return (void)(init_gate = 2);
		memcpy(binds[nbinds], p, l); binds[nbinds++][l] = 0;
		if (!e) break;
		p = e + 1;
	}
	// built against one glibc: our DIR streams, stat layouts and the fortify/cancellation entry points follow it; another
	// glibc (an upgrade) keeps the fast path off until the library is rebuilt and the regression reruns
#define FP_STR2(x) #x
#define FP_STR(x) FP_STR2(x)
	if (strcmp(gnu_get_libc_version(), FP_STR(__GLIBC__) "." FP_STR(__GLIBC_MINOR__)) != 0) return (void)(init_gate = 12);
	if (map_tramp() != 0) return (void)(init_gate = 3);
	// bypass probe: the same readlink once through proot and once from the trampoline. Only proot-fp lets the latter
	// through untranslated, and then the two differ; under any other proot both come back equal: stay off.
	// /proc/self/exe, not the cwd: under proot the kernel's exe is proot's loader and proot answers the program's guest
	// path, so the two always differ through proot-fp; a cwd can name the same string both ways (a bind mapped to the
	// same path, as ~ is here, or the "/" proot-fp parks the kernel cwd on), which kept the fast path off there
	m = raw6(SYS_readlinkat, AT_FDCWD, (long)"/proc/self/exe", (long)g, sizeof(g) - 1, 0, 0);
	n = FP(SYS_readlinkat, AT_FDCWD, "/proc/self/exe", h, sizeof(h) - 1, 0);
	if (m <= 0 || n <= 0 || m >= (long)sizeof(g) - 1 || n >= (long)sizeof(h) - 1 || h[0] != '/'
	    || (m == n && memcmp(g, h, (size_t)n) == 0)) return (void)(init_gate = 4);
	// F8FP_ROOT must be the root proot gives this process (wrong config, or a chroot inherited from a parent)
	if (raw6(SYS_newfstatat, AT_FDCWD, (long)"/", (long)&sr, 0, 0, 0) != 0
	    || FP(SYS_newfstatat, AT_FDCWD, root, &st, 0, 0) != 0 || !S_ISDIR(st.st_mode)
	    || st.st_dev != sr.st_dev || st.st_ino != sr.st_ino) return (void)(init_gate = 5);
	// fake_id0 reports objects of proot's (= our real) uid/gid as the process's fake saved ids
	if (getresuid(&ru, &eu, &fake_suid) != 0 || getresgid(&rg, &eg, &fake_sgid) != 0) return (void)(init_gate = 6);
	{   // proot-fp's binding-change counter: the sealed memfd "f8fp-gen" every guest process inherits as fd 900
		char lk[64];
		long k = FP(SYS_readlinkat, AT_FDCWD, "/proc/self/fd/900", lk, sizeof(lk) - 1, 0), ga;
		if (k <= 0 || k >= (long)sizeof(lk) - 1) return (void)(init_gate = 7);     // not inherited (other proot, or closed): stay off
		lk[k] = 0;
		if (strcmp(lk, "/memfd:f8fp-gen (deleted)") != 0) return (void)(init_gate = 8);
		ga = raw6(SYS_mmap, 0, 4096, PROT_READ, MAP_SHARED, 900, 0);
		if (ga < 0 && ga > -4096) return (void)(init_gate = 9);
		bind_gen = (const volatile unsigned long *)ga;
		gen_fd_ours = 1;
		if (bindings_changed()) return (void)(init_gate = 10);                       // F8FP_BINDS no longer describes proot's table
	}
	huid = (uid_t)FP(SYS_getuid, 0, 0, 0, 0, 0);
	hgid = (gid_t)FP(SYS_getgid, 0, 0, 0, 0, 0);
	refresh_gcwd();
	pthread_atfork(NULL, NULL, gcwd_after_fork);
	if (offed) return (void)(init_gate = 11);
	init_gate = 99;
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

// resolve() found no object. ENOENT is proot's answer too only if proot reaches the same parent directory and finds no
// such entry there: the parent must resolve to exactly its lexical host path (no symlink, no bind on the way), the
// name must not be an ancestor of a bind (proot makes those exist: "glue"), and the name must not exist at all, not
// even as a symlink (one proot would follow its own way, say to an absolute guest path). h is resolve()'s host path
// (reused as the parent's), c a scratch buffer of PMAX. Returns FP_ENOENT, or -1: take the old way.
#define FP_ENOENT (-4096)   /* outside the kernel's -4095..-1: a raw fd or -errno can never be taken for it */
static int missing(const char *ng, char *h, char *c)
{
	size_t nl = strlen(ng), hl = strlen(h);
	const char *leaf = strrchr(ng, '/');
	char link[32];
	struct stat st;
	long n, r = 0;
	int d;

	if (nl < 2 || !leaf || !leaf[1]) return -1;
	for (int i = 0; i < nbinds; i++)
		if (strncmp(binds[i], ng, nl) == 0 && binds[i][nl] == '/') return -1;
	h[hl - strlen(leaf)] = 0;                                  // the parent's host path (the rootfs for "/name")
	d = (int)FP(SYS_openat, AT_FDCWD, h, O_PATH | O_DIRECTORY | O_CLOEXEC, 0, 0);
	if (d < 0) return -1;
	snprintf(link, sizeof(link), "/proc/self/fd/%d", d);
	n = FP(SYS_readlinkat, AT_FDCWD, link, c, PMAX - 1, 0);
	if (n > 0 && n < PMAX - 1 && (size_t)n == strlen(h) && memcmp(c, h, (size_t)n) == 0)
		r = FP(SYS_newfstatat, d, leaf + 1, &st, AT_SYMLINK_NOFOLLOW, 0);
	FP(SYS_close, d, 0, 0, 0, 0);
	return r == -ENOENT ? FP_ENOENT : -1;
}

// O_PATH fd on the host object proot would reach for (dirfd, path), or -1: take the slow path
static int resolve(int dirfd, const char *path, int nofollow)
{
	char ng[PMAX], h[PMAX], c[PMAX], link[32];
	size_t pl;
	long n;
	int fd, dirslash;

	if (!on || !path || !path[0] || bindings_changed() || on_altstack()) return -1;
	pl = strlen(path);
	if (pl >= PMAX) return -1;
	// a trailing slash (git opens "dir/"): proot follows a final symlink and wants a directory; join_normalize drops
	// the empty component, and anything but a directory reached without a symlink (a final symlink, followed or not,
	// fails the readlink or the S_ISDIR check below) goes to proot
	dirslash = pl > 1 && path[pl - 1] == '/';
	if (path[0] == '/') {
		if (join_normalize("", path, ng, sizeof(ng)) < 0) return -1;
	} else {
		const char *base;
		if (dirfd == AT_FDCWD) strcpy(link, "/proc/self/cwd");
		else snprintf(link, sizeof(link), "/proc/self/fd/%d", dirfd);
		n = FP(SYS_readlinkat, AT_FDCWD, link, c, sizeof(c) - 1, 0);
		if (n <= 0 || n >= (long)sizeof(c) - 1) return -1;   // maybe truncated: it would name an ancestor
		c[n] = 0;
		if (!(base = guest_of(c, n))) return -1;              // cwd/dirfd outside the rootfs (a bind, or parked)
		if (dirfd == AT_FDCWD) {
			// proot resolves relative paths from its own record of the cwd, which stops matching the kernel's when
			// the cwd is renamed by someone else or a chdir went past us: then leave it to proot
			unsigned s1 = __atomic_load_n(&gcwd_seq, __ATOMIC_ACQUIRE);
			int same = !(s1 & 1) && !__atomic_load_n(&gcwd_bad, __ATOMIC_ACQUIRE) && strcmp(gcwd, base) == 0;
			__atomic_thread_fence(__ATOMIC_ACQUIRE);
			unsigned s2 = __atomic_load_n(&gcwd_seq, __ATOMIC_RELAXED);
			if (!same || s1 != s2) return -1;
		}
		if (join_normalize(base, path, ng, sizeof(ng)) < 0) return -1;
	}
	for (int i = 0; i < nbinds; i++) {
		size_t bl = strlen(binds[i]);
		if (strncmp(ng, binds[i], bl) == 0 && (ng[bl] == 0 || ng[bl] == '/')) return -1;
	}
	if (snprintf(h, sizeof(h), "%s%s", root, strcmp(ng, "/") ? ng : "") >= (int)sizeof(h)) return -1;
	fd = (int)FP(SYS_openat, AT_FDCWD, h, O_PATH | O_CLOEXEC | (nofollow ? O_NOFOLLOW : 0), 0, 0);
	if (fd < 0) return fd == -ENOENT ? missing(ng, h, c) : -1;
	snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
	n = FP(SYS_readlinkat, AT_FDCWD, link, c, sizeof(c) - 1, 0);
	if (n <= 0 || n >= (long)sizeof(c) - 1 || (size_t)n != strlen(h) || memcmp(c, h, (size_t)n) != 0) { FP(SYS_close, fd, 0, 0, 0, 0); return -1; }
	if (dirslash) {
		struct stat st;
		if (FP(SYS_fstat, fd, &st, 0, 0, 0) != 0 || !S_ISDIR(st.st_mode)) { FP(SYS_close, fd, 0, 0, 0, 0); return -1; }
	}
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
		if (n <= 0 || n >= (long)sizeof(t) - 1) return 1;
		t[n] = 0;
		if (strstr(t, ".l2s")) return 1;
	}
	if (uid == huid) {
		unsigned need = S_ISDIR(mode) ? S_IRWXU : (S_IRUSR | S_IWUSR);
		if ((mode & need) != need) return 1;
	}
	return 0;
}

int fstatat(int dirfd, const char *path, struct stat *st, int flags)
{
	int fd;
	unsigned long s0;
	if (on && !(flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT)) && (s0 = chmod_seq(), 1)
	    && (fd = resolve(dirfd, path, flags & AT_SYMLINK_NOFOLLOW)) != -1) {
		if (fd == FP_ENOENT) { __atomic_fetch_add(&hits, 1, __ATOMIC_RELAXED); errno = ENOENT; return -1; }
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
	    && (fd = resolve(dirfd, path, flags & AT_SYMLINK_NOFOLLOW)) != -1) {
		if (fd == FP_ENOENT) { __atomic_fetch_add(&hits, 1, __ATOMIC_RELAXED); errno = ENOENT; return -1; }
		const unsigned need = STATX_TYPE | STATX_MODE | STATX_UID | STATX_INO;   // what slow_mode()/widened() look at
		long r = FP(SYS_statx, fd, "", AT_EMPTY_PATH | (flags & AT_STATX_SYNC_AS_STAT), mask, stx);
		if (r == 0 && ((stx->stx_mask & need) != need || slow_mode(fd, stx->stx_mode, stx->stx_uid))) r = 1;
		FP(SYS_close, fd, 0, 0, 0, 0);
		if (r == 0 && widened(makedev(stx->stx_dev_major, stx->stx_dev_minor), stx->stx_ino, s0)) r = 1;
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

// fstat on a descriptor. proot-fp answers it from the descriptor's object (v5), rewrites the ids like a stat, and lets
// link2symlink substitute the counts of a ".l2s" store file or a symlink; leave those two to proot. An object proot's
// fake root widened for this very process (say for its last open) is restored at the process's next stop, which
// this call no longer is: widened() sends it to proot, whose stop restores it first. A deleted file goes to proot
// too: v5 strips " (deleted)" and looks at whatever the old name is now.
int fstat(int fd, struct stat *st)
{
	if (on) {
		char p[512], link[32];
		unsigned long s0 = chmod_seq();
		long r = FP(SYS_fstat, fd, st, 0, 0, 0), n;
		if (r != 0) return (int)ret_errno(r);                 // proot gets the very same error from the kernel
		snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
		n = FP(SYS_readlinkat, AT_FDCWD, link, p, sizeof(p) - 1, 0);
		if (n > 0 && n < (long)sizeof(p) - 1 && !S_ISLNK(st->st_mode) && (p[n] = 0, !strstr(p, ".l2s")) && !strstr(p, " (deleted)")
		    && !widened(st->st_dev, st->st_ino, s0)) {
			if (st->st_uid == huid) st->st_uid = fake_suid;
			if (st->st_gid == hgid) st->st_gid = fake_sgid;
			__atomic_fetch_add(&hits, 1, __ATOMIC_RELAXED);
			return 0;
		}
		__atomic_fetch_add(&falls, 1, __ATOMIC_RELAXED);
	}
	return (int)ret_errno(raw6(SYS_fstat, fd, (long)st, 0, 0, 0, 0));
}
int fstat64(int fd, struct stat64 *st) { return fstat(fd, (struct stat *)st); }

// Read-only opens: only what can have no side effect and no proot-specific outcome. resolve() validates the object as
// an O_PATH descriptor; a regular file or a directory is then reopened through /proc/self/fd/N, so what gets opened
// is exactly the inode that was checked (no second walk of the path). Whatever the kernel refuses goes to proot
// (EACCES: proot's fake root would widen the mode). Returns the descriptor, FP_ENOENT (answer ENOENT, whatever the
// flags), or -1: take the old way.
#define FP_OPEN_FLAGS (O_ACCMODE | O_CLOEXEC | O_DIRECTORY | O_NONBLOCK | O_LARGEFILE | O_NOCTTY | O_NOFOLLOW)
static int fast_open(int dirfd, const char *path, int flags)
{
	struct stat st;
	char link[32];
	int p, f;

	if (!on || (flags & O_ACCMODE) != O_RDONLY || (flags & ~FP_OPEN_FLAGS)) return -1;
	if ((p = resolve(dirfd, path, flags & O_NOFOLLOW)) < 0) return p;   // -1, or FP_ENOENT (whatever the flags)
	// an object that exists, opened O_NOFOLLOW: the reopen through the magic link cannot carry the flag, and F_GETFL
	// would show it missing
	if (flags & O_NOFOLLOW) { FP(SYS_close, p, 0, 0, 0, 0); return -1; }
	if (FP(SYS_fstat, p, &st, 0, 0, 0) != 0 || !(S_ISREG(st.st_mode) || S_ISDIR(st.st_mode))
	    || ((flags & O_DIRECTORY) && !S_ISDIR(st.st_mode))) { FP(SYS_close, p, 0, 0, 0, 0); return -1; }
	snprintf(link, sizeof(link), "/proc/self/fd/%d", p);
	// f is a temporary duplicate (or the result, then marked as asked): close-on-exec, so a fork in another thread
	// never inherits it
	f = (int)FP(SYS_openat, AT_FDCWD, link, flags | O_CLOEXEC, 0, 0);
	if (f < 0) { FP(SYS_close, p, 0, 0, 0, 0); return -1; }
	if (f > p) {
		// open(2) returns the lowest free descriptor: that is p's; dup3 replaces p atomically
		long r = raw6(SYS_dup3, f, p, flags & O_CLOEXEC, 0, 0, 0);
		FP(SYS_close, f, 0, 0, 0, 0);
		if (r != p) { FP(SYS_close, p, 0, 0, 0, 0); return -1; }
		f = p;
	} else {
		FP(SYS_close, p, 0, 0, 0, 0);
		if (!(flags & O_CLOEXEC)) raw6(SYS_fcntl, f, F_SETFD, 0, 0, 0, 0);
	}
	return f;
}
// open(2) and fopen are cancellation points: the fast path checks for a pending cancel as glibc's would
static int count_open(int fd) { __atomic_fetch_add(fd >= 0 || fd == FP_ENOENT ? &hits : &falls, 1, __ATOMIC_RELAXED); return fd; }
#define OPEN_MODE(flags) mode_t mode = 0; if ((flags) & (O_CREAT | __O_TMPFILE)) { va_list ap; va_start(ap, flags); mode = va_arg(ap, mode_t); va_end(ap); }
int open(const char *path, int flags, ...)
{
	OPEN_MODE(flags);
	int fd = on ? (pthread_testcancel(), count_open(fast_open(AT_FDCWD, path, flags))) : -1;
	if (fd >= 0 || fd == FP_ENOENT) return fd >= 0 ? fd : (errno = ENOENT, -1);
	NEXT(open); return real(path, flags, mode);
}
int open64(const char *path, int flags, ...)
{
	OPEN_MODE(flags);
	int fd = on ? (pthread_testcancel(), count_open(fast_open(AT_FDCWD, path, flags))) : -1;
	if (fd >= 0 || fd == FP_ENOENT) return fd >= 0 ? fd : (errno = ENOENT, -1);
	NEXT(open64); return real(path, flags, mode);
}
int openat(int dirfd, const char *path, int flags, ...)
{
	OPEN_MODE(flags);
	int fd = on ? (pthread_testcancel(), count_open(fast_open(dirfd, path, flags))) : -1;
	if (fd >= 0 || fd == FP_ENOENT) return fd >= 0 ? fd : (errno = ENOENT, -1);
	NEXT(openat); return real(dirfd, path, flags, mode);
}
int openat64(int dirfd, const char *path, int flags, ...)
{
	OPEN_MODE(flags);
	int fd = on ? (pthread_testcancel(), count_open(fast_open(dirfd, path, flags))) : -1;
	if (fd >= 0 || fd == FP_ENOENT) return fd >= 0 ? fd : (errno = ENOENT, -1);
	NEXT(openat64); return real(dirfd, path, flags, mode);
}
// _FORTIFY_SOURCE entry points (no mode argument)
int __open_2(const char *path, int flags);
int __open64_2(const char *path, int flags);
int __openat_2(int dirfd, const char *path, int flags);
int __openat64_2(int dirfd, const char *path, int flags);
int __open_2(const char *path, int flags) { int fd = on ? (pthread_testcancel(), count_open(fast_open(AT_FDCWD, path, flags))) : -1; if (fd >= 0 || fd == FP_ENOENT) return fd >= 0 ? fd : (errno = ENOENT, -1); NEXT(__open_2); return real(path, flags); }
int __open64_2(const char *path, int flags) { int fd = on ? (pthread_testcancel(), count_open(fast_open(AT_FDCWD, path, flags))) : -1; if (fd >= 0 || fd == FP_ENOENT) return fd >= 0 ? fd : (errno = ENOENT, -1); NEXT(__open64_2); return real(path, flags); }
int __openat_2(int dirfd, const char *path, int flags) { int fd = on ? (pthread_testcancel(), count_open(fast_open(dirfd, path, flags))) : -1; if (fd >= 0 || fd == FP_ENOENT) return fd >= 0 ? fd : (errno = ENOENT, -1); NEXT(__openat_2); return real(dirfd, path, flags); }
int __openat64_2(int dirfd, const char *path, int flags) { int fd = on ? (pthread_testcancel(), count_open(fast_open(dirfd, path, flags))) : -1; if (fd >= 0 || fd == FP_ENOENT) return fd >= 0 ? fd : (errno = ENOENT, -1); NEXT(__openat64_2); return real(dirfd, path, flags); }

// fopen for reading: glibc opens through an internal, uninterposable open; open it here and hand it to fdopen.
// Only modes made of 'r', 'b', 'e' (no "m", no ",ccs=").
static int fopen_flags(const char *mode)
{
	int fl = O_RDONLY;
	if (!mode || mode[0] != 'r') return -1;
	for (const char *m = mode + 1; *m; m++) {
		if (*m == 'e') fl |= O_CLOEXEC;
		else if (*m != 'b') return -1;
	}
	return fl;
}
static FILE *fast_fopen(const char *path, const char *mode, int *gone)
{
	int fl = on ? fopen_flags(mode) : -1, fd;
	FILE *f;
	if (fl < 0) return NULL;
	pthread_testcancel();                                 // fopen is a cancellation point
	if ((fd = count_open(fast_open(AT_FDCWD, path, fl))) < 0) { *gone = fd == FP_ENOENT; return NULL; }
	if ((f = fdopen(fd, mode))) return f;
	raw6(SYS_close, fd, 0, 0, 0, 0, 0);                  // then let the real fopen report it
	return NULL;
}
FILE *fopen(const char *path, const char *mode)
{
	static __typeof__(&fopen) real;
	int gone = 0;
	FILE *f = fast_fopen(path, mode, &gone);
	if (f) return f;
	if (gone) { errno = ENOENT; return NULL; }
	if (!real && !(real = (__typeof__(&fopen))dlsym(RTLD_NEXT, "fopen"))) { errno = ENOSYS; return NULL; }
	return real(path, mode);
}
FILE *fopen64(const char *path, const char *mode)
{
	static __typeof__(&fopen64) real;
	int gone = 0;
	FILE *f = fast_fopen(path, mode, &gone);
	if (f) return f;
	if (gone) { errno = ENOENT; return NULL; }
	if (!real && !(real = (__typeof__(&fopen64))dlsym(RTLD_NEXT, "fopen64"))) { errno = ENOSYS; return NULL; }
	return real(path, mode);
}

// Directory streams. glibc's opendir/fdopendir open and fstat through internal calls proot stops on, so streams on
// descriptors we opened are ours: a getdents64 buffer like glibc's (aarch64: struct dirent is the kernel's
// linux_dirent64). Every DIR function tells ours from glibc's by the magic word (a glibc DIR begins with its fd and
// lock: two small ints) and passes glibc's through.
_Static_assert(sizeof(struct dirent) == sizeof(struct dirent64) && offsetof(struct dirent, d_reclen) == 16
	       && offsetof(struct dirent, d_type) == 18 && offsetof(struct dirent, d_name) == 19, "aarch64 dirent layout");
#define FPDIR_MAGIC 0x2172696470663866UL   /* "f8fpdir!" */
struct fpdir {
	unsigned long magic;
	int fd, lock;
	size_t pos, len;
	long filepos;
	char buf[32768] __attribute__((aligned(8)));
};
static DIR *fp_dir(int fd)
{
	struct fpdir *d = calloc(1, sizeof(*d));
	if (!d) return NULL;
	d->magic = FPDIR_MAGIC;
	d->fd = fd;
	return (DIR *)d;
}
static struct fpdir *ours(DIR *dp) { struct fpdir *d = (struct fpdir *)dp; return d && d->magic == FPDIR_MAGIC ? d : NULL; }
static void dlock(struct fpdir *d) { while (__atomic_exchange_n(&d->lock, 1, __ATOMIC_ACQUIRE)) sched_yield(); }
static void dunlock(struct fpdir *d) { __atomic_store_n(&d->lock, 0, __ATOMIC_RELEASE); }
#define NEXTP(name) static __typeof__(&name) real; if (!real && !(real = (__typeof__(&name))dlsym(RTLD_NEXT, #name))) { errno = ENOSYS; return NULL; }

DIR *opendir(const char *name)
{
	// not a cancellation point: glibc's opendir opens with __open_nocancel
	int fd = on ? count_open(fast_open(AT_FDCWD, name, O_RDONLY | O_NONBLOCK | O_DIRECTORY | O_CLOEXEC)) : -1;
	if (fd == FP_ENOENT) { errno = ENOENT; return NULL; }
	if (fd >= 0) {
		DIR *d = fp_dir(fd);
		if (d) return d;
		raw6(SYS_close, fd, 0, 0, 0, 0, 0);
	}
	NEXTP(opendir); return real(name);
}
// glibc's checks, in glibc's order: fstat (EBADF), S_ISDIR (ENOTDIR), F_GETFL, O_PATH (EBADF), O_WRONLY (EINVAL); and like glibc's
// __alloc_dir it marks the caller's descriptor close-on-exec
DIR *fdopendir(int fd)
{
	struct stat st;
	long fl;
	if (!on) { NEXTP(fdopendir); return real(fd); }
	long r = FP(SYS_fstat, fd, &st, 0, 0, 0);
	if (r != 0) { errno = (int)-r; return NULL; }
	if (!S_ISDIR(st.st_mode)) { errno = ENOTDIR; return NULL; }
	if ((fl = raw6(SYS_fcntl, fd, F_GETFL, 0, 0, 0, 0)) < 0) { errno = (int)-fl; return NULL; }
	if (fl & O_PATH) { errno = EBADF; return NULL; }
	if ((fl & O_ACCMODE) == O_WRONLY) { errno = EINVAL; return NULL; }
	if ((r = raw6(SYS_fcntl, fd, F_SETFD, FD_CLOEXEC, 0, 0, 0)) < 0) { errno = (int)-r; return NULL; }
	return fp_dir(fd);
}
static struct dirent *fp_readdir(struct fpdir *d, int skip0)
{
	struct dirent *e;
	do {
		if (d->pos >= d->len) {
			long n = raw6(SYS_getdents64, d->fd, (long)d->buf, sizeof(d->buf), 0, 0, 0);
			// like glibc: end of directory keeps errno, and so does ENOENT (a directory deleted under us)
			if (n <= 0) { if (n < 0 && n != -ENOENT) errno = (int)-n; return NULL; }
			d->len = (size_t)n;
			d->pos = 0;
		}
		e = (struct dirent *)(d->buf + d->pos);
		d->pos += e->d_reclen;
		d->filepos = e->d_off;
	} while (skip0 && e->d_ino == 0);                      // glibc 2.39: readdir_r skips them, readdir does not
	return e;
}
struct dirent *readdir(DIR *dp)
{
	struct fpdir *d = ours(dp);
	struct dirent *e;
	if (!d) { NEXTP(readdir); return real(dp); }
	dlock(d); e = fp_readdir(d, 0); dunlock(d);
	return e;
}
struct dirent64 *readdir64(DIR *dp)
{
	struct fpdir *d = ours(dp);
	struct dirent *e;
	if (!d) { NEXTP(readdir64); return real(dp); }
	dlock(d); e = fp_readdir(d, 0); dunlock(d);
	return (struct dirent64 *)e;
}
static int fp_readdir_r(struct fpdir *d, struct dirent *entry, struct dirent **result)
{
	int saved = errno, err;
	struct dirent *e;
	errno = 0;
	dlock(d); e = fp_readdir(d, 1);
	if (e) memcpy(entry, e, offsetof(struct dirent, d_name) + strlen(e->d_name) + 1);
	dunlock(d);
	err = errno;
	errno = saved;
	*result = e ? entry : NULL;
	return e ? 0 : err;
}
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"   /* still exported, still called */
int readdir_r(DIR *dp, struct dirent *entry, struct dirent **result)
{
	struct fpdir *d = ours(dp);
	if (!d) { NEXT(readdir_r); return real(dp, entry, result); }
	return fp_readdir_r(d, entry, result);
}
int readdir64_r(DIR *dp, struct dirent64 *entry, struct dirent64 **result)
{
	struct fpdir *d = ours(dp);
	if (!d) { NEXT(readdir64_r); return real(dp, entry, result); }
	return fp_readdir_r(d, (struct dirent *)entry, (struct dirent **)result);
}
#pragma GCC diagnostic pop
long telldir(DIR *dp)
{
	struct fpdir *d = ours(dp);
	long r;
	if (!d) { NEXT(telldir); return real(dp); }
	dlock(d); r = d->filepos; dunlock(d);
	return r;
}
void seekdir(DIR *dp, long loc)
{
	struct fpdir *d = ours(dp);
	if (!d) { static __typeof__(&seekdir) real; if (!real) real = (__typeof__(&seekdir))dlsym(RTLD_NEXT, "seekdir"); if (real) real(dp, loc); return; }
	dlock(d);
	ret_errno(raw6(SYS_lseek, d->fd, loc, SEEK_SET, 0, 0, 0));
	d->pos = d->len = 0;
	d->filepos = loc;
	dunlock(d);
}
void rewinddir(DIR *dp)
{
	struct fpdir *d = ours(dp);
	if (!d) { static __typeof__(&rewinddir) real; if (!real) real = (__typeof__(&rewinddir))dlsym(RTLD_NEXT, "rewinddir"); if (real) real(dp); return; }
	dlock(d);
	ret_errno(raw6(SYS_lseek, d->fd, 0, SEEK_SET, 0, 0, 0));
	d->pos = d->len = 0;
	d->filepos = 0;
	dunlock(d);
}
int dirfd(DIR *dp)
{
	struct fpdir *d = ours(dp);
	if (!d) { NEXT(dirfd); return real(dp); }
	return d->fd;
}
int closedir(DIR *dp)
{
	struct fpdir *d = ours(dp);
	int fd;
	if (!d) { NEXT(closedir); return real(dp); }
	fd = d->fd;
	d->magic = 0;
	free(d);
	return (int)ret_errno(raw6(SYS_close, fd, 0, 0, 0, 0, 0));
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
