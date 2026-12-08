//! Identity gate helpers and argv assembly. Pure functions: no I/O, no unsafe.
#![forbid(unsafe_code)]

use crate::proto::atoi;

/// `TracerPid` from the text of `/proc/<pid>/status`, matched only at the start of a line.
/// The Name line (the comm, which a process sets itself) comes first; an unanchored search can be
/// fooled by a comm such as `TracerPid:123` (PR #81). The kernel escapes a newline inside the comm.
pub fn tracer_pid(status: &[u8]) -> Option<i32> {
    #[cfg(not(feature = "red_unanchored"))]
    {
        for line in status.split(|&c| c == b'\n') {
            if let Some(rest) = line.strip_prefix(b"TracerPid:") {
                return atoi(rest);
            }
        }
        None
    }
    #[cfg(feature = "red_unanchored")]
    {
        // RED CONTROL ONLY: the pre-PR #82 parse.
        let k = b"TracerPid:";
        let at = status.windows(k.len()).position(|w| w == k)?;
        atoi(&status[at + k.len()..])
    }
}

/// Exact match against a colon-separated allowlist; empty entries never match.
pub fn exe_allowed(exe: &[u8], allowlist: &str) -> bool {
    !exe.is_empty() && allowlist.as_bytes().split(|&c| c == b':').any(|e| !e.is_empty() && e == exe)
}

/// PRoot options that take their value as the NEXT argument (from src/cli/proot.h of the live source:
/// `-r -b -m -w -q -k -i -v -R -S`), and long options whose value must be attached with `=`.
const SHORT_WITH_VALUE: [&[u8]; 10] = [b"-r", b"-b", b"-m", b"-w", b"-q", b"-k", b"-i", b"-v", b"-R", b"-S"];
const LONG_WITH_VALUE: [&[u8]; 9] =
    [b"--rootfs", b"--bind", b"--mount", b"--pwd", b"--cwd", b"--qemu", b"--kernel-release", b"--change-id", b"--verbose"];

#[derive(Debug, PartialEq, Eq)]
pub enum OptErr {
    /// No guest command after the options, or the tracer's cmdline is too short (f8d6: g < 2).
    NoCommand,
    /// An option whose value is a separate argument: the split between options and the guest command
    /// cannot be found reliably, so reject (fail closed; Fable review of f8d6.c:97).
    SeparateValue,
}

/// Index of the first argument after the tracer's options (f8d6 `g`), refusing ambiguous forms.
pub fn options_end(a: &[&[u8]]) -> Result<usize, OptErr> {
    let mut g = 0;
    for (i, x) in a.iter().enumerate().skip(1) {
        if x.first() != Some(&b'-') {
            g = i;
            break;
        }
        if *x == &b"--"[..] || SHORT_WITH_VALUE.contains(x) || LONG_WITH_VALUE.contains(x) {
            return Err(OptErr::SeparateValue);
        }
    }
    if g < 2 {
        return Err(OptErr::NoCommand);
    }
    Ok(g)
}

/// Root directory for the new tracer: `PROOT_L2S_DIR` without its last path component (f8d6 behaviour,
/// including the edge case that a value without '/' is used unchanged).
pub fn l2s_root<'a>(tenv: &[&'a [u8]]) -> Option<&'a [u8]> {
    let mut l2s = None;
    for &e in tenv {
        if let Some(v) = e.strip_prefix(b"PROOT_L2S_DIR=") {
            l2s = Some(v); // f8d6 keeps the last occurrence
        }
    }
    let v = l2s?;
    Some(match v.iter().rposition(|&c| c == b'/') {
        Some(i) => &v[..i],
        None => v,
    })
}

/// The relay wrapper run by bash inside the guest (identical to f8d6): the script runs with fd 3 closed,
/// and its exit status is written to fd 3, the rc pipe.
pub const RELAY_WRAPPER: &[u8] = b"cd -- \"$1\" 2>/dev/null || cd /root; /bin/bash -c \"$2\" 3>&-; r=$?; echo $r >&3; exit $r";

/// argv for the new tracer. argv[0] is the VERIFIED executable path (the readlink result that passed the
/// allowlist), not the caller's argv[0] (Fable review of f8d6.c:102-103). The environment is passed
/// separately as envp (no `env -i` wrapper).
pub fn tracer_argv<'a>(exe: &'a [u8], a: &[&'a [u8]], g: usize, genv: &[&'a [u8]], cwd: &'a [u8], script: &'a [u8]) -> Vec<&'a [u8]> {
    let mut v: Vec<&[u8]> = Vec::with_capacity(g + genv.len() + 10);
    v.push(exe);
    for x in &a[1..g] {
        if !x.starts_with(b"--verbose") {
            v.push(x);
        }
    }
    v.push(b"/usr/bin/env");
    v.push(b"-i");
    v.extend_from_slice(genv);
    v.extend_from_slice(&[&b"/bin/bash"[..], b"-c", RELAY_WRAPPER, b"x", cwd, script]);
    v
}

/// Tracer environment for the fp tracer (P2 S1): the caller's tracer environment with every `PROOT_LOADER=`
/// and `PROOT_LOADER_32=` entry removed, then `add` (the fp loader entries) appended.
pub fn fp_env(tenv: &[&[u8]], add: &[Vec<u8>]) -> Vec<Vec<u8>> {
    tenv.iter()
        .filter(|e| !e.starts_with(b"PROOT_LOADER=") && !e.starts_with(b"PROOT_LOADER_32="))
        .map(|e| e.to_vec())
        .chain(add.iter().cloned())
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn anchored() {
        let spoof = b"Name:\tTracerPid:99\nUmask:\t0077\nTracerPid:\t1234\n";
        #[cfg(not(feature = "red_unanchored"))]
        assert_eq!(tracer_pid(spoof), Some(1234));
        #[cfg(feature = "red_unanchored")]
        assert_eq!(tracer_pid(spoof), Some(99));
        assert_eq!(tracer_pid(b"Name:\tx\n"), None);
    }
    #[test]
    fn allowlist() {
        assert!(exe_allowed(b"/a/proot", "/b/x:/a/proot"));
        assert!(!exe_allowed(b"/a/proot (deleted)", "/a/proot"));
        assert!(!exe_allowed(b"", "/a/proot::"));
    }
    #[test]
    fn options() {
        let ok: Vec<&[u8]> = vec![b"proot", b"--rootfs=/", b"-0", b"--link2symlink", b"/bin/bash"];
        assert_eq!(options_end(&ok), Ok(4));
        let sep: Vec<&[u8]> = vec![b"proot", b"-r", b"/", b"/bin/bash"];
        assert_eq!(options_end(&sep), Err(OptErr::SeparateValue));
        let none: Vec<&[u8]> = vec![b"proot", b"--rootfs=/"];
        assert_eq!(options_end(&none), Err(OptErr::NoCommand));
        let short: Vec<&[u8]> = vec![b"proot", b"guest"];
        assert_eq!(options_end(&short), Err(OptErr::NoCommand));
    }
    #[test]
    fn root() {
        let e: Vec<&[u8]> = vec![b"A=1", b"PROOT_L2S_DIR=/data/x/.l2s"];
        assert_eq!(l2s_root(&e), Some(&b"/data/x"[..]));
        assert_eq!(l2s_root(&[&b"B=2"[..]]), None);
    }
    #[test]
    fn fp_loader_env() {
        let t: Vec<&[u8]> = vec![
            b"PROOT_LOADER=/old/loader",
            b"A=1",
            b"PROOT_LOADER_32=/old/loader32",
            b"PROOT_LOADER=/old/again",
            b"PROOT_LOADER_X=keep",
            b"PROOT_LOADERX=keep",
            b"XPROOT_LOADER=keep",
        ];
        let add = vec![b"PROOT_LOADER=/fp/libexec/loader".to_vec()];
        let want: Vec<&[u8]> =
            vec![b"A=1", b"PROOT_LOADER_X=keep", b"PROOT_LOADERX=keep", b"XPROOT_LOADER=keep", b"PROOT_LOADER=/fp/libexec/loader"];
        assert_eq!(fp_env(&t, &add), want);
    }
}
