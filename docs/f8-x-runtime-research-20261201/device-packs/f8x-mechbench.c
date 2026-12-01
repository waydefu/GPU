// f8x-mechbench.c — F8-X X01 syscall-interception mechanism cost probe.
//
// Measures the per-call cost of ONE path syscall (newfstatat on a cached path)
// under each interception mechanism a PRoot-like runtime could use:
//
//   native        plain syscall, no interception
//   sigsys        seccomp RET_TRAP -> in-process SIGSYS handler re-issues the
//                 syscall from a trampoline whose IP the filter allows
//   unotify-cont  seccomp USER_NOTIF, supervisor thread answers CONTINUE
//   unotify-emul  seccomp USER_NOTIF, supervisor reads the path with
//                 process_vm_readv, performs the stat itself, writes the
//                 result back with process_vm_writev (emulation, no CONTINUE)
//   ptrace-sys    classic PTRACE_SYSCALL: 2 stops (enter+exit) per syscall
//   ptrace-secc   seccomp RET_TRACE + PTRACE_O_TRACESECCOMP: 1 stop
//   ptrace-secc2  seccomp RET_TRACE then PTRACE_SYSCALL to also stop at exit
//                 (what a translator needs to restore rewritten registers)
//   pipepp        (control, no interception) one-way pipe wake latency
//                 between the two pinned processes: the bare "W" term
//   ptrace-secc-spin / ptrace-secc2-spin / ptrace-sys-spin   [R03 S4 arm]
//                 same as ptrace-secc / -secc2 / -sys but the tracer SPINS on
//                 waitpid(WNOHANG) instead of blocking. Removes the tracer-side
//                 wake only; the tracee-side wake (inside PTRACE_CONT) remains.
//                 Meaningful only with tracer_cpu != tracee_cpu (both pinned);
//                 same-CPU or unpinned placements report UNAVAILABLE on purpose
//                 (a spinner on the tracee's own CPU starves it).
//   ptrace-xlat   ptrace-secc2 + tracer reads regs, process_vm_readv's the
//                 path, lstat()s every component (PRoot-style canonicalise),
//                 writes the "translated" path back and restores at exit
//
// Every mode reports per-op latency percentiles from individually timed ops
// plus a batch mean. Results are for THE MACHINE IT RUNS ON ONLY.
//
// Build:  cc -O2 -Wall -pthread -o f8x-mechbench f8x-mechbench.c
// Run:    ./f8x-mechbench [-n ops] [-c tracer_cpu,tracee_cpu] [-d depth] mode...
//         ./f8x-mechbench all
//
// Red control: `./f8x-mechbench selftest` checks that every intercepting mode
// actually intercepted (interception counter == ops) and that the result of
// the intercepted stat equals the native stat (st_ino/st_size). A mode that
// silently does not intercept FAILs the selftest.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/ptrace.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>
#include <elf.h>

#if defined(__x86_64__)
#define F8X_AUDIT_ARCH AUDIT_ARCH_X86_64
#include <sys/user.h>
typedef struct user_regs_struct f8x_regs;
#define REG_NR(r) ((r).orig_rax)
#define REG_A1(r) ((r).rsi)
#elif defined(__aarch64__)
#define F8X_AUDIT_ARCH AUDIT_ARCH_AARCH64
#include <asm/ptrace.h>
typedef struct user_pt_regs f8x_regs;
#define REG_NR(r) ((r).regs[8])
#define REG_A1(r) ((r).regs[1])
#else
#error "x86_64 or aarch64 only"
#endif

#ifndef SYS_newfstatat
#define SYS_newfstatat __NR_newfstatat
#endif

static long g_ops = 200000;
static int g_depth = 6;
static int g_cpu_tracer = -1, g_cpu_tracee = -1;
static char g_path[512];
static volatile long g_intercepts;

static inline uint64_t now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ull + ts.tv_nsec;
}

static void pin(int cpu) {
  if (cpu < 0) return;
  cpu_set_t s;
  CPU_ZERO(&s);
  CPU_SET(cpu, &s);
  if (sched_setaffinity(0, sizeof s, &s) != 0) perror("sched_setaffinity");
}

static int cmp_u64(const void *a, const void *b) {
  uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
  return x < y ? -1 : x > y;
}

// Result record written by the measured process (possibly a traced child).
struct result {
  double mean_ns, p50, p95, p99, max;
  long ops, errors;
  long ino_mismatch;
};

static void measure(struct result *r) {
  struct stat ref, st;
  if (stat(g_path, &ref) != 0) { perror("stat ref"); exit(2); }
  long n = g_ops;
  uint64_t *lat = malloc(sizeof(uint64_t) * n);
  long errors = 0, mism = 0;
  // warmup
  for (int i = 0; i < 2000; i++) syscall(SYS_newfstatat, AT_FDCWD, g_path, &st, 0);
  uint64_t t0 = now_ns();
  for (long i = 0; i < n; i++) {
    uint64_t a = now_ns();
    long rc = syscall(SYS_newfstatat, AT_FDCWD, g_path, &st, 0);
    uint64_t b = now_ns();
    lat[i] = b - a;
    if (rc != 0) errors++;
    else if (st.st_ino != ref.st_ino || st.st_size != ref.st_size) mism++;
  }
  uint64_t t1 = now_ns();
  qsort(lat, n, sizeof *lat, cmp_u64);
  r->mean_ns = (double)(t1 - t0) / n;
  r->p50 = lat[n / 2];
  r->p95 = lat[(long)(n * 0.95)];
  r->p99 = lat[(long)(n * 0.99)];
  r->max = lat[n - 1];
  r->ops = n;
  r->errors = errors;
  r->ino_mismatch = mism;
  free(lat);
}

// ---------------------------------------------------------------- seccomp
// Filter: arch check; if nr != newfstatat -> ALLOW; if ip == allow_ip -> ALLOW;
// else -> action.
static int install_filter(uint32_t action, uint64_t allow_ip, unsigned flags) {
  struct sock_filter f[] = {
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, F8X_AUDIT_ARCH, 1, 0),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_newfstatat, 1, 0),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, instruction_pointer)),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (uint32_t)allow_ip, 0, 3),
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, instruction_pointer) + 4),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (uint32_t)(allow_ip >> 32), 0, 1),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
      BPF_STMT(BPF_RET | BPF_K, action),
  };
  struct sock_fprog prog = {.len = sizeof f / sizeof f[0], .filter = f};
  if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)) { perror("no_new_privs"); return -1; }
  int rc = syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, flags, &prog);
  if (rc < 0) perror("seccomp");
  return rc;
}

// Trampoline: the ONLY place the sigsys filter lets newfstatat through.
extern char f8x_tramp_after[];
__attribute__((noinline)) static long tramp6(long nr, long a, long b, long c, long d) {
  long ret;
#if defined(__x86_64__)
  register long r10 __asm__("r10") = d;
  __asm__ volatile("syscall\n\t.globl f8x_tramp_after\nf8x_tramp_after:\n\t"
                   : "=a"(ret)
                   : "a"(nr), "D"(a), "S"(b), "d"(c), "r"(r10)
                   : "rcx", "r11", "memory");
#else
  register long x8 __asm__("x8") = nr;
  register long x0 __asm__("x0") = a;
  register long x1 __asm__("x1") = b;
  register long x2 __asm__("x2") = c;
  register long x3 __asm__("x3") = d;
  __asm__ volatile("svc #0\n\t.globl f8x_tramp_after\nf8x_tramp_after:\n\t"
                   : "+r"(x0)
                   : "r"(x8), "r"(x1), "r"(x2), "r"(x3)
                   : "memory");
  ret = x0;
#endif
  return ret;
}

static void sigsys_handler(int sig, siginfo_t *si, void *vctx) {
  (void)sig; (void)si;
  ucontext_t *uc = vctx;
  g_intercepts++;
#if defined(__x86_64__)
  greg_t *g = uc->uc_mcontext.gregs;
  // A translator would rewrite g[REG_RSI] (the path) here.
  g[REG_RAX] = tramp6(SYS_newfstatat, g[REG_RDI], g[REG_RSI], g[REG_RDX], g[REG_R10]);
#else
  unsigned long long *x = uc->uc_mcontext.regs;
  x[0] = tramp6(SYS_newfstatat, x[0], x[1], x[2], x[3]);
#endif
}

static int run_sigsys(struct result *r) {
  // Run in a child so the filter does not leak into later modes.
  int pfd[2];
  if (pipe(pfd)) return -1;
  pid_t pid = fork();
  if (pid == 0) {
    pin(g_cpu_tracee);
    struct sigaction sa = {0};
    sa.sa_sigaction = sigsys_handler;
    sa.sa_flags = SA_SIGINFO;
    sigaction(SIGSYS, &sa, NULL);
    if (install_filter(SECCOMP_RET_TRAP, (uint64_t)(uintptr_t)f8x_tramp_after, 0)) _exit(3);
    g_intercepts = 0;
    struct result rr;
    measure(&rr);
    long expected = g_ops + 2001;
    if (g_intercepts != expected) rr.errors += labs(g_intercepts - expected) + 1000000;
    write(pfd[1], &rr, sizeof rr);
    _exit(0);
  }
  close(pfd[1]);
  ssize_t k = read(pfd[0], r, sizeof *r);
  close(pfd[0]);
  int st;
  waitpid(pid, &st, 0);
  return k == sizeof *r ? 0 : -1;
}

// ---------------------------------------------------------- user notify
struct unotify_ctx {
  int listener;
  int emulate;
  volatile int ready;
  volatile int done;
  struct result r;
};

static int send_fd_dummy;

static void *unotify_worker(void *arg) {
  struct unotify_ctx *c = arg;
  pin(g_cpu_tracee);
  // Filter applies to this thread only (no TSYNC).
  int fd = install_filter(SECCOMP_RET_USER_NOTIF, 0, SECCOMP_FILTER_FLAG_NEW_LISTENER);
  if (fd < 0) { c->ready = -1; return NULL; }
  c->listener = fd;
  __atomic_store_n(&c->ready, 1, __ATOMIC_RELEASE);
  measure(&c->r);
  __atomic_store_n(&c->done, 1, __ATOMIC_RELEASE);
  return NULL;
}

static int run_unotify(int emulate, struct result *r, long *served) {
  struct unotify_ctx c = {.listener = -1, .emulate = emulate};
  pthread_t th;
  pin(g_cpu_tracer);
  pthread_create(&th, NULL, unotify_worker, &c);
  while (!__atomic_load_n(&c.ready, __ATOMIC_ACQUIRE)) sched_yield();
  if (c.ready < 0) { pthread_join(th, NULL); return -1; }
  struct seccomp_notif_sizes sz;
  syscall(SYS_seccomp, SECCOMP_GET_NOTIF_SIZES, 0, &sz);
  struct seccomp_notif *req = calloc(1, sz.seccomp_notif);
  struct seccomp_notif_resp *resp = calloc(1, sz.seccomp_notif_resp);
  long n = 0;
  pid_t self = getpid();
  for (;;) {
    struct pollfd pf = {c.listener, POLLIN, 0};
    int pr = poll(&pf, 1, 20);
    if (pr == 0) {
      if (__atomic_load_n(&c.done, __ATOMIC_ACQUIRE)) break;
      continue;
    }
    memset(req, 0, sz.seccomp_notif);
    if (ioctl(c.listener, SECCOMP_IOCTL_NOTIF_RECV, req) != 0) {
      if (errno == EINTR) continue;
      perror("NOTIF_RECV");
      break;
    }
    memset(resp, 0, sz.seccomp_notif_resp);
    resp->id = req->id;
    if (!emulate) {
      resp->flags = SECCOMP_USER_NOTIF_FLAG_CONTINUE;
    } else {
      // Read path from "tracee" memory, re-validate the notification
      // (TOCTOU guard real supervisors must do), stat, write result back.
      char path[512];
      struct iovec l = {path, sizeof path}, rm = {(void *)(uintptr_t)req->data.args[1], sizeof path};
      ssize_t got = process_vm_readv(self, &l, 1, &rm, 1, 0);
      if (got <= 0) { resp->error = -EFAULT; goto send; }
      path[sizeof path - 1] = 0;
      if (ioctl(c.listener, SECCOMP_IOCTL_NOTIF_ID_VALID, &req->id) != 0) continue;
      struct stat st;
      int rc = fstatat(AT_FDCWD, path, &st, (int)req->data.args[3]);
      if (rc != 0) { resp->error = -errno; goto send; }
      struct iovec wl = {&st, sizeof st}, wr = {(void *)(uintptr_t)req->data.args[2], sizeof st};
      if (process_vm_writev(self, &wl, 1, &wr, 1, 0) != (ssize_t)sizeof st) resp->error = -EFAULT;
      resp->val = 0;
    }
  send:
    if (ioctl(c.listener, SECCOMP_IOCTL_NOTIF_SEND, resp) != 0 && errno != ENOENT) {
      perror("NOTIF_SEND");
      break;
    }
    n++;
  }
  pthread_join(th, NULL);
  *r = c.r;
  *served = n;
  close(c.listener);
  free(req);
  free(resp);
  (void)send_fd_dummy;
  return 0;
}

// ---------------------------------------------------------------- ptrace
enum { PT_SYS, PT_SECC, PT_SECC2, PT_XLAT };

static int get_regs(pid_t pid, f8x_regs *r) {
  struct iovec io = {r, sizeof *r};
  return ptrace(PTRACE_GETREGSET, pid, (void *)NT_PRSTATUS, &io);
}
static int set_regs(pid_t pid, f8x_regs *r) {
  struct iovec io = {r, sizeof *r};
  return ptrace(PTRACE_SETREGSET, pid, (void *)NT_PRSTATUS, &io);
}

// PRoot-style canonicalisation cost model: lstat every prefix component.
static int canon_lstat_components(const char *p) {
  char buf[512];
  size_t n = strlen(p);
  if (n >= sizeof buf) return -1;
  memcpy(buf, p, n + 1);
  int calls = 0;
  for (size_t i = 1; i <= n; i++) {
    if (buf[i] == '/' || buf[i] == 0) {
      char save = buf[i];
      buf[i] = 0;
      struct stat st;
      lstat(buf, &st);
      calls++;
      buf[i] = save;
    }
  }
  return calls;
}

// Tracer wait: blocking (default) or spinning on WNOHANG (spin arm).
static pid_t wait_child(pid_t pid, int *st, int spin) {
  if (!spin) return waitpid(pid, st, __WALL);
  pid_t w;
  do { w = waitpid(pid, st, __WALL | WNOHANG); } while (w == 0);
  return w;
}

static int run_ptrace(int kind, struct result *r, long *stops, int spin) {
  if (spin && (g_cpu_tracer < 0 || g_cpu_tracee < 0 || g_cpu_tracer == g_cpu_tracee)) {
    errno = EINVAL;  // spin needs two distinct pinned CPUs
    return -1;
  }
  int pfd[2];
  if (pipe(pfd)) return -1;
  pid_t pid = fork();
  if (pid == 0) {
    pin(g_cpu_tracee);
    close(pfd[0]);
    ptrace(PTRACE_TRACEME, 0, 0, 0);
    raise(SIGSTOP);
    if (kind != PT_SYS) {
      if (install_filter(SECCOMP_RET_TRACE, 0, 0)) _exit(3);
    }
    struct result rr;
    measure(&rr);
    write(pfd[1], &rr, sizeof rr);
    _exit(0);
  }
  close(pfd[1]);
  pin(g_cpu_tracer);
  int st;
  waitpid(pid, &st, 0);  // SIGSTOP
  long opts = PTRACE_O_EXITKILL | PTRACE_O_TRACESYSGOOD;
  if (kind != PT_SYS) opts |= PTRACE_O_TRACESECCOMP;
  ptrace(PTRACE_SETOPTIONS, pid, 0, opts);
  long nstops = 0;
  int req = (kind == PT_SYS) ? PTRACE_SYSCALL : PTRACE_CONT;
  ptrace(req, pid, 0, 0);
  f8x_regs saved;
  int in_xlat = 0;
  for (;;) {
    if (wait_child(pid, &st, spin) < 0) break;
    if (WIFEXITED(st) || WIFSIGNALED(st)) break;
    int sig = 0;
    int next = req;
    if (WIFSTOPPED(st)) {
      int s = WSTOPSIG(st);
      int ev = st >> 16;
      if (ev == PTRACE_EVENT_SECCOMP) {
        nstops++;
        if (kind == PT_XLAT) {
          f8x_regs regs;
          get_regs(pid, &regs);
          saved = regs;
          char path[512];
          struct iovec l = {path, sizeof path}, rm = {(void *)(uintptr_t)REG_A1(regs), sizeof path};
          if (process_vm_readv(pid, &l, 1, &rm, 1, 0) > 0) {
            path[sizeof path - 1] = 0;
            canon_lstat_components(path);
            // "Translated" path is identical (guest root == /), but we pay
            // the write-back exactly like PRoot does (to tracee scratch).
            struct iovec wl = {path, strlen(path) + 1}, wr = {(void *)(uintptr_t)REG_A1(regs), strlen(path) + 1};
            process_vm_writev(pid, &wl, 1, &wr, 1, 0);
          }
          set_regs(pid, &regs);
          in_xlat = 1;
        }
        next = (kind == PT_SECC) ? PTRACE_CONT : PTRACE_SYSCALL;
      } else if (s == (SIGTRAP | 0x80)) {
        nstops++;
        if (kind == PT_XLAT && in_xlat) {
          // exit stop: restore argument registers, keep return value
          f8x_regs regs;
          get_regs(pid, &regs);
#if defined(__x86_64__)
          unsigned long long rax = regs.rax;
          regs = saved;
          regs.rax = rax;
#else
          unsigned long long x0 = regs.regs[0];
          regs = saved;
          regs.regs[0] = x0;
#endif
          set_regs(pid, &regs);
          in_xlat = 0;
        }
        next = (kind == PT_SYS) ? PTRACE_SYSCALL : PTRACE_CONT;
      } else if (s == SIGSTOP || s == SIGTRAP) {
        sig = 0;
      } else {
        sig = s;
      }
    }
    ptrace(next, pid, 0, sig);
  }
  ssize_t k = read(pfd[0], r, sizeof *r);
  close(pfd[0]);
  *stops = nstops;
  return k == sizeof *r ? 0 : -1;
}


// ------------------------------------------------------------ pipe ping-pong
// One-way wake latency between two processes pinned to tracer_cpu/tracee_cpu:
// the closest non-ptrace analogue of the PRoot rendezvous (H-O8 / R03 W term).
static int run_pipepp(struct result *r) {
  int a[2], b[2], res[2];
  if (pipe(a) || pipe(b) || pipe(res)) return -1;
  pid_t pid = fork();
  if (pid == 0) {
    pin(g_cpu_tracee);
    char c;
    for (long i = 0; i < g_ops + 2000; i++) {
      if (read(a[0], &c, 1) != 1) _exit(1);
      if (write(b[1], &c, 1) != 1) _exit(1);
    }
    _exit(0);
  }
  pin(g_cpu_tracer);
  long n = g_ops;
  uint64_t *lat = malloc(sizeof(uint64_t) * n);
  char c = 'x';
  for (int i = 0; i < 2000; i++) { if (write(a[1], &c, 1) != 1 || read(b[0], &c, 1) != 1) return -1; }
  uint64_t t0 = now_ns();
  for (long i = 0; i < n; i++) {
    uint64_t s0 = now_ns();
    if (write(a[1], &c, 1) != 1 || read(b[0], &c, 1) != 1) return -1;
    lat[i] = (now_ns() - s0) / 2;  // one-way = round trip / 2
  }
  uint64_t t1 = now_ns();
  waitpid(pid, NULL, 0);
  qsort(lat, n, sizeof *lat, cmp_u64);
  memset(r, 0, sizeof *r);
  r->mean_ns = (double)(t1 - t0) / n / 2;
  r->p50 = lat[n / 2];
  r->p95 = lat[(long)(n * 0.95)];
  r->p99 = lat[(long)(n * 0.99)];
  r->max = lat[n - 1];
  r->ops = n;
  free(lat);
  close(a[0]); close(a[1]); close(b[0]); close(b[1]); close(res[0]); close(res[1]);
  return 0;
}

// ------------------------------------------------------------------ main
static void print_row(const char *mode, struct result *r, const char *note) {
  printf("%-13s mean=%9.1f ns  p50=%8.0f  p95=%8.0f  p99=%8.0f  max=%9.0f  ops=%ld err=%ld mism=%ld %s\n",
         mode, r->mean_ns, r->p50, r->p95, r->p99, r->max, r->ops, r->errors, r->ino_mismatch, note);
  fflush(stdout);
}

static cpu_set_t g_orig_set;  // affinity at startup (run_ptrace pins the parent)
static int is_spin_mode(const char *m) {
  size_t n = strlen(m);
  return n > 5 && !strcmp(m + n - 5, "-spin");
}

static int run_mode(const char *m, int check) {
  // selftest of a spin arm needs two distinct CPUs; with the default unpinned
  // placement borrow the first two CPUs of our affinity mask for the duration.
  if (check && is_spin_mode(m) && (g_cpu_tracer < 0 || g_cpu_tracee < 0 || g_cpu_tracer == g_cpu_tracee)) {
    cpu_set_t set;
    int c[2], k = 0;
    set = g_orig_set;
    for (int i = 0; i < CPU_SETSIZE && k < 2; i++)
      if (CPU_ISSET(i, &set)) c[k++] = i;
    if (k < 2) { printf("%-13s selftest SKIP (needs >=2 CPUs)\n", m); return 0; }
    int st = g_cpu_tracer, se = g_cpu_tracee;
    g_cpu_tracer = c[0]; g_cpu_tracee = c[1];
    int rc = run_mode(m, check);
    g_cpu_tracer = st; g_cpu_tracee = se;
    sched_setaffinity(0, sizeof g_orig_set, &g_orig_set);
    return rc;
  }
  struct result r = {0};
  char note[128] = "";
  long cnt = -1;
  int rc = 0;
  long expect = g_ops + 2001;
  if (!strcmp(m, "native")) {
    pin(g_cpu_tracee);
    measure(&r);
  } else if (!strcmp(m, "pipepp")) {
    rc = run_pipepp(&r);
  } else if (!strcmp(m, "sigsys")) {
    rc = run_sigsys(&r);
  } else if (!strcmp(m, "unotify-cont")) {
    rc = run_unotify(0, &r, &cnt);
  } else if (!strcmp(m, "unotify-emul")) {
    rc = run_unotify(1, &r, &cnt);
  } else if (!strcmp(m, "ptrace-sys")) {
    rc = run_ptrace(PT_SYS, &r, &cnt, 0);
    expect = -1;  // counts every syscall incl. clock_gettime fallbacks
  } else if (!strcmp(m, "ptrace-secc")) {
    rc = run_ptrace(PT_SECC, &r, &cnt, 0);
  } else if (!strcmp(m, "ptrace-secc2")) {
    rc = run_ptrace(PT_SECC2, &r, &cnt, 0);
    expect = 2 * expect;
  } else if (!strcmp(m, "ptrace-sys-spin")) {
    rc = run_ptrace(PT_SYS, &r, &cnt, 1);
    expect = -1;
  } else if (!strcmp(m, "ptrace-secc-spin")) {
    rc = run_ptrace(PT_SECC, &r, &cnt, 1);
  } else if (!strcmp(m, "ptrace-secc2-spin")) {
    rc = run_ptrace(PT_SECC2, &r, &cnt, 1);
    expect = 2 * expect;
  } else if (!strcmp(m, "ptrace-xlat")) {
    rc = run_ptrace(PT_XLAT, &r, &cnt, 0);
    expect = 2 * expect;
  } else {
    fprintf(stderr, "unknown mode %s\n", m);
    return 2;
  }
  if (rc != 0) {
    printf("%-13s UNAVAILABLE (setup failed: %s)\n", m, strerror(errno));
    return check ? 1 : 0;
  }
  if (cnt >= 0) snprintf(note, sizeof note, "intercepts=%ld", cnt);
  print_row(m, &r, note);
  if (check) {
    int bad = r.errors || r.ino_mismatch;
    if (cnt >= 0 && expect >= 0 && cnt < expect) bad = 1;
    if ((!strcmp(m, "ptrace-sys") || !strcmp(m, "ptrace-sys-spin")) && cnt < 2 * (g_ops + 2001)) bad = 1;
    printf("  selftest %s: %s\n", m, bad ? "FAIL" : "PASS");
    return bad;
  }
  return 0;
}

int main(int argc, char **argv) {
  int opt;
  sched_getaffinity(0, sizeof g_orig_set, &g_orig_set);
  while ((opt = getopt(argc, argv, "n:c:d:")) != -1) {
    if (opt == 'n') g_ops = atol(optarg);
    else if (opt == 'c') sscanf(optarg, "%d,%d", &g_cpu_tracer, &g_cpu_tracee);
    else if (opt == 'd') g_depth = atoi(optarg);
  }
  // Build a cached path of the requested depth under $TMPDIR.
  const char *tmp = getenv("TMPDIR");
  if (!tmp) tmp = "/tmp";
  snprintf(g_path, sizeof g_path, "%s/f8x-mech", tmp);
  mkdir(g_path, 0700);
  for (int i = 1; i < g_depth; i++) {
    size_t L = strlen(g_path);
    snprintf(g_path + L, sizeof g_path - L, "/d%d", i);
    mkdir(g_path, 0700);
  }
  strncat(g_path, "/leaf", sizeof g_path - strlen(g_path) - 1);
  int fd = open(g_path, O_CREAT | O_WRONLY, 0600);
  if (fd >= 0) { write(fd, "x", 1); close(fd); }
  printf("# f8x-mechbench path=%s depth=%d ops=%ld tracer_cpu=%d tracee_cpu=%d\n", g_path, g_depth, g_ops,
         g_cpu_tracer, g_cpu_tracee);
  const char *all[] = {"native", "pipepp", "sigsys", "unotify-cont", "unotify-emul", "ptrace-sys", "ptrace-secc",
                       "ptrace-secc2", "ptrace-xlat", "ptrace-secc-spin", "ptrace-secc2-spin", "ptrace-sys-spin"};
  int nall = sizeof all / sizeof all[0];
  int fails = 0;
  for (int i = optind; i < argc; i++) {
    if (!strcmp(argv[i], "all")) {
      for (int k = 0; k < nall; k++) run_mode(all[k], 0);
    } else if (!strcmp(argv[i], "selftest")) {
      long keep = g_ops;
      g_ops = 5000;
      for (int k = 0; k < nall; k++) fails += run_mode(all[k], 1);
      g_ops = keep;
      printf("selftest: %s (%d failing modes)\n", fails ? "FAIL" : "PASS", fails);
    } else {
      run_mode(argv[i], 0);
    }
  }
  return fails ? 1 : 0;
}
