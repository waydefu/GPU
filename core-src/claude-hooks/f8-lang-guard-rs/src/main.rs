//! Claude Code language guard: replies to the user must be in Traditional Chinese (global rule, user
//! decision 2026-12-09). One binary, four hook events, selected by the first argument:
//!
//! - (none)      Stop: Japanese / Korean / other-script / mostly-English / Simplified reply -> exit 2 + reason.
//!               `stop_hook_active` exits 0, so the hook never blocks twice in a row.
//! - `--batch`   PostToolBatch: last main-chain assistant text of the current turn (transcript tail, max
//!               256 KiB) is classified; if not ok, inject additionalContext once per flagged text.
//! - `--prompt`  UserPromptSubmit: prompts carrying another agent's report get a reminder; other short
//!               prompts (30 chars or fewer) get fixed hints for the user's short phrases (`phrase_hints`).
//! - `--compact` SessionStart: inject the reminder when the input's `source` is `compact`.
//!
//! Hooks also fire inside subagents with the main session's session_id and transcript_path; any input with a
//! non-empty string `agent_id` exits 0 silently in every mode (no output, no state write).
//! Every error, unreadable input or bug (catch_unwind, silent panic hook) exits 0 with no stdout or stderr.
//!
//! Thresholds (../lang-scan.py over 5217 replies since 2026-12-01): of 816 replies with 15+ English words and
//! some Han, the 16 with Han/words below 1.0 were all really English, and real Chinese replies sat at 5.7+
//! from the 5th percentile up. Two replies had 1-2 kana; none had 3+ distinct simplified-only characters.
use std::io::{Read, Seek, SeekFrom, Write};

const MIN_WORDS: usize = 15;
const MIN_KANA: usize = 5;
const MIN_HANGUL: usize = 5;
const MIN_SIMPLIFIED: usize = 3;
const MIN_FOREIGN: usize = 20;
const MAX_INPUT: u64 = 16 << 20;
const MAX_TAIL: u64 = 256 << 10;
const SIMPLIFIED: &str = "们这时说对没为会过还进现开关问题发应该动实样经种间见长当学么机无与业东两从来个国将点门电话边让请认识读写钱给习书车语变换显终结录设计护报检测试验证图库网页码输错误仅则须确类项";
const AGENT_MARKERS: [&str; 4] = ["<task-notification>", "[Subagent hand-back]", "<agent-message", "<cross-session-message"];

fn main() {
    std::panic::set_hook(Box::new(|_| {}));
    let code = std::panic::catch_unwind(run).unwrap_or(0);
    std::process::exit(code);
}

fn run() -> i32 {
    match std::env::args().nth(1).as_deref() {
        None => stop(),
        Some("--batch") => { batch(); 0 }
        Some("--prompt") => { prompt(); 0 }
        Some("--compact") => { compact(); 0 }
        Some(_) => 0,
    }
}

/// The hook input, or None when unreadable or when the hook runs inside a subagent (non-empty `agent_id`).
fn read_stdin_json() -> Option<J> {
    let mut raw = String::new();
    std::io::stdin().take(MAX_INPUT).read_to_string(&mut raw).ok()?;
    let input = parse(&raw)?;
    match input.get("agent_id").and_then(J::str) {
        Some(a) if !a.is_empty() => None,
        _ => Some(input),
    }
}

fn compact() -> Option<()> {
    if read_stdin_json()?.get("source")?.str()? == "compact" {
        emit("SessionStart", "f8-lang-guard：對話剛剛被壓縮。即使摘要、系統文字與工具輸出是英文，回覆使用者仍一律用繁體中文（台灣用語），用白話說明。");
    }
    Some(())
}

fn emit(event: &str, text: &str) {
    let line = format!("{{\"hookSpecificOutput\":{{\"hookEventName\":\"{}\",\"additionalContext\":\"{}\"}}}}\n", esc(event), esc(text));
    let mut out = std::io::stdout().lock();
    let _ = out.write_all(line.as_bytes());
    let _ = out.flush();
}

fn esc(s: &str) -> String {
    let mut o = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o
}

fn stop() -> i32 {
    let Some(input) = read_stdin_json() else { return 0 };
    if !matches!(input, J::O(_)) || input.get("stop_hook_active").and_then(J::boolean) == Some(true) {
        return 0;
    }
    let Some(msg) = input.get("last_assistant_message").and_then(J::str) else { return 0 };
    let cause = match classify(msg) {
        Class::Ok => return 0,
        Class::Japanese(n) => format!("這則回覆是日文（假名 {n} 個）"),
        Class::Korean(n) => format!("這則回覆是韓文（諺文 {n} 個）"),
        Class::Foreign(n) => format!("這則回覆是其他外語（外文字母 {n} 個）"),
        Class::English { words, han } => format!("這則回覆以英文為主（英文詞 {words} 個、漢字 {han} 個）"),
        Class::Simplified(s) => format!("這則回覆含簡體字（{s}）"),
    };
    eprintln!(
        "f8-lang-guard：{cause}。全域規則要求回覆使用者一律用繁體中文（台灣用語）。\
         請用繁體中文（台灣用語）把整則回覆重寫一次，內容不變；file:line、指令、路徑、識別符與程式碼保持原文。\
         若使用者明確要的就是這種語言或機器可讀的輸出（英文信件、JSON），把同一則回覆原樣再送一次即可。"
    );
    2
}

#[derive(Debug, PartialEq)]
enum Class { Ok, Japanese(usize), Korean(usize), Foreign(usize), English { words: usize, han: usize }, Simplified(String) }

impl Class {
    fn cause(&self) -> &'static str {
        match self {
            Class::Ok => "",
            Class::Japanese(_) => "日文",
            Class::Korean(_) => "韓文",
            Class::Foreign(_) => "其他外語",
            Class::English { .. } => "以英文為主",
            Class::Simplified(_) => "含簡體字",
        }
    }
}

/// The reply's own prose (outside quotes) is classified; but when it has no Han at all and the `>` quote
/// lines hold MIN_WORDS+ English words, the quoted prose is classified instead (an all-quote English reply).
fn classify(text: &str) -> Class {
    let (own, quoted) = strip(text);
    if !own.chars().any(is_han) && count_words(&quoted) >= MIN_WORDS {
        classify_prose(&quoted)
    } else {
        classify_prose(&own)
    }
}

fn classify_prose(prose: &str) -> Class {
    let (mut han, mut kana, mut hangul, mut foreign) = (0, 0, 0, 0);
    let mut simp = String::new();
    for c in prose.chars() {
        if is_han(c) {
            han += 1;
            if SIMPLIFIED.contains(c) && !simp.contains(c) { simp.push(c); }
        } else if is_kana(c) {
            if c != '\u{30FB}' && c != '\u{30FC}' { kana += 1; }
        } else if ('\u{AC00}'..='\u{D7AF}').contains(&c) {
            hangul += 1;
        } else if is_foreign(c) {
            foreign += 1;
        }
    }
    let words = count_words(prose);
    if kana >= MIN_KANA { Class::Japanese(kana) }
    else if hangul >= MIN_HANGUL { Class::Korean(hangul) }
    else if foreign >= MIN_FOREIGN && foreign > han { Class::Foreign(foreign) }
    else if words >= MIN_WORDS && han < words { Class::English { words, han } }
    else if simp.chars().count() >= MIN_SIMPLIFIED { Class::Simplified(simp) }
    else { Class::Ok }
}

fn is_han(c: char) -> bool {
    matches!(c, '\u{3400}'..='\u{4DBF}' | '\u{4E00}'..='\u{9FFF}' | '\u{F900}'..='\u{FAFF}' | '\u{20000}'..='\u{2FA1F}')
}

/// Hiragana, katakana (incl. U+30FB/U+30FC, which the kana count skips) and halfwidth katakana.
fn is_kana(c: char) -> bool {
    matches!(c, '\u{3040}'..='\u{30FF}' | '\u{FF66}'..='\u{FF9F}')
}

/// A non-ASCII letter of some other script: not Han, kana, Hangul, Bopomofo, fullwidth forms, nor the CJK
/// letter-like symbols (U+3000-303F such as 々〇, radicals, Roman numerals, CJK extensions past U+2FA1F).
fn is_foreign(c: char) -> bool {
    !c.is_ascii() && c.is_alphabetic() && !is_han(c) && !is_kana(c) && !matches!(c,
        '\u{1100}'..='\u{11FF}' | '\u{3130}'..='\u{318F}' | '\u{A960}'..='\u{A97F}' | '\u{AC00}'..='\u{D7FF}'
        | '\u{3100}'..='\u{312F}' | '\u{31A0}'..='\u{31BF}' | '\u{31F0}'..='\u{31FF}' | '\u{FF00}'..='\u{FFEF}'
        | '\u{3000}'..='\u{303F}' | '\u{2E80}'..='\u{2FDF}' | '\u{2160}'..='\u{218F}' | '\u{30000}'..='\u{3FFFF}')
}

/// Returns (own prose, quoted prose). Fenced code blocks (``` or ~~~) are dropped; an opening fence with no
/// closing fence drops only its own line. `>` quote lines go to the quoted prose. In both, inline `code`
/// (a lone unpaired backtick strips nothing), http(s) URLs and `(http…)` / `<http…>` link targets are dropped.
fn strip(text: &str) -> (String, String) {
    let lines: Vec<&str> = text.split('\n').collect();
    let (mut own, mut quoted) = (String::with_capacity(text.len()), String::new());
    let mut i = 0;
    while i < lines.len() {
        let line = lines[i];
        let t = line.trim_start();
        i += 1;
        if t.starts_with("```") || t.starts_with("~~~") {
            let f = &t[..3];
            if let Some(k) = lines[i..].iter().position(|l| l.trim_start().starts_with(f)) {
                i += k + 1;
            }
            continue;
        }
        if t.starts_with('>') {
            inline(t.trim_start_matches(|c: char| c == '>' || c.is_whitespace()), &mut quoted);
        } else {
            inline(line, &mut own);
        }
    }
    (own, quoted)
}

fn inline(line: &str, out: &mut String) {
    let parts: Vec<&str> = line.split('`').collect();
    let n = parts.len();
    for (i, part) in parts.iter().enumerate() {
        if i % 2 == 0 || (n % 2 == 0 && i == n - 1) {
            out.push_str(&drop_urls(part));
        }
        out.push(' ');
    }
    out.push('\n');
}

fn drop_urls(s: &str) -> String {
    drop_link_targets(s)
        .split_inclusive(char::is_whitespace)
        .filter(|w| !(w.starts_with("http://") || w.starts_with("https://")))
        .collect()
}

/// Drop `(http(s)://…)` and `<http(s)://…>`: from the bracket up to its closing bracket or whitespace.
fn drop_link_targets(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut rest = s;
    loop {
        let b = rest.as_bytes();
        let hit = rest.match_indices("http").map(|(i, _)| i).find(|&i| {
            i > 0 && matches!(b[i - 1], b'(' | b'<') && (rest[i + 4..].starts_with("://") || rest[i + 4..].starts_with("s://"))
        });
        let Some(h) = hit else { break };
        let close = if b[h - 1] == b'(' { ')' } else { '>' };
        out.push_str(&rest[..h - 1]);
        let after = &rest[h..];
        let end = after.find(|c: char| c.is_whitespace() || c == close).unwrap_or(after.len());
        rest = &after[end..];
        if rest.starts_with(close) {
            rest = &rest[1..];
        }
    }
    out.push_str(rest);
    out
}

/// Runs of 2+ ASCII letters not touching a letter, digit, `_` or `/` on either side, nor a `.` or `-` that
/// joins them to a letter or digit on its far side, so paths, identifiers and file names (`a.py`, `f8-ship`)
/// do not count but a sentence-ending word (`Merged.`) does (same rule as lang-scan.py).
fn count_words(s: &str) -> usize {
    let c: Vec<char> = s.chars().collect();
    let hard = |ch: char| ch.is_alphanumeric() || matches!(ch, '_' | '/');
    let soft = |ch: char| matches!(ch, '.' | '-');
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
        let before = a > 0 && (hard(c[a - 1]) || (soft(c[a - 1]) && a > 1 && c[a - 2].is_alphanumeric()));
        let after = i < c.len() && (hard(c[i]) || (soft(c[i]) && i + 1 < c.len() && c[i + 1].is_alphanumeric()));
        if i - a >= 2 && !before && !after {
            n += 1;
        }
    }
    n
}

fn batch() -> Option<()> {
    let input = read_stdin_json()?;
    let sid = input.get("session_id")?.str()?;
    if sid.is_empty() || !sid.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-') {
        return None;
    }
    let text = last_assistant_text(input.get("transcript_path")?.str()?)?;
    let class = classify(&text);
    if class == Class::Ok { return None; }
    let dir = match std::env::var_os("F8_LANG_GUARD_STATE") {
        Some(d) if !d.is_empty() => std::path::PathBuf::from(d),
        _ => std::path::PathBuf::from(std::env::var_os("HOME")?).join(".local/state/f8-lang-guard"),
    };
    let file = dir.join(sid);
    let hash = format!("{:016x}", fnv1a(text.as_bytes()));
    if std::fs::read_to_string(&file).map(|s| s.trim() == hash).unwrap_or(false) { return None; }
    std::fs::create_dir_all(&dir).ok()?;
    std::fs::write(&file, format!("{hash}\n")).ok()?;   // no state -> no output (avoids repeating every batch)
    emit("PostToolBatch", &format!(
        "f8-lang-guard：你上一則給使用者的訊息不是繁體中文（{}）。接下來每一則給使用者的訊息都必須用繁體中文（台灣用語）；\
         請先用一句繁體中文重述上一則訊息的重點。", class.cause()));
    Some(())
}

fn fnv1a(b: &[u8]) -> u64 {
    b.iter().fold(0xcbf29ce484222325, |h, &x| (h ^ x as u64).wrapping_mul(0x100000001b3))
}

fn last_assistant_text(path: &str) -> Option<String> {
    let mut f = std::fs::File::open(path).ok()?;
    let len = f.metadata().ok()?.len();
    let start = len.saturating_sub(MAX_TAIL);
    f.seek(SeekFrom::Start(start)).ok()?;
    let mut buf = Vec::new();
    f.take(MAX_TAIL).read_to_end(&mut buf).ok()?;
    let mut tail = &buf[..];
    if start > 0 {
        let nl = tail.iter().position(|&b| b == b'\n')?;
        tail = &tail[nl + 1..];
    }
    for line in tail.split(|&b| b == b'\n').rev() {
        let Ok(line) = std::str::from_utf8(line) else { continue };
        if line.trim().is_empty() { continue; }
        let Some(d) = parse(line) else { continue };
        if d.get("isSidechain").and_then(J::boolean) == Some(true) { continue; }
        let content = d.get("message").and_then(|m| m.get("content"));
        match d.get("type").and_then(J::str) {
            // a prompt (string, or blocks with no tool_result) ends the turn; isMeta entries are passed over
            Some("user") if d.get("isMeta").and_then(J::boolean) != Some(true) && is_prompt(content) => return None,
            Some("assistant") => {
                let Some(J::A(blocks)) = content else { continue };
                let text: Vec<&str> = blocks.iter()
                    .filter(|b| b.get("type").and_then(J::str) == Some("text"))
                    .filter_map(|b| b.get("text").and_then(J::str))
                    .filter(|t| !t.trim().is_empty())
                    .collect();
                if !text.is_empty() { return Some(text.join("\n")); }
            }
            _ => {}
        }
    }
    None
}

fn is_prompt(content: Option<&J>) -> bool {
    match content {
        Some(J::S(_)) => true,
        Some(J::A(blocks)) => !blocks.iter().any(|b| b.get("type").and_then(J::str) == Some("tool_result")),
        _ => false,
    }
}

fn prompt() -> Option<()> {
    let input = read_stdin_json()?;
    let p = input.get("prompt")?.str()?;
    if AGENT_MARKERS.iter().any(|m| p.contains(m)) {
        emit("UserPromptSubmit", "f8-lang-guard：上面的內容是另一個代理的回報，可能是其他語言。回覆使用者仍一律用繁體中文（台灣用語），用白話說明。");
    } else {
        let hints = phrase_hints(p);
        if !hints.is_empty() {
            emit("UserPromptSubmit", &format!("f8-lang-guard：{}", hints.join(" ")));
        }
    }
    Some(())
}

/// Characters dropped before matching a short prompt (besides whitespace).
const PROMPT_PUNCT: &str = "？?！!。，,.~～、：:；;…\"'「」『』“”‘’";

/// Fixed hint texts for the user's short phrases (the user's table of 2026-12-10, tightened after calibration
/// on 1280 real prompts: precision over coverage, so when in doubt a rule does not fire). At most two hints,
/// in rule order, rule 20 checked first. The prompt itself is never echoed.
fn phrase_hints(raw: &str) -> Vec<&'static str> {
    let t = raw.trim();
    if t.starts_with('<') || t.starts_with('/') {
        return Vec::new();
    }
    let s: String = t.chars().filter(|c| !c.is_whitespace() && !PROMPT_PUNCT.contains(*c)).collect();
    let n = s.chars().count();
    if n == 0 || n > 30 {
        return Vec::new();
    }
    let has = |w: &[&str]| w.iter().any(|x| s.contains(x));
    let is = |w: &[&str]| w.contains(&s.as_str());
    let question = raw.contains('嗎') || raw.contains('？') || raw.contains('?');
    let sl = s.to_ascii_lowercase();
    let rule7 = has(&["還有什麼", "還有啥", "還有嗎", "只有這些", "就這些"]);
    let rules: [(bool, &'static str); 19] = [
        // 20
        (is(&["中文", "用中文", "說中文", "請用中文", "繁中", "繁體中文", "用繁中"]),
         "回覆語言：把上一則用繁體中文（台灣用語）重寫，之後都用繁體中文。"),
        // 1
        (n <= 12 && !rule7 && (s == "啥" || has(&["是啥", "啥意思", "啥東西", "這啥", "那啥", "啥是", "啥叫"])),
         "「啥」＝要快速建立認知：用一兩句白話說它是什麼、對使用者代表什麼；術語要解釋。"),
        (s.starts_with("所以"), "「所以」＝提煉結論與實際意義，不重講過程。"),
        (has(&["為啥", "為什麼", "為何"]), "「為啥」＝解釋根因：機制、因果與證據。"),
        (n <= 12 && s.contains("具體"), "「具體」＝給數據、細節與實際影響。"),
        (has(&["你確定", "確定嗎", "真的嗎"]), "「你確定」＝重新驗證（實際再查或再跑一次），不要重複保證。"),
        (s.contains("細查"), "「細查」＝提高研究深度與證據品質：查官方資料或實測，標明來源。"),
        (rule7, "「還有什麼」＝主動檢查遺漏與替代方案，並列出沒檢查的範圍。"),
        (has(&["沒懂", "不懂"]), "「沒懂」＝換一種解釋：重新拆解、降低抽象、換例子，不重複原本的說法。"),
        (s.contains("言簡意賅"), "「言簡意賅」＝壓縮文字，但不刪必要資訊。"),
        // 10
        (has(&["完整列", "列完整", "完整清單", "全部列出"]), "「完整列出」＝保留全部重要項目與既有決策，不省略。"),
        // 11: the sentence must end with the order
        (!question && ["直接做", "直接做吧", "直接做即可"].iter().any(|x| s.ends_with(x))
            && !has(&["不要", "不准", "不許", "不能", "不可", "不用直接", "禁止", "勿", "別", "誰", "你", "為", "怎", "我", "應該", "當初"]),
         "「直接做」＝在已授權的範圍內直接執行，不再確認；既有關卡照舊。"),
        // 12
        (n <= 12 && (has(&["白話", "簡單說", "簡單講", "簡單解釋", "說人話"]) || (s.contains("簡單") && s.contains("一點"))
            || s == "解釋" || (s.starts_with("解釋") && n <= 6)),
         "要白話：用清楚自然的白話重講，先講直觀概念，術語都解釋，換例子，不重複原本的說法。"),
        // 13
        (n <= 10 && has(&["進度", "現況", "待辦", "下一步"]) && !has(&["繼續", "然後", "做其他", "去做"]),
         "要狀態：給清楚明瞭的狀態清單，每項只標「已規劃／已實作／已測試／已部署／已驗收」其中之一，再列阻塞與下一步。"),
        // 14: the whole sentence must have a "done" shape
        (n <= 12 && !question && shape14(&sl), "使用者已完成他那一步：接著做下一步，不必再問他做了沒；既有關卡照舊。"),
        // 15: the whole sentence must have the "merge when green" shape
        (!question && shape15(&sl), "使用者授權：所指的 PR 檢查通過後經 f8-ship 合併；審查與其他關卡照舊。"),
        // 16
        ((3..=10).contains(&n) && s.ends_with('是')
            && !has(&["都是", "就是", "還是", "不是", "也是", "才是", "只是", "算是"])
            && (t.ends_with('？') || t.ends_with('?') || n <= 6),
         "「…是」＝先用一句話直接給答案，再補理由。"),
        (is(&["先不用", "不用了", "不用", "先不要", "維持現狀"]), "這項不做：記下這個決定，之後不再提。"),
        // 18: the sentence must end with the order to stop (a question or a sentence that goes on is not one)
        (n <= 12 && !question && ["收工", "收工交接", "收工吧"].iter().any(|x| s.ends_with(x))
            && !has(&["不", "別", "沒", "誰", "已", "為", "怎", "可", "明天", "晚點", "等", "快", "這麼", "待會", "稍後", "之後",
                     "晚上", "改天"]),
         if has(&["全部", "整個", "交接"]) || sl.contains("handoff") {
            "全部收工：清理（暫存檔、背景工作、用完的工作目錄）、把狀態寫進交接文件、停止派新工作、回報未完成項。"
        } else {
            "收工：清理本輪開的暫存檔、背景工作與用完的工作目錄，回報未完成項。看不出是整個會話還是只有這一輪時，當成只有這一輪；整個會話收工才寫交接文件並停止派工。"
        }),
    ];
    rules.iter().filter(|r| r.0).map(|r| r.1).take(2).collect()
}

/// Strings that make the middle of a "已… 截" sentence doubtful (who did it, negation, unfinished, failed).
const NOT_DONE: [&str; 18] = ["你", "誰", "他", "它", "不", "沒", "快", "等", "應該", "可能", "好像", "失敗", "開始", "但", "還是", "才",
                              "別", "錯"];

/// Rule 14 shape (ASCII-lowercased normalised text): 好了 / noun+V+好了 / 已… exactly / 已H + O + 截….
fn shape14(s: &str) -> bool {
    let clean = |x: &str| x.chars().count() <= 6 && !NOT_DONE.iter().any(|w| x.contains(w));
    if ["好了", "開了", "點了", "按了", "登了", "裝了"].contains(&s) {
        return true;
    }
    if let Some(head) = s.strip_suffix("好了") {
        let verbs = ["開", "登", "裝", "弄", "連", "點", "設", "修", "按", "做", "改", "配對", "重開"];
        // X is empty or a device noun: "…好了" after anything else is often a suggestion (那就重開好了)
        let nouns = ["", "無線偵錯", "usb偵錯", "偵錯", "配對", "權限", "開發者選項", "wifi", "藍牙", "熱點", "vpn", "帳號", "app",
                     "瀏覽器", "終端機", "手機", "電腦"];
        if verbs.iter().any(|v| head.strip_suffix(v).is_some_and(|x| nouns.contains(&x))) {
            return true;
        }
    }
    if ["已登入", "已點", "已點開", "已點了", "已開", "已開啟", "已打開", "已展開", "已按", "已按了", "已裝", "已裝好", "已安裝",
        "已連", "已連上", "已連線", "已重開", "已授權", "已信任", "已同意", "已允許", "已配對", "已切", "已切回", "已切換", "已選",
        "已關", "已關閉"].contains(&s) {
        return true;
    }
    let heads = ["已登入", "已點", "已開", "已展開", "已按", "已切", "已選", "已連", "已重開", "已裝", "已關"];
    let tails = ["截", "截圖", "你截", "你截看看", "你看", "你看看"];
    heads.iter().any(|h| s.strip_prefix(h).is_some_and(|rest| {
        tails.iter().any(|t| rest.strip_suffix(t).is_some_and(|o| clean(o)))
    }))
}

/// Rule 15 shape (lowercased normalised text): the whole text is P + C + M + T (P, M, T optional).
fn shape15(s: &str) -> bool {
    let core = ["綠就合", "綠了就合", "綠燈就合", "綠的都合", "綠了都合", "綠後合", "綠就併", "綠了就併"];
    let tails = ["", "刪除", "刪", "刪分支", "同步", "刪除同步", "同步刪除", "然後刪", "然後刪除", "然後同步", "簡單回報成果",
                 "簡單回報", "回報成果", "然後回報"];
    let after_prefix = |rest: &str| core.iter().any(|c| rest.strip_prefix(c).is_some_and(|r| {
        let ok = |r: &str| tails.contains(&r);
        ok(r) || (c.ends_with('合') && r.strip_prefix('併').is_some_and(ok))
    }));
    if after_prefix(s) {
        return true;
    }
    let words = ["推上", "推", "好", "好的", "可以", "可", "行", "ok", "嗯", "那"];
    if words.iter().any(|p| s.strip_prefix(p).is_some_and(after_prefix)) {
        return true;
    }
    // `#` or `pr` followed by digits
    ["#", "pr"].iter().any(|p| s.strip_prefix(p).is_some_and(|r| {
        let d = r.len() - r.trim_start_matches(|c: char| c.is_ascii_digit()).len();
        d > 0 && after_prefix(&r[d..])
    }))
}

// ---- minimal JSON: a generic value parser (depth-limited) with field lookup ----

enum J {
    Null,
    Bool(bool),
    Num,
    S(String),
    A(Vec<J>),
    O(Vec<(String, J)>),
}

impl J {
    fn get(&self, key: &str) -> Option<&J> {
        match self {
            J::O(kv) => kv.iter().find(|(k, _)| k == key).map(|(_, v)| v),
            _ => None,
        }
    }
    fn str(&self) -> Option<&str> {
        match self {
            J::S(s) => Some(s),
            _ => None,
        }
    }
    fn boolean(&self) -> Option<bool> {
        match self {
            J::Bool(b) => Some(*b),
            _ => None,
        }
    }
}

/// One complete JSON value with nothing but whitespace after it.
fn parse(s: &str) -> Option<J> {
    let mut p = P { b: s.as_bytes(), i: 0 };
    let v = p.value(0)?;
    p.ws();
    (p.i == p.b.len()).then_some(v)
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
    fn value(&mut self, depth: usize) -> Option<J> {
        if depth > 256 {
            return None;
        }
        self.ws();
        match self.peek()? {
            b'"' => self.string().map(J::S),
            b't' => self.lit(b"true").map(|_| J::Bool(true)),
            b'f' => self.lit(b"false").map(|_| J::Bool(false)),
            b'n' => self.lit(b"null").map(|_| J::Null),
            b'{' | b'[' => {
                let obj = self.next()? == b'{';
                let close = if obj { b'}' } else { b']' };
                let (mut kv, mut arr) = (Vec::new(), Vec::new());
                self.ws();
                if self.peek()? == close {
                    self.i += 1;
                } else {
                    loop {
                        self.ws();
                        if obj {
                            let k = self.string()?;
                            self.ws();
                            self.eat(b':')?;
                            kv.push((k, self.value(depth + 1)?));
                        } else {
                            arr.push(self.value(depth + 1)?);
                        }
                        self.ws();
                        match self.next()? {
                            b',' => continue,
                            c if c == close => break,
                            _ => return None,
                        }
                    }
                }
                Some(if obj { J::O(kv) } else { J::A(arr) })
            }
            b'-' | b'0'..=b'9' => {
                let a = self.i;
                while matches!(self.peek(), Some(b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9')) {
                    self.i += 1;
                }
                (self.i > a).then_some(J::Num)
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
