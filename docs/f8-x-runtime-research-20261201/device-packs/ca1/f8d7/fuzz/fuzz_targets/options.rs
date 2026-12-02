// options — the tracer cmdline split (ident::options_end) and argv assembly on arbitrary NUL-split argv.
// Checks: no panic; on Ok(g): 2 <= g < len, A[g] does not start with '-', and no token before g is a PRoot
// option that takes a separate value; argv[0] is the verified exe and ends with the script.
#![no_main]
mod common;
#[path = "../../src/proto.rs"]
#[allow(dead_code)]
mod proto;
#[path = "../../src/ident.rs"]
#[allow(dead_code)]
mod ident;
use ident::*;
use proto::split0;
use common::CALLS;
use libfuzzer_sys::fuzz_target;
use std::sync::atomic::Ordering;

fuzz_target!(|data: &[u8]| {
    common::init_report();
    CALLS.fetch_add(1, Ordering::Relaxed);
    let mut a: Vec<&[u8]> = vec![b"proot"];
    a.extend(split0(data));
    if let Ok(g) = options_end(&a) {
        assert!(g >= 2 && g < a.len());
        assert_ne!(a[g].first(), Some(&b'-'));
        for x in &a[1..g] {
            assert_eq!(x.first(), Some(&b'-'));
            assert!(![&b"-r"[..], b"-b", b"-m", b"-w", b"-q", b"-k", b"-i", b"-v", b"-R", b"-S", b"--", b"--rootfs", b"--bind", b"--cwd"].contains(x));
        }
        let argv = tracer_argv(b"/fz/proot", &a, g, &[b"A=1"], b"/tmp", b"echo hi");
        assert_eq!(argv[0], b"/fz/proot");
        assert_eq!(*argv.last().unwrap(), b"echo hi");
    }
});
