// rcacc — the relay loop's rc-pipe accumulation (proto::RcAcc, the code the daemon runs), fed arbitrary
// chunk sequences: each chunk is <len byte><bytes>. Checks: no panic; the state always equals rc_state of
// the bytes accepted so far; an Rc(v) result really is 1..3 digits then '\n'.
#![no_main]
mod common;
#[path = "../../src/proto.rs"]
#[allow(dead_code)]
mod proto;
#[path = "../../src/ident.rs"]
#[allow(dead_code)]
mod ident;
use proto::*;
use common::CALLS;
use libfuzzer_sys::fuzz_target;
use std::sync::atomic::Ordering;

fuzz_target!(|data: &[u8]| {
    common::init_report();
    CALLS.fetch_add(1, Ordering::Relaxed);
    let mut acc = RcAcc::default();
    let mut seen: Vec<u8> = Vec::new();
    let mut i = 0;
    while i < data.len() {
        let want = data[i] as usize;
        i += 1;
        let chunk = &data[i..(i + want).min(data.len())];
        i += chunk.len();
        let sp = acc.space();
        let k = chunk.len().min(sp.len());
        sp[..k].copy_from_slice(&chunk[..k]);
        seen.extend_from_slice(&chunk[..k]);
        let st = acc.advance(k);
        assert_eq!(st, rc_state(&seen));
        if let RcState::Rc(v) = st {
            let nl = seen.iter().position(|&c| c == b'\n').unwrap();
            assert!((1..=3).contains(&nl) && seen[..nl].iter().all(u8::is_ascii_digit));
            assert_eq!(std::str::from_utf8(&seen[..nl]).unwrap().parse::<u32>().unwrap(), u32::from(v));
        }
        if st != RcState::Pending {
            break;
        }
    }
});
