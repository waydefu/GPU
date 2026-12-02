//! f8d7 — F8-X v2 dispatch daemon, relay mode (ADR-F8X-001 D1, option B2: Rust rewrite of f8d6).
//! Usage: f8d7 <sock> relay [max_active=32] [resident_ttl_s=0 (unlimited)] [root_override]
//! Build-time (see build-f8d7.sh): F8D_TRACER_EXE (required allowlist), F8D_MEM_MIN_KB, F8D_RECV_TIMEOUT_S,
//! F8D_MEMINFO (tests only). Only module `sys` may contain unsafe code (Fable gate G1).
#![deny(unsafe_code)]

mod daemon;
mod ident;
mod proto;
mod sys;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 {
        eprintln!("usage: f8d7 <sock> relay [max_active] [ttl_s] [root_override]");
        std::process::exit(2);
    }
    if args[2] != "relay" {
        eprintln!("f8d7: only relay mode is implemented (f8d6 direct mode is not used by any proposal)");
        std::process::exit(2);
    }
    // H3S2-5: sun_path is 108 bytes including the NUL.
    if args[1].len() >= 108 {
        eprintln!("f8d7: socket path too long ({} >= 108): {}", args[1].len(), args[1]);
        std::process::exit(2);
    }
    let num = |i: usize, d: i64| args.get(i).and_then(|s| s.parse::<i64>().ok()).unwrap_or(d);
    let cfg = daemon::Config {
        sock: args[1].clone(),
        max_active: num(3, 32).clamp(1, 1024) as i32,
        ttl_s: num(4, 0).max(0) as u64,
        root_override: args.get(5).map(|s| s.as_bytes().to_vec()),
    };
    daemon::run(&cfg)
}
