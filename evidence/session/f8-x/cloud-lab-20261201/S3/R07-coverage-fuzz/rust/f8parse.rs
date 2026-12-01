// Rust 版 f8d 解析層（與 R01 f8d.c 的解析/組 argv 語意一致；不 fork/exec，只供 fuzz）。
// 模式：argv[2]="idiom"(用 get/Option) | "naive"(直譯 C：直接切片索引，會 panic)
use std::io::Read;
use std::os::unix::net::UnixListener;
fn split0(b: &[u8]) -> Vec<&[u8]> { let mut v = Vec::new(); let mut s = 0; for (i, &c) in b.iter().enumerate() { if c == 0 { v.push(&b[s..i]); s = i + 1; } } v }
fn handle(mut c: std::os::unix::net::UnixStream, naive: bool) -> Result<usize, &'static str> {
    let mut buf = vec![0u8; 1 << 17]; let n = c.read(&mut buf).map_err(|_| "read")?; if n == 0 { return Err("empty"); } let buf = &buf[..n];
    let mut f = buf.splitn(5, |&x| x == 0);
    let t = f.next().ok_or("T")?; let _cwd = f.next().ok_or("cwd")?; let _script = f.next().ok_or("script")?; let el = f.next().ok_or("elen")?; let rest = f.next().unwrap_or(&[]);
    let t: i64 = std::str::from_utf8(t).ok().and_then(|s| s.trim().parse().ok()).unwrap_or(0);
    let elen: usize = std::str::from_utf8(el).ok().and_then(|s| s.parse::<u64>().ok()).map(|v| v as usize).unwrap_or(0);
    let ab = std::fs::read(format!("/proc/{}/cmdline", t)).map_err(|_| "rc125")?; let eb = std::fs::read(format!("/proc/{}/environ", t)).map_err(|_| "rc125")?;
    let a = split0(&ab); let te = split0(&eb);
    let g = (1..a.len()).find(|&i| !a[i].starts_with(b"-")).unwrap_or(0); if g < 2 { return Err("rc125"); }
    if !te.iter().any(|e| e.starts_with(b"PROOT_L2S_DIR=")) { return Err("rc125"); }
    let genv: &[u8] = if naive { &rest[..elen] } else { rest.get(..elen).ok_or("elen>len")? };
    let ge = split0(genv);
    let mut av: Vec<&[u8]> = vec![b"/usr/bin/env", b"-i"]; av.extend(te.iter().copied()); av.extend(a[..g].iter().copied()); av.push(b"/usr/bin/env"); av.push(b"-i"); av.extend(ge.iter().copied());
    Ok(av.len())
}
fn main() {
    let p = std::env::args().nth(1).unwrap(); let naive = std::env::args().nth(2).as_deref() == Some("naive");
    let _ = std::fs::remove_file(&p); let l = UnixListener::bind(&p).unwrap();
    let (mut ok, mut err, mut pan) = (0u64, 0u64, 0u64);
    for c in l.incoming() { let c = c.unwrap();
        let r = std::thread::spawn(move || handle(c, naive)).join();
        match r { Ok(Ok(_)) => ok += 1, Ok(Err(_)) => err += 1, Err(_) => pan += 1 }
        if (ok + err + pan) % 500 == 0 { eprintln!("STAT ok={} err={} panic={}", ok, err, pan); }
        std::fs::write(format!("{}.stat", p), format!("ok={} err={} panic={}\n", ok, err, pan)).ok();
    }
}
