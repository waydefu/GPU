/* layout.c — Fable gate G2: print the C (target libc headers) sizes, offsets and constants that f8d7's sys.rs
 * uses, in the same format as `cargo test layout -- --nocapture`. Build: cc -O0 -o layout layout.c
 * -DLAYOUT_RED: RED CONTROL ONLY — prints a deliberately wrong ucred layout; the comparison must fail. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stddef.h>
#include <signal.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/uio.h>
#include <sys/wait.h>
#ifdef LAYOUT_RED
struct red_ucred { int pid; unsigned uid; unsigned gid; int extra; };
#define UCRED struct red_ucred
#else
#define UCRED struct ucred
#endif
#define SZ(t,n) printf("size %s %zu\n", n, sizeof(t))
#define OFF(t,f,n) printf("off %s.%s %zu\n", n, #f, offsetof(t,f))
#define K(c,n) printf("const %s %lld\n", n, (long long)(c))
int main(void){
  puts("LAYOUT-BEGIN");
  SZ(UCRED,"ucred"); OFF(UCRED,pid,"ucred"); OFF(UCRED,uid,"ucred"); OFF(UCRED,gid,"ucred");
  SZ(struct msghdr,"msghdr");
  OFF(struct msghdr,msg_name,"msghdr"); OFF(struct msghdr,msg_namelen,"msghdr"); OFF(struct msghdr,msg_iov,"msghdr");
  OFF(struct msghdr,msg_iovlen,"msghdr"); OFF(struct msghdr,msg_control,"msghdr"); OFF(struct msghdr,msg_controllen,"msghdr");
  OFF(struct msghdr,msg_flags,"msghdr");
  SZ(struct cmsghdr,"cmsghdr"); OFF(struct cmsghdr,cmsg_len,"cmsghdr"); OFF(struct cmsghdr,cmsg_level,"cmsghdr"); OFF(struct cmsghdr,cmsg_type,"cmsghdr");
  SZ(struct iovec,"iovec"); OFF(struct iovec,iov_base,"iovec"); OFF(struct iovec,iov_len,"iovec");
  SZ(struct pollfd,"pollfd"); OFF(struct pollfd,fd,"pollfd"); OFF(struct pollfd,events,"pollfd"); OFF(struct pollfd,revents,"pollfd");
  SZ(struct timeval,"timeval"); OFF(struct timeval,tv_sec,"timeval"); OFF(struct timeval,tv_usec,"timeval");
  SZ(struct timespec,"timespec"); OFF(struct timespec,tv_sec,"timespec"); OFF(struct timespec,tv_nsec,"timespec");
  SZ(sigset_t,"sigset_t");
  SZ(struct sigaction,"sigaction"); OFF(struct sigaction,sa_sigaction,"sigaction"); OFF(struct sigaction,sa_mask,"sigaction"); OFF(struct sigaction,sa_flags,"sigaction");
  OFF(struct stat,st_dev,"stat"); OFF(struct stat,st_ino,"stat");
  K(SOL_SOCKET,"SOL_SOCKET"); K(SO_PEERCRED,"SO_PEERCRED"); K(SO_RCVTIMEO,"SO_RCVTIMEO"); K(SCM_RIGHTS,"SCM_RIGHTS");
  K(MSG_CMSG_CLOEXEC,"MSG_CMSG_CLOEXEC"); K(POLLIN,"POLLIN"); K(POLLOUT,"POLLOUT"); K(POLLHUP,"POLLHUP");
  K(POLLERR,"POLLERR"); K(POLLRDHUP,"POLLRDHUP"); K(O_CLOEXEC,"O_CLOEXEC"); K(O_NONBLOCK,"O_NONBLOCK");
  K(SA_RESTART,"SA_RESTART"); K(SIGCHLD,"SIGCHLD"); K(SIGPIPE,"SIGPIPE"); K(SIGQUIT,"SIGQUIT");
  K(WNOHANG,"WNOHANG"); K(F_SETFD,"F_SETFD"); K(SIG_SETMASK,"SIG_SETMASK"); K(SIG_BLOCK,"SIG_BLOCK");
  K(CMSG_SPACE(8),"CMSG_SPACE(8)"); K(CMSG_LEN(0),"CMSG_LEN(0)");
  puts("LAYOUT-END");
  return 0; }
