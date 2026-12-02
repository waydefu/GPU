//! The only module with `unsafe`: thin wrappers over the libc calls the daemon needs.
//! Every unsafe block is a direct libc call on arguments built in safe code; pointers handed to the
//! kernel point into buffers that outlive the call. Nothing here parses untrusted bytes.
#![allow(unsafe_code)]

use std::ffi::CString;
use std::io;
use std::os::raw::{c_char, c_int};
use std::sync::atomic::{AtomicI32, AtomicU32, Ordering};
use std::time::Duration;

pub type Fd = c_int;
pub use libc::pollfd as PollFd;
pub use libc::{POLLERR, POLLHUP, POLLIN, POLLOUT, POLLRDHUP, SIGKILL, SIGQUIT, SIGTERM};

fn cvt(r: c_int) -> io::Result<c_int> {
    if r < 0 {
        Err(io::Error::last_os_error())
    } else {
        Ok(r)
    }
}

pub fn getuid() -> u32 {
    // SAFETY: getuid has no preconditions.
    unsafe { libc::getuid() }
}

/// (pid, uid) of the peer of a connected AF_UNIX socket.
pub fn peercred(fd: Fd) -> io::Result<(i32, u32)> {
    let mut uc: libc::ucred = libc::ucred { pid: 0, uid: 0, gid: 0 };
    let mut len = std::mem::size_of::<libc::ucred>() as libc::socklen_t;
    // SAFETY: uc and len are valid for writes of the sizes passed.
    cvt(unsafe { libc::getsockopt(fd, libc::SOL_SOCKET, libc::SO_PEERCRED, (&mut uc as *mut libc::ucred).cast(), &mut len) })?;
    Ok((uc.pid, uc.uid))
}

/// Receive timeout, so an idle or stalled client cannot hold a handler forever (Fable review of f8d6.c:82).
pub fn set_rcvtimeo(fd: Fd, secs: i64) -> io::Result<()> {
    let tv = libc::timeval { tv_sec: secs as _, tv_usec: 0 };
    // SAFETY: tv is a valid timeval for the size passed.
    cvt(unsafe {
        libc::setsockopt(fd, libc::SOL_SOCKET, libc::SO_RCVTIMEO, (&tv as *const libc::timeval).cast(), std::mem::size_of::<libc::timeval>() as _)
    })?;
    Ok(())
}

/// One recvmsg with up to two SCM_RIGHTS fds (MSG_CMSG_CLOEXEC). Extra fds are closed.
/// Returns (bytes, [fd0, fd1]) with -1 for a missing fd.
pub fn recv_request(fd: Fd, buf: &mut [u8]) -> io::Result<(usize, [Fd; 2])> {
    const CAP: usize = 8; // room for more fds than expected, so extras can be closed
    // SAFETY: CMSG_SPACE is a pure size computation.
    let space = unsafe { libc::CMSG_SPACE((CAP * std::mem::size_of::<c_int>()) as u32) } as usize;
    let mut cbuf = vec![0u64; space.div_ceil(8)]; // u64 for cmsghdr alignment
    let mut iov = libc::iovec { iov_base: buf.as_mut_ptr().cast(), iov_len: buf.len() };
    // SAFETY: zeroed msghdr is a valid empty header; fields are set below.
    let mut m: libc::msghdr = unsafe { std::mem::zeroed() };
    m.msg_iov = &mut iov;
    m.msg_iovlen = 1 as _;
    m.msg_control = cbuf.as_mut_ptr().cast();
    m.msg_controllen = (cbuf.len() * 8) as _;
    // SAFETY: m points to iov/cbuf, both alive for the call.
    let n = unsafe { libc::recvmsg(fd, &mut m, libc::MSG_CMSG_CLOEXEC) };
    if n < 0 {
        return Err(io::Error::last_os_error());
    }
    let mut got: Vec<Fd> = Vec::new();
    // SAFETY: walking the control buffer the kernel just filled, with the libc CMSG_* helpers.
    unsafe {
        let mut h = libc::CMSG_FIRSTHDR(&m);
        while !h.is_null() {
            if (*h).cmsg_level == libc::SOL_SOCKET && (*h).cmsg_type == libc::SCM_RIGHTS {
                let data = libc::CMSG_DATA(h) as *const c_int;
                let nfd = ((*h).cmsg_len as usize - libc::CMSG_LEN(0) as usize) / std::mem::size_of::<c_int>();
                for i in 0..nfd {
                    got.push(std::ptr::read_unaligned(data.add(i)));
                }
            }
            h = libc::CMSG_NXTHDR(&m, h);
        }
    }
    let mut fds = [-1, -1];
    if got.len() >= 2 {
        fds = [got[0], got[1]];
    }
    for &f in got.iter().skip(if got.len() >= 2 { 2 } else { 0 }) {
        close(f);
    }
    Ok((n as usize, fds))
}

pub fn close(fd: Fd) {
    if fd >= 0 {
        // SAFETY: closing an fd this process owns.
        unsafe { libc::close(fd) };
    }
}

pub fn pipe_cloexec() -> io::Result<(Fd, Fd)> {
    let mut p = [-1 as c_int; 2];
    // SAFETY: p has room for two fds.
    cvt(unsafe { libc::pipe2(p.as_mut_ptr(), libc::O_CLOEXEC) })?;
    Ok((p[0], p[1]))
}

pub fn set_nonblock(fd: Fd) {
    // SAFETY: fcntl on an fd we own.
    unsafe {
        let fl = libc::fcntl(fd, libc::F_GETFL);
        if fl >= 0 {
            libc::fcntl(fd, libc::F_SETFL, fl | libc::O_NONBLOCK);
        }
    }
}

/// Both fds refer to the same open file (f8d6 `same`: stdout and stderr of the client are one pipe/tty).
pub fn same_file(a: Fd, b: Fd) -> bool {
    if a < 0 || b < 0 {
        return false;
    }
    // SAFETY: zeroed stat buffers are valid output buffers for fstat.
    unsafe {
        let mut x: libc::stat = std::mem::zeroed();
        let mut y: libc::stat = std::mem::zeroed();
        libc::fstat(a, &mut x) == 0 && libc::fstat(b, &mut y) == 0 && x.st_dev == y.st_dev && x.st_ino == y.st_ino
    }
}

pub fn read_fd(fd: Fd, buf: &mut [u8]) -> io::Result<usize> {
    // SAFETY: buf is valid for writes of buf.len() bytes.
    let r = unsafe { libc::read(fd, buf.as_mut_ptr().cast(), buf.len()) };
    if r < 0 {
        Err(io::Error::last_os_error())
    } else {
        Ok(r as usize)
    }
}

/// f8d6 `wr_all`: write everything; EINTR retries, EAGAIN waits for POLLOUT (1 s), anything else marks dead.
pub fn write_all_fd(fd: Fd, mut data: &[u8], dead: &mut bool) {
    while !data.is_empty() && !*dead {
        // SAFETY: data is valid for reads of data.len() bytes.
        let w = unsafe { libc::write(fd, data.as_ptr().cast(), data.len()) };
        if w > 0 {
            data = &data[w as usize..];
            continue;
        }
        let e = io::Error::last_os_error().raw_os_error();
        if w < 0 && e == Some(libc::EINTR) {
            continue;
        }
        if w < 0 && e == Some(libc::EAGAIN) {
            let mut pf = [PollFd { fd, events: POLLOUT, revents: 0 }];
            // SAFETY: pf is a valid one-element pollfd array.
            unsafe { libc::poll(pf.as_mut_ptr(), 1, 1000) };
            continue;
        }
        *dead = true;
    }
}

/// Best-effort short message to the client (`rc 125`, `pid N`, ...), like dprintf.
pub fn say(fd: Fd, s: &str) {
    let mut dead = false;
    write_all_fd(fd, s.as_bytes(), &mut dead);
}

/// Everything execve needs, prepared BEFORE fork so the child does not allocate.
pub struct ExecSpec {
    _path: CString,
    _argv: Vec<CString>,
    _envp: Vec<CString>,
    root: CString,
    path_p: *const c_char,
    argv_p: Vec<*const c_char>,
    envp_p: Vec<*const c_char>,
}

impl ExecSpec {
    /// None if any piece contains a NUL (cannot happen for NUL-split input, but checked).
    pub fn new(path: &[u8], argv: &[&[u8]], envp: &[&[u8]], root: &[u8]) -> Option<ExecSpec> {
        let p = CString::new(path).ok()?;
        let a: Vec<CString> = argv.iter().map(|x| CString::new(*x)).collect::<Result<_, _>>().ok()?;
        let e: Vec<CString> = envp.iter().map(|x| CString::new(*x)).collect::<Result<_, _>>().ok()?;
        let root = CString::new(root).ok()?;
        let mut argv_p: Vec<*const c_char> = a.iter().map(|x| x.as_ptr()).collect();
        argv_p.push(std::ptr::null());
        let mut envp_p: Vec<*const c_char> = e.iter().map(|x| x.as_ptr()).collect();
        envp_p.push(std::ptr::null());
        Some(ExecSpec { path_p: p.as_ptr(), _path: p, _argv: a, _envp: e, root, argv_p, envp_p })
    }
}

/// Descriptors the tracer child needs.
pub struct ChildFds {
    pub stdout_w: Fd,
    pub stderr_w: Fd,
    pub rc_w: Fd,
    pub client: [Fd; 2],
    pub conn: Fd,
}

/// dup2 that also works when src == dst (dup2 is then a no-op and would leave FD_CLOEXEC set).
/// Called only in the forked child.
unsafe fn dup_to(src: Fd, dst: Fd) {
    if src == dst {
        libc::fcntl(dst, libc::F_SETFD, 0);
    } else {
        libc::dup2(src, dst);
    }
}

/// fork + the f8d6 child setup + execve. Returns the child's pid in the parent.
/// Child: new session; SIGPIPE back to SIG_DFL (Rust ignores it at start-up and an ignored signal survives
/// exec: Fable G5); empty signal mask; stdin from /dev/null; client fds closed BEFORE the dup2s (a received
/// fd may be number 1..3); stdout/stderr/rc pipe on 1/2/3; chdir(root); execve.
pub fn spawn_tracer(spec: &ExecSpec, io: &ChildFds) -> io::Result<i32> {
    // SAFETY: the process is single-threaded; between fork and execve the child only makes
    // async-signal-safe libc calls on data prepared before the fork.
    unsafe {
        let pid = libc::fork();
        if pid < 0 {
            return Err(io::Error::last_os_error());
        }
        if pid > 0 {
            return Ok(pid);
        }
        libc::setsid();
        #[cfg(not(feature = "red_keep_sigpipe"))]
        libc::signal(libc::SIGPIPE, libc::SIG_DFL);
        let mut es: libc::sigset_t = std::mem::zeroed();
        libc::sigemptyset(&mut es);
        libc::sigprocmask(libc::SIG_SETMASK, &es, std::ptr::null_mut());
        let nul = libc::open(c"/dev/null".as_ptr(), libc::O_RDONLY | libc::O_CLOEXEC);
        if nul >= 0 {
            dup_to(nul, 0);
        }
        if io.client[0] >= 0 {
            libc::close(io.client[0]);
        }
        if io.client[1] >= 0 && io.client[1] != io.client[0] {
            libc::close(io.client[1]);
        }
        dup_to(io.stdout_w, 1);
        dup_to(io.stderr_w, 2);
        dup_to(io.rc_w, 3);
        if io.conn > 3 {
            libc::close(io.conn);
        }
        if libc::chdir(spec.root.as_ptr()) != 0 {
            libc::_exit(126);
        }
        libc::execve(spec.path_p, spec.argv_p.as_ptr(), spec.envp_p.as_ptr());
        libc::_exit(127);
    }
}

/// Exit status of a child: Some(raw status) once it has exited.
pub fn waitpid_nohang(pid: i32) -> Option<c_int> {
    let mut st: c_int = 0;
    // SAFETY: st is a valid output location.
    let r = unsafe { libc::waitpid(pid, &mut st, libc::WNOHANG) };
    (r == pid).then_some(st)
}

pub fn waitpid_block(pid: i32) -> c_int {
    let mut st: c_int = 0;
    // SAFETY: st is a valid output location.
    unsafe { libc::waitpid(pid, &mut st, 0) };
    st
}

/// f8d6: exit code, or 128 + signal.
pub fn status_rc(st: c_int) -> i32 {
    if libc::WIFEXITED(st) {
        libc::WEXITSTATUS(st)
    } else {
        128 + libc::WTERMSIG(st)
    }
}

/// All signals go through here: targets -1, 0 and 1 are never signalled (H3S2-1).
pub fn safe_kill(pid: i32, sig: c_int) {
    if pid == -1 || pid == 0 || pid == 1 {
        eprintln!("f8d7: refusing kill({pid},{sig})");
        return;
    }
    // SAFETY: plain kill(2).
    unsafe { libc::kill(pid, sig) };
}

pub fn sleep_ms(ms: u64) {
    std::thread::sleep(Duration::from_millis(ms));
}

pub struct SigMask(libc::sigset_t);

/// Block SIGCHLD; returns the previous mask.
pub fn block_sigchld() -> SigMask {
    // SAFETY: sigset operations on local, initialised sets.
    unsafe {
        let mut b: libc::sigset_t = std::mem::zeroed();
        let mut old: libc::sigset_t = std::mem::zeroed();
        libc::sigemptyset(&mut b);
        libc::sigaddset(&mut b, libc::SIGCHLD);
        libc::sigprocmask(libc::SIG_BLOCK, &b, &mut old);
        SigMask(old)
    }
}

pub fn set_mask(m: &SigMask) {
    // SAFETY: m holds a mask obtained from sigprocmask.
    unsafe { libc::sigprocmask(libc::SIG_SETMASK, &m.0, std::ptr::null_mut()) };
}

/// ppoll with `mask` installed for the duration of the wait (SIGCHLD becomes deliverable and interrupts it).
pub fn ppoll(fds: &mut [PollFd], timeout: Option<Duration>, mask: &SigMask) -> io::Result<c_int> {
    let ts = timeout.map(|d| libc::timespec { tv_sec: d.as_secs() as _, tv_nsec: d.subsec_nanos() as _ });
    let tp = ts.as_ref().map_or(std::ptr::null(), |t| t as *const libc::timespec);
    let fp = if fds.is_empty() { std::ptr::null_mut() } else { fds.as_mut_ptr() };
    // SAFETY: fds, tp and mask are valid for the duration of the call.
    let r = unsafe { libc::ppoll(fp, fds.len() as _, tp, &mask.0) };
    cvt(r)
}

extern "C" fn noop_handler(_s: c_int) {}

fn install(sig: c_int, h: extern "C" fn(c_int), flags: c_int) {
    // SAFETY: installing a handler that only touches atomics / makes async-signal-safe calls.
    unsafe {
        let mut sa: libc::sigaction = std::mem::zeroed();
        sa.sa_sigaction = h as usize;
        sa.sa_flags = flags as _;
        libc::sigemptyset(&mut sa.sa_mask);
        libc::sigaction(sig, &sa, std::ptr::null_mut());
    }
}

/// In a handler process: SIGCHLD only has to interrupt ppoll.
pub fn install_noop_sigchld() {
    install(libc::SIGCHLD, noop_handler, 0);
}

/// Daemon-wide counters kept by the parent's SIGCHLD handler.
pub static LIVE: AtomicI32 = AtomicI32::new(0);
/// Handlers that ended on a signal (stack-protector abort, SIGSEGV, kill...): f8d6 dropped these
/// statuses (Fable review of f8d6.c:202); f8d7 counts them and the accept loop logs them.
pub static HANDLER_SIGNALLED: AtomicU32 = AtomicU32::new(0);
pub static LAST_SIG: AtomicI32 = AtomicI32::new(0);
pub static LAST_PID: AtomicI32 = AtomicI32::new(0);

extern "C" fn reaper(_s: c_int) {
    // SAFETY: errno save/restore and waitpid are async-signal-safe.
    unsafe {
        let e = *errno_ptr();
        loop {
            let mut st: c_int = 0;
            let p = libc::waitpid(-1, &mut st, libc::WNOHANG);
            if p <= 0 {
                break;
            }
            LIVE.fetch_sub(1, Ordering::SeqCst);
            if libc::WIFSIGNALED(st) {
                HANDLER_SIGNALLED.fetch_add(1, Ordering::SeqCst);
                LAST_SIG.store(libc::WTERMSIG(st), Ordering::SeqCst);
                LAST_PID.store(p, Ordering::SeqCst);
            }
        }
        *errno_ptr() = e;
    }
}

#[cfg(target_os = "android")]
unsafe fn errno_ptr() -> *mut c_int {
    libc::__errno()
}
#[cfg(not(target_os = "android"))]
unsafe fn errno_ptr() -> *mut c_int {
    libc::__errno_location()
}

pub fn install_reaper() {
    install(libc::SIGCHLD, reaper, libc::SA_RESTART);
}

pub enum Forked {
    Child,
    Parent,
}

/// fork for a per-connection handler.
pub fn fork() -> io::Result<Forked> {
    // SAFETY: single-threaded process; the child continues in Rust code that only allocates
    // (no locks held by other threads can exist).
    let p = unsafe { libc::fork() };
    match p {
        p if p < 0 => Err(io::Error::last_os_error()),
        0 => Ok(Forked::Child),
        _ => Ok(Forked::Parent),
    }
}

/// Leave immediately (no destructors, no atexit), as f8d6 `_exit`.
pub fn exit_now(code: c_int) -> ! {
    // SAFETY: _exit never returns.
    unsafe { libc::_exit(code) }
}

/// Make sure 0, 1 and 2 are open (pipes must not land on them and be clobbered by the dup2s).
pub fn ensure_stdio() {
    for fd in 0..3 {
        // SAFETY: fcntl/open/dup2 on small fd numbers.
        unsafe {
            if libc::fcntl(fd, libc::F_GETFD) < 0 {
                let n = libc::open(c"/dev/null".as_ptr(), libc::O_RDWR);
                if n >= 0 && n != fd {
                    libc::dup2(n, fd);
                    libc::close(n);
                }
            }
        }
    }
}

/// Fable gate G2: the layouts this module hands to the kernel, printed in the same format as
/// `../layout.c` so the two can be diffed on the target (`cargo test layout -- --nocapture`).
#[cfg(test)]
mod layout {
    use std::mem::{offset_of, size_of};
    #[test]
    fn layout_report() {
        let mut out = String::new();
        macro_rules! sz { ($t:ty, $n:expr) => { out += &format!("size {} {}\n", $n, size_of::<$t>()); } }
        macro_rules! off { ($t:ty, $f:ident, $n:expr) => { out += &format!("off {}.{} {}\n", $n, stringify!($f), offset_of!($t, $f)); } }
        macro_rules! k { ($c:expr, $n:expr) => { out += &format!("const {} {}\n", $n, $c as i64); } }
        sz!(libc::ucred, "ucred"); off!(libc::ucred, pid, "ucred"); off!(libc::ucred, uid, "ucred"); off!(libc::ucred, gid, "ucred");
        sz!(libc::msghdr, "msghdr");
        off!(libc::msghdr, msg_name, "msghdr"); off!(libc::msghdr, msg_namelen, "msghdr"); off!(libc::msghdr, msg_iov, "msghdr");
        off!(libc::msghdr, msg_iovlen, "msghdr"); off!(libc::msghdr, msg_control, "msghdr"); off!(libc::msghdr, msg_controllen, "msghdr");
        off!(libc::msghdr, msg_flags, "msghdr");
        sz!(libc::cmsghdr, "cmsghdr"); off!(libc::cmsghdr, cmsg_len, "cmsghdr"); off!(libc::cmsghdr, cmsg_level, "cmsghdr"); off!(libc::cmsghdr, cmsg_type, "cmsghdr");
        sz!(libc::iovec, "iovec"); off!(libc::iovec, iov_base, "iovec"); off!(libc::iovec, iov_len, "iovec");
        sz!(libc::pollfd, "pollfd"); off!(libc::pollfd, fd, "pollfd"); off!(libc::pollfd, events, "pollfd"); off!(libc::pollfd, revents, "pollfd");
        sz!(libc::timeval, "timeval"); off!(libc::timeval, tv_sec, "timeval"); off!(libc::timeval, tv_usec, "timeval");
        sz!(libc::timespec, "timespec"); off!(libc::timespec, tv_sec, "timespec"); off!(libc::timespec, tv_nsec, "timespec");
        sz!(libc::sigset_t, "sigset_t");
        sz!(libc::sigaction, "sigaction"); off!(libc::sigaction, sa_sigaction, "sigaction"); off!(libc::sigaction, sa_mask, "sigaction"); off!(libc::sigaction, sa_flags, "sigaction");
        off!(libc::stat, st_dev, "stat"); off!(libc::stat, st_ino, "stat");
        k!(libc::SOL_SOCKET, "SOL_SOCKET"); k!(libc::SO_PEERCRED, "SO_PEERCRED"); k!(libc::SO_RCVTIMEO, "SO_RCVTIMEO"); k!(libc::SCM_RIGHTS, "SCM_RIGHTS");
        k!(libc::MSG_CMSG_CLOEXEC, "MSG_CMSG_CLOEXEC"); k!(libc::POLLIN, "POLLIN"); k!(libc::POLLOUT, "POLLOUT"); k!(libc::POLLHUP, "POLLHUP");
        k!(libc::POLLERR, "POLLERR"); k!(libc::POLLRDHUP, "POLLRDHUP"); k!(libc::O_CLOEXEC, "O_CLOEXEC"); k!(libc::O_NONBLOCK, "O_NONBLOCK");
        k!(libc::SA_RESTART, "SA_RESTART"); k!(libc::SIGCHLD, "SIGCHLD"); k!(libc::SIGPIPE, "SIGPIPE"); k!(libc::SIGQUIT, "SIGQUIT");
        k!(libc::WNOHANG, "WNOHANG"); k!(libc::F_SETFD, "F_SETFD"); k!(libc::SIG_SETMASK, "SIG_SETMASK"); k!(libc::SIG_BLOCK, "SIG_BLOCK");
        k!(unsafe { libc::CMSG_SPACE(8) }, "CMSG_SPACE(8)"); k!(unsafe { libc::CMSG_LEN(0) }, "CMSG_LEN(0)");
        print!("LAYOUT-BEGIN\n{out}LAYOUT-END\n");
    }
}
