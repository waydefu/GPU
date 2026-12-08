/* hermes-bash: `bash` as Hermes Desktop finds it on PATH (2026-12-08).
 *
 * Why: Hermes runs every terminal-tool command as `<bash> -c '<script>'`, where <bash> is the first `bash` on PATH
 * (pm.shell.bash()), under the ONE proot tracer that also carries the Hermes Electron UI and its Python backend
 * (hermes-desktop-f8 starts them in a shard of their own). A heavy command makes that tracer wait, and the whole app
 * stalls. This hands exactly those commands to f8-offload, which runs each under a tracer of its own (D1: f8c6 ->
 * f8d7) and streams back stdout, stderr and the exit status -- the same path Claude Code's Bash commands take.
 *
 * Offloaded only when all of these hold; anything else is `exec /usr/bin/bash` with the same argv, unchanged:
 *  - argv is exactly `bash -c <script>` (login `-l -c`, background `-lic`, scripts and options run in place);
 *  - the parent is the Hermes Python (its argv[0] starts with the Hermes tool-python prefix), not some other program
 *    Hermes started;
 *  - stdin is /dev/null (f8-offload gives the command /dev/null; a command Hermes feeds stdin_data runs in place);
 *  - every other open fd is a pipe or a read-only regular file, at most MAXFD of them. Hermes passes each command its
 *    env snapshot (read-only file) and its secret hand-off pipes (in, out) as extra fds whose numbers are written into
 *    the script. The command then runs on another tracer, where they are not inherited, so the script is prefixed with
 *    `exec N</proc/<this pid>/fd/N ...` (same line: LINENO unchanged): it reopens the very same pipe or file. This pid
 *    stays alive (f8-offload is exec'd in it and waits) until the command ends, so the reopen cannot miss; a failed
 *    reopen exits 126 instead of running the command without its environment. A socket, tty or writable file: in place;
 *  - the switch file F8HB_OFF (default /root/.config/f8hb/disabled) does not exist.
 * f8-offload itself falls back to running the script in place whenever D1 or the shard is unavailable.
 * Known differences from in place, as for Claude: death by a signal is reported as exit 128+n; output a background
 * job (`cmd &`) writes after the script has ended is lost. Hermes' own background processes use `bash -lic` and stay.
 *
 * Build: gcc -O2 -static -Wall -o hermes-bash hermes-bash.c
 * Tests only: F8HB_REAL, F8HB_OFFLOAD, F8HB_PARENT, F8HB_OFF replace the paths below.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

static const char *cfg(const char *env, const char *def) {
  const char *v = getenv(env);
  return v && *v ? v : def;
}

/* argv[0] of the parent starts with prefix */
static int parent_is(const char *prefix) {
  char path[64], buf[512];
  snprintf(path, sizeof path, "/proc/%d/cmdline", (int)getppid());
  int fd = open(path, O_RDONLY | O_CLOEXEC);
  if (fd < 0) return 0;
  ssize_t n = read(fd, buf, sizeof buf - 1);
  close(fd);
  if (n <= 0) return 0;
  buf[n] = 0;
  return strncmp(buf, prefix, strlen(prefix)) == 0;
}

static int stdin_is_null(void) {
  struct stat s;
  return fstat(0, &s) == 0 && S_ISCHR(s.st_mode) && major(s.st_rdev) == 1 && minor(s.st_rdev) == 3;
}

#define MAXFD 16
/* Writes `exec N<path ... || exit 126; ` for every fd > 2 to pre (size n). 0 when one cannot be reopened that way (or unreadable). */
static int fd_prefix(char *pre, size_t n) {
  DIR *d = opendir("/proc/self/fd");
  if (!d) return 0;
  int own = dirfd(d), ok = 1, count = 0;
  size_t len = 0;
  pre[0] = 0;
  struct dirent *e;
  while (ok && (e = readdir(d))) {
    if (e->d_name[0] == '.') continue;
    int fd = atoi(e->d_name);
    if (fd <= 2 || fd == own) continue;
    struct stat s;
    int fl = fcntl(fd, F_GETFL);
    if (fstat(fd, &s) != 0 || fl < 0 || ++count > MAXFD) { ok = 0; break; }
    const char *op;
    int acc = fl & O_ACCMODE;
    if (S_ISFIFO(s.st_mode)) op = acc == O_RDONLY ? "<" : acc == O_WRONLY ? ">" : "<>";
    else if (S_ISREG(s.st_mode) && acc == O_RDONLY) op = "<";
    else { ok = 0; break; }
    int w = snprintf(pre + len, n - len, "%s%d%s/proc/%d/fd/%d", len ? " " : "exec ", fd, op, (int)getpid(), fd);
    if (w < 0 || (size_t)w >= n - len) { ok = 0; break; }
    len += w;
  }
  closedir(d);
  if (ok && len) {
    if (len + 15 >= n) return 0;
    strcpy(pre + len, " || exit 126; ");
  }
  return ok;
}

int main(int argc, char **argv) {
  const char *real = cfg("F8HB_REAL", "/usr/bin/bash");
  if (argc == 3 && strcmp(argv[1], "-c") == 0 &&
      parent_is(cfg("F8HB_PARENT", "/root/.hermes/tools/python-")) &&
      stdin_is_null() && access(cfg("F8HB_OFF", "/root/.config/f8hb/disabled"), F_OK) != 0) {
    static char pre[MAXFD * 48 + 16];
    size_t sl = strlen(argv[2]);
    char *script = fd_prefix(pre, sizeof pre) ? malloc(strlen(pre) + sl + 1) : NULL;
    if (script) {
      strcpy(script, pre);
      strcat(script, argv[2]);
      const char *off = cfg("F8HB_OFFLOAD", "/root/.local/bin/f8-offload");
      char *args[] = {(char *)"f8-offload", script, NULL};
      execv(off, args);   /* returns only on failure: run in place below */
    }
  }
  execv(real, argv);    /* argv[0] kept: a leading '-' is how a login shell is asked for */
  perror("hermes-bash: exec bash");
  return 127;
}
