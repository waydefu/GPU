//! Claude Code Stop hook: a reply to the user with no Chinese at all is sent back to be rewritten in
//! Traditional Chinese (global rule, user decision 2026-12-09).
//!
//! Measured before this hook (../lang-scan.py, 2026-11-01..12-09): 4.9% of replies of 15+ English words had
//! no Han character, 21% of the first reply after a context compaction. The `language` setting and the
//! CLAUDE.md compact instructions prevent; this hook verifies.
//!
//! Exit 2 + stderr makes Claude continue with that text as the reason (Stop hook contract). Everything
//! else exits 0: `stop_hook_active` (already continuing because of a Stop hook), unreadable input, short
//! or mixed replies, and any bug (catch_unwind). So the hook never blocks twice in a row.
use std::io::Read;

/// Plain English words outside code before a reply with no Han character counts as English.
const MIN_WORDS: usize = 15;
const MAX_INPUT: u64 = 16 << 20;

fn main() {
    let code = std::panic::catch_unwind(run).unwrap_or(0);
    std::process::exit(code);
}

fn run() -> i32 {
    let mut raw = String::new();
    if std::io::stdin().take(MAX_INPUT).read_to_string(&mut raw).is_err() {
        return 0;
    }
    let Some(input) = parse_input(&raw) else { return 0 };
    if input.stop_hook_active {
        return 0;
    }
    let Some(msg) = input.last_assistant_message else { return 0 };
    let (han, words) = measure(&msg);
    if han == 0 && words >= MIN_WORDS {
        eprintln!(
            "f8-lang-guard：剛才那則回覆沒有任何中文字（英文詞 {words} 個）。全域規則要求回覆使用者一律用繁體中文（台灣用語）。\
             請用繁體中文把整則回覆重寫一次，內容不變；file:line、指令、路徑、識別符與程式碼保持原文。\
             若使用者明確要的就是英文或機器可讀的輸出（英文信件、JSON），把同一則回覆原樣再送一次即可。"
        );
        return 2;
    }
    0
}

#[derive(Default)]
struct Input {
    last_assistant_message: Option<String>,
    stop_hook_active: bool,
}

/// Han characters and plain English words in `text`, ignoring code, block quotes and URLs.
fn measure(text: &str) -> (usize, usize) {
    let prose = strip(text);
    let han = prose.chars().filter(|&c| is_han(c)).count();
    (han, count_words(&prose))
}

fn is_han(c: char) -> bool {
    matches!(c, '\u{3400}'..='\u{4DBF}' | '\u{4E00}'..='\u{9FFF}' | '\u{F900}'..='\u{FAFF}' | '\u{20000}'..='\u{2FA1F}')
}

/// Drop fenced code blocks (``` or ~~~), inline `code`, `>` quote lines and http(s) URLs.
fn strip(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut fence: Option<&str> = None;
    for line in text.split('\n') {
        let t = line.trim_start();
        if let Some(f) = fence {
            if t.starts_with(f) {
                fence = None;
            }
            continue;
        }
        if t.starts_with("```") || t.starts_with("~~~") {
            fence = Some(&t[..3]);
            continue;
        }
        if t.starts_with('>') {
            continue;
        }
        for (i, part) in line.split('`').enumerate() {
            if i % 2 == 0 {
                out.push_str(&drop_urls(part));
            }
            out.push(' ');
        }
        out.push('\n');
    }
    out
}

fn drop_urls(s: &str) -> String {
    s.split_inclusive(char::is_whitespace)
        .filter(|w| !(w.starts_with("http://") || w.starts_with("https://")))
        .collect()
}

/// Runs of 2+ ASCII letters not touching a letter, digit, `_`, `/`, `.` or `-` on either side, so paths,
/// identifiers, flags and file names do not count (same rule as lang-scan.py).
fn count_words(s: &str) -> usize {
    let c: Vec<char> = s.chars().collect();
    let glue = |ch: char| ch.is_alphanumeric() || matches!(ch, '_' | '/' | '.' | '-');
    let (mut n, mut i) = (0, 0);
    while i < c.len() {
        if !c[i].is_ascii_alphabetic() {
            i += 1;
            continue;
        }
        let a = i;
        while i < c.len() && c[i].is_ascii_alphabetic() {
            i += 1;
        }
        if i - a >= 2 && !(a > 0 && glue(c[a - 1])) && !(i < c.len() && glue(c[i])) {
            n += 1;
        }
    }
    n
}

// ---- minimal JSON: the top-level object's two fields; other values are validated and skipped ----

fn parse_input(s: &str) -> Option<Input> {
    let mut p = P { b: s.as_bytes(), i: 0 };
    let mut out = Input::default();
    p.ws();
    p.eat(b'{')?;
    p.ws();
    if p.peek()? == b'}' {
        return Some(out);
    }
    loop {
        p.ws();
        let key = p.string()?;
        p.ws();
        p.eat(b':')?;
        p.ws();
        match key.as_str() {
            "last_assistant_message" if p.peek()? == b'"' => out.last_assistant_message = Some(p.string()?),
            "stop_hook_active" if matches!(p.peek()?, b't' | b'f') => {
                out.stop_hook_active = p.peek()? == b't';
                p.value(0)?;
            }
            _ => p.value(0)?,
        }
        p.ws();
        match p.next()? {
            b',' => continue,
            b'}' => return Some(out),
            _ => return None,
        }
    }
}

struct P<'a> {
    b: &'a [u8],
    i: usize,
}

impl P<'_> {
    fn peek(&self) -> Option<u8> {
        self.b.get(self.i).copied()
    }
    fn next(&mut self) -> Option<u8> {
        let c = self.peek()?;
        self.i += 1;
        Some(c)
    }
    fn eat(&mut self, c: u8) -> Option<()> {
        (self.next()? == c).then_some(())
    }
    fn ws(&mut self) {
        while matches!(self.peek(), Some(b' ' | b'\t' | b'\n' | b'\r')) {
            self.i += 1;
        }
    }
    fn lit(&mut self, w: &[u8]) -> Option<()> {
        self.b.get(self.i..self.i + w.len()).filter(|s| *s == w)?;
        self.i += w.len();
        Some(())
    }
    fn value(&mut self, depth: usize) -> Option<()> {
        if depth > 256 {
            return None;
        }
        self.ws();
        match self.peek()? {
            b'"' => self.string().map(|_| ()),
            b't' => self.lit(b"true"),
            b'f' => self.lit(b"false"),
            b'n' => self.lit(b"null"),
            b'{' | b'[' => {
                let close = if self.next()? == b'{' { b'}' } else { b']' };
                self.ws();
                if self.peek()? == close {
                    self.i += 1;
                    return Some(());
                }
                loop {
                    self.ws();
                    if close == b'}' {
                        self.string()?;
                        self.ws();
                        self.eat(b':')?;
                    }
                    self.value(depth + 1)?;
                    self.ws();
                    match self.next()? {
                        b',' => continue,
                        c if c == close => return Some(()),
                        _ => return None,
                    }
                }
            }
            b'-' | b'0'..=b'9' => {
                let a = self.i;
                while matches!(self.peek(), Some(b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9')) {
                    self.i += 1;
                }
                (self.i > a).then_some(())
            }
            _ => None,
        }
    }
    fn hex4(&mut self) -> Option<u32> {
        let s = std::str::from_utf8(self.b.get(self.i..self.i + 4)?).ok()?;
        self.i += 4;
        u32::from_str_radix(s, 16).ok()
    }
    fn string(&mut self) -> Option<String> {
        self.eat(b'"')?;
        let mut out = Vec::new();
        loop {
            match self.next()? {
                b'"' => return String::from_utf8(out).ok(),
                b'\\' => {
                    let ch = match self.next()? {
                        b'"' => '"',
                        b'\\' => '\\',
                        b'/' => '/',
                        b'b' => '\u{8}',
                        b'f' => '\u{c}',
                        b'n' => '\n',
                        b'r' => '\r',
                        b't' => '\t',
                        b'u' => {
                            let hi = self.hex4()?;
                            let cp = if (0xD800..0xDC00).contains(&hi) && self.lit(b"\\u").is_some() {
                                let lo = self.hex4()?;
                                if !(0xDC00..0xE000).contains(&lo) {
                                    return None;
                                }
                                0x10000 + ((hi - 0xD800) << 10) + (lo - 0xDC00)
                            } else {
                                hi
                            };
                            char::from_u32(cp).unwrap_or('\u{FFFD}')
                        }
                        _ => return None,
                    };
                    let mut buf = [0u8; 4];
                    out.extend_from_slice(ch.encode_utf8(&mut buf).as_bytes());
                }
                c => out.push(c),
            }
        }
    }
}
