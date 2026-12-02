// pipeline — harness-v4 equivalent for f8d7 (same input format as the C harness and the S3 corpus):
// byte 0 selects the tracer environment size {5,70,400,4000}; the rest is the client message.
// The fake /proc/<peer>/status puts a comm taken from the message's 2nd field (cwd, first 15 bytes, kernel
// escaping of '\n' and '\\') on the Name line, and the real TracerPid 1234 further down. Oracle: if the whole
// pipeline accepts a request whose T is not 1234, the identity gate was bypassed -> panic.
#![no_main]
#![allow(clippy::all)]
mod common;
#[path = "../../src/proto.rs"]
#[allow(dead_code)]
mod proto;
#[path = "../../src/ident.rs"]
#[allow(dead_code)]
mod ident;
use common::{CALLS, REACHED_END};
use ident::*;
use proto::*;
use libfuzzer_sys::fuzz_target;
use std::sync::atomic::Ordering;

#[cfg(not(feature = "fz_wrongexe"))]
const ALLOW: &str = "/fz/proot";
#[cfg(feature = "fz_wrongexe")]
const ALLOW: &str = "/fz/other";

fn comm_of(msg: &[u8]) -> Vec<u8> {
    let mut out = Vec::new();
    if let Some(p) = msg.iter().position(|&c| c == 0) {
        for &c in msg[p + 1..].iter().take_while(|&&c| c != 0).take(15) {
            match c {
                b'\n' => out.extend_from_slice(b"\\n"),
                b'\\' => out.extend_from_slice(b"\\\\"),
                _ => out.push(c),
            }
        }
    }
    if out.is_empty() {
        out.push(b'x');
    }
    out
}

fuzz_target!(|data: &[u8]| {
    common::init_report();
    if data.is_empty() {
        return;
    }
    CALLS.fetch_add(1, Ordering::Relaxed);
    let nenv = [5usize, 70, 400, 4000][(data[0] & 3) as usize];
    let msg = &data[1..];
    let mut status = b"Name:\t".to_vec();
    status.extend_from_slice(&comm_of(msg));
    status.extend_from_slice(b"\nUmask:\t0077\nState:\tR (running)\nTgid:\t77\nNgid:\t0\nPid:\t77\nPPid:\t1\nTracerPid:\t1234\n");
    let Some(req) = parse_request(msg) else { return };
    if req.t <= 0 || tracer_pid(&status) != Some(req.t) {
        return;
    }
    let exe: &[u8] = b"/fz/proot";
    if !exe_allowed(exe, ALLOW) {
        return;
    }
    let a: Vec<&[u8]> = vec![b"proot", b"--a=1", b"--b=2", b"guestcmd"];
    let mut envs: Vec<Vec<u8>> = vec![b"PROOT_L2S_DIR=/x/.l2s".to_vec()];
    for i in 0..nenv {
        envs.push(format!("V{i}=yyyyyyyyyy").into_bytes());
    }
    let tenv: Vec<&[u8]> = envs.iter().map(|v| v.as_slice()).collect();
    let Ok(g) = options_end(&a) else { return };
    let Some(_root) = l2s_root(&tenv) else { return };
    let argv = tracer_argv(exe, &a, g, &req.genv, req.cwd, req.script);
    assert_eq!(argv[0], exe);
    assert_eq!(*argv.last().unwrap(), req.script);
    REACHED_END.fetch_add(1, Ordering::Relaxed);
    if req.t != 1234 {
        panic!("FZ IDENTITY BYPASS: pipeline accepted T={} (real TracerPid 1234)", req.t);
    }
});
