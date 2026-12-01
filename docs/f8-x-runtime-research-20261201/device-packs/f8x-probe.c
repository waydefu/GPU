// f8x-probe.c — F8-X DP-00: what can an unprivileged Android app process do?
//
// Each probe runs in its own forked child so a seccomp SIGSYS kill (Android's
// app filter answers some syscalls with SIGSYS) is recorded instead of
// crashing the probe. Output: one JSON object per line on stdout.
//
//   status: "ok" | "errno" | "killed" | "unsupported-build" | "skip"
//
// The probe changes nothing outside its own process tree: it creates only
// anonymous memory, memfds, an inotify fd on $TMPDIR and seccomp filters in
// its own short-lived children. It never signals any other process.
//
// Build (Termux):  clang -O2 -Wall -o f8x-probe f8x-probe.c
// Build (Linux):   cc -O2 -Wall -o f8x-probe f8x-probe.c
// Run:             ./f8x-probe > probe-<context>.jsonl
//                  (run once in Termux native and once inside PRoot)
// Red control:     ./f8x-probe --red  -> must print a "killed" row for the
//                  deliberate SIGSYS self-test and exit 0; if that row is not
//                  "killed", the harness cannot detect kills and every
//                  result is INVALID.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef PR_SET_SYSCALL_USER_DISPATCH
#define PR_SET_SYSCALL_USER_DISPATCH 59
#endif
#ifndef PR_SYS_DISPATCH_OFF
#define PR_SYS_DISPATCH_OFF 0
#define PR_SYS_DISPATCH_ON 1
#endif
#ifndef MAP_FIXED_NOREPLACE
#define MAP_FIXED_NOREPLACE 0x100000
#endif

static const char *g_ctx = "unknown";

// Child result channel: child writes "rc errno detail" to a pipe.
typedef long (*probe_fn)(char *detail, size_t n);

static void emit(const char *name, const char *status, long rc, int err, int sig, const char *detail) {
  printf("{\"ctx\":\"%s\",\"probe\":\"%s\",\"status\":\"%s\",\"rc\":%ld,\"errno\":%d,\"errname\":\"%s\",\"signal\":%d,\"detail\":\"",
         g_ctx, name, status, rc, err, err ? strerror(err) : "", sig);
  for (const char *p = detail; p && *p; p++) {
    if (*p == '"' || *p == '\\') putchar('\\');
    if ((unsigned char)*p >= 0x20) putchar(*p);
  }
  printf("\"}\n");
  fflush(stdout);
}

static void run(const char *name, probe_fn fn) {
  int pfd[2];
  if (pipe(pfd)) { emit(name, "skip", -1, errno, 0, "pipe failed"); return; }
  pid_t pid = fork();
  if (pid == 0) {
    close(pfd[0]);
    char detail[512] = "";
    errno = 0;
    long rc = fn(detail, sizeof detail);
    int e = errno;
    char buf[640];
    int len = snprintf(buf, sizeof buf, "%ld %d %s", rc, rc < 0 ? e : 0, detail);
    if (write(pfd[1], buf, len) < 0) _exit(98);
    _exit(0);
  }
  close(pfd[1]);
  char buf[640] = "";
  ssize_t k = read(pfd[0], buf, sizeof buf - 1);
  close(pfd[0]);
  int st = 0;
  waitpid(pid, &st, 0);
  if (WIFSIGNALED(st)) { emit(name, "killed", -1, 0, WTERMSIG(st), ""); return; }
  if (k <= 0) { emit(name, "skip", -1, 0, 0, "no result"); return; }
  buf[k] = 0;
  long rc = 0;
  int e = 0, off = 0;
  sscanf(buf, "%ld %d %n", &rc, &e, &off);
  if (rc == -2 && e == 0) { emit(name, "unsupported-build", rc, 0, 0, buf + off); return; }
  emit(name, rc < 0 ? "errno" : "ok", rc, e, 0, buf + off);
}

// --------------------------------------------------------------- probes
static long p_red_sigsys(char *d, size_t n) {
  // Deliberate kill: SECCOMP_RET_KILL_PROCESS on getppid, then call it.
  struct sock_filter f[] = {
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_getppid, 0, 1),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
  };
  struct sock_fprog prog = {sizeof f / sizeof f[0], f};
  prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
  if (syscall(__NR_seccomp, SECCOMP_SET_MODE_FILTER, 0, &prog)) { snprintf(d, n, "filter install failed"); return -1; }
  syscall(__NR_getppid);
  snprintf(d, n, "NOT KILLED: harness broken");
  return 0;
}

static long install_simple(uint32_t action, unsigned flags) {
  struct sock_filter f[] = {
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_getppid, 0, 1),
      BPF_STMT(BPF_RET | BPF_K, action),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
  };
  struct sock_fprog prog = {sizeof f / sizeof f[0], f};
  prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
  return syscall(__NR_seccomp, SECCOMP_SET_MODE_FILTER, flags, &prog);
}

static volatile int g_sigsys_seen;
static void on_sigsys(int s) { (void)s; g_sigsys_seen = 1; }

static long p_seccomp_trap(char *d, size_t n) {
  signal(SIGSYS, on_sigsys);
  long rc = install_simple(SECCOMP_RET_TRAP, 0);
  if (rc) return rc;
  syscall(__NR_getppid);
  snprintf(d, n, "handler_ran=%d", g_sigsys_seen);
  return g_sigsys_seen ? 0 : -1;
}

static long p_seccomp_errno(char *d, size_t n) {
  long rc = install_simple(SECCOMP_RET_ERRNO | 77, 0);
  if (rc) return rc;
  long r = syscall(__NR_getppid);
  snprintf(d, n, "getppid=%ld errno=%d", r, errno);
  return (r == -1 && errno == 77) ? 0 : -1;
}

static long p_seccomp_notif(char *d, size_t n) {
  long fd = install_simple(SECCOMP_RET_USER_NOTIF, SECCOMP_FILTER_FLAG_NEW_LISTENER);
  snprintf(d, n, "listener_fd=%ld", fd);
  return fd < 0 ? -1 : 0;
}

static long p_sud(char *d, size_t n) {
  static char sel = 0;  // SYSCALL_DISPATCH_FILTER_ALLOW
  long rc = prctl(PR_SET_SYSCALL_USER_DISPATCH, PR_SYS_DISPATCH_ON, 0, 0, &sel);
  if (rc == 0) prctl(PR_SET_SYSCALL_USER_DISPATCH, PR_SYS_DISPATCH_OFF, 0, 0, 0);
  snprintf(d, n, "prctl(SYSCALL_USER_DISPATCH)");
  return rc;
}

static long p_io_uring(char *d, size_t n) {
#ifdef __NR_io_uring_setup
  char params[120];
  memset(params, 0, sizeof params);
  long fd = syscall(__NR_io_uring_setup, 4, params);
  snprintf(d, n, "fd=%ld", fd);
  return fd < 0 ? -1 : 0;
#else
  snprintf(d, n, "no __NR_io_uring_setup");
  return -2;
#endif
}

static long p_userfaultfd(char *d, size_t n) {
#ifdef __NR_userfaultfd
  long fd = syscall(__NR_userfaultfd, O_CLOEXEC | 1 /* UFFD_USER_MODE_ONLY */);
  snprintf(d, n, "fd=%ld", fd);
  return fd < 0 ? -1 : 0;
#else
  snprintf(d, n, "no __NR_userfaultfd");
  return -2;
#endif
}

static long p_inotify(char *d, size_t n) {
  long fd = syscall(__NR_inotify_init1, O_CLOEXEC);
  if (fd < 0) return -1;
  const char *t = getenv("TMPDIR");
  long wd = syscall(__NR_inotify_add_watch, fd, t ? t : "/tmp", 0x00000002 /*IN_MODIFY*/);
  char lim[64] = "null";
  FILE *f = fopen("/proc/sys/fs/inotify/max_user_watches", "r");
  if (f) { if (!fgets(lim, sizeof lim, f)) strcpy(lim, "null"); fclose(f); lim[strcspn(lim, "\n")] = 0; }
  snprintf(d, n, "wd=%ld max_user_watches=%s", wd, lim);
  return wd < 0 ? -1 : 0;
}

static long p_fanotify(char *d, size_t n) {
#ifdef __NR_fanotify_init
  long fd = syscall(__NR_fanotify_init, 0, O_RDONLY);
  snprintf(d, n, "fd=%ld (needs CAP_SYS_ADMIN unless FAN_REPORT_FID unpriv mode)", fd);
  return fd < 0 ? -1 : 0;
#else
  return -2;
#endif
}

static long p_affinity(char *d, size_t n) {
  // For every CPU in our mask: pin, spin briefly, check sched_getcpu.
  cpu_set_t orig;
  sched_getaffinity(0, sizeof orig, &orig);
  int ok = 0, tried = 0;
  char *p = d;
  size_t left = n;
  for (int c = 0; c < 64; c++) {
    if (!CPU_ISSET(c, &orig)) continue;
    cpu_set_t s;
    CPU_ZERO(&s);
    CPU_SET(c, &s);
    tried++;
    if (sched_setaffinity(0, sizeof s, &s) == 0) {
      volatile unsigned long x = 0;
      for (int i = 0; i < 200000; i++) x += i;
      int now = sched_getcpu();
      if (now == c) ok++;
      int w = snprintf(p, left, "%d:%d ", c, now);
      if (w > 0 && (size_t)w < left) { p += w; left -= w; }
    }
  }
  snprintf(p, left, "| pinned_ok=%d/%d", ok, tried);
  return ok == tried ? 0 : -1;
}

static long p_perf_event(char *d, size_t n) {
  // PERF_TYPE_SOFTWARE / PERF_COUNT_SW_TASK_CLOCK, then HW cycles.
  struct {
    uint32_t type, size;
    uint64_t config, sample, sample_type, read_format, flags;
    uint32_t wakeup, bp_type;
    uint64_t c1, c2, bsm;
    uint32_t sru, sws;
    uint64_t sru2;
    uint32_t aux, smm;
    uint16_t pad1;
    uint16_t pad2;
    uint32_t pad3;
    uint64_t pad4[4];
  } attr;
  memset(&attr, 0, sizeof attr);
  attr.size = 112;  // PERF_ATTR_SIZE_VER5..; kernel accepts bigger with zeroes
  attr.type = 1;    // SOFTWARE
  attr.config = 1;  // TASK_CLOCK
  attr.flags = (1ull << 5) | (1ull << 6);  // exclude_kernel | exclude_hv
  long sw = syscall(__NR_perf_event_open, &attr, 0, -1, -1, 0);
  int esw = errno;
  attr.type = 0;    // HARDWARE
  attr.config = 0;  // CPU_CYCLES
  long hw = syscall(__NR_perf_event_open, &attr, 0, -1, -1, 0);
  int ehw = errno;
  char par[32] = "null";
  FILE *f = fopen("/proc/sys/kernel/perf_event_paranoid", "r");
  if (f) { if (!fgets(par, sizeof par, f)) strcpy(par, "null"); fclose(f); par[strcspn(par, "\n")] = 0; }
  snprintf(d, n, "sw_task_clock=%ld(err %d) hw_cycles=%ld(err %d) paranoid=%s", sw, sw < 0 ? esw : 0, hw,
           hw < 0 ? ehw : 0, par);
  return (sw >= 0 || hw >= 0) ? 0 : -1;
}

static long p_memfd_seal(char *d, size_t n) {
  long fd = syscall(__NR_memfd_create, "f8x", 0x0002 /*MFD_ALLOW_SEALING*/);
  if (fd < 0) return -1;
  long rc = fcntl(fd, 1033 /*F_ADD_SEALS*/, 0x0010 /*F_SEAL_FUTURE_WRITE*/);
  snprintf(d, n, "fd=%ld future_write_seal=%ld", fd, rc);
  return rc;
}

static long p_rwx(char *d, size_t n) {
  void *p = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (p == MAP_FAILED) return -1;
  int rx = mprotect(p, 4096, PROT_READ | PROT_EXEC);
  int ex_rx = errno;
  int rwx = mprotect(p, 4096, PROT_READ | PROT_WRITE | PROT_EXEC);
  int ex_rwx = errno;
  snprintf(d, n, "rw->rx=%d(err %d) rwx=%d(err %d)", rx, rx ? ex_rx : 0, rwx, rwx ? ex_rwx : 0);
  return rx;
}

static long p_fixed_noreplace(char *d, size_t n) {
  void *want = (void *)0x28f8f00000ull;
  void *p = mmap(want, 4096, PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
  snprintf(d, n, "got=%p", p);
  return p == want ? 0 : -1;
}

static long p_pidfd_getfd(char *d, size_t n) {
#if defined(__NR_pidfd_open) && defined(__NR_pidfd_getfd)
  long pfd = syscall(__NR_pidfd_open, getpid(), 0);
  if (pfd < 0) return -1;
  long fd = syscall(__NR_pidfd_getfd, pfd, 1, 0);
  snprintf(d, n, "pidfd=%ld dup_of_stdout=%ld", pfd, fd);
  return fd < 0 ? -1 : 0;
#else
  return -2;
#endif
}

static long p_process_vm(char *d, size_t n) {
  char src[16] = "f8x-probe", dst[16] = "";
  struct iovec l = {dst, sizeof dst}, r = {src, sizeof src};
  long k = process_vm_readv(getpid(), &l, 1, &r, 1, 0);
  snprintf(d, n, "bytes=%ld", k);
  return k == (long)sizeof src ? 0 : -1;
}

static long p_clone3(char *d, size_t n) {
#ifdef __NR_clone3
  struct { uint64_t flags, pidfd, child_tid, parent_tid, exit_signal, stack, stack_size, tls; } a;
  memset(&a, 0, sizeof a);
  a.exit_signal = SIGCHLD;
  long pid = syscall(__NR_clone3, &a, sizeof a);
  if (pid == 0) _exit(0);
  if (pid > 0) waitpid(pid, NULL, 0);
  snprintf(d, n, "pid=%ld", pid);
  return pid < 0 ? -1 : 0;
#else
  return -2;
#endif
}

static long p_landlock(char *d, size_t n) {
#ifdef __NR_landlock_create_ruleset
  long abi = syscall(__NR_landlock_create_ruleset, NULL, 0, 1 /*VERSION*/);
  snprintf(d, n, "abi=%ld", abi);
  return abi < 0 ? -1 : 0;
#else
  return -2;
#endif
}

static long p_rseq(char *d, size_t n) {
#ifdef __NR_rseq
  static __attribute__((aligned(32))) char area[32];
  long rc = syscall(__NR_rseq, area, 32, 0, 0x53053053);
  snprintf(d, n, "rc=%ld (EBUSY means libc already registered)", rc);
  return (rc == 0 || errno == EBUSY) ? 0 : -1;
#else
  return -2;
#endif
}

static long p_faccessat2(char *d, size_t n) {
#ifdef __NR_faccessat2
  long rc = syscall(__NR_faccessat2, AT_FDCWD, "/", R_OK, 0);
  snprintf(d, n, "rc=%ld", rc);
  return rc;
#else
  return -2;
#endif
}

static long p_openat2(char *d, size_t n) {
#ifdef __NR_openat2
  struct { uint64_t flags, mode, resolve; } how = {O_RDONLY | O_PATH, 0, 0};
  long fd = syscall(__NR_openat2, AT_FDCWD, "/", &how, sizeof how);
  snprintf(d, n, "fd=%ld", fd);
  return fd < 0 ? -1 : 0;
#else
  return -2;
#endif
}

static long read_first_line(const char *path, char *out, size_t n) {
  FILE *f = fopen(path, "r");
  if (!f) { snprintf(out, n, "null"); return -1; }
  if (!fgets(out, n, f)) snprintf(out, n, "null");
  fclose(f);
  out[strcspn(out, "\n")] = 0;
  return 0;
}

static long p_cpufreq_cpuidle(char *d, size_t n) {
  char a[64], b[64], c[64], e[64];
  read_first_line("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", a, sizeof a);
  read_first_line("/sys/devices/system/cpu/cpu6/cpufreq/scaling_cur_freq", b, sizeof b);
  read_first_line("/sys/devices/system/cpu/cpu0/cpuidle/state1/name", c, sizeof c);
  read_first_line("/sys/devices/system/cpu/cpu0/cpuidle/state1/latency", e, sizeof e);
  snprintf(d, n, "cpu0_cur=%s cpu6_cur=%s cpu0_idle1=%s idle1_latency_us=%s", a, b, c, e);
  return 0;
}


static long p_hypervisor_nodes(char *d, size_t n) {
  // H-O8: is Android itself running under a hypervisor (Gunyah / pKVM)?
  // Existence/type only; nothing is opened for writing.
  const char *paths[] = {"/dev/gunyah", "/dev/kvm", "/sys/hypervisor/type", "/dev/vhost-vsock", NULL};
  char *p = d;
  size_t left = n;
  for (int i = 0; paths[i]; i++) {
    int r = access(paths[i], F_OK);
    int w = snprintf(p, left, "%s=%s ", paths[i], r == 0 ? "present" : (errno == ENOENT ? "absent" : strerror(errno)));
    if (w > 0 && (size_t)w < left) { p += w; left -= w; }
  }
  char t[64];
  if (read_first_line("/sys/hypervisor/type", t, sizeof t) == 0) snprintf(p, left, "type=%s", t);
  return 0;
}

static long p_clock_res(char *d, size_t n) {
  struct timespec r;
  clock_getres(CLOCK_MONOTONIC, &r);
  struct timespec a, b;
  long best = 1L << 30;
  for (int i = 0; i < 1000; i++) {
    clock_gettime(CLOCK_MONOTONIC, &a);
    clock_gettime(CLOCK_MONOTONIC, &b);
    long dt = (b.tv_sec - a.tv_sec) * 1000000000L + (b.tv_nsec - a.tv_nsec);
    if (dt < best) best = dt;
  }
  snprintf(d, n, "res_ns=%ld min_back_to_back_ns=%ld", r.tv_nsec, best);
  return 0;
}

int main(int argc, char **argv) {
  const char *c = getenv("F8X_CTX");
  if (c) g_ctx = c;
  if (argc > 1 && !strcmp(argv[1], "--red")) {
    run("red_seccomp_kill_selftest", p_red_sigsys);
    return 0;
  }
  run("red_seccomp_kill_selftest", p_red_sigsys);
  run("seccomp_ret_trap_sigsys", p_seccomp_trap);
  run("seccomp_ret_errno", p_seccomp_errno);
  run("seccomp_user_notif_listener", p_seccomp_notif);
  run("syscall_user_dispatch", p_sud);
  run("io_uring_setup", p_io_uring);
  run("userfaultfd_user_mode", p_userfaultfd);
  run("inotify", p_inotify);
  run("fanotify_init", p_fanotify);
  run("sched_setaffinity_each_cpu", p_affinity);
  run("perf_event_open", p_perf_event);
  run("memfd_future_write_seal", p_memfd_seal);
  run("mprotect_rx_rwx", p_rwx);
  run("map_fixed_noreplace", p_fixed_noreplace);
  run("pidfd_getfd", p_pidfd_getfd);
  run("process_vm_readv_self", p_process_vm);
  run("clone3", p_clone3);
  run("landlock_abi", p_landlock);
  run("rseq", p_rseq);
  run("faccessat2", p_faccessat2);
  run("openat2", p_openat2);
  run("cpufreq_cpuidle_sysfs", p_cpufreq_cpuidle);
  run("clock_resolution", p_clock_res);
  run("hypervisor_nodes", p_hypervisor_nodes);
  return 0;
}
