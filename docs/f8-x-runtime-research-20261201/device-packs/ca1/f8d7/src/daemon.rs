//! Accept loop and per-connection handler (relay mode). No unsafe here: all system calls go through `sys`.
#![forbid(unsafe_code)]

use crate::ident::{exe_allowed, fp_env, l2s_root, options_end, tracer_argv, tracer_pid};
use crate::proto::{parse_request, split0, RcAcc, RcState};
use crate::sys::{self, Fd, PollFd};
use std::os::fd::{AsRawFd, IntoRawFd};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::PermissionsExt;
use std::os::unix::net::UnixListener;
use std::sync::atomic::Ordering;
use std::time::{Duration, Instant};

/// Compile-time allowlist of tracer executables (colon-separated canonical paths). Required: a build without
/// it fails, as f8d6's #error does.
pub const TRACER_EXE: &str = env!("F8D_TRACER_EXE");
/// Optional (P2 S1): an installed `outfp-*` directory (absolute, canonical; build-f8d7.sh checks it). Unset = no fp
/// tracer: a `+fp` request runs the caller's tracer, as every request did before.
const FP_DIR: Option<&str> = option_env!("F8D_FP_DIR");
const MEMINFO: &str = match option_env!("F8D_MEMINFO") {
    Some(p) => p,
    None => "/proc/meminfo",
};

fn mem_min_kb() -> u64 {
    option_env!("F8D_MEM_MIN_KB").and_then(|s| s.parse().ok()).unwrap_or(1500 * 1024)
}
fn recv_timeout_s() -> i64 {
    option_env!("F8D_RECV_TIMEOUT_S").and_then(|s| s.parse().ok()).unwrap_or(10)
}

/// MemAvailable ≥ the floor; unreadable or malformed → false (fail closed).
fn mem_ok() -> bool {
    let Ok(s) = std::fs::read_to_string(MEMINFO) else { return false };
    for line in s.lines() {
        if let Some(rest) = line.strip_prefix("MemAvailable:") {
            let kb: Option<u64> = rest.split_whitespace().next().and_then(|v| v.parse().ok());
            return kb.is_some_and(|k| k >= mem_min_kb());
        }
    }
    false
}

pub struct Config {
    pub sock: String,
    pub max_active: i32,
    pub ttl_s: u64,
    pub root_override: Option<Vec<u8>>,
}

pub fn run(cfg: &Config) -> ! {
    sys::ensure_stdio();
    let _ = std::fs::remove_file(&cfg.sock); // f8d6: unlink(sp)
    let listener = match UnixListener::bind(&cfg.sock) {
        Ok(l) => l,
        Err(e) => {
            eprintln!("f8d7: bind {}: {e}", cfg.sock);
            sys::exit_now(1);
        }
    };
    sys::install_reaper();
    let mut logged_sig = 0u32;
    loop {
        let conn = match listener.accept() {
            Ok((c, _)) => c,
            Err(_) => continue,
        };
        let n = sys::HANDLER_SIGNALLED.load(Ordering::SeqCst);
        if n != logged_sig {
            eprintln!(
                "f8d7: handler pid {} ended by signal {} (handlers ended by a signal so far: {n})",
                sys::LAST_PID.load(Ordering::SeqCst),
                sys::LAST_SIG.load(Ordering::SeqCst)
            );
            logged_sig = n;
        }
        let c = conn.as_raw_fd();
        let old = sys::block_sigchld(); // LIVE must not change under us (f8d4 SIGCHLD critical section)
        let live = sys::LIVE.load(Ordering::SeqCst);
        if live >= cfg.max_active {
            sys::set_mask(&old);
            eprintln!("f8d7: reject (cap) live={live} max={}", cfg.max_active);
            sys::say(c, "rc 125\n");
            continue;
        }
        if !mem_ok() {
            sys::set_mask(&old);
            eprintln!("f8d7: reject (MemAvailable < {} kB or unreadable)", mem_min_kb());
            sys::say(c, "rc 125\n");
            continue;
        }
        sys::LIVE.fetch_add(1, Ordering::SeqCst);
        match sys::fork() {
            Err(_) => {
                sys::LIVE.fetch_sub(1, Ordering::SeqCst);
                sys::set_mask(&old);
                sys::say(c, "rc 125\n");
            }
            Ok(sys::Forked::Parent) => sys::set_mask(&old),
            Ok(sys::Forked::Child) => {
                sys::set_mask(&old);
                sys::install_noop_sigchld();
                drop(listener);
                handle(conn.into_raw_fd(), cfg);
            }
        }
    }
}

fn reject(c: Fd, client: [Fd; 2], why: &str) -> ! {
    eprintln!("f8d7: reject ({why})");
    sys::close(client[0]);
    if client[1] != client[0] {
        sys::close(client[1]);
    }
    sys::say(c, "rc 125\n");
    sys::exit_now(0);
}

fn read_proc(pid: i32, what: &str) -> Option<Vec<u8>> {
    std::fs::read(format!("/proc/{pid}/{what}")).ok()
}

fn peer_tracer(peer: i32) -> Option<i32> {
    tracer_pid(&read_proc(peer, "status")?)
}

/// readlink /proc/<T>/exe, if it is on the allowlist.
fn tracer_exe(t: i32) -> Option<Vec<u8>> {
    let p = std::fs::read_link(format!("/proc/{t}/exe")).ok()?;
    let b = p.as_os_str().as_bytes().to_vec();
    exe_allowed(&b, TRACER_EXE).then_some(b)
}

/// The fp tracer in `dir`, checked at request time: (exe, loader entries for its environment), or why not.
fn fp_tracer(dir: Option<&str>) -> Result<(Vec<u8>, Vec<Vec<u8>>), String> {
    let d = dir.filter(|d| !d.is_empty()).ok_or("F8D_FP_DIR not compiled in")?;
    let (exe, ld, ld32) = (format!("{d}/bin/proot-fp"), format!("{d}/libexec/loader"), format!("{d}/libexec/loader32"));
    let exec_file = |p: &str| std::fs::metadata(p).is_ok_and(|m| m.is_file() && m.permissions().mode() & 0o111 != 0);
    let canonical = std::fs::canonicalize(&exe).is_ok_and(|c| c.as_os_str().as_bytes() == exe.as_bytes());
    // proot-fp execs the loaders: a loader that is present but not executable would make the command fail, so the
    // whole fp tracer counts as unavailable (also for loader32: present but broken = a broken install, not "absent").
    let has32 = std::fs::symlink_metadata(&ld32).is_ok();
    if !exec_file(&exe) || !canonical || !exec_file(&ld) || (has32 && !exec_file(&ld32)) {
        return Err(format!("{exe}, {ld} or {ld32} missing, not executable or not canonical"));
    }
    let mut add = vec![format!("PROOT_LOADER={ld}").into_bytes()];
    if has32 {
        add.push(format!("PROOT_LOADER_32={ld32}").into_bytes());
    }
    Ok((exe.into_bytes(), add))
}

/// Executable and environment of the new tracer: the caller's (verified) tracer unless `fp` was requested and the
/// fp tracer is available. fp never causes a reject; when it is unavailable one line goes to the log.
fn pick_tracer(fp: bool, dir: Option<&str>, exe: &[u8], tenv: &[&[u8]]) -> (Vec<u8>, Vec<Vec<u8>>) {
    if fp {
        match fp_tracer(dir) {
            Ok((fexe, add)) => return (fexe, fp_env(tenv, &add)),
            Err(why) => eprintln!("f8d7: +fp requested but unavailable ({why}); running the caller's tracer"),
        }
    }
    (exe.to_vec(), tenv.iter().map(|e| e.to_vec()).collect())
}

fn handle(c: Fd, cfg: &Config) -> ! {
    // H3S2-7: identity (same uid) before receiving anything.
    match sys::peercred(c) {
        Ok((_, uid)) if uid == sys::getuid() => {}
        _ => {
            sys::say(c, "rc 125\n");
            sys::exit_now(0);
        }
    }
    let _ = sys::set_rcvtimeo(c, recv_timeout_s());
    let mut buf = vec![0u8; 1 << 17];
    let (n, client) = match sys::recv_request(c, &mut buf[..(1 << 17) - 1]) {
        Ok((n, f)) if n > 0 => (n, f),
        _ => {
            eprintln!("f8d7: no request (closed, error or receive timeout)");
            sys::exit_now(1);
        }
    };
    let Some(req) = parse_request(&buf[..n]) else { reject(c, client, "parse") };
    let Some(peer) = sys::peercred(c).ok().map(|(p, _)| p) else { reject(c, client, "peercred") };
    // Identity gate: the peer is traced by T, and T runs an allowlisted executable.
    if req.t <= 0 || peer_tracer(peer) != Some(req.t) {
        reject(c, client, "gate");
    }
    let Some(exe) = tracer_exe(req.t) else { reject(c, client, "tracer exe") };
    let (Some(ab), Some(eb)) = (read_proc(req.t, "cmdline"), read_proc(req.t, "environ")) else { reject(c, client, "proc read") };
    // Re-check after reading T's data: T still traces the peer and still runs the same allowlisted file
    // (T may have exited and its pid been reused in between).
    if peer_tracer(peer) != Some(req.t) || tracer_exe(req.t).as_deref() != Some(&exe[..]) {
        reject(c, client, "gate recheck");
    }
    let a = split0(&ab);
    let tenv = split0(&eb);
    let g = match options_end(&a) {
        Ok(g) => g,
        Err(e) => reject(c, client, &format!("tracer options: {e:?}")),
    };
    let root: Vec<u8> = match &cfg.root_override {
        Some(r) => r.clone(),
        None => match l2s_root(&tenv) {
            Some(r) => r.to_vec(),
            None => reject(c, client, "no PROOT_L2S_DIR"),
        },
    };
    let (run_exe, run_env) = pick_tracer(req.fp, FP_DIR, &exe, &tenv);
    let run_env: Vec<&[u8]> = run_env.iter().map(Vec::as_slice).collect();
    let argv = tracer_argv(&run_exe, &a, g, &req.genv, req.cwd, req.script);
    let Some(spec) = sys::ExecSpec::new(&run_exe, &argv, &run_env, &root) else { reject(c, client, "exec spec") };
    relay(c, client, &spec, cfg.ttl_s)
}

fn relay(c: Fd, client: [Fd; 2], spec: &sys::ExecSpec, ttl_s: u64) -> ! {
    let same = sys::same_file(client[0], client[1]);
    let Ok((po_r, po_w)) = sys::pipe_cloexec() else { reject(c, client, "pipe") };
    let Ok((pr_r, pr_w)) = sys::pipe_cloexec() else { reject(c, client, "pipe") };
    let (pe_r, pe_w) = if same {
        (-1, -1)
    } else {
        match sys::pipe_cloexec() {
            Ok(p) => p,
            Err(_) => reject(c, client, "pipe"),
        }
    };
    let fds = sys::ChildFds { stdout_w: po_w, stderr_w: if same { po_w } else { pe_w }, rc_w: pr_w, client, conn: c };
    let ch = match sys::spawn_tracer(spec, &fds) {
        Ok(p) => p,
        Err(e) => {
            eprintln!("f8d7: fork failed: {e}");
            reject(c, client, "fork");
        }
    };
    sys::say(c, &format!("pid {ch}\n"));
    let em = sys::block_sigchld();
    sys::close(po_w);
    sys::close(pr_w);
    if !same {
        sys::close(pe_w);
    }
    sys::set_nonblock(po_r);
    sys::set_nonblock(pr_r);
    if !same {
        sys::set_nonblock(pe_r);
    }
    let (mut o_open, mut e_open, mut rc_open) = (true, !same, true);
    let (mut dead_o, mut dead_e) = (false, false);
    let (mut forward, mut sock_open, mut reaped) = (true, true, false);
    let mut rc: Option<i32> = None;
    let mut rc_from_pipe = false;
    let mut st = 0;
    let mut acc = RcAcc::default();
    let mut data = vec![0u8; 65536];
    let mut t_rc: Option<Instant> = None;
    let rd = |fd: Fd, buf: &mut [u8]| sys::read_fd(fd, buf);
    loop {
        let mut pf: Vec<PollFd> = Vec::with_capacity(4);
        let (mut io, mut ie, mut ir, mut is) = (None, None, None, None);
        if o_open {
            io = Some(pf.len());
            pf.push(PollFd { fd: po_r, events: sys::POLLIN, revents: 0 });
        }
        if e_open {
            ie = Some(pf.len());
            pf.push(PollFd { fd: pe_r, events: sys::POLLIN, revents: 0 });
        }
        if rc.is_none() && rc_open {
            ir = Some(pf.len());
            pf.push(PollFd { fd: pr_r, events: sys::POLLIN, revents: 0 });
        }
        if sock_open && rc.is_none() {
            is = Some(pf.len());
            pf.push(PollFd { fd: c, events: sys::POLLRDHUP, revents: 0 });
        }
        if !reaped {
            if let Some(s) = sys::waitpid_nohang(ch) {
                st = s;
                reaped = true;
            }
        }
        if rc.is_some() && t_rc.is_none() {
            t_rc = Some(Instant::now());
        }
        if reaped && !o_open && !e_open && rc.is_some() {
            break;
        }
        if let Some(t0) = t_rc {
            if ttl_s > 0 && t0.elapsed() > Duration::from_secs(ttl_s) {
                sys::safe_kill(ch, sys::SIGQUIT); // resident limit
                break;
            }
        }
        let mut drain_now = false;
        if reaped && rc.is_none() {
            // H3S2-6: the tracer is gone; read what is left of the rc pipe before deciding "unknown".
            if rc_open {
                loop {
                    match rd(pr_r, acc.space()) {
                        Ok(0) => {
                            rc_open = false;
                            break;
                        }
                        Ok(k) => {
                            match acc.advance(k) {
                                RcState::Rc(v) => {
                                    rc = Some(i32::from(v));
                                    rc_from_pipe = true;
                                    break;
                                }
                                RcState::Bad => {
                                    rc_open = false;
                                    break;
                                }
                                RcState::Pending => continue,
                            }
                        }
                        Err(_) => break,
                    }
                }
            }
            if rc.is_none() {
                rc = Some(sys::status_rc(st));
                rc_from_pipe = false;
            }
            drain_now = true;
        }
        if !drain_now {
            if pf.is_empty() {
                if !reaped {
                    let _ = sys::ppoll(&mut [], None, &em);
                    continue;
                }
                break;
            }
            let to = if ttl_s > 0 && rc.is_some() { Duration::from_secs(1) } else { Duration::from_secs(3600) };
            if let Err(e) = sys::ppoll(&mut pf, Some(to), &em) {
                if e.raw_os_error() != Some(libc::EINTR) {
                    break;
                }
            }
            let ready = |i: Option<usize>, m: i16| i.is_some_and(|i| pf[i].revents & m != 0);
            if ready(io, sys::POLLIN | sys::POLLHUP | sys::POLLERR) {
                match rd(po_r, &mut data) {
                    Ok(0) => o_open = false,
                    Ok(k) if forward => sys::write_all_fd(client[0], &data[..k], &mut dead_o),
                    Ok(_) => {}
                    Err(e) if is_retry(&e) => {}
                    Err(_) => o_open = false,
                }
            }
            if ready(ie, sys::POLLIN | sys::POLLHUP | sys::POLLERR) {
                match rd(pe_r, &mut data) {
                    Ok(0) => e_open = false,
                    Ok(k) if forward => sys::write_all_fd(client[1], &data[..k], &mut dead_e),
                    Ok(_) => {}
                    Err(e) if is_retry(&e) => {}
                    Err(_) => e_open = false,
                }
            }
            if ready(ir, sys::POLLIN | sys::POLLHUP) {
                match rd(pr_r, acc.space()) {
                    Ok(0) => rc_open = false,
                    Ok(k) => {
                        match acc.advance(k) {
                            RcState::Rc(v) => {
                                rc = Some(i32::from(v));
                                rc_from_pipe = true;
                                drain_now = true;
                            }
                            RcState::Bad => rc_open = false, // malformed or full: use the tracer's status
                            RcState::Pending => {}
                        }
                    }
                    Err(e) if is_retry(&e) => {}
                    Err(_) => rc_open = false,
                }
            }
            if !drain_now && rc.is_none() && ready(is, sys::POLLRDHUP | sys::POLLHUP | sys::POLLERR) {
                // Client gone before the rc: clean up this request's tracer only (no process-group kill of
                // anything else; -ch is the tracer's own session/group created by setsid).
                sys::safe_kill(ch, sys::SIGQUIT);
                sys::safe_kill(-ch, sys::SIGTERM);
                for _ in 0..40 {
                    if reaped {
                        break;
                    }
                    if sys::waitpid_nohang(ch).is_some() {
                        reaped = true;
                    } else {
                        sys::sleep_ms(50);
                    }
                }
                if !reaped {
                    sys::safe_kill(ch, sys::SIGKILL);
                    sys::waitpid_block(ch);
                }
                sys::exit_now(0);
            }
            if !drain_now {
                continue;
            }
        }
        // drain: forward what the guest wrote before the rc, then report it; afterwards keep reading the
        // pipes and discard (background jobs keep them open; they must not get SIGPIPE).
        for _ in 0..2 {
            loop {
                match rd(po_r, &mut data) {
                    Ok(0) => {
                        o_open = false;
                        break;
                    }
                    Ok(k) => {
                        if forward {
                            sys::write_all_fd(client[0], &data[..k], &mut dead_o);
                        }
                    }
                    Err(_) => break,
                }
            }
            if !same {
                loop {
                    match rd(pe_r, &mut data) {
                        Ok(0) => {
                            e_open = false;
                            break;
                        }
                        Ok(k) => {
                            if forward {
                                sys::write_all_fd(client[1], &data[..k], &mut dead_e);
                            }
                        }
                        Err(_) => break,
                    }
                }
            }
        }
        let v = rc.unwrap_or(125);
        sys::say(c, &format!("{} {v}\n", if rc_from_pipe { "rc" } else { "rcx" }));
        forward = false;
        sys::close(client[0]);
        if client[1] != client[0] {
            sys::close(client[1]);
        }
        sys::close(c);
        sock_open = false;
        sys::close(pr_r);
        rc_open = false;
    }
    sys::exit_now(0);
}

fn is_retry(e: &std::io::Error) -> bool {
    matches!(e.raw_os_error(), Some(libc::EAGAIN) | Some(libc::EINTR))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    fn fp_dir(tag: &str, mode: u32, loader32: bool) -> String {
        let d = std::env::temp_dir().join(format!("f8d7-fp-test-{}-{tag}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(d.join("bin")).unwrap();
        fs::create_dir_all(d.join("libexec")).unwrap();
        fs::write(d.join("bin/proot-fp"), b"x").unwrap();
        fs::set_permissions(d.join("bin/proot-fp"), fs::Permissions::from_mode(mode)).unwrap();
        for (f, on) in [("libexec/loader", true), ("libexec/loader32", loader32)] {
            if on {
                fs::write(d.join(f), b"x").unwrap();
                fs::set_permissions(d.join(f), fs::Permissions::from_mode(0o700)).unwrap();
            }
        }
        fs::canonicalize(&d).unwrap().to_str().unwrap().to_string()
    }

    const EXE: &[u8] = b"/caller/proot-fast8";
    const TENV: [&[u8]; 3] = [b"PROOT_LOADER=/caller/loader", b"PROOT_L2S_DIR=/r/.l2s", b"PROOT_LOADER_32=/caller/l32"];

    fn caller() -> (Vec<u8>, Vec<Vec<u8>>) {
        (EXE.to_vec(), TENV.iter().map(|e| e.to_vec()).collect())
    }

    #[test]
    fn no_fp_is_unchanged() {
        let d = fp_dir("nofp", 0o755, true);
        // Without the bit, or with it but no FP_DIR compiled in: exactly the caller's tracer and environment.
        assert_eq!(pick_tracer(false, Some(&d), EXE, &TENV), caller());
        assert_eq!(pick_tracer(false, None, EXE, &TENV), caller());
        assert_eq!(pick_tracer(true, None, EXE, &TENV), caller());
        assert_eq!(pick_tracer(true, Some(""), EXE, &TENV), caller());
        // This build: unless built with F8D_FP_DIR, a +fp request runs the caller's tracer.
        if FP_DIR.is_none() {
            assert_eq!(pick_tracer(true, FP_DIR, EXE, &TENV), caller());
        }
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn fp_available() {
        let d = fp_dir("ok", 0o700, true);
        let (exe, env) = pick_tracer(true, Some(&d), EXE, &TENV);
        assert_eq!(exe, format!("{d}/bin/proot-fp").into_bytes());
        let want: Vec<Vec<u8>> = vec![
            b"PROOT_L2S_DIR=/r/.l2s".to_vec(),
            format!("PROOT_LOADER={d}/libexec/loader").into_bytes(),
            format!("PROOT_LOADER_32={d}/libexec/loader32").into_bytes(),
        ];
        assert_eq!(env, want);
        fs::remove_file(format!("{d}/libexec/loader32")).unwrap();
        let (_, env) = pick_tracer(true, Some(&d), EXE, &TENV);
        assert_eq!(env, want[..2].to_vec()); // no loader32 file: no PROOT_LOADER_32 at all
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn fp_unavailable_falls_back() {
        let d = fp_dir("noexec", 0o600, false);
        assert_eq!(pick_tracer(true, Some(&d), EXE, &TENV), caller()); // not executable
        fs::set_permissions(format!("{d}/bin/proot-fp"), fs::Permissions::from_mode(0o700)).unwrap();
        assert_ne!(pick_tracer(true, Some(&d), EXE, &TENV), caller()); // now available
        fs::set_permissions(format!("{d}/libexec/loader"), fs::Permissions::from_mode(0o600)).unwrap();
        assert_eq!(pick_tracer(true, Some(&d), EXE, &TENV), caller()); // loader not executable
        fs::write(format!("{d}/libexec/loader32"), b"x").unwrap();
        fs::set_permissions(format!("{d}/libexec/loader"), fs::Permissions::from_mode(0o700)).unwrap();
        fs::set_permissions(format!("{d}/libexec/loader32"), fs::Permissions::from_mode(0o600)).unwrap();
        assert_eq!(pick_tracer(true, Some(&d), EXE, &TENV), caller()); // loader32 present but not executable
        fs::remove_file(format!("{d}/libexec/loader32")).unwrap();
        fs::remove_file(format!("{d}/libexec/loader")).unwrap();
        assert_eq!(pick_tracer(true, Some(&d), EXE, &TENV), caller()); // no loader
        fs::remove_dir_all(&d).unwrap();
        assert_eq!(pick_tracer(true, Some(&d), EXE, &TENV), caller()); // gone
        let d = fp_dir("link", 0o700, false);
        let l = format!("{d}.lnk");
        let _ = fs::remove_file(&l);
        std::os::unix::fs::symlink(&d, &l).unwrap();
        assert_eq!(pick_tracer(true, Some(&l), EXE, &TENV), caller()); // not canonical
        fs::remove_file(&l).unwrap();
        fs::remove_dir_all(&d).unwrap();
    }
}
