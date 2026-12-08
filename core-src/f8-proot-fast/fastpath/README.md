# fastpath — path calls without a ptrace stop (isolated prototype, 2026-12-01)

Not deployed. Nothing here touches the live `out8/` tracer.

- `../patches/10-f8-fastpath-trampoline-bpf.patch`: proot's seccomp filter lets openat/close/readlinkat/newfstatat/
  fstat/statx/getuid/getgid through without a stop when they come from the trampoline libf8fp maps at a fixed address
  (0x28f8f00000; the test is on the instruction pointer, so a signal handler or any other code cannot inherit it).
- `../patches/11-f8-fastpath-cwd-sync.patch`: chdir/fchdir also move the kernel cwd to the host path of the new guest
  cwd (proot used to void them), or park it on the host "/" when that is not possible; the first tracee starts parked.
- `../patches/12-f8-fastpath-binding-gen.patch`: once the first tracee is about to start, every change of proot's
  binding table (emulated mount/umount, pivot_root, chroot) bumps a counter in a sealed memfd (no shrink/grow/new
  writer: the guest cannot truncate or write it; no disk; nothing left behind) that every guest process inherits as
  fd 900; libf8fp maps it read-only and stops as soon as it is not 0. (A tracee cannot open the tracer's fds via
  /proc, hence the inherited fd.)
- `../patches/13-f8-fastpath-widened-list.patch`: fake_id0 widens permissions of path components for a traced call
  and restores them at that tracee's next stop. The same page lists the objects widened right now ({dev, ino}
  slots, an overflow count, a sequence); widen = take slot, bump, fence, chmod; restore = chmod, bump, free slot.
  libf8fp drops a result whose object is listed, on overflow, or when the sequence moved during its lookup (order
  checked against a counter-example from a protocol review).
- `../patches/14-f8-fastpath-loader-tramp.patch`: proot's loader maps the trampoline page before the program runs
  (Electron's allocator, reserving a large randomly placed pool from another library's constructor, took the address
  now and then: the fast path then stayed off for the whole browser); unmapped again if it cannot be made executable.
  libf8fp uses that page when it holds exactly the trampoline code, making it read+exec itself.
- `../patches/17-f8-fastpath-exec-strip-preload.patch` (P2 S4, 2026-12-08): on execve entry, once proot has resolved the
  final program (for a script: its final interpreter) and parsed its ELF, a program that is static or whose PT_INTERP
  is not glibc's `/lib/ld-linux-aarch64.so.1` (compared as canonical host paths) gets every LD_PRELOAD element whose
  basename is `libf8fp.so` removed from its new envp (split on ':' and ' ' like ld.so; other elements kept; the
  variable dropped when empty). glibc programs, and environments without `libf8fp.so`, are left as they are (envp is
  not even read for glibc programs; for others only an 11-byte prefix of each variable is, and LD_PRELOAD in full).
  The new envp table goes on the tracee's stack and points at the caller's strings except the rewritten ones.
  Anything unrelated to the library (NULL envp, unreadable or oversized variables) leaves envp to the kernel; once an
  LD_PRELOAD value names `libf8fp.so`, a failure fails the execve (E2BIG / ENOMEM / EFAULT). An ELF proot cannot
  parse never runs (execve fails before this point). Bionic's linker refuses the glibc preload, and doing it in the
  tracer also covers raw execve, posix_spawn and static programs. `build-fp.sh` writes `out/P2-EXECSTRIP` (the
  patch's sha256) when the series has patch 17, and removes it otherwise; f8-offload (S3) is to turn the Bash
  preload on only when it is there. Test: `tests/g-execstrip.sh` (+ `tests/execstrip-env.c`): glibc / bionic Termux and /system /
  static / both kinds of shebang, preload with and without the library, NULL envp, a 128 KiB variable; red controls
  against the build without patch 17 and against the first patch 17 (9c576c5: EFAULT on NULL envp, ENOMEM on the
  128 KiB variable).
- `libf8fp.c` (LD_PRELOAD, glibc/aarch64): stat/lstat/fstatat(64)/statx and `syscall(SYS_statx|SYS_newfstatat)`.
  Slice 2: read-only open/openat/fortify variants and `fopen` "r" (validated O_PATH, reopened through
  /proc/self/fd/N, moved into the lowest free descriptor; O_NOFOLLOW, writes and creates stay with proot), its own
  directory streams (glibc's opendir opens and fstats through internal calls nothing can interpose; a magic word
  tells ours from glibc's in every DIR function), fstat (".l2s", symlinks, deleted files and objects proot is widening
  stay with proot), and trailing-slash paths (proot's rule: follow, must be a directory).
  Slice 3: a missing name answers ENOENT itself (stat family, opens including O_NOFOLLOW, opendir, fopen) when it
  is no bind ancestor (proot makes those exist: placeholders in the rootfs, or a temporary glue rootfs), its parent
  resolves to exactly its lexical host path, and the name is absent there even as a symlink (`missing()`).
  Resolves the guest path itself, opens it O_PATH natively and keeps the result only when the kernel reached exactly
  that host path; applies fake_id0's uid/gid rewrite; leaves everything proot treats specially to proot.
  Off for the whole proot instance once its binding table changes (patch 12 counter: covers mounts by processes
  without the preload too); off for this process after chroot/unshare/setns/set*id, and after any mmap/munmap/mremap/
  mprotect that touches the trampoline page. close/close_range/closefrom keep fd 900 (Python's subprocess and
  Chromium close every fd before exec) until the program dup()s its own file onto 900. Relative paths only while
  proot's cwd record matches the kernel cwd; slow path on a signal alternate stack, for host paths at the 1 KB
  buffer limit, and for objects without owner permissions (proot's stat and statx disagree on them).
- `build-fp.sh`: native build of fast9+09c + 10 + 11 + 12 + 13 + 14 + 17 into `$F8FP_BUILD_DIR/out` (default `~/build/proot-fastpath/out`; `proot-fp`).
- `tests/`: `fptests.c` + `g-review.sh` (review cases: signal handler, chroot, bind mount by this or another
  process, renamed cwd, setresuid via syscall, long dirfd, MAP_FIXED over the trampoline, alternate stack, m2),
  `make-mutants.sh` (one guard removed each; must go red), `fpcompare.py`; `../fastpath/run-review.sh` drives
  g-review with a fresh proot-fp instance per binding-changing case and exits 1 on any unexpected DIFF or blind red, `fpdiff.c` + `g-diff.sh` (field-by-field diff vs proot over a path corpus, git/node/python output equality,
  red controls), `g-compat.sh` (npm, pip, apt, dpkg, find, tsc, headless Chromium), `perf.py` (interleaved A/B),
  `gen-runners.py` (native runners with the live tracer's argv/env). Slice 2: `fpdiff-open.c` + `fpopen-corpus.txt` +
  `mk-open-fixtures.sh` (written from the spec alone by a separate agent: open/fopen/DIR/fstat semantics, fd numbers,
  F_GETFL/F_GETFD, listings, telldir/seekdir), `make-mutants-open.sh` (9 red controls), `probe-review2.c` (fork
  while opening, fdopendir on O_PATH, pending cancel), `tblock.c` + `tblockmain.c` (a dependency's constructor takes
  or reprotects the trampoline page first, or changes ids), `../fastpath/reg-all.sh` / `../fastpath/reg-rest.sh` (whole regression; red
  controls rebuilt from the current source every run; heavy steps each behind their own memory gate). Slice 3:
  `g-glue.sh` (an instance with extra binds under a missing `/fpglue` and a read-only `/fpro`: placeholder and
  temporary-glue ancestors), `perf3.py` (no preload / previous library / current one interleaved under one load).
  Every script takes its work dir from `F8FP_BUILD_DIR` (default `~/build/proot-fastpath`; the runners hand it to the
  guest scripts); `stage-work.sh` fills a non-default one (scripts, test binaries, runners, jobs) after `build-fp.sh`.

- P1 (deployed 2026-12-01 15:08, git only): `../shard/f8-git` runs the read-only git that Claude Desktop / Claude Code
  start under a `proot-fp` tracer (f8-shard's `F8_SHARD_PROOT`) with this library preloaded for that git alone; every
  other program stays on `out8/`. For that the library gained three guards: it stays off unless the running glibc is
  the one it was built against (gate 12); `F8FP_STRIP_PRELOAD` drops `LD_PRELOAD` from the environment git's children
  inherit (bionic's linker refuses a glibc preload: Termux tools, textconv); the bypass probe reads `/proc/self/exe`
  instead of the cwd (an identity bind or "/" as cwd made both answers equal and kept it off). Tests:
  `../tests/test_f8_git_fp.sh` (offline, stub f8-offload), `p1/e2e.sh` (the real chain on two repositories),
  `tests/fpstress.c` + `g-stress.sh` (threads, forks, a signal timer and, since P2, one writer thread cycling
  create/write/rename/link/symlink/chmod/truncate/mkdir/rmdir/unlink in a private /var/tmp directory, against
  libc-vs-raw answers; red controls mut-nouid and mut-nol2s, the latter through the writer alone),
  `tests/fpwrdiff.c` + `g-wrdiff.sh` (P2: write-then-read diff, preloaded vs plain, times as relations; red controls
  mut-nouid, mut-nol2s),
  `g-glibclock.sh`, `g-strip.sh`, `g-probe.sh`, `g-widenrace.sh`.

Results and verdict: `evidence/session/proot/PTRACE-HOTPATH-STEP1-20261201.md` (slices 1–2) and
`PTRACE-HOTPATH-STEP1C-20261201.md` (slice 3), `FASTPATH-P1-LIVE-20261201.md` (P1 go-live) in the GPU加速 project.
