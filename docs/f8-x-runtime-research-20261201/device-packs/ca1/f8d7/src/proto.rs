//! Client request and rc-pipe parsing. Pure functions over byte slices: no I/O, no unsafe.
//! Semantics mirror f8d6.c (same message format as f8c3/f8c4):
//!   T \0 cwd \0 script \0 elen \0 <elen bytes of NUL-terminated guest env entries>
//! P2 (S1): field 0 may be `<digits>+fp` (f8c6 with F8C_FP=1) to ask for the fp tracer. `t` is still atoi of
//! the whole field, so an old daemon and this one read the same T; any other suffix is just not fp.
#![forbid(unsafe_code)]

/// A parsed client request. All slices borrow from the receive buffer and contain no NUL.
#[derive(Debug, PartialEq, Eq)]
pub struct Request<'a> {
    pub t: i32,
    /// Field 0 was exactly `<one or more digits>+fp`. One bit: the client never names a path.
    pub fp: bool,
    pub cwd: &'a [u8],
    pub script: &'a [u8],
    pub genv: Vec<&'a [u8]>,
}

/// C `atoi` for the values that matter: leading spaces, optional sign, decimal digits.
/// Returns None when the digits do not fit an i32 (C would be undefined there).
pub fn atoi(s: &[u8]) -> Option<i32> {
    let mut i = 0;
    while i < s.len() && matches!(s[i], b' ' | b'\t' | b'\n' | b'\x0b' | b'\x0c' | b'\r') {
        i += 1;
    }
    let mut neg = false;
    if i < s.len() && (s[i] == b'+' || s[i] == b'-') {
        neg = s[i] == b'-';
        i += 1;
    }
    let mut v: i64 = 0;
    while i < s.len() && s[i].is_ascii_digit() {
        v = v.checked_mul(10)?.checked_add(i64::from(s[i] - b'0'))?;
        if v > i64::from(i32::MAX) + 1 {
            return None;
        }
        i += 1;
    }
    let v = if neg { -v } else { v };
    i32::try_from(v).ok()
}

/// `<one or more ASCII digits>+fp`, nothing else (no sign, spaces, case change or extra bytes).
pub fn fp_flag(f0: &[u8]) -> bool {
    f0.strip_suffix(b"+fp").is_some_and(|d| !d.is_empty() && d.iter().all(u8::is_ascii_digit))
}

/// C `strtoul(s, 0, 10)` as used for `elen`: a negative non-zero value wraps to a huge number in C,
/// which then fails the length check, so it is reported here as `usize::MAX`.
pub fn strtoul(s: &[u8]) -> usize {
    let mut i = 0;
    while i < s.len() && matches!(s[i], b' ' | b'\t' | b'\n' | b'\x0b' | b'\x0c' | b'\r') {
        i += 1;
    }
    let mut neg = false;
    if i < s.len() && (s[i] == b'+' || s[i] == b'-') {
        neg = s[i] == b'-';
        i += 1;
    }
    let mut v: usize = 0;
    while i < s.len() && s[i].is_ascii_digit() {
        v = match v.checked_mul(10).and_then(|x| x.checked_add(usize::from(s[i] - b'0'))) {
            Some(x) => x,
            None => return usize::MAX,
        };
        i += 1;
    }
    if neg && v != 0 {
        usize::MAX
    } else {
        v
    }
}

/// Entries that are terminated by a NUL inside `b` (trailing bytes without a NUL are ignored), as f8d6 `split0`.
pub fn split0(b: &[u8]) -> Vec<&[u8]> {
    let mut v = Vec::new();
    let mut s = 0;
    for (i, &c) in b.iter().enumerate() {
        if c == 0 {
            v.push(&b[s..i]);
            s = i + 1;
        }
    }
    v
}

/// Parse a request. None = reject (the daemon answers `rc 125`, the client runs in place).
pub fn parse_request(buf: &[u8]) -> Option<Request<'_>> {
    let mut fields: [&[u8]; 4] = [&[]; 4];
    let mut p = 0;
    for f in fields.iter_mut() {
        let rel = buf.get(p..)?.iter().position(|&c| c == 0)?;
        *f = &buf[p..p + rel];
        p += rel + 1;
    }
    let elen = strtoul(fields[3]);
    let rest = buf.get(p..)?;
    #[cfg(not(feature = "red_naive"))]
    if elen > rest.len() {
        return None;
    }
    // With feature red_naive the check above is missing and the slice below panics on a long elen
    // (RED CONTROL ONLY: shows that the fuzz target catches an unchecked index).
    Some(Request { t: atoi(fields[0]).unwrap_or(0), fp: fp_flag(fields[0]), cwd: fields[1], script: fields[2], genv: split0(&rest[..elen]) })
}

/// Accumulates rc-pipe bytes exactly as the relay loop reads them (the loop reads into `space()` and
/// calls `advance`); kept here so the fuzz target exercises the same code.
pub struct RcAcc {
    buf: [u8; RC_BUF],
    len: usize,
}

impl Default for RcAcc {
    fn default() -> Self {
        RcAcc { buf: [0; RC_BUF], len: 0 }
    }
}

impl RcAcc {
    /// Free room (one byte is kept back, as in f8d6's 64-byte buffer read with `sizeof rb-1-rl`).
    pub fn space(&mut self) -> &mut [u8] {
        &mut self.buf[self.len..RC_BUF - 1]
    }
    /// Record `n` bytes just read into `space()`; returns the state of everything read so far.
    pub fn advance(&mut self, n: usize) -> RcState {
        self.len = (self.len + n).min(RC_BUF - 1);
        rc_state(&self.buf[..self.len])
    }
}

/// rc pipe content: `^[0-9]{1,3}\n` with a value ≤ 255 (f8d6 `parse_rc`).
#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum RcState {
    /// No newline yet and still room in the 64-byte buffer.
    Pending,
    Rc(u8),
    /// Malformed, or the buffer filled up without a newline: fall back to the tracer's exit status.
    Bad,
}

pub const RC_BUF: usize = 64;

pub fn rc_state(acc: &[u8]) -> RcState {
    match acc.iter().position(|&c| c == b'\n') {
        None => {
            if acc.len() >= RC_BUF - 1 {
                RcState::Bad
            } else {
                RcState::Pending
            }
        }
        Some(nl) => {
            let d = &acc[..nl];
            if d.is_empty() || d.len() > 3 || !d.iter().all(u8::is_ascii_digit) {
                return RcState::Bad;
            }
            let v: u32 = d.iter().fold(0, |a, &c| a * 10 + u32::from(c - b'0'));
            u8::try_from(v).map_or(RcState::Bad, RcState::Rc)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn request_ok() {
        let m = b"1234\0/tmp\0echo hi\08\0A=1\0B=2\0";
        let r = parse_request(m).unwrap();
        assert_eq!((r.t, r.cwd, r.script), (1234, &b"/tmp"[..], &b"echo hi"[..]));
        assert_eq!(r.genv, vec![&b"A=1"[..], &b"B=2"[..]]);
    }
    #[test]
    fn request_rejects() {
        assert!(parse_request(b"1234\0/tmp\0x\0").is_none()); // only 3 fields
        assert!(parse_request(b"1234\0/tmp\0x\099\0A=1\0").is_none()); // elen too long
        assert!(parse_request(b"1234\0/tmp\0x\0-1\0A=1\0").is_none()); // negative elen
    }
    #[test]
    fn fp_suffix() {
        let r = parse_request(b"1234+fp\0/tmp\0x\00\0").unwrap();
        assert_eq!((r.t, r.fp, r.cwd, r.script), (1234, true, &b"/tmp"[..], &b"x"[..]));
        // Not fp: t is whatever atoi made of the field before P2 (so these behave exactly as they did).
        for (f0, t) in [
            (&b"1234"[..], 1234),
            (b"1234+fpX", 1234),
            (b"1234+", 1234),
            (b"1234+FP", 1234),
            (b"1234+fp+fp", 1234),
            (b"1234 +fp", 1234),
            (b"+1234+fp", 1234),
            (b" 1234+fp", 1234),
            (b"1234+fp/bin/sh", 1234),
            (b"+fp", 0),
            (b"fp", 0),
            (b"", 0),
        ] {
            let mut m = f0.to_vec();
            m.extend_from_slice(b"\0/tmp\0x\00\0");
            let r = parse_request(&m).unwrap();
            assert_eq!((r.t, r.fp), (atoi(f0).unwrap_or(0), false), "{:?}", String::from_utf8_lossy(f0));
            assert_eq!(r.t, t);
        }
        // fp with an invalid T is still rejected by the identity gate (t <= 0).
        assert_eq!(parse_request(b"0+fp\0/\0x\00\0").map(|r| (r.t, r.fp)), Some((0, true)));
    }
    #[test]
    fn trailing_env_without_nul_is_ignored() {
        let r = parse_request(b"1\0/\0x\x005\0A=1\0B").unwrap();
        assert_eq!(r.genv, vec![&b"A=1"[..]]);
    }
    #[test]
    fn rc() {
        assert_eq!(rc_state(b"0\n"), RcState::Rc(0));
        assert_eq!(rc_state(b"255\n"), RcState::Rc(255));
        assert_eq!(rc_state(b"256\n"), RcState::Bad);
        assert_eq!(rc_state(b"1234\n"), RcState::Bad);
        assert_eq!(rc_state(b"12"), RcState::Pending);
        assert_eq!(rc_state(&[b'1'; 63]), RcState::Bad);
    }
}
