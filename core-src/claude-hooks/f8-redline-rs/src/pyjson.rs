//! Python `json.loads` (C scanner, strict) and `str()` of its result, as the hook sees them.

use crate::pyclass;
use std::collections::HashMap;
use std::fmt::Write;

/// Python strings may hold lone surrogates (JSON `\udXXX`, or surrogateescape'd stdin bytes);
/// Rust chars cannot, so they live in the last 2048 code points of plane 16. Those are
/// non-word/non-space/non-printable like surrogates; only a genuine U+10F800..U+10FFFF in
/// the same input could collide with them.
const SUR_BASE: u32 = 0x10F800;

pub fn surrogate_char(u: u32) -> char {
    char::from_u32(SUR_BASE + (u - 0xD800)).unwrap_or('\u{FFFD}')
}

pub fn sentinel_surrogate(c: char) -> Option<u32> {
    let c = c as u32;
    (c >= SUR_BASE).then(|| c - SUR_BASE + 0xD800)
}

pub enum J {
    Null,
    Bool(bool),
    Int(String), // canonical decimal text (Python int has no size limit here)
    Float(f64),
    Str(String),
    List(Vec<J>),
    Dict(Vec<(String, J)>), // insertion order of first occurrence, value of last (Python dict)
}

// CPython 3.12 raises RecursionError beyond this container depth when the hook calls
// json.load (measured in the hook's own call context); json.load errors mean "allow".
const MAX_DEPTH: usize = 9997;
// int() refuses decimal strings longer than sys.get_int_max_str_digits() (default 4300).
const MAX_INT_DIGITS: usize = 4300;

pub fn loads(s: &[char]) -> Option<J> {
    let mut p = P { s, i: 0 };
    p.ws();
    let v = p.value(0)?;
    p.ws();
    (p.i == s.len()).then_some(v)
}

struct P<'a> {
    s: &'a [char],
    i: usize,
}

impl P<'_> {
    fn peek(&self) -> Option<char> {
        self.s.get(self.i).copied()
    }
    fn ws(&mut self) {
        while matches!(self.peek(), Some(' ' | '\t' | '\n' | '\r')) {
            self.i += 1;
        }
    }
    fn lit(&mut self, w: &str) -> bool {
        let n = w.chars().count();
        let ok = self.s.len() >= self.i + n && self.s[self.i..self.i + n].iter().copied().eq(w.chars());
        if ok {
            self.i += n;
        }
        ok
    }
    fn value(&mut self, depth: usize) -> Option<J> {
        match self.peek()? {
            '"' => {
                self.i += 1;
                self.string().map(J::Str)
            }
            '{' | '[' if depth + 1 > MAX_DEPTH => None,
            '{' => self.object(depth + 1),
            '[' => self.array(depth + 1),
            'n' if self.lit("null") => Some(J::Null),
            't' if self.lit("true") => Some(J::Bool(true)),
            'f' if self.lit("false") => Some(J::Bool(false)),
            'N' if self.lit("NaN") => Some(J::Float(f64::NAN)),
            'I' if self.lit("Infinity") => Some(J::Float(f64::INFINITY)),
            '-' if self.lit("-Infinity") => Some(J::Float(f64::NEG_INFINITY)),
            _ => self.number(),
        }
    }
    fn digits(&mut self) -> usize {
        let st = self.i;
        while matches!(self.peek(), Some('0'..='9')) {
            self.i += 1;
        }
        self.i - st
    }
    // Leftovers after a shorter-than-greedy number are always a parse error in Python too,
    // so plain greedy JSON number grammar gives the same accept/reject and value.
    fn number(&mut self) -> Option<J> {
        let st = self.i;
        if self.peek() == Some('-') {
            self.i += 1;
        }
        match self.peek() {
            Some('0') => self.i += 1,
            Some('1'..='9') => {
                self.digits();
            }
            _ => return None,
        }
        let mut is_float = false;
        if self.peek() == Some('.') && matches!(self.s.get(self.i + 1), Some('0'..='9')) {
            self.i += 1;
            self.digits();
            is_float = true;
        }
        if matches!(self.peek(), Some('e' | 'E')) {
            let save = self.i;
            self.i += 1;
            if matches!(self.peek(), Some('+' | '-')) {
                self.i += 1;
            }
            if self.digits() > 0 {
                is_float = true;
            } else {
                self.i = save;
            }
        }
        let text: String = self.s[st..self.i].iter().collect();
        if is_float {
            return text.parse::<f64>().ok().map(J::Float);
        }
        let digits = text.trim_start_matches('-');
        if digits.len() > MAX_INT_DIGITS {
            return None;
        }
        Some(J::Int(if digits == "0" { digits.to_string() } else { text }))
    }
    fn hex4(&self, at: usize) -> Option<u32> {
        let h = self.s.get(at..at + 4)?;
        h.iter().try_fold(0u32, |acc, c| Some(acc * 16 + c.to_digit(16)?))
    }
    fn string(&mut self) -> Option<String> {
        let mut out = String::new();
        loop {
            let c = self.peek()?;
            self.i += 1;
            match c {
                '"' => return Some(out),
                '\\' => {
                    let e = self.peek()?;
                    self.i += 1;
                    let ch = match e {
                        '"' => '"',
                        '\\' => '\\',
                        '/' => '/',
                        'b' => '\u{8}',
                        'f' => '\u{c}',
                        'n' => '\n',
                        'r' => '\r',
                        't' => '\t',
                        'u' => {
                            let mut u = self.hex4(self.i)?;
                            self.i += 4;
                            if (0xD800..=0xDBFF).contains(&u)
                                && self.peek() == Some('\\')
                                && self.s.get(self.i + 1) == Some(&'u')
                            {
                                // C scanner: a following \u must be valid hex; joined only if low
                                let u2 = self.hex4(self.i + 2)?;
                                if (0xDC00..=0xDFFF).contains(&u2) {
                                    u = 0x10000 + (((u - 0xD800) << 10) | (u2 - 0xDC00));
                                    self.i += 6;
                                }
                            }
                            if (0xD800..=0xDFFF).contains(&u) {
                                surrogate_char(u)
                            } else {
                                char::from_u32(u)?
                            }
                        }
                        _ => return None,
                    };
                    out.push(ch);
                }
                c if (c as u32) < 0x20 => return None,
                c => out.push(c),
            }
        }
    }
    fn object(&mut self, depth: usize) -> Option<J> {
        self.i += 1;
        let mut items: Vec<(String, J)> = Vec::new();
        let mut index: HashMap<String, usize> = HashMap::new();
        self.ws();
        if self.peek() == Some('}') {
            self.i += 1;
            return Some(J::Dict(items));
        }
        loop {
            if self.peek()? != '"' {
                return None;
            }
            self.i += 1;
            let k = self.string()?;
            self.ws();
            if self.peek()? != ':' {
                return None;
            }
            self.i += 1;
            self.ws();
            let v = self.value(depth)?;
            match index.get(&k) {
                Some(&at) => items[at].1 = v,
                None => {
                    index.insert(k.clone(), items.len());
                    items.push((k, v));
                }
            }
            self.ws();
            match self.peek()? {
                '}' => {
                    self.i += 1;
                    return Some(J::Dict(items));
                }
                ',' => {
                    self.i += 1;
                    self.ws();
                }
                _ => return None,
            }
        }
    }
    fn array(&mut self, depth: usize) -> Option<J> {
        self.i += 1;
        let mut items = Vec::new();
        self.ws();
        if self.peek() == Some(']') {
            self.i += 1;
            return Some(J::List(items));
        }
        loop {
            items.push(self.value(depth)?);
            self.ws();
            match self.peek()? {
                ']' => {
                    self.i += 1;
                    return Some(J::List(items));
                }
                ',' => {
                    self.i += 1;
                    self.ws();
                }
                _ => return None,
            }
        }
    }
}

pub fn dict_get<'a>(d: &'a [(String, J)], k: &str) -> Option<&'a J> {
    d.iter().find(|(key, _)| key == k).map(|(_, v)| v)
}

impl J {
    pub fn truthy(&self) -> bool {
        match self {
            J::Null => false,
            J::Bool(b) => *b,
            J::Int(s) => s != "0",
            J::Float(f) => *f != 0.0, // NaN is truthy in Python too
            J::Str(s) => !s.is_empty(),
            J::List(v) => !v.is_empty(),
            J::Dict(v) => !v.is_empty(),
        }
    }

    /// Python `str(value)`.
    pub fn py_str(&self) -> String {
        match self {
            J::Str(s) => s.clone(),
            _ => {
                let mut out = String::new();
                self.repr(&mut out);
                out
            }
        }
    }

    fn repr(&self, out: &mut String) {
        match self {
            J::Null => out.push_str("None"),
            J::Bool(b) => out.push_str(if *b { "True" } else { "False" }),
            J::Int(s) => out.push_str(s),
            J::Float(f) => out.push_str(&float_repr(*f)),
            J::Str(s) => repr_str(s, out),
            J::List(v) => {
                out.push('[');
                for (k, x) in v.iter().enumerate() {
                    if k > 0 {
                        out.push_str(", ");
                    }
                    x.repr(out);
                }
                out.push(']');
            }
            J::Dict(v) => {
                out.push('{');
                for (k, (key, x)) in v.iter().enumerate() {
                    if k > 0 {
                        out.push_str(", ");
                    }
                    repr_str(key, out);
                    out.push_str(": ");
                    x.repr(out);
                }
                out.push('}');
            }
        }
    }
}

fn repr_str(s: &str, out: &mut String) {
    let q = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    out.push(q);
    for ch in s.chars() {
        let cp = ch as u32;
        match ch {
            _ if ch == q || ch == '\\' => {
                out.push('\\');
                out.push(ch);
            }
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            _ if cp < 0x20 || cp == 0x7f => {
                let _ = write!(out, "\\x{cp:02x}");
            }
            _ if cp < 0x7f => out.push(ch),
            _ => {
                if let Some(su) = sentinel_surrogate(ch) {
                    let _ = write!(out, "\\u{su:04x}");
                } else if pyclass_has(pyclass::PRINTABLE, ch) {
                    out.push(ch);
                } else if cp <= 0xff {
                    let _ = write!(out, "\\x{cp:02x}");
                } else if cp <= 0xffff {
                    let _ = write!(out, "\\u{cp:04x}");
                } else {
                    let _ = write!(out, "\\U{cp:08x}");
                }
            }
        }
    }
    out.push(q);
}

pub fn pyclass_has(t: &[(u32, u32)], c: char) -> bool {
    let c = c as u32;
    t.binary_search_by(|&(lo, hi)| {
        if hi < c {
            std::cmp::Ordering::Less
        } else if lo > c {
            std::cmp::Ordering::Greater
        } else {
            std::cmp::Ordering::Equal
        }
    })
    .is_ok()
}

/// Python `repr(float)`: shortest round-trip digits, scientific when decpt <= -4 or > 16.
pub fn float_repr(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf" } else { "-inf" }.into();
    }
    let sign = if x.is_sign_negative() { "-" } else { "" };
    if x == 0.0 {
        return format!("{sign}0.0");
    }
    // `{:e}` gives the shortest round-trip digit count but may break a tie upwards; Python's
    // dtoa picks the even neighbour, which exact formatting at that digit count reproduces.
    let n = format!("{:e}", x.abs()).split_once('e').map_or(1, |(m, _)| m.chars().filter(char::is_ascii_digit).count());
    let e = format!("{:.*e}", n - 1, x.abs());
    let (mant, exp) = e.split_once('e').unwrap_or((&e, "0"));
    let digits: String = mant.chars().filter(|c| *c != '.').collect();
    let decpt = exp.parse::<i32>().unwrap_or(0) + 1;
    let nd = digits.len() as i32;
    if decpt <= -4 || decpt > 16 {
        let (d0, tail) = digits.split_at(1);
        let frac = if tail.is_empty() { String::new() } else { format!(".{tail}") };
        let ex = decpt - 1;
        let esign = if ex < 0 { '-' } else { '+' };
        format!("{sign}{d0}{frac}e{esign}{:02}", ex.abs())
    } else if decpt <= 0 {
        format!("{sign}0.{}{digits}", "0".repeat((-decpt) as usize))
    } else if decpt >= nd {
        format!("{sign}{digits}{}.0", "0".repeat((decpt - nd) as usize))
    } else {
        let (a, b) = digits.split_at(decpt as usize);
        format!("{sign}{a}.{b}")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn str_of(json: &str) -> String {
        let c: Vec<char> = json.chars().collect();
        loads(&c).map(|v| v.py_str()).unwrap_or_else(|| "<err>".into())
    }

    // Expected values are Python 3.12 `str(json.loads(x))`.
    #[test]
    fn python_str_of_json() {
        let cases = [
            ("1e16", "1e+16"),
            ("1e15", "1000000000000000.0"),
            ("0.0001", "0.0001"),
            ("0.00001", "1e-05"),
            ("-0.0", "-0.0"),
            ("-0", "0"),
            ("123456789012345678.5", "1.2345678901234568e+17"),
            ("1.5e300", "1.5e+300"),
            // round-half-even on exact ties
            ("[247600580198296.625]", "[247600580198296.62]"),
            ("[0.125, 2.5, 1e23, 5e-324, 1.7976931348623157e308]", "[0.125, 2.5, 1e+23, 5e-324, 1.7976931348623157e+308]"),
            ("[9007199254740993, 0.1, 0.3]", "[9007199254740993, 0.1, 0.3]"),
            ("1e400", "inf"),
            ("[NaN, -Infinity, true, null]", "[nan, -inf, True, None]"),
            (r#"{"a": 1, "b": 2, "a": 3}"#, "{'a': 3, 'b': 2}"),
            (r#"["it's", "q\"", "both'\"", "\u0001\u007f é​"]"#,
             "[\"it's\", 'q\"', 'both\\'\"', '\\x01\\x7f\\xa0é\\u200b']"),
            (r#"["\ud800", "😀", "\ud800A"]"#, "['\\ud800', '😀', '\\ud800A']"),
            ("[1,]", "<err>"),
            ("01", "<err>"),
            ("\"a\tb\"", "<err>"),
            (r#""\ud800\uzzzz""#, "<err>"),
        ];
        for (j, want) in cases {
            assert_eq!(str_of(j), want, "input {j}");
        }
        assert_eq!(str_of(&"1".repeat(4300)).len(), 4300);
        assert_eq!(str_of(&"1".repeat(4301)), "<err>");
        // main() runs on a 64 MiB stack; test threads only get 2 MiB
        std::thread::Builder::new()
            .stack_size(64 << 20)
            .spawn(|| {
                let deep = |n: usize| format!("{}{}", "[".repeat(n), "]".repeat(n));
                assert_ne!(str_of(&deep(MAX_DEPTH)), "<err>");
                assert_eq!(str_of(&deep(MAX_DEPTH + 1)), "<err>");
            })
            .unwrap()
            .join()
            .unwrap();
    }
}
