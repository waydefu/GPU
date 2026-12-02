// difftest (Rust side): same stubs and output format as cdiff.c, using f8d7's proto/ident unchanged.
#[path = "/home/user/GPU/docs/f8-x-runtime-research-20261201/device-packs/ca1/f8d7/src/proto.rs"]
#[allow(dead_code)]
mod proto;
#[path = "/home/user/GPU/docs/f8-x-runtime-research-20261201/device-packs/ca1/f8d7/src/ident.rs"]
#[allow(dead_code)]
mod ident;
use ident::*;
use proto::*;
fn comm_of(msg: &[u8]) -> Vec<u8> {
    let mut out = Vec::new();
    if let Some(p) = msg.iter().position(|&c| c == 0) {
        for &c in msg[p + 1..].iter().take_while(|&&c| c != 0).take(15) {
            match c { b'\n' => out.extend_from_slice(b"\\n"), b'\\' => out.extend_from_slice(b"\\\\"), _ => out.push(c) }
        }
    }
    if out.is_empty() { out.push(b'x'); }
    out
}
fn hex(v: &[u8]) -> String { v.iter().map(|b| format!("{b:02x}")).collect() }
fn main() {
    for f in std::env::args().skip(1) {
        let Ok(data) = std::fs::read(&f) else { continue };
        let data = &data[..data.len().min(1 << 18)];
        let r = (|| -> Option<String> {
            if data.is_empty() { return None; }
            let nenv = [5usize, 70, 400, 4000][(data[0] & 3) as usize];
            let msg = &data[1..];
            let msg = &msg[..msg.len().min((1 << 17) - 1)];
            let mut status = b"Name:\t".to_vec();
            status.extend_from_slice(&comm_of(msg));
            status.extend_from_slice(b"\nUmask:\t0077\nState:\tR (running)\nTgid:\t77\nNgid:\t0\nPid:\t77\nPPid:\t1\nTracerPid:\t1234\n");
            let req = parse_request(msg)?;
            if req.t <= 0 || tracer_pid(&status) != Some(req.t) { return None; }
            let exe: &[u8] = b"/fz/proot";
            if !exe_allowed(exe, "/fz/proot") { return None; }
            let a: Vec<&[u8]> = vec![b"proot", b"--a=1", b"--b=2", b"guestcmd"];
            let mut envs: Vec<Vec<u8>> = vec![b"PROOT_L2S_DIR=/x/.l2s".to_vec()];
            for i in 0..nenv { envs.push(format!("V{i}=yyyyyyyyyy").into_bytes()); }
            let tenv: Vec<&[u8]> = envs.iter().map(|v| v.as_slice()).collect();
            let g = options_end(&a).ok()?;
            l2s_root(&tenv)?;
            let argv = tracer_argv(exe, &a, g, &req.genv, req.cwd, req.script);
            let mut s = String::new();
            for e in &tenv { s += &hex(e); s += "00"; }
            s += "01";
            for x in &argv[1..] { s += &hex(x); s += "00"; }
            Some(s)
        })();
        match r { Some(s) => println!("{f}\tACCEPT\t{s}"), None => println!("{f}\tREJECT") }
    }
}
