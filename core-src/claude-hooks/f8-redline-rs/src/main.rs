//! Rust port of /root/.claude/hooks/f8-redline.py (Claude Code PreToolUse hook).
//! Spec = byte-identical stdout and exit code to `python3 -I f8-redline.py` for every stdin;
//! rules, quirks and reason strings are copied, not improved. Comments explain where a
//! Python semantic had to be reproduced by hand (re `$`, `\w`, `\b`, backreference, shlex).

mod pyclass;
mod pyjson;

use pyjson::{dict_get, pyclass_has, J};
use std::collections::{HashMap, HashSet, VecDeque};
use std::rc::Rc;
use std::io::{Read, Write};

// ---------- CPython character predicates (tables dumped from CPython) ----------
fn is_word(c: char) -> bool {
    if c.is_ascii() {
        c.is_ascii_alphanumeric() || c == '_'
    } else {
        pyclass_has(pyclass::WORD, c)
    }
}
fn is_space(c: char) -> bool {
    pyclass_has(pyclass::SPACE, c)
}
fn decimal_value(c: char) -> Option<u32> {
    let x = c as u32;
    let k = pyclass::DECIMAL.partition_point(|&(_, hi, _)| hi < x);
    pyclass::DECIMAL.get(k).filter(|&&(lo, _, _)| lo <= x).map(|&(lo, _, v)| v + (x - lo))
}
fn is_decimal(c: char) -> bool {
    decimal_value(c).is_some()
}
/// `str.isdigit()`
fn py_isdigit(s: &str) -> bool {
    !s.is_empty() && s.chars().all(|c| pyclass_has(pyclass::DIGIT, c))
}
/// `str.strip()`
fn py_strip(s: &str) -> &str {
    s.trim_matches(is_space)
}
/// `str.split()`
fn py_split(s: &str) -> Vec<String> {
    s.split(is_space).filter(|x| !x.is_empty()).map(String::from).collect()
}
/// `os.path.basename`
fn basename(s: &str) -> &str {
    &s[s.rfind('/').map_or(0, |i| i + 1)..]
}
fn starts_at(c: &[char], i: usize, w: &str) -> bool {
    let mut k = i;
    for x in w.chars() {
        if c.get(k) != Some(&x) {
            return false;
        }
        k += 1;
    }
    true
}
/// Python `$` without MULTILINE matches at the end or just before a final "\n".
fn strip_one_nl(s: &str) -> &str {
    s.strip_suffix('\n').unwrap_or(s)
}
fn dollar_at(s: &str, at: usize) -> bool {
    at == s.len() || (at + 1 == s.len() && s.as_bytes()[at] == b'\n')
}
/// Byte positions right after a `(^|/)`.
fn slash_starts(s: &str) -> impl Iterator<Item = usize> + '_ {
    (0..s.len()).filter(move |&i| i == 0 || s.as_bytes()[i - 1] == b'/')
}

// ---------- the module-level regexes, hand-matched ----------
const DIRS: [&str; 6] = ["usr/local/bin", "usr/bin", "$PREFIX/bin", "${PREFIX/bin", "$PREFIX}/bin", "${PREFIX}/bin"];

fn f8desk_tail(r: &str) -> bool {
    r.strip_prefix("f8desk").is_some_and(|t| t.chars().all(|c| is_word(c) || c == '-'))
}
/// `proot-fast/(out8|shard2)(/|$)`
fn proot_out(s: &str) -> bool {
    s.match_indices("proot-fast/").any(|(i, m)| {
        let r = i + m.len();
        ["out8", "shard2"].iter().any(|x| {
            s[r..].starts_with(x) && (dollar_at(s, r + x.len()) || s.as_bytes().get(r + x.len()) == Some(&b'/'))
        })
    })
}
/// FROZEN `(^|/)gate-a-a1(/|$)`
fn frozen_re(s: &str) -> bool {
    s.match_indices("gate-a-a1").any(|(i, m)| {
        let e = i + m.len();
        (i == 0 || s.as_bytes()[i - 1] == b'/') && (dollar_at(s, e) || s.as_bytes().get(e) == Some(&b'/'))
    })
}
/// EVID_PARENT `(^|/)evidence(/session)?/?$`
fn evid_parent(s: &str) -> bool {
    slash_starts(s).any(|i| {
        matches!(strip_one_nl(&s[i..]), "evidence" | "evidence/" | "evidence/session" | "evidence/session/")
    })
}
/// LIVE_PATH `proot-fast/(out8|shard2)(/|$)|(^|/)(DIRS)/(f8desk[\w-]*|f8-shard)$`
fn live_path(s: &str) -> bool {
    proot_out(s)
        || slash_starts(s).any(|i| {
            DIRS.iter().any(|d| {
                s[i..].strip_prefix(d).and_then(|r| r.strip_prefix('/')).is_some_and(|r| {
                    let r = strip_one_nl(r);
                    r == "f8-shard" || f8desk_tail(r)
                })
            })
        })
}
/// LIVE_DIR `(^|/)(DIRS)/?$|proot-fast/(out8|shard2)(/|$)`
fn live_dir(s: &str) -> bool {
    proot_out(s)
        || slash_starts(s).any(|i| {
            DIRS.iter().any(|d| s[i..].strip_prefix(d).is_some_and(|r| matches!(strip_one_nl(r), "" | "/")))
        })
}
/// LIVE_NAME `^(f8desk[\w-]*|f8-shard|proot-fast8|shard-daemon\.sh)$` (re.match)
fn live_name(s: &str) -> bool {
    let r = strip_one_nl(s);
    matches!(r, "f8-shard" | "proot-fast8" | "shard-daemon.sh") || f8desk_tail(r)
}
/// STABLE `(^|[^\w.])com\.termux\.x11($|[^\w.])`
fn stable(s: &str) -> bool {
    let ok = |c: Option<char>| c.is_none_or(|c| !(is_word(c) || c == '.'));
    s.match_indices("com.termux.x11")
        .any(|(i, m)| ok(s[..i].chars().next_back()) && ok(s[i + m.len()..].chars().next()))
}
/// P5037 `(^|[^0-9])5037($|[^0-9])`
fn p5037(s: &str) -> bool {
    let b = s.as_bytes();
    s.match_indices("5037").any(|(i, _)| {
        (i == 0 || !b[i - 1].is_ascii_digit()) && b.get(i + 4).is_none_or(|x| !x.is_ascii_digit())
    })
}
/// GLOB.sub('', t) with GLOB `\{[^}]*\}|[*?\[\]]`
fn glob_sub(t: &str) -> String {
    let mut out = String::with_capacity(t.len());
    let mut it = t.char_indices();
    let mut no_close = false; // once no '}' follows, none follows later either (keeps it linear)
    while let Some((i, c)) = it.next() {
        match c {
            '{' if !no_close => match t[i + 1..].find('}') {
                Some(k) => {
                    let end = i + 1 + k;
                    while it.next().is_some_and(|(j, _)| j < end) {}
                }
                None => {
                    no_close = true;
                    out.push('{');
                }
            },
            '*' | '?' | '[' | ']' => {}
            _ => out.push(c),
        }
    }
    out
}
/// `evidence/session/[^/\s]*[*?\[{]`
fn evid_glob(t: &str) -> bool {
    t.match_indices("evidence/session/").any(|(i, m)| {
        t[i + m.len()..].chars().take_while(|&c| c != '/' && !is_space(c)).any(|c| matches!(c, '*' | '?' | '[' | '{'))
    })
}
fn fz(t: &str) -> bool {
    frozen_re(&glob_sub(t)) || evid_glob(t)
}
fn lv(t: &str) -> bool {
    live_path(&glob_sub(t))
}
/// `\b(pgrep|pidof|ps)\b` with Python's \w
fn proc_word(u: &str) -> bool {
    u.match_indices('p').any(|(i, _)| {
        u[..i].chars().next_back().is_none_or(|c| !is_word(c))
            && ["pgrep", "pidof", "ps"]
                .iter()
                .any(|w| u[i..].starts_with(w) && u[i + w.len()..].chars().next().is_none_or(|c| !is_word(c)))
    })
}
/// `re.match(r'^[A-Za-z_]\w*=', a)` then `a.split('=', 1)`
fn assign_split(a: &str) -> Option<(&str, &str)> {
    let mut it = a.char_indices();
    let (_, c0) = it.next()?;
    if !(c0.is_ascii_alphabetic() || c0 == '_') {
        return None;
    }
    for (i, c) in it {
        if c == '=' {
            return Some((&a[..i], &a[i + 1..]));
        }
        if !is_word(c) {
            return None;
        }
    }
    None
}
/// fullmatch `-[a-z]*c[a-z]*` / `-[a-zA-Z]*k[a-zA-Z]*`
fn dash_letters(a: &str, need: char, upper_ok: bool) -> bool {
    a.strip_prefix('-').is_some_and(|r| {
        r.contains(need) && r.chars().all(|c| c.is_ascii_lowercase() || (upper_ok && c.is_ascii_uppercase()))
    })
}
/// fullmatch `\$\{?(\w+)\}?` -> group(1)
fn var_ref_name(a: &str) -> Option<String> {
    let c: Vec<char> = a.chars().collect();
    if c.first() != Some(&'$') {
        return None;
    }
    let st = if c.get(1) == Some(&'{') { 2 } else { 1 };
    let mut j = st;
    while j < c.len() && is_word(c[j]) {
        j += 1;
    }
    if j == st {
        return None;
    }
    let name = c[st..j].iter().collect();
    if c.get(j) == Some(&'}') {
        j += 1;
    }
    (j == c.len()).then_some(name)
}
/// fullmatch `:1(\.\d+)?` (\d = Unicode decimal, as in Python)
fn colon_one(s: &str) -> bool {
    s.strip_prefix(":1")
        .is_some_and(|r| r.is_empty() || r.strip_prefix('.').is_some_and(|d| !d.is_empty() && d.chars().all(is_decimal)))
}
/// fullmatch `[\w.-]*:1(\.\d+)?`; the class has no ':', so the prefix ends at the first ':'
fn display_one(s: &str) -> bool {
    match s.find(':') {
        Some(p) => s[..p].chars().all(|c| is_word(c) || c == '.' || c == '-') && colon_one(&s[p..]),
        None => false,
    }
}

const R_STABLE: &str = "Stable com.termux.x11 is not touched without the user's pass; only read-only queries (dumpsys/pidof/logcat/pm list|path) are allowed. Experiments use com.waydefu.x11gpu.";
const R_DISP: &str = "Stable display :1 is not started, stopped or restarted from here without the user's pass (this session's default DISPLAY is :1). Experiments use DISPLAY=:3.";
const R_GPU: &str = "Stable display :1 takes GPU clients only with the user's pass (this session's default DISPLAY is :1). Pass DISPLAY=:3 for experiments, or DISPLAY= for a headless query.";
const R_SESSION: &str = "this ends the whole desktop session on the daily display :1 (closing one program is allowed).";
const R_KILL: &str = "no broad kill (pkill/killall/xargs kill/kill $(pgrep)/kill -1/fuser -k). Kill one exact pid and record pid+cmdline as construction.";
const R_ADB: &str = "adb/scrcpy must name the 5038 server (adb -P 5038 ...); bare adb auto-starts 5037, and 5037 is never touched.";
const R_FROZEN: &str = "evidence under gate-a-a1 is frozen: never rewritten, re-judged or re-run. Read-only commands only.";
const R_BIG: &str = "a variable expands past 64 KiB, too large to judge. Put the data in a file and pass the file name, or split the command.";
const R_WORK: &str = "the command is too large for the checks after the first reading to judge (more than 400000 characters to read, or a here-string or echo/printf output past 64 KiB fed to a shell). Put the data in a file and pass the file name, or split the command.";
/// characters extra_checks may read (texts it judges and the words they expand to)
const WORK_MAX: usize = 400000;
const R_TTY: &str = "an interactive shell (no command given) lets later stdin writes bypass this check; pass the command with -c or as arguments.";
const R_CD: &str = "this agent keeps the shell cwd across commands and its hook cannot see it: do not leave the shell inside frozen/live directories (end with `cd` back out, or use absolute paths).";
const R_ENV: &str = "this agent keeps shell variables across commands and its hook cannot see them later: do not put frozen/live paths in variables; write the path out in each command.";
const R_CODE: &str = "code tools (JS/Python REPLs) must not start processes: the guard cannot read those commands. Run shell commands through the shell tool instead.";
const R_CLIENT: &str = "unknown --client; expected codex, hermes or agy. The guard is not running: fix the hook config.";
const R_LIVE: &str = "this writes live proot-fast8/auto-shard/f8desk artifacts. Deployment goes only through core-src/f8-proot-fast/deploy (deploy-proot-candidate.sh, rollback-to-fast8.sh, release-files.sh).";
const R_REPO_DEL: &str = "deleting a GitHub repository cannot be undone.";
const R_PUBLIC: &str = "this makes code public (a public repo, gist or npm package, or a PR to termux/termux-x11); publishing something new is the user's decision.";
const R_DEL_ROOT: &str = "recursive delete of a root directory (/, home, /root/projects or a project in it, an agent config directory, a .git, Termux files/home/usr, shared storage). Delete the subdirectory you mean instead.";
const R_DISK: &str = "this writes a filesystem or raw data onto a block device.";
const R_GUARD: &str = "this deletes the redline guard or the f8 git hooks. Replacing the guard binary (cp/install/mv onto it) is allowed; removing them is not.";
const R_SCAN_OFF: &str = "this turns off or replaces the leak scan that runs before every push (F8_SHIP_SCAN, core.hooksPath, git push --no-verify or git config from the environment, or a write to the installed f8-ship, f8-prepush-scan or git hooks); a pushed secret cannot be recalled. If the scan stopped on a false positive, add a `SECRET <glob>` or `TOO_LARGE <glob>` line to .f8-prepush-allow on the pushed branch; the installed tools are updated by their install scripts.";
const R_GUARD_STATE: &str = "this deletes the directory that holds the redline guard's state (its decision log and the user's passes). Delete the subdirectory you mean instead.";
const ZH_GUARD_STATE: &str = "這條指令會刪掉守門程式的紀錄和你設的放行。";
const R_GUARD_EDIT: &str = "this edits the installed redline guard (~/.claude/hooks/bin/f8-redline*, ~/.claude/hooks/f8-redline.py) or turns it off in a Claude settings file (disableAllHooks, or dropping the f8-redline hook). The guard is installed by f8-redline-rs/install.sh; other settings edits are allowed.";
const ZH_GUARD_EDIT: &str = "這個修改會改掉或關掉守門程式本身。";
const R_PASS: &str = "only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); they can run f8-allow <sha> in their own terminal. If you were only editing or reading a file whose text mentions f8-allow or the pass directory, do it with the Edit or Write tool (or a script file) instead of inline interpreter code; no pass is needed for that.";
const EXT_MIN_MB: u64 = 4100; // an external agent CLI takes about 2.6 GB at cold start; F8_REDLINE_EXT_MIN_MB overrides
const CATASTROPHIC: &[&str] = &["stable", "display", "desktop-session", "frozen", "live-direct", "repo-delete", "make-public", "delete-root", "disk-device", "guard-delete", "mem-external", "guard-pass", "scan-off"];
const NEVER_PASS: &[&str] = &["frozen", "guard-pass"]; // no user pass overrides these
const NO_RULE: &[&str] = &["internal-error"]; // a rule pass never lifts these; a one-time sha pass can
const PASS_AHEAD: f64 = 86700.0; // 24 h 5 min: a pass further ahead than f8-allow ever writes is ignored
const RAW_DEV: &[&str] = &["block/", "sd", "mmcblk", "nvme"]; // copy/redirect destinations that are disks
const DISK_TOOLS: &[&str] = &["mke2fs", "mkswap", "wipefs", "blkdiscard"];
const STATE_REL: &str = "/.local/state/f8-redline"; // the guard's state directory under the home directory
const PASS_NAME: &str = "allow"; // the pass directory in it
// Python builds these from STATE_REL; a unit test checks they agree
const STATE_LIT: &[&str] = &["~/.local/state/f8-redline", "$HOME/.local/state/f8-redline", "${HOME}/.local/state/f8-redline"];
const STATE_RO: &[&str] = &[
    "ls", "cat", "head", "tail", "stat", "wc", "grep", "find", "jq", "test", "[", "[[", "echo", "printf", "sha256sum", "md5sum",
    "diff", "cmp", "file", "od", "xxd", "realpath", "readlink", "tree", "rg", "less", "more", "du",
];
const LAUNCHERS: &[&str] = &["watch", "strace", "ltrace", "flock", "proot-distro", "parallel", "script", "unbuffer"];
const FIND_RUN: &[&str] = &["-exec", "-execdir", "-ok", "-okdir"];
// interpreter -> (option letters after which the script is inline text, option letters that take a value)
const INTERP: &[(&str, &str, &str)] = &[
    ("perl", "eE", "IMm"), ("node", "ep", "r"), ("nodejs", "ep", "r"), ("ruby", "e", "Ir"), ("bun", "ep", "r"), ("lua", "e", "l"),
    ("php", "rBRE", "cdztSF"),
]; // deno: `deno eval TEXT` (see script_of)
const AWKS: &[&str] = &["awk", "gawk", "mawk", "nawk"];
const INTERP_LONG: &[(&str, u8)] = &[("--eval", 2), ("--print", 2), ("--require", 1), ("--import", 1), ("--rcfile", 1), ("--init-file", 1)];
const NO_RETRY: &str = " Do not retry: this is logged for the user to decide.";
const NO_RERUN: &str = " Do not run this command again as it is."; // guard-pass: the same edit may go through Edit/Write
// rule id -> sentence for the user (Python: ZH[id][1]; the short labels live there and in f8-allow)
const ZH: &[(&str, &str)] = &[
    ("repo-delete", "這條指令會刪除整個 GitHub 倉庫，刪了救不回來。"),
    ("make-public", "這條指令會把內容公開到網路上，公開後收不回來。"),
    ("delete-root", "這條指令會刪掉整個資料夾（專案、設定或 .git），刪了救不回來。"),
    ("disk-device", "這條指令會直接覆寫儲存裝置，上面的資料會全毀。"),
    ("guard-delete", "這條指令會刪掉守門程式本身。"),
    ("scan-off", "這條指令會關掉或換掉推送前的外洩掃描，金鑰可能跟著被推上網路，推出去就收不回來。"),
    ("live-direct", "這條指令會直接改寫正在使用的 proot-fast8、shard 或 f8desk，寫壞了整個工作環境會當掉。"),
    ("mem-external", "現在可用記憶體只有 {mb} MB（門檻 {thr} MB），再啟動外部代理程式（Hermes、AGY、Codex 或 Claude）可能讓系統把整個 Termux 關掉。"),
    ("desktop-session", "這條指令會結束日常桌面的工作階段，所有開著的程式都會關掉。"),
    ("stable", "這條指令會動到日常使用的桌面（Stable :1）；只有確定出事後桌面小工具能重開、或可以復原時才放行。"),
    ("display", "這條指令會動到日常使用的桌面（Stable :1）；只有確定出事後桌面小工具能重開、或可以復原時才放行。"),
    ("frozen", "這條指令會改動已凍結的證據，這是永不做的紅線。"),
    ("guard-pass", "代理不能替自己放行，放行只能由你執行。"),
];
// every rule id (Python: the keys of ZH; a unit test checks they agree)
const RULE_IDS: &[&str] = &[
    "repo-delete", "make-public", "delete-root", "disk-device", "guard-delete", "scan-off", "live-direct", "mem-external", "mem-floor",
    "kill", "desktop-session", "stable", "display", "gpu-client", "frozen", "guard-pass", "adb-port", "ship", "pgrep-loop",
    "regex-bomb", "heavy-direct", "cd-state", "env-state", "big-var", "tty", "code-tool", "internal-error", "unknown-client",
];
const NO_HINT: &str = "這一類不能放行。"; // the guard-pass hint when the agent's f8-allow names an id f8-allow refuses
const ZH_ASK: &str ="給使用者（請用繁體中文白話轉述；不要重試，也不要自己放行）：";
const ZH_ASK_PASS: &str = "給使用者（請用繁體中文白話轉述；不要原樣重跑，也不要自己放行）："; // guard-pass
const TERMUX: &str = "/data/data/com.termux/files";
const AGENT_DIRS: &[&str] = &[".claude", ".codex", ".gemini", ".hermes", ".serena", ".local"];
const BLOCK_DEV: &[&str] = &["block/", "sd", "hd", "vd", "xvd", "nvme", "mmcblk", "loop", "dm-", "md", "mapper/", "disk/", "mtd", "ram", "zram", "sr"];
const FIND_TESTS: &[&str] = &["-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex", "-newer", "-mtime", "-mmin", "-atime", "-amin", "-ctime", "-cmin", "-size", "-empty", "-user", "-group", "-perm", "-links", "-inum", "-samefile", "-lname", "-ilname"];
const R_SHIP: &str = "publish through f8-ship (f8-ship push | pr | merge): it scans for leaks, refuses force pushes and the default branch, and records merges that need review. Direct git push, gh pr merge, gh repo create --push gh alias set and gh api writes outside the governance allow-list (repo settings, branch protection, rulesets, labels, issues, PR reviews and comments, Actions config) are blocked. Delete merged branches with f8-ship too (f8-ship push --delete origin <branch>). In a gh api read keep $(...) off the line: x=$(...) first, then $x. A gh api write names its repository and path literally, without a variable.";
// rule 8 (was no-pgrep-wait.py) and rule 9 (was no-regex-bomb.py); Python: R_PGREP, R_REGEX
const R_PGREP: &str = "a while/until loop around `pgrep -f` matches its own command line and never exits. Run the command in the foreground with a timeout (f8-heavy ... with Bash timeout up to 600000), or run_in_background and wait for the completion notification, or Monitor the output file. Stop any background task you started before reporting.";
const R_REGEX: &str = "a regex repeat count of 1000 or more (like `{0,4000}`) makes grep/sed/awk use gigabytes of memory, and low memory gets all of Termux killed. Parse the file in Python instead (for JSONL: json.loads per line), or drop the upper bound (`*` instead of `{0,N}`).";
// gh api writes are allowed only on these governance endpoints and mutations (Python: GOV_REPO, GOV_ROOT, GOV_GQL)
const GOV_REPO: &[&str] = &["topics", "labels", "labels/*", "milestones", "milestones/*", "issues", "issues/*", "issues/*/comments", "issues/*/labels", "issues/*/labels/*", "issues/*/assignees", "issues/*/lock", "issues/*/reactions", "issues/comments/*", "issues/comments/*/reactions", "pulls", "pulls/*", "pulls/*/comments", "pulls/*/comments/*/replies", "pulls/*/reviews", "pulls/*/reviews/**", "pulls/*/requested_reviewers", "pulls/comments/*", "pulls/comments/*/reactions", "branches/*/protection", "branches/*/protection/**", "rulesets", "rulesets/*", "actions/**", "environments/**", "hooks", "hooks/**", "vulnerability-alerts", "automated-security-fixes", "private-vulnerability-reporting", "autolinks", "autolinks/*", "pages", "pages/**", "collaborators/*", "invitations/*", "properties/values", "subscription", "dependabot/**", "code-scanning/default-setup", "interaction-limits", "notifications", "forks", "generate"];
const GOV_ROOT: &[&str] = &["user/repos", "orgs/*/repos", "notifications", "notifications/threads/*"];
const GOV_GQL: &[&str] = &["updateRepository", "createRepository", "cloneTemplateRepository", "archiveRepository", "unarchiveRepository", "updateTopics", "createBranchProtectionRule", "updateBranchProtectionRule", "deleteBranchProtectionRule", "createRepositoryRuleset", "updateRepositoryRuleset", "deleteRepositoryRuleset", "addComment", "updateIssueComment", "deleteIssueComment", "minimizeComment", "unminimizeComment", "createIssue", "updateIssue", "closeIssue", "reopenIssue", "deleteIssue", "pinIssue", "unpinIssue", "transferIssue", "addLabelsToLabelable", "removeLabelsFromLabelable", "clearLabelsFromLabelable", "createLabel", "updateLabel", "deleteLabel", "addAssigneesToAssignable", "removeAssigneesFromAssignable", "updatePullRequest", "closePullRequest", "reopenPullRequest", "markPullRequestReadyForReview", "convertPullRequestToDraft", "requestReviews", "addPullRequestReview", "addPullRequestReviewComment", "addPullRequestReviewThread", "addPullRequestReviewThreadReply", "submitPullRequestReview", "updatePullRequestReview", "deletePullRequestReview", "dismissPullRequestReview", "updatePullRequestReviewComment", "deletePullRequestReviewComment", "resolveReviewThread", "unresolveReviewThread", "disablePullRequestAutoMerge", "dequeuePullRequest", "addReaction", "removeReaction", "lockLockable", "unlockLockable", "addProjectV2ItemById", "updateProjectV2ItemFieldValue", "deleteProjectV2Item", "archiveProjectV2Item", "createDiscussion", "updateDiscussion", "addDiscussionComment", "updateDiscussionComment", "markDiscussionCommentAsAnswer", "addStar", "removeStar", "updateSubscription"];

const RO: &[&str] = &[
    "grep", "rg", "egrep", "fgrep", "echo", "printf", "cat", "zcat", "zstdcat", "xzcat", "bzcat", "less", "more", "head",
    "tail", "wc", "ls", "stat", "file", "sha256sum", "sha1sum", "md5sum", "b3sum", "diff", "cmp", "man", "which", "type",
    "pgrep", "ps", "pidof", "cd", "pwd", "tree", "true", "false", "test", "[", "[[", "strings", "readelf", "objdump", "nm",
    "jq", "du", "df", "realpath", "readlink", "basename", "dirname", "read", "sort", "uniq", "cut", "tr", "column", "od",
    "hexdump", "date", "env", "printenv", "id", "whoami", "uname", "nproc", "free", "getprop", "dumpsys", "logcat",
];
const RO_ANDROID: &[&str] = &["dumpsys", "pidof", "logcat", "getprop", "ps", "top", "cat", "ls", "grep"];
const RO_GIT: &[&str] = &[
    "log", "diff", "show", "status", "ls-files", "blame", "grep", "add", "commit", "push", "fetch", "rev-parse", "branch",
    "remote", "describe", "shortlog", "cat-file", "ls-tree", "reflog",
];
const KEYWORDS: &[&str] = &["if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "fi", "done", "esac"];
const BLOCK_OPEN: &[&str] = &["while", "until", "for", "if", "select", "case"];
const BLOCK_CLOSE: &[&str] = &["done", "fi", "esac"];
const SKIP_SEG: &[&str] = &["for", "select", "case", "function"];
const X11_GPU: &[&str] = &[
    "glxgears", "glxinfo", "eglinfo", "es2gears", "es2_info", "vkcube", "vulkaninfo", "glmark2", "glmark2-es2", "vkmark",
    "f8-gpu",
];
const X11_SESSION: &[&str] = &["xfce4-session-logout"]; // ends the desktop session; xkill closes one program
const SHELLS: &[&str] = &["bash", "sh", "zsh", "dash", "ash"];
const GIT_VALUED: &[&str] = &["-C", "-c", "--attr-source", "--git-dir", "--work-tree", "--namespace", "--config-env", "-o", "--push-option", "--repo", "--receive-pack", "--exec"];
// git config options that take a value (`git config --file x core.hooksPath` reads it)
const CONFIG_VALUED: &[&str] = &["-f", "-t", "--file", "--blob", "--type", "--default", "--comment", "--value", "--url"];
// long `git config` options without a value, git 2.43-2.47: a prefix shared with one of these is not a valued option
const CONFIG_FLAGS: &[&str] = &[
    "--global", "--system", "--local", "--worktree", "--get", "--get-all", "--get-regexp", "--get-urlmatch", "--replace-all",
    "--add", "--unset", "--unset-all", "--rename-section", "--remove-section", "--list", "--fixed-value", "--edit",
    "--get-color", "--get-colorbool", "--bool", "--int", "--bool-or-int", "--path", "--expiry-date", "--no-type", "--null",
    "--name-only", "--includes", "--no-includes", "--show-origin", "--show-scope", "--show-names", "--all", "--regexp",
    "--append",
];
const CONFIG_SUBCMDS: &[&str] = &["get", "set", "unset", "list", "edit", "rename-section", "remove-section", "get-color", "get-colorbool"];
const GH_VALUED: &[&str] = &[
    "-R", "--repo", "-X", "--method", "-f", "-F", "--field", "--raw-field", "-H", "--header", "--input", "-q", "--jq", "-t",
    "--template", "--cache", "-p", "--preview", "--hostname", "--match-head-commit", "-A", "--author-email", "--subject",
];
const PATCHERS: &[&str] = &["apply_patch", "applypatch"];
const MSG_FLAGS: &[&str] = &["-m", "--message", "-b", "--body", "-t", "--title", "--notes", "--subject"];

fn is_punct(c: char) -> bool {
    matches!(c, ';' | '&' | '|' | '(' | ')' | '<' | '>' | '\n' | '`')
}
/// `all(c in PUNCT for c in t)` (true for ""; callers add Python's `t and ...`)
fn all_punct(t: &str) -> bool {
    t.chars().all(is_punct)
}
fn has(set: &[&str], x: &str) -> bool {
    set.contains(&x)
}
fn any_in(set: &[&str], xs: &[String]) -> bool {
    xs.iter().any(|x| has(set, x))
}
fn starts_abs(s: &str) -> bool {
    s.starts_with('/') || s.starts_with('~')
}
fn writes_outside_tmp(writes: &[String]) -> bool {
    writes.iter().any(|t| !(t.starts_with("/dev/") || t.starts_with("/tmp/")))
}

// ---------- paths (Python: home, allow_dir, norm, resolve, under, root_target, wild, guard_target, ...) ----------

/// os.environ.get(k) as text (None when unset)
fn env_str(k: &str) -> Option<String> {
    std::env::var_os(k).map(|v| v.to_string_lossy().into_owned())
}
fn home() -> String {
    env_str("HOME").filter(|h| !h.is_empty()).unwrap_or_else(|| "/root".into())
}
fn allow_dir() -> String {
    env_str("F8_REDLINE_ALLOW_DIR").unwrap_or_else(|| format!("{}{STATE_REL}/{PASS_NAME}", home()))
}
/// posixpath.normpath, with a leading "//" folded to "/"
fn norm(p: &str) -> String {
    let p = normpath(p);
    if p.starts_with("//") { format!("/{}", p.trim_start_matches('/')) } else { p }
}
/// A word as a normalised path: ~, $HOME and $PREFIX expanded, a relative one joined to cwd (if known).
fn resolve(t: &str, cwd: &str) -> String {
    if t.is_empty() {
        return String::new();
    }
    let (h, usr) = (home(), format!("{TERMUX}/usr"));
    let mut t = t.to_string();
    for (pre, rep) in [("~", &h), ("$HOME", &h), ("${HOME}", &h), ("$PREFIX", &usr), ("${PREFIX}", &usr)] {
        if t == pre || t.starts_with(&format!("{pre}/")) {
            t = format!("{rep}{}", &t[pre.len()..]);
            break;
        }
    }
    if !t.starts_with('/') && !cwd.is_empty() {
        t = format!("{}/{t}", cwd.trim_end_matches('/'));
    }
    norm(&t)
}
/// p is d or inside it
fn under(p: &str, d: &str) -> bool {
    p == d || p.starts_with(&format!("{}/", d.trim_end_matches('/')))
}
/// posixpath.split
fn psplit(p: &str) -> (String, &str) {
    let i = p.rfind('/').map_or(0, |i| i + 1);
    let head = &p[..i];
    let head = if !head.is_empty() && head.chars().any(|c| c != '/') { head.trim_end_matches('/') } else { head };
    (head.to_string(), &p[i..])
}
fn protected() -> Vec<String> {
    let h = home();
    let mut prot: Vec<String> = ["/root", &h, "/root/projects", TERMUX].iter().map(|x| x.to_string()).collect();
    prot.extend([format!("{TERMUX}/home"), format!("{TERMUX}/usr"), "/sdcard".into(), "/storage/emulated/0".into()]);
    for b in ["/root", &h] {
        prot.extend(AGENT_DIRS.iter().map(|d| format!("{b}/{d}")));
    }
    prot
}
/// A repository directory under /tmp, $TMPDIR or a `scratchpad` directory: its .git is scratch.
fn scratch_repo(d: &str) -> bool {
    if !d.starts_with('/') {
        return false;
    }
    let t = env_str("TMPDIR").unwrap_or_default();
    under(d, "/tmp") || (t.starts_with('/') && norm(&t) != "/" && under(d, &norm(&t))) || d.split('/').any(|c| c == "scratchpad")
}
/// A path whose recursive delete is catastrophic: a protected root, an ancestor of one, or a .git
/// (except a scratch repository's).
fn root_target(p: &str) -> bool {
    let (dir, base) = psplit(p);
    if base == ".git" && !scratch_repo(&dir) {
        return true;
    }
    if !p.starts_with('/') {
        return false;
    }
    dir == "/root/projects" || protected().iter().any(|q| under(q, p))
}
/// Python's code point of a char (lone surrogates live in sentinel chars here)
fn cp(c: char) -> u32 {
    pyjson::sentinel_surrogate(c).unwrap_or(c as u32)
}
/// Shell pattern match: `*`, `?` and `[...]` classes (`!`/`^` negation, `a-z` ranges); no `[` closer = literal.
fn glob_match(pat: &str, s: &str) -> bool {
    enum T {
        Star,
        Any,
        Lit(char),
        Set(bool, Vec<char>),
    }
    let p: Vec<char> = pat.chars().collect();
    let (mut toks, mut i) = (Vec::new(), 0);
    while i < p.len() {
        let c = p[i];
        let close = if c == '[' && i + 2 <= p.len() { p[i + 2..].iter().position(|&x| x == ']').map(|k| k + i + 2) } else { None };
        if let Some(j) = close {
            let neg = p[i + 1] == '!' || p[i + 1] == '^';
            toks.push(T::Set(neg, p[if neg { i + 2 } else { i + 1 }..j].to_vec()));
            i = j + 1;
        } else {
            toks.push(match c {
                '*' => T::Star,
                '?' => T::Any,
                _ => T::Lit(c),
            });
            i += 1;
        }
    }
    let one = |t: &T, ch: char| match t {
        T::Any => true,
        T::Lit(x) => *x == ch,
        T::Set(neg, body) => {
            let (mut k, mut hit) = (0, false);
            while k < body.len() {
                if k + 2 < body.len() && body[k + 1] == '-' {
                    hit = hit || (cp(body[k]) <= cp(ch) && cp(ch) <= cp(body[k + 2]));
                    k += 3;
                } else {
                    hit = hit || body[k] == ch;
                    k += 1;
                }
            }
            hit != *neg
        }
        T::Star => false,
    };
    let s: Vec<char> = s.chars().collect();
    let (mut ti, mut si, mut star, mut mark) = (0usize, 0usize, None::<usize>, 0usize);
    while si < s.len() {
        if ti < toks.len() && !matches!(toks[ti], T::Star) && one(&toks[ti], s[si]) {
            ti += 1;
            si += 1;
        } else if ti < toks.len() && matches!(toks[ti], T::Star) {
            star = Some(ti);
            mark = si;
            ti += 1;
        } else if let Some(st) = star {
            ti = st + 1;
            mark += 1;
            si = mark;
        } else {
            return false;
        }
    }
    while ti < toks.len() && matches!(toks[ti], T::Star) {
        ti += 1;
    }
    ti == toks.len()
}
fn has_glob(b: &str) -> bool {
    b.contains(['*', '?', '['])
}
/// A last segment made only of glob characters and dots (`*`, `.*`, `?*`, `.[!.]*`): it can match everything.
/// Python: `not re.sub(r'\[[^\]]*\]|[*?.]', '', b)`.
fn match_all(b: &str) -> bool {
    if !has_glob(b) {
        return false;
    }
    let c: Vec<char> = b.chars().collect();
    let mut i = 0;
    while i < c.len() {
        if c[i] == '[' {
            if let Some(k) = c[i + 1..].iter().position(|&x| x == ']') {
                i += k + 2;
                continue;
            }
            return false;
        }
        if !matches!(c[i], '*' | '?' | '.') {
            return false;
        }
        i += 1;
    }
    true
}
/// A recursive delete of p (resolved) is catastrophic. A match-all last segment stands for its directory; a glob
/// with a literal part (`*.egg-info`, `build*`) is a child path, caught when it can match a protected child.
fn del_root(p: &str) -> bool {
    let (d, b) = psplit(p);
    if match_all(b) {
        return root_target(&d);
    }
    if !has_glob(b) {
        return root_target(p);
    }
    if glob_match(b, ".git") && !scratch_repo(&d) {
        return true;
    }
    if !d.starts_with('/') {
        return false;
    }
    let pre = format!("{}/", d.trim_end_matches('/'));
    d == "/root/projects"
        || protected().iter().any(|q| q.strip_prefix(&pre).is_some_and(|r| glob_match(b, r.split('/').next().unwrap_or(""))))
}
/// fnmatch with `*` and `?` only
fn wild(pat: &str, s: &str) -> bool {
    let (p, s): (Vec<char>, Vec<char>) = (pat.chars().collect(), s.chars().collect());
    let (mut i, mut j, mut star, mut mark) = (0usize, 0usize, None::<usize>, 0usize);
    while j < s.len() {
        if i < p.len() && (p[i] == '?' || p[i] == s[j]) {
            i += 1;
            j += 1;
        } else if i < p.len() && p[i] == '*' {
            star = Some(i);
            mark = j;
            i += 1;
        } else if let Some(st) = star {
            i = st + 1;
            mark += 1;
            j = mark;
        } else {
            return false;
        }
    }
    while i < p.len() && p[i] == '*' {
        i += 1;
    }
    i == p.len()
}
/// The redline binary/client or an f8 git hook, or (recursive) a directory holding them.
fn guard_target(p: &str, recursive: bool) -> bool {
    if p.is_empty() {
        return false;
    }
    for b in ["/root".to_string(), home()] {
        let (bindir, gh) = (format!("{b}/.claude/hooks/bin"), format!("{b}/.local/share/f8-git-hooks"));
        let (d, base) = psplit(p);
        if d == bindir && (base.starts_with("f8-redline") || wild(base, "f8-redline") || wild(base, "f8-redline-client")) {
            return true;
        }
        if under(p, &gh) || (recursive && (under(&bindir, p) || under(&gh, p))) {
            return true;
        }
    }
    false
}
/// The installed guard as a Write/Edit target: the binary/client, or the reference .py the binary defers to when
/// the two differ (so writing it turns the guard into that text).
fn guard_file(p: &str) -> bool {
    let (d, base) = psplit(p);
    ["/root".to_string(), home()].iter().any(|b| {
        (d == format!("{b}/.claude/hooks/bin") && base.starts_with("f8-redline")) || p == format!("{b}/.claude/hooks/f8-redline.py")
    })
}
/// A Write/Edit/MultiEdit of a Claude settings file (`.claude/settings.json` or `settings.local.json`, any project)
/// that turns hooks off (`disableAllHooks` in the new text), or of the home ones that drops the redline hook (an old
/// text naming f8-redline; a whole settings.json without `hooks/bin/f8-redline`).
fn settings_off(p: &str, tool: &str, ti: &[(String, J)]) -> bool {
    let (d, base) = psplit(p);
    if !matches!(base, "settings.json" | "settings.local.json") || psplit(&d).1 != ".claude" {
        return false;
    }
    let es: Vec<&[(String, J)]> = if tool == "MultiEdit" {
        match dict_get(ti, "edits") {
            Some(J::List(xs)) => xs.iter().filter_map(|e| if let J::Dict(e) = e { Some(&e[..]) } else { None }).collect(),
            _ => Vec::new(),
        }
    } else {
        vec![ti]
    };
    let text = |e: &[(String, J)], k: &str, needle: &str| matches!(dict_get(e, k), Some(J::Str(x)) if x.contains(needle));
    let new = if tool == "Write" { "content" } else { "new_string" };
    // JSON `\uXXXX` decoded: `"\u0064isableAllHooks"` is the same key
    if es.iter().any(|e| matches!(dict_get(e, new), Some(J::Str(x)) if json_u(x).contains("disableAllHooks"))) {
        return true;
    }
    if !["/root".to_string(), home()].iter().any(|b| d == format!("{b}/.claude")) {
        return false;
    }
    if matches!(tool, "Edit" | "MultiEdit") && es.iter().any(|e| text(e, "old_string", "f8-redline")) {
        return true;
    }
    tool == "Write" && base == "settings.json" && !text(ti, "content", "hooks/bin/f8-redline")
}
/// re.sub(r'\\u([0-9a-fA-F]{4})', chr, s): JSON `\uXXXX` escapes decoded (a surrogate becomes U+FFFD: only
/// ASCII is looked for in the result).
fn json_u(s: &str) -> String {
    let c: Vec<char> = s.chars().collect();
    let (mut out, mut i) = (String::new(), 0);
    while i < c.len() {
        if c[i] == '\\' && c.get(i + 1) == Some(&'u') && i + 6 <= c.len() && c[i + 2..i + 6].iter().all(|x| x.is_ascii_hexdigit()) {
            let o = c[i + 2..i + 6].iter().fold(0u32, |a, d| a * 16 + d.to_digit(16).unwrap_or(0));
            out.push(char::from_u32(o).unwrap_or('\u{fffd}'));
            i += 6;
        } else {
            out.push(c[i]);
            i += 1;
        }
    }
    out
}
/// An installed leak-scan file: the global git hooks directory or anything in it, f8-ship, or the scanner link
/// next to it (f8-ship runs the f8-prepush-scan beside itself).
fn scan_tool(p: &str) -> bool {
    !p.is_empty()
        && ["/root".to_string(), home()].iter().any(|b| {
            under(p, &format!("{b}/.local/share/f8-git-hooks"))
                || p == format!("{b}/.local/bin/f8-ship")
                || p == format!("{b}/.local/bin/f8-prepush-scan")
        })
}
/// `cp f8-ship ~/.local/bin/`: a scan tool's name copied, moved or linked into the directory it is installed in.
/// A word that sets F8_SHIP_SCAN or points at it, as scan_var: `F8_SHIP_SCAN[+]=v`, the bare name, `-vF8_SHIP_SCAN`
/// (printf), or a nameref `r=F8_SHIP_SCAN`.
fn scan_var(t: &str) -> bool {
    scan_name(t)
        || t.starts_with("F8_SHIP_SCAN=")
        || t.starts_with("F8_SHIP_SCAN+=")
        || assign_split(t).is_some_and(|(_, v)| v == "F8_SHIP_SCAN")
}

/// F8_SHIP_SCAN or an element of it (`F8_SHIP_SCAN[0]` is the scalar's value), as scan_name.
/// The option words a bash builtin reads: those before its first operand or `--` (as lead_opts).
fn lead_opts(args: &[String]) -> &[String] {
    let n = args
        .iter()
        .position(|x| x == "--" || x.chars().count() < 2 || !(x.starts_with('-') || x.starts_with('+')))
        .unwrap_or(args.len());
    &args[..n]
}

/// A `git config` option that takes the next word as its value, as config_valued: git also takes a unique prefix of
/// a long option (`--fil x` is `--file x`); a prefix shared with a flag is ambiguous, so git refuses it.
fn config_valued(a: &str) -> bool {
    has(CONFIG_VALUED, a)
        || (a.len() > 2
            && a.starts_with("--")
            && !a.contains('=')
            && CONFIG_VALUED.iter().any(|v| v.starts_with("--") && v.starts_with(a))
            && !CONFIG_FLAGS.iter().any(|f| f.starts_with(a)))
}

fn scan_name(t: &str) -> bool {
    t == "F8_SHIP_SCAN" || t.starts_with("F8_SHIP_SCAN[")
}

/// A bash builtin's words, as its getopts reads them, as getopt_words: (values of option `name`, operands). A
/// letter in `takes` takes the rest of its cluster or the next word; the first operand or `--` ends the options.
fn getopt_words(rest: &[String], takes: &str, name: Option<char>) -> (Vec<String>, Vec<String>) {
    let (mut named, mut pos, mut k) = (Vec::new(), Vec::new(), 0);
    while k < rest.len() {
        let a = &rest[k];
        if !pos.is_empty() || a == "-" || !a.starts_with('-') {
            pos.push(a.clone());
        } else if a == "--" {
            pos.extend(rest[k + 1..].iter().cloned());
            break;
        } else {
            let cs: Vec<char> = a.chars().collect();
            for i in 1..cs.len() {
                if takes.contains(cs[i]) {
                    let v = if i + 1 < cs.len() {
                        cs[i + 1..].iter().collect()
                    } else {
                        k += 1;
                        rest.get(k).cloned().unwrap_or_default()
                    };
                    if Some(cs[i]) == name {
                        named.push(v);
                    }
                    break;
                }
            }
        }
        k += 1;
    }
    (named, pos)
}

/// `re.fullmatch(r'HOME|GIT_CONFIG\w*', x.split('=', 1)[0])`
fn cfg_name(x: &str) -> bool {
    let n = x.split('=').next().unwrap_or("");
    n == "HOME" || n.strip_prefix("GIT_CONFIG").is_some_and(|r| r.chars().all(is_word))
}

fn scan_copy(w: &str, rest: &[String], cwd: &str) -> bool {
    if !matches!(w, "cp" | "mv" | "rsync" | "install" | "ln") {
        return false;
    }
    let dt = dest(rest);
    let d = resolve(&dt, cwd);
    ["/root".to_string(), home()].iter().any(|b| d == format!("{b}/.local/bin"))
        && rest.iter().any(|a| {
            !a.starts_with('-') && *a != dt && matches!(basename(a.trim_end_matches('/')), "f8-ship" | "f8-prepush-scan")
        })
}
fn pass_target(p: &str) -> bool {
    let h = home();
    !p.is_empty()
        && [allow_dir(), format!("{h}{STATE_REL}/{PASS_NAME}"), format!("/root{STATE_REL}/{PASS_NAME}")]
            .iter()
            .any(|d| !d.is_empty() && under(p, &norm(d)))
}
fn path_char(c: char) -> bool {
    c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-')
}
/// A word that names the guard's state directory (passes, decision log) or anything under it: as a path
/// (`~`, `$HOME`, `..` and the cwd resolved), or written out inside a longer word (`of=…`, `python -c '…'`).
fn state_word(t: &str, cwd: &str) -> bool {
    if t.is_empty() {
        return false;
    }
    let ds: Vec<String> = [home() + STATE_REL, format!("/root{STATE_REL}"), allow_dir()]
        .iter()
        .filter(|d| d.starts_with('/'))
        .map(|d| norm(d))
        .collect();
    let r = resolve(t, cwd);
    if ds.iter().any(|d| under(&r, d)) {
        return true;
    }
    // every s starts with an ASCII char, so i + 1 is a char boundary (Python: t.find(s, i + 1))
    for s in ds.iter().map(|s| s.as_str()).chain(STATE_LIT.iter().copied()) {
        let mut from = 0;
        while let Some(k) = t[from..].find(s) {
            let i = from + k;
            if t[i + s.len()..].chars().next().is_none_or(|c| !path_char(c)) {
                return true;
            }
            from = i + 1;
        }
    }
    false
}
/// The pass directory's distinctive tails, matched in a word whatever precedes them (Python: pass_tails): (text,
/// the state directory as a whole, the component lists a path written right before the tail may end with). The
/// state directory's last two components with the pass directory name, those two alone, and the last two
/// components of F8_REDLINE_ALLOW_DIR when it is set.
fn pass_tails() -> Vec<(String, bool, Vec<Vec<String>>)> {
    let c: Vec<&str> = STATE_REL.split('/').collect();
    let st = c[c.len().saturating_sub(2)..].join("/");
    let pre: Vec<Vec<String>> = [home(), "/root".to_string()]
        .iter()
        .map(|h| {
            let n = norm(&format!("{h}{STATE_REL}"));
            let c: Vec<String> = n.split('/').filter(|x| !x.is_empty()).map(String::from).collect();
            c[..c.len().saturating_sub(2)].to_vec()
        })
        .collect();
    let mut out = vec![(format!("{st}/{PASS_NAME}"), false, pre.clone()), (st, true, pre)];
    if let Some(d) = env_str("F8_REDLINE_ALLOW_DIR").filter(|d| d.starts_with('/')) {
        let n = norm(&d);
        let c: Vec<&str> = n.split('/').filter(|x| !x.is_empty()).collect();
        if c.len() >= 2 {
            let pre = vec![c[..c.len() - 2].iter().map(|x| x.to_string()).collect()];
            out.push((c[c.len() - 2..].join("/"), false, pre));
        }
    }
    out
}
/// A run of path characters and slashes, normalised lexically (Python: norm_run): posixpath.normpath, but a
/// leading `//` is `/`, a trailing `/` stays and a leading `..` stays, also after a leading `/`.
fn norm_run(s: &str) -> String {
    let lead = s.starts_with('/');
    let mut out: Vec<&str> = Vec::new();
    for c in s.split('/') {
        if c.is_empty() || c == "." {
            continue;
        }
        if c == ".." && out.last().is_some_and(|l| *l != "..") {
            out.pop();
        } else {
            out.push(c);
        }
    }
    let mut r = format!("{}{}", if lead { "/" } else { "" }, out.join("/"));
    if !out.is_empty() && s.ends_with('/') {
        r.push('/');
    }
    if r.is_empty() {
        ".".into()
    } else {
        r
    }
}
/// Every run of path characters and slashes that holds a slash, normalised (Python: norm_text, a re.sub over
/// `[A-Za-z0-9_.\-/]*/[A-Za-z0-9_.\-/]*`, which takes each such run whole).
fn norm_text(t: &str) -> String {
    let b = t.as_bytes();
    let run = |x: u8| x.is_ascii_alphanumeric() || matches!(x, b'_' | b'.' | b'-' | b'/');
    let (mut out, mut i) = (String::with_capacity(t.len()), 0);
    while i < b.len() {
        if !run(b[i]) {
            let j = (i + 1..b.len()).find(|&j| run(b[j])).unwrap_or(b.len());
            out.push_str(&t[i..j]);
            i = j;
            continue;
        }
        let j = (i..b.len()).find(|&j| !run(b[j])).unwrap_or(b.len());
        let r = &t[i..j];
        if r.contains('/') {
            out.push_str(&norm_run(r));
        } else {
            out.push_str(r);
        }
        i = j;
    }
    out
}
/// t[k..] is `mktemp` (after blanks) with only options and a template up to `close` (Python: mktemp_end): the
/// index of `close`. Another command, an operator, a redirection or a substitution in it is not.
fn mktemp_end(t: &str, mut k: usize, close: u8) -> Option<usize> {
    let b = t.as_bytes();
    while k < b.len() && matches!(b[k], b' ' | b'\t') {
        k += 1;
    }
    if !b[k.min(b.len())..].starts_with(b"mktemp") {
        return None;
    }
    let s0 = k + 6;
    let e = s0 + b[s0..].iter().position(|&x| x == close)?;
    let body = &b[s0..e];
    if body.first().is_some_and(|&x| x != b' ' && x != b'\t') || body.iter().any(|x| b";|&<>$`()\n\\".contains(x)) {
        return None;
    }
    Some(e)
}
/// Variables that hold a fresh mktemp directory (Python: tmp_vars): assigned once in text (every `name=` and
/// `name+=` counts) and that by a substitution of only mktemp.
fn tmp_vars(text: &str) -> HashSet<String> {
    let b = text.as_bytes();
    let n = b.len();
    let ident = |c: u8| c.is_ascii_alphanumeric() || c == b'_';
    let (mut seen, mut clean): (HashMap<String, usize>, HashSet<String>) = (HashMap::new(), HashSet::new());
    let mut i = 0;
    while i < n {
        let c = b[i];
        if !(c.is_ascii_alphabetic() || c == b'_') || (i > 0 && ident(b[i - 1])) {
            i += 1;
            continue;
        }
        let mut j = i;
        while j < n && ident(b[j]) {
            j += 1;
        }
        let k = if b.get(j) == Some(&b'+') { j + 1 } else { j };
        if b.get(k) == Some(&b'=') {
            let name = text[i..j].to_string();
            *seen.entry(name.clone()).or_insert(0) += 1;
            let v = if b.get(k + 1) == Some(&b'"') { k + 2 } else { k + 1 };
            if k == j
                && ((b[v..].starts_with(b"$(") && mktemp_end(text, v + 2, b')').is_some())
                    || (b.get(v) == Some(&b'`') && mktemp_end(text, v + 1, b'`').is_some()))
            {
                clean.insert(name);
            }
        }
        i = j;
    }
    let mut out: HashSet<String> = clean.iter().filter(|x| seen.get(*x) == Some(&1)).cloned().collect();
    if out.len() < clean.len() {
        out.insert("$(".into()); // a mktemp variable assigned again (see tmp_prefix)
    }
    out
}
/// The path text p = t[k..] before a tail starts in a fresh temporary directory (Python: tmp_prefix): `$d/…` or
/// `${d}/…` with d in tmp (see tmp_vars), or `$(mktemp …)/…` (see mktemp_end) unless a mktemp variable is assigned
/// again (`$(` in tmp). Never with a `..` after it.
fn tmp_prefix(t: &str, k: usize, p: &str, tmp: &HashSet<String>) -> bool {
    if p.split('/').any(|c| c == "..") {
        return false;
    }
    let b = t.as_bytes();
    if k > 0 && b[k - 1] == b'$' {
        return tmp.contains(p.split('/').next().unwrap_or(""));
    }
    if p.starts_with('/') && t[..k].ends_with('}') {
        return t[..k].rfind("${").is_some_and(|j| j + 2 <= k - 1 && tmp.contains(&t[j + 2..k - 1]));
    }
    if p.starts_with('/') && t[..k].ends_with(')') {
        let Some(j) = t[..k].rfind("$(") else { return false };
        return !tmp.contains("$(") && mktemp_end(t, j + 2, b')') == Some(k - 1);
    }
    false
}
/// A tail found at t[i..] (normalised text) can be the real directory (Python: tail_here): the path written right
/// before it is empty, or its components, after a leading `$VAR`, a glued option (`-o/…`) and leading `..`, are the
/// last components of one of `pre`. A fresh mktemp directory never is.
fn tail_here(t: &str, i: usize, pre: &[Vec<String>], tmp: &HashSet<String>) -> bool {
    let b = t.as_bytes();
    let mut k = i;
    while k > 0 && (b[k - 1].is_ascii_alphanumeric() || matches!(b[k - 1], b'_' | b'.' | b'-' | b'/')) {
        k -= 1;
    }
    let p = &t[k..i];
    if p.is_empty() {
        return true;
    }
    let pc: Vec<&str> = p.split('/').collect();
    if pc.len() > 4
        && pc[0].is_empty()
        && pc[1] == "proc"
        && ((!pc[2].is_empty() && pc[2].bytes().all(|x| x.is_ascii_digit())) || pc[2] == "self" || pc[2] == "thread-self")
        && (pc[3] == "root" || pc[3] == "cwd")
    {
        return true; // /proc/self/cwd/…, /proc/1/root/…: any directory
    }
    if tmp_prefix(t, k, p, tmp) {
        return false;
    }
    let mut c: Vec<&str> = p.split('/').collect();
    if k > 0 && b[k - 1] == b'$' || c[0].starts_with('-') {
        c.remove(0);
    }
    let mut c: Vec<&str> = c.into_iter().filter(|x| !x.is_empty()).collect();
    while c.first() == Some(&"..") {
        c.remove(0);
    }
    pre.iter().any(|r| c.len() <= r.len() && r[r.len() - c.len()..].iter().zip(&c).all(|(a, b)| a == b))
}
/// The pass directory, absolute and normalised (Python: pass_dirs).
fn pass_dirs() -> Vec<String> {
    let h = home();
    [allow_dir(), format!("{h}{STATE_REL}/{PASS_NAME}"), format!("/root{STATE_REL}/{PASS_NAME}")]
        .iter()
        .filter(|d| d.starts_with('/'))
        .map(|d| norm(d))
        .collect()
}
/// A tree placed in directory d under the name b, or its contents (b None), can hold or be the pass directory
/// (Python: pass_tree).
fn pass_tree(d: &str, b: Option<&str>) -> bool {
    for p in pass_dirs() {
        if !d.starts_with('/') || !under(&p, d) {
            continue;
        }
        let Some(b) = b else { return true };
        if p == d {
            return true;
        }
        let c = p[d.trim_end_matches('/').len() + 1..].split('/').next().unwrap_or("");
        if b == c || (b.contains(['*', '?', '[']) && glob_match(b, c)) {
            return true;
        }
    }
    false
}
/// Above the guard's state directory, or a glob there that can match the next component on the way (Python:
/// state_target).
fn state_target(p: &str) -> bool {
    for s in [norm(&(home() + STATE_REL)), norm(&format!("/root{STATE_REL}"))] {
        if under(&s, p) && p != s {
            return true;
        }
        let (d, b) = psplit(p);
        if b.contains(['*', '?', '[']) && under(&s, &d) && s != d {
            let c = s[d.trim_end_matches('/').len() + 1..].split('/').next().unwrap_or("");
            // `f8*` next to the state directory is guard-pass (state_glob)
            if glob_match(b, c) && !(d == psplit(&s).0 && !match_all(b)) {
                return true;
            }
        }
    }
    false
}
/// A glob with a literal part next to the state directory that can match it (Python: state_glob): guard-pass.
fn state_glob(r: &str) -> bool {
    let (d, b) = psplit(r);
    b.contains(['*', '?', '['])
        && !match_all(b)
        && [norm(&(home() + STATE_REL)), norm(&format!("/root{STATE_REL}"))].iter().any(|s| {
            let (sd, sb) = psplit(s);
            d == sd && glob_match(b, sb)
        })
}
/// The text at t[j..] ends a pass-directory literal (Python: lit_end): no more path characters; for the state
/// directory as a whole a `/` must be followed by nothing, a non-path character or a glob component that can match
/// `allow`.
fn lit_end(t: &str, j: usize, whole: bool) -> bool {
    let rest = &t[j..];
    let Some(a) = rest.chars().next() else { return true };
    if path_char(a) {
        return false;
    }
    if !whole || a != '/' {
        return true;
    }
    let after = &rest[1..];
    let n = after.find(|c: char| !(path_char(c) || "*?[]!^".contains(c))).unwrap_or(after.len());
    let c = &after[..n];
    match c.chars().next() {
        None => true,
        Some(f) if !path_char(f) => true,
        Some(_) => c.contains(['*', '?', '[']) && glob_match(c, PASS_NAME),
    }
}
/// A word that reaches the passes: the pass directory or anything in it, or the state directory as a whole
/// (`<state>`, `<state>/`, `<state>/a*`), as a path or written out inside a longer word, also by its tail only
/// (see pass_tails). Other files in the state directory (the decision log) are only guarded against a positive
/// write (see state_writes).
fn pass_word(t: &str, cwd: &str, tmp: &HashSet<String>) -> bool {
    if t.is_empty() {
        return false;
    }
    let st: Vec<String> = vec![norm(&(home() + STATE_REL)), norm(&format!("/root{STATE_REL}"))];
    let ad = allow_dir();
    let mut pd: Vec<String> = if ad.starts_with('/') { vec![norm(&ad)] } else { Vec::new() };
    pd.extend(st.iter().map(|d| format!("{d}/{PASS_NAME}")));
    let r = resolve(t, cwd);
    if st.contains(&r) || pd.iter().any(|d| under(&r, d)) || state_glob(&r) {
        return true;
    }
    for d in &st {
        let first = if under(&r, d) && r != *d { r[d.len() + 1..].split('/').next().unwrap_or("") } else { "" };
        if first.contains(['*', '?', '[']) && glob_match(first, PASS_NAME) {
            return true;
        }
    }
    // inside a longer word: a full spelling not glued to a longer path, or a tail (Python: the same loop)
    let mut lits: Vec<(String, bool, Option<Vec<Vec<String>>>)> = pd.iter().map(|d| (d.clone(), false, None)).collect();
    lits.extend(STATE_LIT.iter().map(|x| (format!("{x}/{PASS_NAME}"), false, None)));
    lits.extend(st.iter().map(|d| (d.clone(), true, None)));
    lits.extend(STATE_LIT.iter().map(|x| (x.to_string(), true, None)));
    lits.extend(pass_tails().into_iter().map(|(x, w, pre)| (x, w, Some(pre))));
    let t = norm_text(t);
    let t = t.as_str();
    for (s, whole, pre) in &lits {
        let Some(c0) = s.chars().next() else { continue };
        let mut from = 0;
        while let Some(k) = t[from..].find(s.as_str()) {
            let i = from + k;
            let glued = t[..i].chars().next_back().is_some_and(|a| {
                if pre.is_some() {
                    path_char(a)
                } else {
                    s.starts_with('/') && (path_char(a) || a == '/')
                }
            });
            if !glued && lit_end(t, i + s.len(), *whole) && pre.as_ref().is_none_or(|pre| tail_here(t, i, pre, tmp)) {
                return true;
            }
            from = i + c0.len_utf8(); // Python: t.find(s, i + 1), one character on
        }
    }
    false
}
/// `f8-allow` as a whole word inside script text (python -c, perl -e, node -e).
fn allow_word(t: &str) -> bool {
    let mut from = 0;
    while let Some(k) = t[from..].find("f8-allow") {
        let i = from + k;
        let (a, b) = (t[..i].chars().next_back(), t[i + 8..].chars().next());
        if !a.is_some_and(path_char) && !b.is_some_and(path_char) {
            return true;
        }
        from = i + 1;
    }
    false
}
/// The program texts of an awk command: `-e`/`--source` values (gawk), else the first operand unless `-f` names a
/// program file (Python: awk_programs).
fn awk_programs(rest: &[String]) -> Vec<String> {
    let (mut out, mut k, mut files): (Vec<String>, usize, bool) = (Vec::new(), 0, false);
    while k < rest.len() {
        let a = rest[k].as_str();
        if a == "--" {
            k += 1;
            break;
        }
        if a == "-e" || a == "--source" {
            out.extend(rest.get(k + 1).cloned());
            k += 2;
        } else if let Some(v) = a.strip_prefix("--source=") {
            out.push(v.to_string());
            k += 1;
        } else if a == "-f" || a == "--file" {
            files = true;
            k += 2;
        } else if a.starts_with("-f") || a.starts_with("--file=") {
            files = true;
            k += 1;
        } else if matches!(a, "-F" | "-v" | "--field-separator" | "--assign") {
            k += 2;
        } else if a == "-" || !a.starts_with('-') {
            break;
        } else {
            k += 1;
        }
    }
    if out.is_empty() && !files && k < rest.len() {
        out.push(rest[k].clone());
    }
    out
}
/// The byte index after the awk string literal that starts at p[i] == '"' (p.len() when it is not closed).
fn awk_str_end(p: &[u8], i: usize) -> usize {
    let mut k = i + 1;
    while k < p.len() {
        match p[k] {
            b'\\' => k += 2,
            b'"' => return k + 1,
            _ => k += 1,
        }
    }
    p.len()
}
/// awk program text that runs f8-allow: a whole word f8-allow inside `system(…)`, or in a string next to a `|`
/// (`print … | "f8-allow …"`, `"f8-allow …" | getline`) (Python: awk_runs_allow).
fn awk_runs_allow(p: &str) -> bool {
    let b = p.as_bytes();
    // every index below sits on an ASCII byte or the end, so the slices are on char boundaries
    let text = |x: usize, y: usize| &p[x.min(p.len())..y.min(p.len())];
    let mut from = 0;
    while let Some(off) = p[from..].find("system") {
        let i = from + off;
        let (mut k, mut nxt) = (i + 6, i + 1);
        while k < b.len() && (b[k] == b' ' || b[k] == b'\t') {
            k += 1;
        }
        if !(i > 0 && (b[i - 1].is_ascii_alphanumeric() || b[i - 1] == b'_')) && b.get(k) == Some(&b'(') {
            let (mut j, mut depth) = (k + 1, 1i64);
            while j < b.len() && depth != 0 {
                if b[j] == b'"' {
                    j = awk_str_end(b, j);
                    continue;
                }
                depth += (b[j] == b'(') as i64 - (b[j] == b')') as i64;
                j += 1;
            }
            if allow_word(text(k + 1, j)) {
                return true;
            }
            nxt = j; // a system( inside this one is part of the text just judged
        }
        if nxt > p.len() {
            break;
        }
        from = nxt;
    }
    let ws = |c: u8| matches!(c, b' ' | b'\t' | b'\r' | b'\n');
    let mut i = 0;
    while i < b.len() {
        if b[i] != b'"' {
            i += 1;
            continue;
        }
        let j = awk_str_end(b, i);
        if allow_word(text(i + 1, j)) {
            let mut x = i;
            while x > 0 && ws(b[x - 1]) {
                x -= 1;
            }
            let mut a = j;
            while a < b.len() && ws(b[a]) {
                a += 1;
            }
            let before = x > 0 && (b[x - 1] == b'|' || (b[x - 1] == b'&' && x > 1 && b[x - 2] == b'|'));
            if before || b.get(a) == Some(&b'|') {
                return true;
            }
        }
        i = j;
    }
    false
}
fn block_dev(v: &str) -> bool {
    v.strip_prefix("/dev/").is_some_and(|r| BLOCK_DEV.iter().any(|b| r.starts_with(b)))
}
fn raw_dev(v: &str) -> bool {
    v.strip_prefix("/dev/").is_some_and(|r| RAW_DEV.iter().any(|b| r.starts_with(b)))
}

// ---------- sha256 (cmd_sha) and json.dumps for the decision log ----------

fn sha256(data: &[u8]) -> [u8; 32] {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98,
        0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8,
        0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819,
        0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];
    let mut h: [u32; 8] =
        [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    let mut msg = data.to_vec();
    msg.push(0x80);
    while msg.len() % 64 != 56 {
        msg.push(0);
    }
    msg.extend(((data.len() as u64).wrapping_mul(8)).to_be_bytes());
    for chunk in msg.chunks(64) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([chunk[4 * i], chunk[4 * i + 1], chunk[4 * i + 2], chunk[4 * i + 3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let mut v = h;
        for i in 0..64 {
            let s1 = v[4].rotate_right(6) ^ v[4].rotate_right(11) ^ v[4].rotate_right(25);
            let ch = (v[4] & v[5]) ^ (!v[4] & v[6]);
            let t1 = v[7].wrapping_add(s1).wrapping_add(ch).wrapping_add(K[i]).wrapping_add(w[i]);
            let s0 = v[0].rotate_right(2) ^ v[0].rotate_right(13) ^ v[0].rotate_right(22);
            let maj = (v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]);
            let t2 = s0.wrapping_add(maj);
            v = [t1.wrapping_add(t2), v[0], v[1], v[2], v[3].wrapping_add(t1), v[4], v[5], v[6]];
        }
        for i in 0..8 {
            h[i] = h[i].wrapping_add(v[i]);
        }
    }
    let mut out = [0u8; 32];
    for i in 0..8 {
        out[4 * i..4 * i + 4].copy_from_slice(&h[i].to_be_bytes());
    }
    out
}
/// sha256 of s.encode('utf-8', 'surrogatepass'), first 12 hex digits
fn sha12(s: &str) -> String {
    let mut b = Vec::with_capacity(s.len());
    for c in s.chars() {
        match pyjson::sentinel_surrogate(c) {
            Some(u) => b.extend([0xE0 | (u >> 12) as u8, 0x80 | ((u >> 6) & 0x3F) as u8, 0x80 | (u & 0x3F) as u8]),
            None => b.extend(c.encode_utf8(&mut [0u8; 4]).as_bytes()),
        }
    }
    sha256(&b)[..6].iter().map(|x| format!("{x:02x}")).collect()
}
/// cmd_sha: the client, the tool, the cwd and the judged text; the same command elsewhere is another sha.
fn cmd_sha(client: &str, tool: &str, cwd: &str, judged: &str) -> String {
    sha12(&format!("{}\0{tool}\0{cwd}\0{judged}", if client.is_empty() { "claude" } else { client }))
}
/// json.dumps(str) with ensure_ascii
fn json_str(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            ' '..='~' => out.push(c),
            _ => {
                if let Some(u) = pyjson::sentinel_surrogate(c) {
                    out.push_str(&format!("\\u{u:04x}"));
                } else {
                    let mut buf = [0u16; 2];
                    for u in c.encode_utf16(&mut buf) {
                        out.push_str(&format!("\\u{u:04x}"));
                    }
                }
            }
        }
    }
    out.push('"');
    out
}
fn now_f64() -> f64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64())
}

/// User passes (f8-allow) in allow_dir(); mirrors Python's Passes.
#[derive(Default)]
struct Passes {
    entries: Option<Vec<(String, Option<String>, String)>>, // (file, sha of a one-time pass, rule id)
    used: Vec<(String, String, String, String)>,             // (rule id, pass file, cmd_sha, word)
    consume: Vec<(String, Denied)>,                          // one-time passes applied, in order: used up before an allow
}

impl Passes {
    fn load(&mut self) -> &[(String, Option<String>, String)] {
        if self.entries.is_none() {
            let (mut out, now, d) = (Vec::new(), now_f64(), allow_dir());
            let mut names: Vec<String> = if d.is_empty() {
                Vec::new()
            } else {
                std::fs::read_dir(&d)
                    .map(|it| it.filter_map(|e| e.ok()).map(|e| e.file_name().to_string_lossy().into_owned()).collect())
                    .unwrap_or_default()
            };
            names.sort();
            for n in names {
                if !n.ends_with(".json") {
                    continue;
                }
                // a regular file only (no symlink, directory or fifo), and the one that was opened
                use std::os::unix::fs::MetadataExt;
                let p = std::path::Path::new(&d).join(&n);
                let Ok(st) = std::fs::symlink_metadata(&p) else { continue };
                if !st.file_type().is_file() {
                    continue;
                }
                let Some(b) = std::fs::File::open(&p).ok().and_then(|f| {
                    let fs = f.metadata().ok()?;
                    if (fs.dev(), fs.ino()) != (st.dev(), st.ino()) {
                        return None;
                    }
                    let mut b = Vec::new();
                    f.take(65537).read_to_end(&mut b).ok().map(|_| b)
                }) else {
                    continue;
                };
                if b.len() > 65536 {
                    continue;
                }
                let Ok(text) = String::from_utf8(b) else { continue };
                let Some(J::Dict(o)) = pyjson::loads(&text.chars().collect::<Vec<_>>()) else { continue };
                // now < until <= now + PASS_AHEAD; an int of more than 15 digits is far beyond it
                let ok = |x: f64| x > now && x <= now + PASS_AHEAD;
                let live = match dict_get(&o, "until") {
                    Some(J::Int(u)) => !u.starts_with('-') && u.len() <= 15 && u.parse::<f64>().is_ok_and(ok),
                    Some(J::Float(u)) => ok(*u),
                    _ => false,
                };
                if !live {
                    continue;
                }
                if let Some(v) = dict_get(&o, "sha") {
                    if let (J::Str(v), Some(J::Str(id))) = (v, dict_get(&o, "id")) {
                        if v.chars().count() == 12 && v.chars().all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c)) {
                            out.push((n, Some(v.clone()), id.clone()));
                        }
                    }
                } else if let Some(J::Str(id)) = dict_get(&o, "id") {
                    out.push((n, None, id.clone()));
                }
            }
            self.entries = Some(out);
        }
        self.entries.as_deref().unwrap_or(&[])
    }

    /// The pass that lifts this deny: (file, one-time) or None.
    fn check(&mut self, rid: &str, sha: &str, word: &str) -> Option<(String, bool)> {
        if has(NEVER_PASS, rid) {
            return None;
        }
        let hit = self
            .load()
            .iter()
            .find(|(_, s, pid)| {
                pid == rid
                    && match s {
                        Some(s) => s == sha,
                        None => !has(NO_RULE, rid),
                    }
            })
            .map(|(n, s, _)| (n.clone(), s.is_some()))?;
        let rec = (rid.to_string(), hit.0.clone(), sha.to_string(), word.to_string());
        if !self.used.contains(&rec) {
            self.used.push(rec);
        }
        Some(hit)
    }

    /// True when a pass lifts the deny `den`; a one-time pass is queued to be used up.
    fn lift(&mut self, rid: &str, sha: &str, word: &str, den: Denied) -> bool {
        match self.check(rid, sha, word) {
            Some((n, one_time)) => {
                if one_time && self.consume.iter().all(|(c, _)| *c != n) {
                    self.consume.push((n, den));
                }
                true
            }
            None => false,
        }
    }
}

// ---------- lexing ----------

/// shlex.shlex(text, posix=True, punctuation_chars=PUNCT) with whitespace=' \t\r',
/// whitespace_split=True, commenters=''. None = the ValueError Python raises (open quote/escape).
fn shlex_split(text: &str) -> Option<Vec<String>> {
    #[derive(Clone, Copy, PartialEq)]
    enum St {
        Space,
        Word,
        Punct,
        Quote(char),
        Escape,
        Eof,
    }
    let chars: Vec<char> = text.chars().collect();
    let ws = |c: char| matches!(c, ' ' | '\t' | '\r');
    let (mut pos, mut pushback, mut state) = (0usize, None::<char>, St::Space);
    let mut toks = Vec::new();
    loop {
        let (mut quoted, mut escapedstate, mut token) = (false, St::Word, String::new());
        loop {
            let next = pushback.take().or_else(|| {
                let c = chars.get(pos).copied();
                pos += c.is_some() as usize;
                c
            });
            match state {
                St::Eof => {
                    token.clear();
                    break;
                }
                // wordchars and the whitespace_split fallback both start a word; '\n' is punctuation
                St::Space => match next {
                    None => {
                        state = St::Eof;
                        break;
                    }
                    Some(c) if ws(c) => {
                        if !token.is_empty() || quoted {
                            break;
                        }
                    }
                    Some('\\') => {
                        escapedstate = St::Word;
                        state = St::Escape;
                    }
                    Some(c) if is_punct(c) => {
                        token = c.to_string();
                        state = St::Punct;
                    }
                    Some(c @ ('\'' | '"')) => state = St::Quote(c),
                    Some(c) => {
                        token = c.to_string();
                        state = St::Word;
                    }
                },
                St::Quote(q) => {
                    quoted = true;
                    match next {
                        None => return None,
                        Some(c) if c == q => state = St::Word,
                        // only '"' is in escapedquotes
                        Some('\\') if q == '"' => {
                            escapedstate = St::Quote('"');
                            state = St::Escape;
                        }
                        Some(c) => token.push(c),
                    }
                }
                St::Escape => {
                    let c = next?;
                    // inside "...", only \\ and \" lose the backslash
                    if let St::Quote(q) = escapedstate {
                        if c != '\\' && c != q {
                            token.push('\\');
                        }
                    }
                    token.push(c);
                    state = escapedstate;
                }
                St::Word | St::Punct => match next {
                    None => {
                        state = St::Eof;
                        break;
                    }
                    Some(c) if ws(c) => {
                        state = St::Space;
                        if !token.is_empty() || quoted {
                            break;
                        }
                    }
                    // a punctuation run takes any mix of PUNCT chars (";;", "|&", ")\n", "<(")
                    Some(c) if state == St::Punct => {
                        if is_punct(c) {
                            token.push(c);
                        } else {
                            pushback = Some(c);
                            state = St::Space;
                            break;
                        }
                    }
                    Some(c @ ('\'' | '"')) => state = St::Quote(c),
                    Some('\\') => {
                        escapedstate = St::Word;
                        state = St::Escape;
                    }
                    Some(c) if !is_punct(c) => token.push(c),
                    Some(c) => {
                        pushback = Some(c);
                        state = St::Space;
                        if !token.is_empty() || quoted {
                            break;
                        }
                    }
                },
            }
        }
        if !quoted && token.is_empty() {
            return Some(toks);
        }
        toks.push(token);
    }
}

/// re.findall(r'<\(|>\(|&?[<>]+[&|]?|[^<>]+', t): every char falls in some alternative
fn split_glued(t: &str) -> Vec<String> {
    let c: Vec<char> = t.chars().collect();
    let lt_gt = |x: &char| matches!(x, '<' | '>');
    let (mut out, mut i) = (Vec::new(), 0);
    while i < c.len() {
        let st = i;
        if starts_at(&c, i, "<(") || starts_at(&c, i, ">(") {
            i += 2;
        } else if c[i..].iter().skip((c[i] == '&') as usize).take(1).any(lt_gt) {
            i += (c[i] == '&') as usize;
            while c.get(i).is_some_and(lt_gt) {
                i += 1;
            }
            i += matches!(c.get(i), Some('&' | '|')) as usize;
        } else {
            while c.get(i).is_some_and(|x| !lt_gt(x)) {
                i += 1;
            }
        }
        out.push(c[st..i].iter().collect());
    }
    out
}

fn lex(text: &str) -> Vec<String> {
    let toks = lex_raw(text);
    // shlex glues adjacent operators (`)>`, `;>`, `\n>`): split so the redirect is seen as one
    let mut out = Vec::with_capacity(toks.len());
    for t in toks {
        if !t.is_empty() && all_punct(&t) && (t.contains('<') || t.contains('>')) {
            out.extend(split_glued(&t));
        } else {
            out.push(t);
        }
    }
    out
}

fn lex_raw(text: &str) -> Vec<String> {
    shlex_split(text).unwrap_or_else(|| {
        // re.findall(r'[;&|()<>\n`]+|[^\s;&|()<>`]+', ...): maximal runs of either class
        let t = text.replace(['"', '\''], " ");
        let class = |c: char| {
            if is_punct(c) {
                1
            } else if !is_space(c) {
                2
            } else {
                0
            }
        };
        let (mut out, mut prev): (Vec<String>, u8) = (Vec::new(), 0);
        for c in t.chars() {
            let k = class(c);
            if k != 0 && k == prev {
                if let Some(last) = out.last_mut() {
                    last.push(c);
                }
            } else if k != 0 {
                out.push(c.to_string());
            }
            prev = k;
        }
        out
    })
}

fn strip_comments(text: &str) -> String {
    let c: Vec<char> = text.chars().collect();
    let (mut out, mut sq, mut dq, mut i) = (String::new(), false, false, 0);
    while i < c.len() {
        let ch = c[i];
        if ch == '\\' && !sq {
            out.extend(&c[i..(i + 2).min(c.len())]);
            i += 2;
            continue;
        }
        if ch == '\'' && !dq {
            sq = !sq;
        } else if ch == '"' && !sq {
            dq = !dq;
        } else if ch == '#' && !sq && !dq && (i == 0 || " \t\n;&|(".contains(c[i - 1])) {
            i = c[i..].iter().position(|&x| x == '\n').map_or(c.len(), |p| i + p);
            continue;
        }
        out.push(ch);
        i += 1;
    }
    out
}

/// Backslash escapes decoded as bash 5.2 does (measured): mode "ansi" inside $'...', "echo" for `echo -e`, "b" for
/// a printf %b argument, "fmt" for a printf format. -> (text, whether a `\c` ended all output (echo, b)).
/// Only ansi and fmt decode `\'`, `\"` and `\?`; octal is `\0` and up to three digits in echo and b, a digit and up
/// to two more in ansi, fmt and b; echo leaves `\1`-`\7` as they are. ansi `\cX` is a control character (the first
/// UTF-8 byte of X; `\c\\` takes both backslashes), fmt keeps `\c`. `\u`/`\U` above 0x7FFFFFFF give nothing.
/// A NUL ends a $'...' string; elsewhere it is dropped (a shell reading it skips it).
fn unescape(s: &str, mode: &str) -> (String, bool) {
    let c: Vec<char> = s.chars().collect();
    let (mut out, mut i) = (String::new(), 0);
    while i < c.len() {
        if c[i] != '\\' || i + 1 >= c.len() {
            out.push(c[i]);
            i += 1;
            continue;
        }
        let e = c[i + 1];
        i += 2;
        let mut v: String = format!("\\{e}"); // an unknown escape stays as it is
        match e {
            'a' => v = "\x07".into(),
            'b' => v = "\x08".into(),
            'e' | 'E' => v = "\x1b".into(),
            'f' => v = "\x0c".into(),
            'n' => v = "\n".into(),
            'r' => v = "\r".into(),
            't' => v = "\t".into(),
            'v' => v = "\x0b".into(),
            '\\' => v = "\\".into(),
            '\'' | '"' | '?' if matches!(mode, "ansi" | "fmt") => v = e.to_string(),
            '0'..='7' if e == '0' || mode != "echo" => {
                let mut n = if e == '0' && matches!(mode, "echo" | "b") { 3 } else { 2 };
                let mut o = e as u32 - '0' as u32;
                while n > 0 && i < c.len() && ('0'..='7').contains(&c[i]) {
                    o = o * 8 + (c[i] as u32 - '0' as u32);
                    i += 1;
                    n -= 1;
                }
                v = char::from_u32(o & 0xFF).map_or(String::new(), String::from);
            }
            'x' | 'u' | 'U' => {
                let max = match e {
                    'x' => 2,
                    'u' => 4,
                    _ => 8,
                };
                let mut j = i;
                while j < c.len() && j - i < max && c[j].is_ascii_hexdigit() {
                    j += 1;
                }
                if j > i {
                    let o = c[i..j].iter().fold(0u32, |a, d| a * 16 + d.to_digit(16).unwrap_or(0));
                    i = j;
                    // no surrogates (and not the top of plane 16, where lone surrogates are kept: see pyjson.rs); bash
                    // writes bytes that are no character for those and for 0x110000-0x7FFFFFFF
                    v = if e == 'x' || o < 0xD800 || (0xDFFF < o && o < 0x10F800) {
                        char::from_u32(o).map_or(String::new(), String::from)
                    } else if o > 0x7FFF_FFFF {
                        String::new()
                    } else {
                        "\u{fffd}".into()
                    };
                }
            }
            'c' if matches!(mode, "echo" | "b") => return (out, true),
            'c' if mode == "ansi" && i < c.len() => {
                let x = c[i];
                i += 1;
                if x == '\\' && c.get(i) == Some(&'\\') {
                    i += 1;
                }
                let o = pyjson::sentinel_surrogate(x).unwrap_or(x as u32); // a kept lone surrogate: its own code
                let b0 = if o < 0x80 {
                    o
                } else if o < 0x800 {
                    0xC0 | o >> 6
                } else if o < 0x10000 {
                    0xE0 | o >> 12
                } else {
                    0xF0 | o >> 18
                };
                v = if x == '?' { "\x7f".into() } else { char::from_u32(b0 & 31).map_or(String::new(), String::from) };
                if o >= 0x80 && x != '?' {
                    v.push('\u{fffd}');
                }
            }
            _ => {}
        }
        if v.starts_with('\0') {
            if mode == "ansi" {
                break;
            }
            if mode != "b" {
                v.remove(0);
            }
        }
        out.push_str(&v);
    }
    (out, false)
}

/// The text with bash's quoting read: `$'...'` outside quotes rewritten as the plain '...' string bash makes of
/// it, `$"..."` as "...", a backslash-newline outside single quotes and comments removed (bash joins the lines), and
/// a comment (a `#` that starts a word outside quotes, after what is written so far) dropped up to the newline. An
/// unterminated `$'` leaves the rest as it is.
fn ansi_c(text: &str) -> String {
    if !text.contains('$') && !text.contains("\\\n") && !text.contains('#') {
        return text.to_string();
    }
    let c: Vec<char> = text.chars().collect();
    // last: the last character written
    let (mut out, mut sq, mut dq, mut i, mut last): (String, bool, bool, usize, Option<char>) = (String::new(), false, false, 0, None);
    while i < c.len() {
        let ch = c[i];
        if ch == '\\' && !sq {
            if c.get(i + 1) == Some(&'\n') {
                // bash removes a backslash-newline: `r\<NL>m` is `rm`
            } else {
                out.extend(&c[i..(i + 2).min(c.len())]);
                last = Some('\\'); // an escaped character starts no comment: `a\ #b` is `a #b`
            }
            i += 2;
            continue;
        }
        if ch == '$' && !sq {
            let next = c.get(i + 1).copied();
            if next == Some('$') {
                out.push_str("$$");
                last = Some('$');
                i += 2;
                continue;
            }
            if next == Some('\'') && !dq {
                let mut j = i + 2;
                while j < c.len() && c[j] != '\'' {
                    j += if c[j] == '\\' { 2 } else { 1 };
                }
                if j >= c.len() {
                    out.extend(&c[i..]);
                    break;
                }
                let body: String = c[i + 2..j].iter().collect();
                out.push('\'');
                out.push_str(&unescape(&body, "ansi").0.replace('\'', "'\\''"));
                out.push('\'');
                last = Some('\'');
                i = j + 1;
                continue;
            }
            if next == Some('"') && !dq {
                i += 1;
                continue;
            }
        }
        if ch == '\'' && !dq {
            sq = !sq;
        } else if ch == '"' && !sq {
            dq = !dq;
        } else if ch == '#' && !sq && !dq && last.is_none_or(|p| " \t\n;&|(".contains(p)) {
            i = c[i..].iter().position(|&x| x == '\n').map_or(c.len(), |p| i + p);
            continue;
        }
        out.push(ch);
        last = Some(ch);
        i += 1;
    }
    out
}

/// A printf width or precision written in the format (digits), capped: only the word boundaries matter here.
fn num(a: &str) -> i64 {
    const CAP: i64 = 1_000_000;
    let body = a.strip_prefix(['-', '+']).unwrap_or(a);
    if body.is_empty() || !body.chars().all(|c| c.is_ascii_digit()) {
        return 0;
    }
    let d = body.trim_start_matches('0');
    let v = if d.len() > 7 { CAP } else { d.parse::<i64>().unwrap_or(0).min(CAP) };
    if a.starts_with('-') { -v } else { v }
}

/// An integer argument as bash's printf reads it: `'c`/`"c`, the character's code, or leading blanks, a sign, then
/// 0x hex, leading-0 octal or decimal (the longest valid prefix; none is 0); the magnitude capped at 2**64.
fn bash_int(a: &str) -> i128 {
    if a.starts_with(['\'', '"']) {
        // a kept lone surrogate counts as its own code, as in Python
        return a.chars().nth(1).map_or(0, |x| pyjson::sentinel_surrogate(x).unwrap_or(x as u32) as i128);
    }
    let s: Vec<char> = a.trim_start_matches([' ', '\t', '\n', '\r', '\x0c', '\x0b']).chars().collect();
    let neg = s.first() == Some(&'-');
    let mut i = usize::from(matches!(s.first(), Some('+' | '-')));
    let (base, st) = if s.get(i) == Some(&'0') && matches!(s.get(i + 1), Some('x' | 'X')) && s.get(i + 2).is_some_and(|c| c.is_ascii_hexdigit()) {
        (16, i + 2)
    } else if s.get(i) == Some(&'0') {
        (8, i)
    } else if s.get(i).is_some_and(|c| matches!(c, '1'..='9')) {
        (10, i)
    } else {
        return 0;
    };
    i = st;
    while s.get(i).is_some_and(|c| c.to_digit(base).is_some() && c.is_ascii()) {
        i += 1;
    }
    let d: String = s[st..i].iter().collect();
    let d = d.trim_start_matches('0');
    let v: i128 = if d.len() > 30 { 1 << 64 } else { i128::from_str_radix(if d.is_empty() { "0" } else { d }, base).unwrap_or(0).min(1 << 64) };
    if neg { -v } else { v }
}

/// %d %i %u %o %x %X of bash_int's v as bash writes it: signed ones clamped to 64 bits, unsigned ones wrapped
/// (a magnitude above 2**64-1 is 2**64-1); C's flags, a negative precision as none (zero padding and precision capped
/// at 64 digits).
fn int_text(conv: char, v: i128, flags: &str, width: i64, prec: Option<i64>) -> String {
    let prec = prec.filter(|&p| p >= 0);
    let (sign, mut digits) = if matches!(conv, 'd' | 'i') {
        let v = v.clamp(i64::MIN as i128, i64::MAX as i128);
        let sign = if v < 0 {
            "-"
        } else if flags.contains('+') {
            "+"
        } else if flags.contains(' ') {
            " "
        } else {
            ""
        };
        (sign, v.unsigned_abs().to_string())
    } else {
        let u = if v.unsigned_abs() > u64::MAX as u128 { u64::MAX } else { v.rem_euclid(1 << 64) as u64 };
        let t = match conv {
            'u' => u.to_string(),
            'o' => format!("{u:o}"),
            'x' => format!("{u:x}"),
            _ => format!("{u:X}"),
        };
        ("", t)
    };
    let rjust = |s: &str, w: usize| if s.len() >= w { s.to_string() } else { format!("{}{s}", "0".repeat(w - s.len())) };
    if let Some(p) = prec {
        digits = if p == 0 && digits == "0" { String::new() } else { rjust(&digits, p.min(64) as usize) };
    }
    if flags.contains('#') && conv == 'o' && !digits.starts_with('0') {
        digits.insert(0, '0');
    } else if flags.contains('#') && matches!(conv, 'x' | 'X') && v != 0 {
        digits = format!("0{conv}{digits}");
    }
    if flags.contains('0') && !flags.contains('-') && prec.is_none() && width > 0 {
        digits = rjust(&digits, (width.min(64) as usize).saturating_sub(sign.len()));
    }
    format!("{sign}{digits}")
}

/// A printf width or precision: written in the format, or `*` (the next argument).
enum Num {
    Star,
    Val(i64),
}

/// A printf format read once: literal text (escapes decoded, `%%` as `%`), a conversion (flags, width, precision,
/// conversion, %(fmt)T text), or the end an invalid conversion makes.
enum Fmt {
    Lit(String),
    Conv(String, Num, Option<Num>, char, String),
    End,
}

/// What bash's printf writes for these arguments (None for -v, which writes a variable, or another option): the
/// format's escapes decoded and each conversion filled from the next argument: %s, %q and %Q the argument as written,
/// %b decoded, %c its first character, the integer ones parsed and printed as bash does, the floating ones as `0`,
/// %(fmt)T its fmt with strftime's `%n` a newline, `%t` a tab (flags, width and E/O allowed before them) and the other
/// `%X` dropped, %n nothing; width, precision (a `*` read like an integer argument) and flags applied, a NUL (%c of an
/// empty argument, `\0` in %b) taking its place in the width and then dropped. The format is reused while arguments
/// remain. An invalid conversion or a `\c` in a %b argument ends the output. Past 64 KiB (every character written
/// counts, `%%` too) the output stops: the caller denies text that long.
fn printf_out(args: &[String]) -> Option<String> {
    let args = if args.first().is_some_and(|a| a == "--") {
        &args[1..]
    } else if args.first().is_some_and(|a| a.chars().count() > 1 && a.starts_with('-')) {
        return None;
    } else {
        args
    };
    let Some(fmt) = args.first() else { return Some(String::new()) };
    let f: Vec<char> = fmt.chars().collect();
    let at = |j: usize| f.get(j).copied();
    // the format read once, so a long format reused per argument costs its conversions, not its length
    let (mut parts, mut lit_text, mut i, mut lit): (Vec<Fmt>, String, usize, usize) = (Vec::new(), String::new(), 0, 0);
    loop {
        if i < f.len() && f[i] != '%' {
            i += 1;
            continue;
        }
        lit_text.push_str(&unescape(&f[lit..i].iter().collect::<String>(), "fmt").0);
        if i == f.len() {
            parts.push(Fmt::Lit(lit_text));
            break;
        }
        if at(i + 1) == Some('%') {
            lit_text.push('%');
            i += 2;
            lit = i;
            continue;
        }
        parts.push(Fmt::Lit(std::mem::take(&mut lit_text)));
        let (mut j, mut flags) = (i + 1, String::new());
        while let Some(x) = at(j).filter(|x| "-+ #0'".contains(*x)) {
            flags.push(x);
            j += 1;
        }
        let number = |j: &mut usize| {
            if at(*j) == Some('*') {
                *j += 1;
                return Num::Star;
            }
            let k = *j;
            while at(*j).is_some_and(|x| x.is_ascii_digit()) {
                *j += 1;
            }
            Num::Val(num(&f[k..*j].iter().collect::<String>()))
        };
        let width = number(&mut j);
        let mut prec = None;
        if at(j) == Some('.') {
            j += 1;
            prec = Some(number(&mut j));
        }
        while at(j).is_some_and(|x| "hlLjzt".contains(x)) {
            j += 1;
        }
        let mut a = String::new();
        let conv = match at(j) {
            // %(datefmt)T: the text of datefmt; its other %X fields are digits or names
            Some('(') => {
                let Some(k) = (j..f.len().saturating_sub(1)).find(|&k| f[k] == ')' && f[k + 1] == 'T') else {
                    parts.push(Fmt::End);
                    break;
                };
                let mut m = j + 1;
                while m < k {
                    if f[m] == '%' && m + 1 < k {
                        // re.sub(r'%[-_0^#]*[0-9]*[EO]?(.)'): flags, width and E/O, then the field letter; when
                        // the modifiers run to the end the last of them is the letter
                        let mut p = m + 1;
                        while p < k && "-_0^#".contains(f[p]) {
                            p += 1;
                        }
                        while p < k && f[p].is_ascii_digit() {
                            p += 1;
                        }
                        if p < k && matches!(f[p], 'E' | 'O') {
                            p += 1;
                        }
                        let p = p.min(k - 1);
                        match f[p] {
                            '%' => a.push('%'),
                            'n' => a.push('\n'),
                            't' => a.push('\t'),
                            _ => {}
                        }
                        m = p + 1;
                    } else {
                        a.push(f[m]);
                        m += 1;
                    }
                }
                j = k + 1;
                'T'
            }
            Some(x) if "diouxXeEfFgGaAcsbqQn".contains(x) => x,
            _ => {
                parts.push(Fmt::End);
                break;
            }
        };
        parts.push(Fmt::Conv(flags, width, prec, conv, a));
        i = j + 1;
        lit = i;
    }
    let (mut rest, mut out) = (&args[1..], String::new());
    let mut size = 0usize; // characters in out, for the 64 KiB cap
    loop {
        let mut used = 0usize;
        let arg = |u: usize| rest.get(u).map_or("", |s| s.as_str());
        // a `*` width or precision: an integer argument clamped to C's int
        let star = |u: usize| bash_int(arg(u)).clamp(i32::MIN as i128, i32::MAX as i128) as i64;
        for p in &parts {
            let (piece, stop) = match p {
                Fmt::End => return Some(out),
                Fmt::Lit(t) => (t.clone(), false),
                Fmt::Conv(flags, width, prec, conv, text) => {
                    let mut value = |n: &Num| match n {
                        Num::Star => {
                            used += 1;
                            star(used - 1)
                        }
                        Num::Val(v) => *v,
                    };
                    let width = value(width);
                    let prec = prec.as_ref().map(value);
                    let arg_now = arg(used).to_string();
                    used += 1;
                    if *conv == 'n' {
                        continue;
                    }
                    let (mut a, mut stop) = (text.clone(), false);
                    match conv {
                        'b' => (a, stop) = unescape(&arg_now, "b"),
                        'c' => a = arg_now.chars().next().unwrap_or('\0').to_string(),
                        'd' | 'i' | 'o' | 'u' | 'x' | 'X' => a = int_text(*conv, bash_int(&arg_now), flags, width, prec),
                        'e' | 'E' | 'f' | 'F' | 'g' | 'G' | 'a' | 'A' => a = "0".into(),
                        'T' => {}
                        _ => a = arg_now,
                    }
                    let mut a: Vec<char> = a.chars().collect();
                    if let Some(p) = prec.filter(|&p| p >= 0 && "sbqQT".contains(*conv)) {
                        a.truncate(p as usize);
                    }
                    let pad = " ".repeat((width.unsigned_abs() as usize).saturating_sub(a.len()).min(64));
                    let a: String = a.into_iter().collect();
                    (if width < 0 || flags.contains('-') { a + &pad } else { pad + &a }.replace('\0', ""), stop)
                }
            };
            size += piece.chars().count();
            out.push_str(&piece);
            if stop || size > 65536 {
                return Some(out);
            }
        }
        if used == 0 || rest.len() <= used {
            return Some(out);
        }
        rest = &rest[used..];
    }
}

fn redir_op(t: &str) -> bool {
    !t.is_empty() && t.chars().all(|c| "<>&|".contains(c)) && (t.contains('<') || t.contains('>'))
}

/// What an echo/printf segment writes into a pipe, as a shell reading it may get it ([] for another command;
/// leading assignments and redirections skipped). echo drops its own options; its text counts as bash's echo writes
/// it and, since dash's and zsh's echo decode escapes by default, also decoded (the %b table). printf as printf_out.
fn echo_out(seg: &[String]) -> Vec<String> {
    let mut k = 0;
    while k < seg.len() {
        if assign_split(&seg[k]).is_some() {
            k += 1;
        } else if redir_op(&seg[k]) {
            k += 2;
        } else if py_isdigit(&seg[k]) && seg.get(k + 1).is_some_and(|t| redir_op(t)) {
            k += 1;
        } else {
            break;
        }
    }
    let seg = &seg[k.min(seg.len())..];
    match seg.first().map(String::as_str) {
        Some("printf") => return printf_out(&seg[1..]).into_iter().collect(),
        Some("echo") => {}
        _ => return Vec::new(),
    }
    let (mut k, mut esc) = (1, false);
    while k < seg.len() && seg[k].len() > 1 && seg[k].starts_with('-') && seg[k][1..].chars().all(|c| matches!(c, 'n' | 'e' | 'E')) {
        for ch in seg[k][1..].chars() {
            esc = match ch {
                'e' => true,
                'E' => false,
                _ => esc,
            };
        }
        k += 1;
    }
    let text = seg[k..].join(" ");
    let first = if esc { unescape(&text, "echo").0 } else { text.clone() };
    let second = unescape(&text, "b").0.replace('\0', "");
    if first == second { vec![first] } else { vec![first, second] }
}

/// Bodies of $(...) and `...` inside one token (outermost only).
fn substs(t: &str) -> Vec<String> {
    let c: Vec<char> = t.chars().collect();
    let n = c.len();
    let (mut res, mut i) = (Vec::new(), 0);
    while i < n {
        if starts_at(&c, i, "$(") && !starts_at(&c, i, "$((") {
            let (mut d, mut j) = (1i64, i + 2);
            while j < n && d != 0 {
                d += match c[j] {
                    '(' => 1,
                    ')' => -1,
                    _ => 0,
                };
                j += 1;
            }
            // t[i+2:j-1]: also drops the last char when ')' never came (kept as in Python)
            res.push(if j - 1 > i + 2 { c[i + 2..j - 1].iter().collect() } else { String::new() });
            i = j;
        } else if c[i] == '`' {
            match c[i + 1..].iter().position(|&x| x == '`') {
                None => break,
                Some(p) => {
                    res.push(c[i + 1..i + 1 + p].iter().collect());
                    i += 2 + p;
                }
            }
        } else {
            i += 1;
        }
    }
    res
}

/// Where the first `<<` outside quotes is. st: (in '..', in "..") at the start of the line, updated to the end of
/// the line (heredocs with carry). As Judge._heredoc_pos.
fn heredoc_pos(line: &[char], st: Option<&mut (bool, bool)>) -> Option<usize> {
    let (mut sq, mut dq) = st.as_deref().copied().unwrap_or((false, false));
    let (mut arith, mut i, mut found) = (0u64, 0, None);
    while i < line.len() {
        let c = line[i];
        if c == '\\' && !sq {
            i += 2;
            continue;
        }
        if st.is_some() && c == '#' && !sq && !dq && (i == 0 || " \t;&|(".contains(line[i - 1])) {
            break;
        }
        if c == '\'' && !dq {
            sq = !sq;
        } else if c == '"' && !sq {
            dq = !dq;
        } else if !sq && !dq {
            if starts_at(line, i, "$((") {
                arith += 1;
                i += 3;
                continue;
            }
            if arith > 0 && starts_at(line, i, "))") {
                arith -= 1;
                i += 2;
                continue;
            }
            if arith == 0 && starts_at(line, i, "<<") && !starts_at(line, i, "<<<") && (i == 0 || line[i - 1] != '<') {
                if st.is_none() {
                    return Some(i);
                }
                found = found.or(Some(i));
            }
        }
        i += 1;
    }
    if let Some(st) = st {
        *st = (sq, dq);
    }
    found
}

/// re.match(r'<<(-?)\s*([\'"]?)([^\s\'";|&)<>]+)\2', s) -> (dash, word).
/// Backreference done by hand; `-?` must backtrack: `<<-'X` (no closing quote) yields word "-".
fn heredoc_match(s: &[char]) -> Option<(bool, String)> {
    let word_ch = |c: char| !is_space(c) && !matches!(c, '\'' | '"' | ';' | '|' | '&' | ')' | '<' | '>');
    let attempt = |dash: bool| -> Option<String> {
        let mut i = 2 + dash as usize;
        while i < s.len() && is_space(s[i]) {
            i += 1;
        }
        let q = s.get(i).copied().filter(|&c| c == '\'' || c == '"');
        i += q.is_some() as usize;
        let st = i;
        while i < s.len() && word_ch(s[i]) {
            i += 1;
        }
        // with a quote, backtracking `(['"]?)` to empty cannot help: the word can't start with a quote
        (i > st && q.is_none_or(|q| s.get(i) == Some(&q))).then(|| s[st..i].iter().collect())
    };
    if !starts_at(s, 0, "<<") {
        return None;
    }
    if s.get(2) == Some(&'-') {
        if let Some(w) = attempt(true) {
            return Some((true, w));
        }
    }
    attempt(false).map(|w| (false, w))
}

/// Split here-doc bodies out. Returns (main_text, [(heredoc_line, body)]).
/// carry (a nest view, see extra_checks): a quote left open at the end of a line is still open on the next one and
/// a comment holds no quote, where the first reading takes every line as starting outside quotes.
fn heredocs(text: &str, carry: bool) -> (String, Vec<(String, String)>) {
    let lines: Vec<&str> = text.split('\n').collect();
    let mut st = (false, false);
    let (mut main, mut bodies, mut i) = (Vec::new(), Vec::new(), 0);
    // line content -> ascending line indices, so an unterminated `<<X` costs a lookup, not a rescan.
    // `<<-` compares lstrip('\t').strip(), which equals strip() since '\t' is whitespace.
    let mut index: Option<(HashMap<&str, Vec<usize>>, HashMap<&str, Vec<usize>>)> = None;
    let first_after = |m: &HashMap<&str, Vec<usize>>, key: &str, after: usize| {
        m.get(key).and_then(|v| v.get(v.partition_point(|&j| j <= after)).copied())
    };
    while i < lines.len() {
        let line = lines[i];
        let lc: Vec<char> = line.chars().collect();
        let Some(pos) = heredoc_pos(&lc, carry.then_some(&mut st)) else {
            main.push(line);
            i += 1;
            continue;
        };
        let end = heredoc_match(&lc[pos..]).and_then(|(dash, word)| {
            let (exact, stripped) = index.get_or_insert_with(|| {
                let (mut e, mut s): (HashMap<&str, Vec<usize>>, HashMap<&str, Vec<usize>>) = Default::default();
                for (j, l) in lines.iter().enumerate() {
                    e.entry(*l).or_default().push(j);
                    s.entry(py_strip(l)).or_default().push(j);
                }
                (e, s)
            });
            first_after(if dash { stripped } else { exact }, &word, i)
        });
        main.push(line);
        match end {
            None => i += 1,
            Some(e) => {
                // whole line: `cat <<EOF | bash` feeds bash
                bodies.push((line.to_string(), lines[i + 1..e].join("\n")));
                i = e + 1;
            }
        }
    }
    (main.join("\n"), bodies)
}

/// Names from re.finditer(r'([A-Za-z_]\w*)=["\']?(\$\(|`)', main) whose substitution text (up to the first `)` or
/// backtick) names f8-allow. A failing word run is skipped whole, as in scan_procvars.
fn scan_allowvars(main: &str, out: &mut HashSet<String>) {
    let c: Vec<char> = main.chars().collect();
    let n = c.len();
    let opener = |r: usize| -> Option<(usize, char)> {
        let mut j = r;
        if c.get(j) != Some(&'=') {
            return None;
        }
        j += 1;
        if matches!(c.get(j), Some('"' | '\'')) {
            j += 1;
        }
        if starts_at(&c, j, "$(") {
            Some((j + 2, ')'))
        } else if c.get(j) == Some(&'`') {
            Some((j + 1, '`'))
        } else {
            None
        }
    };
    let mut s = 0;
    while s < n {
        if !is_word(c[s]) {
            s += 1;
            continue;
        }
        let mut r = s;
        while r < n && is_word(c[r]) {
            r += 1;
        }
        let start = (s..r).find(|&k| c[k].is_ascii_alphabetic() || c[k] == '_');
        match (start, opener(r)) {
            (Some(k), Some((e, closer))) => {
                let body: String = c[e..].iter().take_while(|&&x| x != closer).collect();
                if allow_word(&body) {
                    out.insert(c[k..r].iter().collect());
                }
                s = e;
            }
            _ => s = r,
        }
    }
}

/// Names from re.finditer(r'([A-Za-z_]\w*)=["\']?(\$\(|`)\s*(pgrep|pidof|ps)\b', main) (cmds: the
/// alternatives; `mktemp` for tmpvars). Every start inside one word run shares the same tail, so a failing run is
/// skipped whole.
fn scan_procvars(main: &str, out: &mut HashSet<String>, cmds: &[&str]) {
    let c: Vec<char> = main.chars().collect();
    let n = c.len();
    let tail = |r: usize| -> Option<usize> {
        let mut j = r;
        if c.get(j) != Some(&'=') {
            return None;
        }
        j += 1;
        if matches!(c.get(j), Some('"' | '\'')) {
            j += 1;
        }
        if starts_at(&c, j, "$(") {
            j += 2;
        } else if c.get(j) == Some(&'`') {
            j += 1;
        } else {
            return None;
        }
        while j < n && is_space(c[j]) {
            j += 1;
        }
        cmds.iter().find_map(|w| {
            let e = j + w.len();
            (starts_at(&c, j, w) && (e == n || !is_word(c[e]))).then_some(e)
        })
    };
    let mut s = 0;
    while s < n {
        if !is_word(c[s]) {
            s += 1;
            continue;
        }
        let mut r = s;
        while r < n && is_word(c[r]) {
            r += 1;
        }
        let start = (s..r).find(|&k| c[k].is_ascii_alphabetic() || c[k] == '_');
        match (start, tail(r)) {
            (Some(k), Some(e)) => {
                out.insert(c[k..r].iter().collect());
                s = e;
            }
            _ => s = r,
        }
    }
}

// ---------- evaluation ----------

#[derive(Clone, Default)]
struct Ctx {
    cwd_frozen: bool,
    cwd_live: bool,
    pipe_frozen: bool,
    blk_frozen: u64,
    cd_seen: bool,  // a `cd`/`pushd` ran: the (Hermes) session shell moves
    piped_in: bool, // this segment's stdin comes from a pipe
    pipe_text: Option<String>, // what the previous segment's echo/printf writes into the pipe
    pipe_seg: Vec<String>,      // the previous segment, for what it writes into a shell (echo_out, extra_checks)
    cwd: String,    // the shell's cwd as a path when known ("" = unknown): relative targets resolve against it
}

/// What Judge.extra_checks judges, queued by evaluate and command (see extra_checks).
enum Extra {
    View(String, bool),                                           // a text evaluate read, and whether with carry
    Nest(String),                                                 // the nest view (nest_view) of a text evaluate read
    Brace(String),                                                // a text evaluate read, for its brace view (brace_view)
    Stdin(String, Vec<String>, Vec<String>, Option<Vec<String>>), // a shell, its arguments, here-strings, the segment piped in
    Pipe(String, Vec<(String, String)>),                          // main text and here-doc bodies, as heredocs returns them
    Scope(String),                                                // the command text, for the second judgment
}

/// Python's Deny: rule id, English reason, and for the user a sentence override and the f8-allow command asked for
struct Denial {
    rid: &'static str,
    msg: String,
    zh: String,
    hint: String,
}
type R = Result<(), Denial>; // Err aborts the whole judgement

/// One match of `\$\{(\w+)(?::?-([^}]*))?\}|\$(\w+)` at i: (end, name, default).
/// The alternatives are deterministic (no backtracking choice changes the result).
/// `last_close` = index of the last '}' in c: an unclosed `${a-` fails without rescanning.
fn ref_at(c: &[char], i: usize, last_close: Option<usize>) -> Option<(usize, String, Option<String>)> {
    if c.get(i) != Some(&'$') {
        return None;
    }
    let word_end = |st: usize| {
        let mut j = st;
        while j < c.len() && is_word(c[j]) {
            j += 1;
        }
        j
    };
    if c.get(i + 1) == Some(&'{') {
        let j = word_end(i + 2);
        if j > i + 2 {
            let name: String = c[i + 2..j].iter().collect();
            if c.get(j) == Some(&'}') {
                return Some((j + 1, name, None));
            }
            let k = match (c.get(j), c.get(j + 1)) {
                (Some('-'), _) => Some(j + 1),
                (Some(':'), Some('-')) => Some(j + 2),
                _ => None,
            };
            if let Some(k) = k.filter(|&k| last_close.is_some_and(|l| l >= k)) {
                if let Some(p) = c[k..].iter().position(|&x| x == '}') {
                    return Some((k + p + 1, name, Some(c[k..k + p].iter().collect())));
                }
            }
        }
        return None; // `\$(\w+)` cannot match at "${"
    }
    let j = word_end(i + 1);
    (j > i + 1).then(|| (j, c[i + 1..j].iter().collect(), None))
}

struct Judge<'a> {
    ps: &'a mut Passes, // user passes; a deny they cover lets judging go on
    sha: String,        // cmd_sha of what is judged
    word: String,       // real first word of the simple command being judged (for the decision log)
    vars: HashMap<Rc<str>, Rc<str>>, // shared with the snapshots that hold them (Judge.snapshot)
    procvars: HashSet<String>,
    tmpvars: HashSet<String>, // variables assigned a fresh `$(mktemp …)` directory (see tail_here)
    allowvars: HashSet<String>, // variables filled from a substitution that names f8-allow (rule 16)
    cfg_home: bool,             // HOME or a GIT_CONFIG* variable exported in an earlier segment (rule 18)
    head: Option<String>,       // command word of the last simple command once wrappers are stripped ("" when none)
    cwd0: String, // the session's cwd from the hook input; commands without a `cd` run there
    seg_end: String, // separator after the current segment: a word cut by a backtick continues with unknown output
    tick_open: bool, // the segment ended at an opening backtick: its output adds words
    spread: Vec<String>, // the words expand gave that an expansion split into more (`merg$x`, x='e -X PUT')
    splitting: bool, // in the second reading of a command word a variable splits (command)
    client: String, // set for Codex/Hermes/AGY input (see to_claude)
    queued: bool, // inside the `bash -c`/eval text or here-doc of an f8-heavy/f8-shot command
    heavy: Vec<(usize, String)>, // (class 0-4 = H1-H5, word) of the heavy commands not run through f8-heavy
    // what extra_checks judges: (what, on_device, depth, queued, variables then, scoped, tainted names then)
    extra: VecDeque<(Extra, bool, u32, bool, Rc<Snap>, bool, Rc<HashSet<Rc<str>>>)>,
    snap: Rc<Snap>,   // the variables as last copied or restored (snapshot)
    serial: u64,      // of the last snapshot
    vars_dirty: bool, // a variable was assigned since self.snap (see pristine)
    read: HashSet<(String, u32, bool, u64, u8)>, // (text, depth, on_device, snapshot serial, mode) extra_checks read (evaluate)
    counting: bool, // extra_checks is running: evaluate and expand count their characters in work
    work: usize,    // characters extra_checks read, and made for its queue (past WORK_MAX: big-var)
    spent: bool,    // work passed WORK_MAX: nothing more is read
    hv: Option<(Option<u64>, i64, u64)>, // heavy_direct ran: (MemAvailable kB, now, ramp MB), read and logged once per command
    alog: Vec<Rc<str>>,       // the names of the shell variables given a new value, in order
    tainted: Rc<HashSet<Rc<str>>>, // names a subshell gave a value that is still there after it (evaluate, nested)
    leak: bool,               // a tainted variable was read: the command is judged again scoped (extra_checks, scope)
    scoped: bool,             // that second judgment is running: each subshell works on a copy of the variables
    root: Option<String>,     // the command text, until it is queued for it
}

/// vars, procvars, tmpvars, allowvars, cfg_home as copied by Judge.snapshot (names and values shared), its serial
/// number and what copying it costs.
#[derive(Default)]
struct Snap {
    vars: HashMap<Rc<str>, Rc<str>>,
    procvars: HashSet<String>,
    tmpvars: HashSet<String>,
    allowvars: HashSet<String>,
    cfg_home: bool,
    serial: u64,
    cost: usize,
}

impl Judge<'_> {
    /// Python Judge.deny: Err unless a user pass covers it.
    fn deny(&mut self, rid: &'static str, r: impl Into<String>) -> R {
        self.deny_zh(rid, r.into(), String::new(), String::new())
    }
    fn deny_zh(&mut self, rid: &'static str, msg: String, zh: String, hint: String) -> R {
        let den = (rid.to_string(), msg.clone(), self.sha.clone(), self.word.clone(), zh.clone(), hint.clone());
        if self.ps.lift(rid, &self.sha, &self.word, den) {
            Ok(())
        } else {
            Err(Denial { rid, msg, zh, hint })
        }
    }

    /// Rule 17, after every other rule has let the command through (a catastrophic deny must not hide behind a
    /// reroute). The neediest match decides for the whole command; memory is read only when there is one.
    fn heavy_direct(&mut self) -> R {
        // the first of the neediest (max_by_key would give the last)
        let Some(top) = self.heavy.iter().map(|(c, _)| HEAVY_NEED_MB[*c]).max() else { return Ok(()) };
        let Some(word) = self.heavy.iter().find(|(c, _)| HEAVY_NEED_MB[*c] == top).map(|(_, w)| w.clone()) else { return Ok(()) };
        let first = self.hv.is_none();
        let (kb, now, ramp) = *self.hv.get_or_insert_with(|| {
            let now = heavy_now();
            (mem_kb(), now, heavy_ramp(now))
        });
        let mb = kb.map(|kb| kb / 1024);
        let thr = HEAVY_FLOOR_MB + top + ramp;
        let mut res = Ok(());
        if let Some(mb) = mb.filter(|&mb| mb < thr) {
            self.word = word;
            res = self.deny("heavy-direct", format!("MemAvailable {mb} MB < {thr} MB{R_HEAVY}"));
        }
        let client = if self.client.is_empty() { "claude" } else { &self.client };
        let rows: String = self
            .heavy
            .iter()
            .map(|(c, _)| {
                format!(
                    "{{\"ts\": {now}, \"client\": {}, \"class\": \"H{}\", \"need\": {}, \"mem_mb\": {}, \"ramp_mb\": {ramp}, \"verdict\": \"{}\", \"cmd_sha\": \"{}\"}}\n",
                    json_str(client),
                    c + 1,
                    HEAVY_NEED_MB[*c],
                    mb.map_or("null".into(), |m| m.to_string()),
                    if res.is_err() { "deny" } else { "pass" },
                    self.sha
                )
            })
            .collect();
        if first {
            heavy_log(&rows);
        }
        res
    }

    /// evaluate text that an f8-heavy/f8-shot command runs (queued) or that inherits the caller's state. same: the
    /// shell that runs it is the caller's (eval); any other text runs in a shell of its own (sub_end). As nested.
    fn nested(&mut self, text: &str, on_device: bool, depth: u32, queued: bool, same: bool) -> R {
        let old = self.queued;
        self.queued |= queued;
        let n = self.alog.len();
        let saved = if self.scoped && !same {
            self.spend(1 + self.vars.len())?;
            Some(self.vars.clone())
        } else {
            None
        };
        let r = self.evaluate(text, on_device, depth, false);
        self.queued = old;
        r?;
        if !same {
            self.sub_end(n, saved);
        }
        Ok(())
    }

    /// A subshell ends: what it assigned (the names logged since n) does not reach the text after it. Read scoped,
    /// the variables are again the copy made at its start (saved); otherwise those names are tainted. As sub_end.
    fn sub_end(&mut self, n: usize, saved: Option<HashMap<Rc<str>, Rc<str>>>) {
        if n != self.alog.len() {
            if let Some(v) = saved {
                (self.vars, self.vars_dirty) = (v, true);
            } else if !self.scoped {
                Rc::make_mut(&mut self.tainted).extend(self.alog[n..].iter().cloned());
            }
        }
    }

    /// Queue the second judgment (extra_checks, scope) once a tainted variable was read. As rescope.
    fn rescope(&mut self) {
        if self.leak {
            if let Some(t) = self.root.take() {
                let st = Rc::new(Snap { cost: 1, ..Snap::default() });
                self.extra.push_back((Extra::Scope(t), false, 0, false, st, true, Rc::default()));
            }
        }
    }

    /// The checks added after 88c01f5, run only once its evaluation (evaluate without view, unchanged) has let the
    /// command through. That evaluation only queues what they read (self.extra); each judges more text nested, so it
    /// can only add a deny, never take a line away from the first reading. Nest: a text with every `$(...)` that
    /// is inside double quotes and holds quotes taken out of its string, read as the first reading reads any text
    /// but with its here-docs cut by a scan that keeps the quotes open from line to line (its view likewise). As
    /// Judge.extra_checks.
    fn extra_checks(&mut self) -> R {
        self.counting = true;
        self.spend(0)?; // what the queue holds may be past it already
        self.rescope();
        // judging queues more: they are read too
        while let Some((x, on_device, depth, queued, st, scoped, tainted)) = self.extra.pop_front() {
            if self.spent {
                break;
            }
            let stdin = matches!(x, Extra::Stdin(..));
            let mut texts: Vec<(String, bool, bool, bool)> = Vec::new(); // (text, queued, view, carry)
            match x {
                Extra::Nest(t) => texts.push((t, queued, false, true)),
                Extra::Brace(t) => match brace_view(&t, WORK_MAX, 0, 0) {
                    // more words than can be read: a pass that lifts it leaves the rest of the queue read
                    None => self.deny("big-var", R_WORK)?,
                    Some(v) if v != t => texts.push((v, queued, false, false)),
                    Some(_) => {}
                },
                Extra::Scope(t) => texts.push((t, queued, false, false)),
                Extra::View(t, carry) => {
                    let v = ansi_c(&t);
                    let c: Vec<char> = t.chars().collect();
                    if v != t.replace("\\\n", " ") || c.windows(3).any(|w| w[0] == '\\' && " \t;&|(".contains(w[1]) && w[2] == '#') {
                        texts.push((v, queued, true, carry));
                    }
                }
                Extra::Stdin(w, rest, herestr, seg) => {
                    let k = script_of(&w, &rest, true).0;
                    if k.is_none_or(|k| matches!(rest[k].as_str(), "/dev/stdin" | "/dev/fd/0" | "/proc/self/fd/0")) {
                        let piped = seg.map_or(Vec::new(), |s| echo_out(&s));
                        texts.extend(herestr.into_iter().chain(piped).map(|s| (s, queued, false, false)));
                    }
                }
                Extra::Pipe(main, bodies) => {
                    // each body's operator line is the next line of main equal to it
                    let (lines, mut b): (Vec<&str>, usize) = (main.split('\n').collect(), 0);
                    for (i, ln) in lines.iter().enumerate() {
                        if b == bodies.len() {
                            break;
                        }
                        if *ln != bodies[b].0 {
                            continue;
                        }
                        b += 1;
                        let ptoks = lex(&strip_comments(ln));
                        if !ptoks.last().is_some_and(|t| t == "|" || t == "|&") {
                            continue;
                        }
                        let mut j = i + 1; // the pipeline goes on at the next line with a word
                        while j < lines.len() && py_strip(lines[j]).is_empty() {
                            j += 1;
                        }
                        let ctoks = if j < lines.len() { lex(&strip_comments(lines[j])) } else { Vec::new() };
                        if pipe_shell(&ctoks) {
                            let all: Vec<String> = ptoks.iter().chain(&ctoks).cloned().collect();
                            texts.push((bodies[b - 1].1.clone(), queued || heredoc_queued(&all), false, false));
                        }
                    }
                }
            }
            for (s, q, view, carry) in texts {
                if stdin && s.chars().count() > 65536 {
                    // printf's format reuse multiplies; too large to judge
                    self.deny("big-var", R_WORK)?;
                    continue;
                }
                if self.spent {
                    break;
                }
                self.restore(&st)?;
                let old = self.queued;
                self.queued = q;
                (self.scoped, self.tainted) = (scoped, tainted.clone());
                let r = self.evaluate_c(&s, on_device, depth, view, carry);
                (self.queued, self.scoped) = (old, false);
                r?;
            }
            self.rescope();
        }
        self.spend(0)
    }

    /// Count n characters of work; past WORK_MAX, while extra_checks runs, deny big-var once (a pass that lifts it
    /// leaves the rest unread). As Judge.spend.
    fn spend(&mut self, n: usize) -> R {
        self.work += n;
        if self.counting && self.work > WORK_MAX && !self.spent {
            self.spent = true;
            return self.deny("big-var", R_WORK);
        }
        Ok(())
    }

    /// The variables are those of self.snap: none assigned since, and procvars, tmpvars and allowvars only grow, so
    /// equal sizes are equal sets. As Judge.pristine.
    fn pristine(&self) -> bool {
        let s = &self.snap;
        !self.vars_dirty
            && self.cfg_home == s.cfg_home
            && self.procvars.len() == s.procvars.len()
            && self.tmpvars.len() == s.tmpvars.len()
            && self.allowvars.len() == s.allowvars.len()
    }

    /// The variables now: self.snap while pristine (work 1), else a new copy, counted as one plus the number of
    /// variables plus the characters of the names in the sets (what copying it costs; names and values are shared).
    /// As Judge.snapshot.
    fn snapshot(&mut self) -> Result<Rc<Snap>, Denial> {
        if self.pristine() {
            self.spend(1)?;
            return Ok(self.snap.clone());
        }
        let members: usize = self.procvars.iter().chain(&self.tmpvars).chain(&self.allowvars).map(|x| x.chars().count()).sum();
        let cost = 1 + self.vars.len() + members;
        self.spend(cost)?;
        self.serial += 1;
        self.snap = Rc::new(Snap {
            vars: self.vars.clone(),
            procvars: self.procvars.clone(),
            tmpvars: self.tmpvars.clone(),
            allowvars: self.allowvars.clone(),
            cfg_home: self.cfg_home,
            serial: self.serial,
            cost,
        });
        self.vars_dirty = false;
        Ok(self.snap.clone())
    }

    /// Make the variables those of snapshot st: nothing to do (work 1) when they are already, else its cost. As
    /// Judge.restore.
    fn restore(&mut self, st: &Rc<Snap>) -> R {
        if Rc::ptr_eq(st, &self.snap) && self.pristine() {
            return self.spend(1);
        }
        self.spend(st.cost)?;
        self.vars = st.vars.clone();
        (self.procvars, self.tmpvars, self.allowvars) = (st.procvars.clone(), st.tmpvars.clone(), st.allowvars.clone());
        self.cfg_home = st.cfg_home;
        self.snap = st.clone();
        self.vars_dirty = false;
        Ok(())
    }

    /// Queue what x makes for extra_checks with the variables now. made: the characters made for it (expanded words),
    /// counted as work so that the queue holds no more than WORK_MAX of them. As Judge.queue.
    fn queue(&mut self, x: impl FnOnce() -> Extra, on_device: bool, depth: u32, queued: bool, made: usize) -> R {
        self.work += made + self.tainted.len();
        if self.work <= WORK_MAX {
            let st = self.snapshot()?;
            self.extra.push_back((x(), on_device, depth, queued, st, self.scoped, self.tainted.clone()));
        }
        Ok(())
    }

    fn evaluate(&mut self, text: &str, on_device: bool, depth: u32, view: bool) -> R {
        self.evaluate_c(text, on_device, depth, view, false)
    }

    /// Judge.evaluate; carry: see heredocs.
    fn evaluate_c(&mut self, text: &str, on_device: bool, depth: u32, view: bool, carry: bool) -> R {
        if depth > 4 || py_strip(text).is_empty() {
            return Ok(());
        }
        if self.counting {
            // extra_checks reads it, once per text, depth and variables
            if !self.spent {
                self.spend(text.chars().count())?;
            }
            if self.spent {
                return Ok(());
            }
            // a text that decodes alike is read alike as a view and not (mode 2, Python None)
            let mode = if decodes(text) { view as u8 } else { 2 } + 4 * carry as u8 + 8 * self.scoped as u8;
            if self.pristine() && !self.read.insert((text.to_string(), depth, on_device, self.snap.serial, mode)) {
                return Ok(());
            }
        }
        let (hmain, main, bodies) = if view {
            // extra_checks: the text as bash reads it
            let (hmain, bodies) = heredocs(text, carry);
            let main = ansi_c(&hmain); // quotes read again without the here-doc bodies
            (hmain, main, bodies)
        } else {
            if decodes(text) {
                self.queue(|| Extra::View(text.to_string(), carry), on_device, depth, self.queued, 0)?;
            }
            let flat = nest_view(text, true).0;
            if flat != text {
                self.queue(|| Extra::Nest(flat), on_device, depth, self.queued, 0)?;
            }
            if text.contains('{') && text.contains('}') {
                // bash expands `{a,b}` before it runs the words (brace_view)
                self.queue(|| Extra::Brace(text.to_string()), on_device, depth, self.queued, 0)?;
            }
            let text = text.replace("\\\n", " ");
            let (hmain, bodies) = heredocs(&text, carry);
            let main = strip_comments(&hmain);
            (hmain, main, bodies)
        };
        // variables filled from a process listing, for `pids=$(pgrep x); kill $pids`
        scan_procvars(&main, &mut self.procvars, &["pgrep", "pidof", "ps"]);
        self.tmpvars.extend(tmp_vars(&main));
        // variables filled from a substitution that names f8-allow, for `X=$(which f8-allow); "$X" --rule r`
        scan_allowvars(&main, &mut self.allowvars);
        let mut toks = lex(&main);
        // kill $(pgrep ...) / kill `ps ... | awk ...`
        // Python rescans from every `kill` token (O(n^2)); every live scan sees the same tokens
        // and stops at the same breaker, so one pass with an "inside a kill scan" flag is equivalent.
        let mut scanning = false;
        for t in &toks {
            let skip = matches!(t.as_str(), "$" | "`" | "(") || t.starts_with("$(");
            if scanning && !skip {
                if matches!(basename(t), "pgrep" | "pidof" | "ps") || proc_word(t) {
                    self.deny("kill", R_KILL)?;
                }
                // '' is an argument, not a separator
                if !t.is_empty() && all_punct(t) && t != "(" && t != "`" {
                    scanning = false;
                }
            }
            if basename(t) == "kill" {
                scanning = true;
            }
        }
        let here = !on_device && !self.cwd0.is_empty();
        let mut ctx = Ctx {
            cwd_frozen: here && fz(&self.cwd0),
            cwd_live: here && live_dir(&glob_sub(&self.cwd0)),
            cwd: if here { self.cwd0.clone() } else { String::new() },
            ..Ctx::default()
        };
        let (mut seg, mut piped): (Vec<String>, bool) = (Vec::new(), false);
        // an unquoted $(…) or `…` in command position: (closer, open depth, names f8-allow); `args` then holds
        // true while the words after it (its arguments) are collected
        let (mut sub, mut args, mut ticks): (Option<(char, i64, bool)>, bool, usize) = (None, false, 0);
        // per open `(` or backtick: self.alog.len() at it, the variables then when read scoped, which it is
        let mut par: Vec<(usize, Option<HashMap<Rc<str>, Rc<str>>>, char)> = Vec::new();
        toks.push(";".into());
        for t in toks {
            if (!t.is_empty() && all_punct(&t) && !(t.contains('<') || t.contains('>'))) || t == "<(" || t == ">(" {
                ctx.piped_in = piped;
                self.seg_end = t.clone();
                // opening: the stack as the separator's characters before its first backtick leave it (`)\`` closes)
                let mut kinds: Vec<char> = par.iter().map(|p| p.2).collect();
                for c in t.split('`').next().unwrap_or("").chars() {
                    if c == ')' && kinds.last().is_some_and(|k| *k != '`') {
                        kinds.pop();
                    } else if c == '(' {
                        kinds.push(c);
                    }
                }
                self.tick_open = t.contains('`') && kinds.last() != Some(&'`');
                self.head = None;
                self.command(&seg, &mut ctx, on_device, depth, false)?;
                // a subshell's variables are its own (nested)
                for ch in t.chars().filter(|x| matches!(x, '(' | ')' | '`')) {
                    if ch != '(' && par.last().is_some_and(|p| (p.2 == '`') == (ch == '`')) {
                        // the innermost one ends here
                        if let Some((n, saved, _)) = par.pop() {
                            self.sub_end(n, saved);
                        }
                    } else if ch != ')' {
                        let saved = if self.scoped {
                            self.spend(1 + self.vars.len())?;
                            Some(self.vars.clone())
                        } else {
                            None
                        };
                        par.push((self.alog.len(), saved, ch));
                    }
                }
                // what an echo/printf writes into a pipe: script text when the next command is an interpreter
                ctx.pipe_text = if seg.first().is_some_and(|x| x == "echo" || x == "printf") { Some(seg[1..].join(" ")) } else { None };
                if args {
                    args = false;
                    if !allow_info(&seg) {
                        self.deny_zh("guard-pass", R_PASS.into(), String::new(), allow_hint(&seg))?;
                    }
                }
                let count = |c: char| t.chars().filter(|&x| x == c).count() as i64;
                if let Some((closer, depth_now, hit)) = sub {
                    let d = depth_now + if closer == ')' { count('(') - count(')') } else { -count('`') };
                    sub = Some((closer, d, hit));
                    if d <= 0 {
                        if hit && t.chars().eq([closer]) {
                            args = true;
                        } else if hit {
                            self.deny("guard-pass", R_PASS)?;
                        }
                        sub = None;
                    }
                } else if self.head.as_deref() == Some("$") && t.starts_with('(') {
                    sub = Some((')', count('(') - count(')'), false));
                } else if self.head.as_deref() == Some("")
                    && t.starts_with('`')
                    && ticks % 2 == 0
                    && !seg.last().is_some_and(|x| x.ends_with('='))
                {
                    sub = if count('`') == 1 { Some(('`', 1, false)) } else { None };
                }
                ticks += count('`') as usize;
                ctx.pipe_seg = std::mem::take(&mut seg); // what it writes into a shell (echo_out, in extra_checks)
                let core = t.replace('\n', "");
                if core == "|" || core == "|&" {
                    piped = true;
                } else if core.is_empty() && piped {
                    // newline right after a pipe continues the pipeline
                } else {
                    piped = false;
                    ctx.pipe_frozen = false;
                }
            } else {
                if let Some(s) = sub.as_mut() {
                    s.2 |= allow_word(&t);
                }
                seg.push(t);
            }
        }
        if bodies.iter().any(|(h, _)| h.contains('|')) {
            // with the variables as the bodies below are judged
            self.queue(|| Extra::Pipe(hmain.clone(), bodies.clone()), on_device, depth + 1, self.queued, 0)?;
        }
        for (hline, body) in bodies {
            let ptoks = lex(&hline);
            let words: Vec<&str> = ptoks.iter().map(|w| basename(w)).collect();
            // a body fed to python/perl/node/ruby is script text, judged like `python3 -c` text (rule 16)
            if words.iter().any(|w| interp(w)) && (allow_word(&body) || pass_word(&body, &ctx.cwd, &self.tmpvars)) {
                self.deny("guard-pass", R_PASS)?;
            }
            if words.iter().any(|w| has(SHELLS, w) || *w == "su" || *w == "eval") {
                self.nested(&body, on_device, depth + 1, heredoc_queued(&ptoks), false)?;
            } else if (words.contains(&"adb") || words.contains(&"f8-adb")) && ptoks.iter().any(|t| t == "shell") {
                self.evaluate(&body, true, depth + 1, false)?;
            }
            if words.iter().any(|w| has(PATCHERS, w)) {
                self.patch_check(&patch_paths(&body), &ctx)?;
            }
        }
        // a one-off workdir does not move the session
        if depth == 0 && self.client == "hermes" && ctx.cd_seen {
            if ctx.cwd_frozen {
                self.deny("cd-state", R_CD)?;
            }
            if ctx.cwd_live {
                self.deny("cd-state", R_CD)?;
            }
        }
        Ok(())
    }

    /// Hermes keeps shell variables between commands: a protected path stored now is used unseen later.
    fn var_check(&mut self, values: &[String]) -> R {
        if self.client != "hermes" {
            return Ok(());
        }
        for v in values {
            if fz(v) {
                self.deny("env-state", R_ENV)?;
            }
            if lv(v) || live_dir(&glob_sub(v)) {
                self.deny("env-state", R_ENV)?;
            }
        }
        Ok(())
    }

    fn patch_check(&mut self, paths: &[String], ctx: &Ctx) -> R {
        for p in paths {
            let rel = !starts_abs(p);
            if fz(p) || (ctx.cwd_frozen && rel) {
                self.deny("frozen", R_FROZEN)?;
            }
            let r = resolve(p, &ctx.cwd);
            if lv(p) || lv(&r) {
                self.deny("live-direct", R_LIVE)?;
            }
            if pass_target(&r) {
                self.deny("guard-pass", R_PASS)?;
            }
            if scan_tool(&r) {
                self.deny("scan-off", R_SCAN_OFF)?;
            }
        }
        Ok(())
    }

    /// re.sub(ref, ..., t)
    /// re.sub(ref, ..., t), or None once it passes `cap` chars. Python builds the whole string
    /// and then checks len(); stopping early gives the same verdict without the memory blow-up.
    fn sub_refs(&mut self, c: &[char], last_close: Option<usize>, cap: usize) -> Option<String> {
        let (mut out, mut n, mut i) = (String::new(), 0usize, 0);
        while i < c.len() {
            if let Some((end, name, dflt)) = ref_at(c, i, last_close) {
                self.leak |= self.tainted.contains(name.as_str()); // Judge.var
                match (self.vars.get(name.as_str()), dflt) {
                    (Some(v), _) => {
                        n += v.chars().count();
                        out.push_str(v);
                    }
                    (None, Some(d)) => {
                        n += d.chars().count();
                        out.push_str(&d);
                    }
                    (None, None) => {
                        n += end - i;
                        out.extend(&c[i..end]);
                    }
                }
                i = end;
            } else {
                n += 1;
                out.push(c[i]);
                i += 1;
            }
            if n > cap {
                return None;
            }
        }
        Some(out)
    }

    /// Set shell variable k, logging its name when the value is new (Judge.alog).
    fn assign(&mut self, k: &str, v: &str) {
        let k: Rc<str> = Rc::from(k);
        if self.vars.get(&k).map(|x| &**x) != Some(v) {
            self.alog.push(k.clone());
        }
        self.vars.insert(k, Rc::from(v));
    }

    fn expand(&mut self, toks: &[String]) -> Result<Vec<String>, Denial> {
        let mut out = Vec::new();
        for t in toks {
            let c: Vec<char> = t.chars().collect();
            let last_close = c.iter().rposition(|&x| x == '}');
            // `A=$A$A` repeated doubles each time; stop before memory runs out
            let Some(v) = self.sub_refs(&c, last_close, 65536) else {
                self.deny("big-var", R_BIG)?;
                out.push(t.clone());
                continue;
            };
            // re.fullmatch(ref, t)
            if ref_at(&c, 0, last_close).is_some_and(|(end, _, _)| end == c.len()) {
                if v != *t {
                    out.extend(py_split(&v));
                } else {
                    out.push(t.clone());
                }
                continue;
            }
            if py_split(&v).len() > py_split(t).len() {
                self.spread.push(v.clone()); // bash splits it unquoted; read as one word here (rule 7 only)
            }
            out.push(v);
        }
        if self.counting {
            // extra_checks reads the words
            self.spend(out.iter().map(|w| w.chars().count()).sum())?;
        }
        Ok(out)
    }

    /// The second reading of a command with a `time` that has options: what it denies, queues and counts stays; what
    /// it assigns, exports, evals or cds to does not reach the first reading: ctx is a copy, the variables are put
    /// back. As Judge.time_read.
    fn time_read(&mut self, toks: &[String], ctx: &Ctx, on_device: bool, depth: u32) -> R {
        let st = (
            self.vars.clone(),
            self.procvars.clone(),
            self.tmpvars.clone(),
            self.allowvars.clone(),
            self.cfg_home,
            self.tainted.clone(),
            self.head.clone(),
            self.word.clone(),
        );
        let (n, dirty, serial) = (self.alog.len(), self.vars_dirty, self.serial);
        let r = self.command(toks, &mut ctx.clone(), on_device, depth, true);
        let word = std::mem::take(&mut self.word); // a deny raised here logs the word of the command it denied
        (self.vars, self.procvars, self.tmpvars, self.allowvars, self.cfg_home, self.tainted, self.head, self.word) = st;
        if r.is_err() {
            self.word = word;
        }
        self.alog.truncate(n);
        self.vars_dirty = dirty || self.serial != serial; // a snapshot it took is not of these variables
        r
    }

    /// topt: the second reading of a command with a `time` that has options (see there).
    fn command(&mut self, toks: &[String], ctx: &mut Ctx, on_device: bool, depth: u32, topt: bool) -> R {
        let (toks0, mut timed) = (toks, false);
        if toks.is_empty() {
            self.head = Some(String::new());
            return Ok(());
        }
        let cut = self.seg_end.contains('`'); // read before the substitutions below evaluate (and reset it)
        // the last word was cut by an unquoted $(…): `a$` before the `(`; the rest of it and the words after are unseen
        let scut = self.seg_end.contains('(') && toks.last().is_some_and(|t| t.ends_with('$'));
        let tick = self.tick_open; // an opening backtick: unlike `cut`, not the end of `x=\`gh pr list\``
        let wrapped = toks.iter().any(|t| has(HEAVY_QUEUE, basename(t)));
        for t in toks {
            // $(...) / `...` inside quoted tokens still run
            for inner in substs(t) {
                // rule 17 skips them when f8-heavy may run them (`f8-heavy bash -c '… $(npm test)'`), and quoted
                // backticks: here they look the same as Markdown in a message (`--body "\`npm test\` passes"`)
                self.nested(&inner, on_device, depth + 1, wrapped || t.contains('`'), false)?;
            }
        }
        self.head = None; // the command word once wrappers are stripped ("" when none): see evaluate
        let raw0 = toks[0].as_str();
        let frozen_ctx = ctx.pipe_frozen || ctx.blk_frozen > 0;
        let skip = has(SKIP_SEG, raw0);
        if topt {
            // the first reading counted the block
        } else if has(BLOCK_OPEN, raw0) || skip {
            if frozen_ctx || (skip && toks.iter().any(|t| fz(t))) {
                ctx.blk_frozen += 1;
            }
        } else if has(BLOCK_CLOSE, raw0) {
            ctx.blk_frozen = ctx.blk_frozen.saturating_sub(1);
        }
        self.spread = Vec::new();
        let toks = self.expand(toks)?;
        let spread = std::mem::take(&mut self.spread);
        // redirections
        let (mut args, mut writes, mut herestr): (Vec<String>, Vec<String>, Vec<String>) = (Vec::new(), Vec::new(), Vec::new());
        let mut stdin_in = ctx.piped_in; // input from a pipe, file or here-doc: not an interactive shell
        let mut i = 0;
        while i < toks.len() {
            let t = &toks[i];
            if !t.is_empty() && t.chars().all(|c| "<>&|".contains(c)) && (t.contains('<') || t.contains('>')) {
                if t.contains('<') {
                    stdin_in = true;
                }
                if args.last().is_some_and(|a| py_isdigit(a)) {
                    args.pop();
                }
                let tgt = toks.get(i + 1).map_or("", |s| s.as_str());
                if t == "<<<" {
                    herestr.push(tgt.to_string());
                }
                // `>&2`/`>&-` are dups, `>& f` writes f
                if t.contains('>') && !py_isdigit(tgt) && tgt != "-" {
                    writes.push(tgt.to_string());
                }
                i += 2;
                continue;
            }
            args.push(t.clone());
            i += 1;
        }
        // a redirect writes even with no command word or an early-return one (`> f`, `X=1 > f`, `export X=1 > f`)
        if writes_outside_tmp(&writes) {
            if writes.iter().any(|t| fz(t)) || frozen_ctx || ctx.cwd_frozen {
                self.deny("frozen", R_FROZEN)?;
            }
            if writes.iter().any(|t| lv(t) || lv(&resolve(t, &ctx.cwd))) {
                self.deny("live-direct", R_LIVE)?;
            }
            if writes.iter().any(|t| pass_target(&resolve(t, &ctx.cwd))) {
                self.deny("guard-pass", R_PASS)?;
            }
        }
        // keywords, assignments, wrappers
        let mut env: HashMap<String, String> = HashMap::new();
        let mut in_xargs = false;
        let mut xrepl = String::new(); // the replace string of a plain `xargs -I`
        let mut queued = false;
        let mut home_off = false; // env -u HOME / -i: git reads no ~/.gitconfig
        let mut a: &[String] = &args;
        let skip_opts = |mut a: &[String], two: &[&str]| -> usize {
            let len0 = a.len();
            while a.first().is_some_and(|x| x.starts_with('-')) {
                a = &a[if has(two, &a[0]) { a.len().min(2) } else { 1 }..];
            }
            len0 - a.len()
        };
        let mut split_read = false; // once a command: each would read it all again
        while let Some(first) = a.first() {
            if !self.splitting && !split_read && spread.contains(first) {
                let parts = py_split(first);
                if parts.len() > 1 {
                    // `gh$x`, x=' api': bash runs the words it splits into. Read a second time with them, on copies
                    // (time_read), so that reading only adds denies: this one goes on with the word whole (88c01f5).
                    // That reading expands the words again (a `$y` in the value too: more denies only) and splits
                    // none: `x=' nice$x'; nice$x` would split for ever
                    let mut t2: Vec<String> = args[..args.len() - a.len()].to_vec();
                    t2.extend(parts);
                    t2.extend(a[1..].iter().cloned());
                    self.splitting = true;
                    split_read = true;
                    let r = self.time_read(&t2, ctx, on_device, depth);
                    self.splitting = false;
                    r?;
                }
            }
            let b = basename(first);
            if b == "time" && a.get(1).is_some_and(|x| x.starts_with('-')) {
                // bash runs the word after time's options. 88c01f5 goes on with the option as the command word (below):
                // the command is read a second time with the options skipped, on copies (time_read), so that
                // reading only adds denies
                if topt {
                    a = &a[1..];
                    a = &a[skip_opts(a, TIME_OPTS)..];
                    continue;
                }
                if !timed {
                    timed = true;
                    self.time_read(toks0, ctx, on_device, depth)?;
                }
            }
            if has(KEYWORDS, first) {
                a = &a[1..];
            } else if has(SKIP_SEG, first) {
                if (first == "for" || first == "select") && a.get(1).is_some_and(|v| scan_name(v)) {
                    // `set -a` exports the loop variable
                    self.deny("scan-off", R_SCAN_OFF)?;
                }
                return Ok(());
            } else if first.starts_with("F8_SHIP_SCAN+=") || first.starts_with("F8_SHIP_SCAN[") {
                // rule 18: += and an element set it too
                self.deny("scan-off", R_SCAN_OFF)?;
            } else if let Some((k, v)) = assign_split(first) {
                env.insert(k.to_string(), v.to_string());
                a = &a[1..];
                if k == "F8_SHIP_SCAN" || v == "F8_SHIP_SCAN" {
                    // rule 18: f8-ship would run this in place of the leak scanner
                    self.deny("scan-off", R_SCAN_OFF)?;
                }
                if a.is_empty() && k == "HOME" {
                    // HOME is exported already: a later git reads another ~/.gitconfig
                    self.cfg_home = true;
                }
                if a.is_empty() {
                    // a bare assignment sets a shell variable; a prefix one is per-command only
                    // `x=$(...)` is split by the lexer; a variable that names f8-allow stays a reference (rule 16)
                    self.vars_dirty = true;
                    for (k, v) in &env {
                        if v != "$" && v != "`" && !self.allowvars.contains(k) {
                            self.assign(k, v);
                        }
                    }
                    let vals: Vec<String> = env.values().cloned().collect();
                    self.var_check(&vals)?;
                }
            } else if matches!(b, "export" | "local" | "declare" | "readonly" | "typeset") {
                // `declare -p F8_SHIP_SCAN` prints it and `export -n F8_SHIP_SCAN` unexports it: the bare name passes
                // (`export -p NAME` exports it: only `export -n` is quiet there)
                // bash reads options only up to the first operand or `--`: `export F8_SHIP_SCAN -n` exports it
                let quiet = lead_opts(&a[1..]).iter().any(|x| dash_letters(x, if b == "export" { 'n' } else { 'p' }, true));
                if a[1..].iter().any(|x| scan_var(x) && !(quiet && x == "F8_SHIP_SCAN")) {
                    self.deny("scan-off", R_SCAN_OFF)?;
                }
                if (b == "export" || a[1..].iter().any(|x| dash_letters(x, 'x', true))) && a[1..].iter().any(|x| cfg_name(x)) {
                    self.cfg_home = true;
                }
                for x in &a[1..] {
                    if let Some((k, v)) = assign_split(x) {
                        if !self.allowvars.contains(k) {
                            self.vars_dirty = true;
                            self.assign(k, v);
                        }
                        self.var_check(&[v.to_string()])?;
                    }
                }
                return Ok(());
            } else if b == "unset" {
                if a[1..].iter().any(|x| x == "HOME") {
                    // a later git reads no ~/.gitconfig
                    self.cfg_home = true;
                }
                return Ok(());
            } else if matches!(b, "command" | "exec" | "nohup" | "time" | "f8-heavy" | "f8-shot" | "builtin") {
                queued |= has(HEAVY_QUEUE, b);
                a = &a[1..];
            } else if b == "rtk" {
                a = &a[if a.len() > 1 && a[1] == "bypass" { 2 } else { 1 }..];
            } else if matches!(b, "env" | "sudo" | "nice" | "stdbuf" | "setsid" | "ionice" | "chrt" | "taskset") {
                a = &a[1..];
                if b == "env" {
                    // env -S / --split-string: the string is a command line of its own
                    let mut k = 0;
                    while k < a.len() && a[k].starts_with('-') {
                        let o = a[k].as_str();
                        if o == "--split-string" || o.starts_with("--split-string=") || o.starts_with("-S") {
                            let head = if let Some(h) = o.strip_prefix("--split-string=") {
                                h.to_string()
                            } else if let Some(h) = o.strip_prefix("-S") {
                                h.to_string()
                            } else {
                                String::new()
                            };
                            // after xargs, env splits what xargs put into the string (`-I{} env -S'gh api x {}'`)
                            // into words of their own, and appends its words: read as xargs adding words. Its options
                            // are left out: none changes what runs, and joined back into text a value (`-d ' '`,
                            // `-E ''`) would eat a word
                            let mut parts: Vec<String> = if in_xargs { vec!["xargs".to_string()] } else { Vec::new() };
                            if !head.is_empty() {
                                parts.push(head);
                            }
                            parts.extend(a[k + 1..].iter().cloned());
                            return self.nested(&parts.join(" "), on_device, depth + 1, queued, false);
                        }
                        if ["-", "-i", "--ignore-environment", "-uHOME", "--unset=HOME"].contains(&o)
                            || ((o == "-u" || o == "--unset") && a.get(k + 1).is_some_and(|v| v == "HOME"))
                        {
                            home_off = true; // git reads no ~/.gitconfig without HOME
                        }
                        k += if ["-u", "--unset", "-n", "-g", "-c", "-C", "-p"].contains(&o) { 2 } else { 1 };
                    }
                }
                a = &a[skip_opts(a, &["-u", "--unset", "-n", "-g", "-c", "-C", "-p"])..];
            } else if b == "timeout" {
                a = &a[1..];
                a = &a[skip_opts(a, &["-k", "-s"])..];
                a = &a[a.len().min(1)..]; // duration
            } else if b == "xargs" {
                in_xargs = true;
                a = &a[1..];
                // `xargs -I{} gh api repos/o/r/actions/runs/{}/artifacts`: each input line replaces {} inside a word and
                // adds none. Only -I (once) with -r, -0 or -t: -n and -L after it turn it off
                let (mut k, mut ri, mut plain): (usize, Vec<&str>, bool) = (0, Vec::new(), true);
                while k < a.len() && a[k].starts_with('-') {
                    let o = a[k].as_str();
                    let n = if ["-n", "-I", "-P", "-L", "-d", "-s", "-a", "-E"].contains(&o) { 2 } else { 1 };
                    if o.starts_with("-I") {
                        ri.push(if n == 2 { a.get(k + 1).map_or("", |s| s.as_str()) } else { &o[2..] });
                    } else if !matches!(o, "-r" | "-0" | "-t") {
                        plain = false;
                    }
                    k += n;
                }
                a = &a[k.min(a.len())..];
                if ri.len() == 1 && !ri[0].is_empty() && plain && a.len() > 1 && !a[0].contains(ri[0]) {
                    xrepl = ri[0].to_string();
                }
            } else if b == "eval" {
                return self.nested(&a[1..].join(" "), on_device, depth + 1, queued, true);
            } else if has(SHELLS, b) || b == "su" {
                for k in 1..a.len() {
                    if dash_letters(&a[k], 'c', false) && k + 1 < a.len() {
                        return self.nested(&a[k + 1], on_device, depth + 1, queued, false);
                    }
                }
                break;
            } else {
                break;
            }
        }
        if a.is_empty() {
            self.head = Some(String::new());
            return Ok(());
        }
        let head = a[0].clone();
        self.head = Some(head.clone());
        let mut arg0 = a[0].clone();
        let mut w = basename(&arg0).to_string();
        let mut rest: Vec<String> = a[1..].to_vec();
        self.word = w.clone();
        if w == "f8-adb" {
            // the f8-adb wrapper always talks to the 5038 server
            arg0 = "adb".into();
            w = "adb".into();
            rest.insert(0, "5038".to_string());
            rest.insert(0, "-P".to_string());
        }
        if !(on_device || queued || self.queued) {
            let mut words = rest.clone();
            if in_xargs {
                words.push("$".into()); // xargs adds words the guard cannot see
            }
            if let Some(c) = heavy_class(&w, &words) {
                self.heavy.push((c, w.clone()));
            }
        }
        // allv = {**self.vars, **env}; only these two keys are ever read
        let allv = |k: &str| env.get(k).cloned().or_else(|| self.vars.get(k).map(|v| v.to_string()));
        let all_display = allv("DISPLAY");
        let all_port = allv("ANDROID_ADB_SERVER_PORT");
        // what the rules below read of it
        self.leak |= self.tainted.contains("DISPLAY") || self.tainted.contains("ANDROID_ADB_SERVER_PORT");
        if has(PATCHERS, &w) {
            self.patch_check(&patch_paths(&rest.join("\n")), ctx)?;
        }
        if !self.client.is_empty()
            && (has(SHELLS, &w) || w == "su")
            && !stdin_in
            && rest.iter().all(|a| a.starts_with('-'))
            && !rest.iter().any(|a| a == "--version" || a == "--help")
        {
            self.deny("tty", R_TTY)?;
        }

        let raw_rest = rest.clone(); // rule 7 reads options before the message stripping (`gh pr merge -m` is a flag)
        // message arguments of git/gh are prose ($(...) inside them was evaluated above)
        if w == "git" || w == "gh" {
            let (mut kept, mut skip) = (Vec::new(), false);
            for x in rest {
                if skip {
                    skip = false;
                    continue;
                }
                if has(MSG_FLAGS, &x) {
                    skip = true;
                    continue;
                }
                if x.split_once('=').is_some_and(|(k, _)| has(MSG_FLAGS, k)) {
                    continue;
                }
                // a short cluster ending in the message flag takes the next word (`git commit -am msg`); one with
                // text after it holds the message itself (`-m"msg"`, `-am"msg"`, gh `-t"title"`)
                // Python: re.match(r'-[A-Za-z]*?[m]', x) for git, [bt] for gh
                let flags = if w == "git" { "m" } else { "bt" };
                let xs: Vec<char> = x.chars().collect();
                let lead = if xs.first() == Some(&'-') {
                    xs[1..].iter().take_while(|c| c.is_ascii_alphabetic()).position(|c| flags.contains(*c)).map(|p| p + 2)
                } else {
                    None
                };
                if let Some(end) = lead {
                    skip = end == xs.len();
                    continue;
                }
                kept.push(x);
            }
            rest = kept;
        }
        let alltok: Vec<String> = std::iter::once(arg0.clone()).chain(rest.iter().cloned()).collect();
        // rule 7: publishing goes through f8-ship (Claude only; other clients are out of scope)
        // git/gh config from the environment can define aliases (GIT_CONFIG_*, GH_CONFIG_DIR) the Judge cannot see
        let cfg_env = env.iter().any(|(k, v)| {
            ["GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GH_CONFIG_DIR"].contains(&k.as_str())
                || k.starts_with("GIT_CONFIG_KEY_")
                || (["GIT_CONFIG", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"].contains(&k.as_str()) && v != "/dev/null")
        });
        let mut ro = is_ro(&w, &rest);
        if w == "tee" {
            // tee is read-only except for the files it writes
            writes.extend(rest.iter().filter(|x| !x.starts_with('-')).cloned());
            ro = true;
        }
        if w == "sort" {
            for (k, x) in rest.iter().enumerate() {
                if (x == "-o" || x == "--output") && k + 1 < rest.len() {
                    writes.push(rest[k + 1].clone());
                } else if (x.starts_with("-o") || x.starts_with("--output=")) && x.chars().count() > 2 {
                    writes.push(match x.split_once('=') {
                        Some((_, v)) => v.to_string(),
                        None => x.chars().skip(2).collect(),
                    });
                }
            }
        }

        // catastrophic: GitHub, publishing, recursive deletes, block devices, the guard itself, memory. Judged before
        // the f8-ship reroute, so `gh api -X DELETE repos/o/r` is repo-delete, not ship.
        self.catastrophic(&w, &rest, &raw_rest, ctx, on_device, &writes)?;
        if self.client.is_empty() && (w == "git" || w == "gh") && (cfg_env || publishes(&w, &raw_rest, cut, in_xargs, scut, tick, &spread, &xrepl)) {
            self.deny("ship", R_SHIP)?;
        }
        // rule 18: git that turns the pre-push scan off (every client; a Claude push was denied as ship above)
        if w == "git"
            && hooks_off(&raw_rest, self.cfg_home || home_off || env.keys().any(|k| k.starts_with("GIT_CONFIG") || k == "HOME"))
        {
            self.deny("scan-off", R_SCAN_OFF)?;
        }
        // the variables these builtins set: printf -v NAME, read [-a NAME] NAME..., mapfile/readarray [ARRAY]
        if matches!(w.as_str(), "printf" | "read" | "mapfile" | "readarray") {
            let (takes, name) = match w.as_str() {
                "printf" => ("v", Some('v')),
                "read" => ("adinNptu", Some('a')),
                _ => ("dnOsuCc", None),
            };
            let (named, pos) = getopt_words(&raw_rest, takes, name);
            if named.iter().chain(if w == "printf" { [].iter() } else { pos.iter() }).any(|x| scan_name(x)) {
                self.deny("scan-off", R_SCAN_OFF)?;
            }
        }

        // rule 2: broad kill
        if !ro {
            let bases: Vec<&str> = alltok.iter().map(|t| basename(t)).collect();
            if bases.iter().any(|b| matches!(*b, "pkill" | "killall" | "killall5")) {
                self.deny("kill", R_KILL)?;
            }
            if let Some(k) = bases.iter().position(|b| *b == "kill") {
                let ka = &alltok[k + 1..];
                if in_xargs || ka.iter().any(|x| x.contains("pgrep") || x.contains("pidof")) {
                    self.deny("kill", R_KILL)?;
                }
                if let Some(p) = ka.iter().position(|x| x == "-1") {
                    if !ka[p + 1..].iter().any(|x| py_isdigit(x)) {
                        self.deny("kill", R_KILL)?;
                    }
                }
                if ka.iter().any(|x| x == "0")
                    || ka.iter().any(|x| var_ref_name(x).is_some_and(|n| self.procvars.contains(&n)))
                {
                    self.deny("kill", R_KILL)?;
                }
            }
            if w == "fuser" && rest.iter().any(|x| dash_letters(x, 'k', true)) {
                self.deny("kill", R_KILL)?;
            }
        }

        // rule 1: Stable package / display :1
        if w == "am" && rest.first().is_some_and(|x| x == "kill-all") {
            self.deny("stable", R_STABLE)?;
        }
        let is_adb = w == "adb" || w == "scrcpy";
        let runs_cmd = matches!(
            w.as_str(),
            "watch" | "strace" | "ltrace" | "flock" | "proot-distro" | "parallel" | "script" | "unbuffer"
        ) || (w == "find" && any_in(&["-exec", "-execdir", "-ok", "-okdir"], &rest));
        if !is_adb && runs_cmd {
            // wrappers that run their argument as a command
            if let Some(k) = rest.iter().position(|t| matches!(basename(t), "adb" | "scrcpy" | "f8-adb")) {
                self.command(&rest[k..], &mut ctx.clone(), on_device, depth + 1, false)?;
            }
        }
        let first_is = |x: &str| rest.first().is_some_and(|r| r == x);
        if w.starts_with("f8desk") && any_in(&["stop", "restart", "kill"], &rest) {
            self.deny("desktop-session", R_DISP)?;
        }
        if !is_adb && !ro && alltok.iter().any(|t| stable(t)) {
            let ok = has(RO_ANDROID, &w)
                || (w == "pm" && rest.first().is_some_and(|r| matches!(r.as_str(), "list" | "path" | "dump")))
                || (w == "cmd"
                    && first_is("package")
                    && rest.len() > 1
                    && matches!(rest[1].as_str(), "list" | "path" | "dump" | "resolve-activity"));
            if !ok {
                self.deny("stable", R_STABLE)?;
            }
        }
        if (has(X11_GPU, &w) || has(X11_SESSION, &w)) && !on_device {
            let mut disp = all_display;
            for (k, x) in rest.iter().enumerate() {
                if matches!(x.as_str(), "--display" | "-display" | "-d") && k + 1 < rest.len() {
                    disp = Some(rest[k + 1].clone());
                } else if let Some(v) = x.strip_prefix("--display=") {
                    disp = Some(v.to_string());
                }
            }
            if disp.is_none_or(|d| display_one(&d)) {
                if has(X11_GPU, &w) {
                    self.deny("gpu-client", R_GPU)?;
                } else {
                    self.deny("desktop-session", R_SESSION)?;
                }
            }
        }
        if w == "termux-x11" && rest.iter().any(|x| colon_one(x)) {
            self.deny("display", R_DISP)?;
        }

        // rule 3: adb lane
        if is_adb && !on_device {
            if rest.iter().any(|t| p5037(t)) || p5037(all_port.as_deref().unwrap_or("")) {
                self.deny("adb-port", R_ADB)?;
            }
            let mut port_ok = all_port.as_deref() == Some("5038");
            for (k, x) in rest.iter().enumerate() {
                let nxt = rest.get(k + 1).map_or("", |s| s.as_str());
                if (x == "-P" && nxt == "5038")
                    || x == "-P5038"
                    || (x == "-L" && matches!(nxt, "tcp:5038" | "tcp:localhost:5038" | "tcp:127.0.0.1:5038"))
                {
                    port_ok = true;
                }
            }
            if !port_ok {
                self.deny("adb-port", R_ADB)?;
            }
            if w == "adb" {
                let (mut k, mut sub) = (0, None);
                while k < rest.len() {
                    // skip global options
                    if matches!(rest[k].as_str(), "-P" | "-s" | "-L" | "-H" | "-t") {
                        k += 2;
                    } else if rest[k].starts_with('-') {
                        k += 1;
                    } else {
                        sub = Some(rest[k].as_str());
                        break;
                    }
                }
                if matches!(sub, Some("shell" | "exec-out")) {
                    let mut inner = &rest[k + 1..];
                    while inner.first().is_some_and(|x| x.starts_with('-')) {
                        inner = &inner[1..];
                    }
                    if !inner.is_empty() {
                        // adb joins args; the device shell re-parses
                        self.evaluate(&inner.join(" "), true, depth + 1, false)?;
                    } else if !self.client.is_empty() && !stdin_in {
                        self.deny("tty", R_TTY)?;
                    }
                } else if !matches!(sub, None | Some("logcat" | "devices" | "get-state" | "get-serialno" | "version"))
                    && rest.iter().any(|t| stable(t))
                {
                    self.deny("stable", R_STABLE)?;
                }
            }
        }

        // rule 5: frozen evidence
        if w == "cd" || w == "pushd" {
            ctx.cd_seen = true;
            let tgt = rest.first().map_or("~", |s| s.as_str());
            let rel = !starts_abs(tgt) && !tgt.contains("..");
            ctx.cwd_frozen = fz(tgt) || (ctx.cwd_frozen && rel);
            ctx.cwd_live = live_dir(&glob_sub(tgt)) || (ctx.cwd_live && rel);
            ctx.cwd = if tgt == "-" { String::new() } else { resolve(tgt, &ctx.cwd) };
            return Ok(());
        }
        if w == "popd" {
            ctx.cwd = String::new();
        }
        if matches!(w.as_str(), "mv" | "rm" | "rmdir") && rest.iter().any(|x| evid_parent(x)) {
            self.deny("frozen", R_FROZEN)?;
        }
        let mentions_frozen = alltok.iter().chain(&writes).any(|t| fz(t));
        if mentions_frozen || frozen_ctx || ctx.cwd_frozen {
            if mentions_frozen {
                ctx.pipe_frozen = true;
            }
            if w == "cp" || w == "rsync" {
                let d = dest(&rest);
                if fz(&d) || (ctx.cwd_frozen && !starts_abs(&d)) {
                    self.deny("frozen", R_FROZEN)?;
                }
            } else if !ro {
                self.deny("frozen", R_FROZEN)?;
            }
            if writes_outside_tmp(&writes) {
                self.deny("frozen", R_FROZEN)?;
            }
        }

        // rule 4: a positively identified write to a live artifact. Mentioning or running one is fine, and so is
        // running the repo's deploy scripts (deploy-proot-candidate.sh, ...): running a script is not a write form.
        let tg: Vec<String> = write_targets(&w, &rest, false).into_iter().chain(writes.iter().cloned()).collect();
        if tg.iter().any(|t| lv(t) || lv(&resolve(t, &ctx.cwd))) {
            self.deny("live-direct", R_LIVE)?;
        }
        if matches!(w.as_str(), "cp" | "rsync" | "install" | "ln") {
            let d = dest(&rest);
            let mut srcs = rest
                .iter()
                .filter(|x| !x.starts_with('-') && **x != d)
                .map(|x| basename(x.trim_end_matches('/')));
            if live_dir(&glob_sub(&resolve(&d, &ctx.cwd))) && srcs.any(live_name) {
                self.deny("live-direct", R_LIVE)?;
            }
        }
        let tg: Vec<String> = write_targets(&w, &rest, true).into_iter().chain(writes.iter().cloned()).collect();
        if tg.iter().any(|t| pass_target(&resolve(t, &ctx.cwd))) {
            self.deny("guard-pass", R_PASS)?;
        }
        // rule 18: a positively identified write to the installed leak-scan tools
        if write_targets(&w, &rest, false).iter().chain(writes.iter()).any(|t| scan_tool(&resolve(t, &ctx.cwd)))
            || scan_copy(&w, &rest, &ctx.cwd)
        {
            self.deny("scan-off", R_SCAN_OFF)?;
        }
        // a tree copied, moved or linked to where it can become the pass directory, or an archive extracted at or
        // above it: its contents are not known
        if matches!(w.as_str(), "cp" | "mv" | "rsync" | "ln") {
            let dt = dest(&rest);
            let d = resolve(&dt, &ctx.cwd);
            for a in &rest {
                if a.starts_with('-') || *a == dt {
                    continue;
                }
                let b = if w == "rsync" && a.ends_with('/') { None } else { Some(basename(a.trim_end_matches('/'))) };
                if pass_tree(&d, b.filter(|b| !matches!(*b, "" | "." | ".."))) {
                    self.deny("guard-pass", R_PASS)?;
                }
            }
        }
        if w == "tar" && tar_extracts(&rest) || w == "unzip" {
            let mut xd = if w == "tar" { opt_values(&rest, "-C", Some("--directory")) } else { opt_values(&rest, "-d", None) };
            if xd.is_empty() && w == "tar" {
                xd.push(ctx.cwd.clone());
            }
            if xd.iter().any(|x| pass_tree(&resolve(x, &ctx.cwd), None)) {
                self.deny("guard-pass", R_PASS)?;
            }
        }
        // rule 16: only the user runs f8-allow (except --list/--help/-h). A run is f8-allow as the command word, a
        // $(…)/`…` there or a variable that names it, the script of an interpreter or launcher, or a path-like
        // f8-allow inside python -c/perl -e/node -e text. Naming it as an argument (which, grep, git add) is no run.
        let (k, text) = script_of(&w, &rest, false);
        let mut run: Option<Vec<String>> = None;
        if basename(&head) == "f8-allow"
            || substs(&head).iter().any(|s| allow_word(s))
            || var_ref_name(&head).is_some_and(|n| self.allowvars.contains(&n))
        {
            run = Some(rest.clone());
        } else if let Some(k) = k.filter(|&k| basename(&rest[k]) == "f8-allow") {
            run = Some(rest[k + 1..].to_vec());
        } else if text.as_deref().is_some_and(|t| !has(SHELLS, &w) && allow_word(t)) {
            run = Some(Vec::new());
        } else if has(AWKS, &w) && awk_programs(&rest).iter().any(|p| awk_runs_allow(p)) {
            run = Some(Vec::new());
        } else if w == "find" || has(LAUNCHERS, &w) {
            // find -exec CMD, watch CMD, flock LOCK CMD, ...
            for (i, a) in rest.iter().enumerate() {
                if basename(a) == "f8-allow" && (w != "find" || (i > 0 && has(FIND_RUN, &rest[i - 1]))) {
                    run = Some(rest[i + 1..].to_vec());
                    break;
                }
            }
        }
        if let Some(run) = run.filter(|r| !allow_info(r)) {
            self.deny_zh("guard-pass", R_PASS.into(), String::new(), allow_hint(&run))?;
        }
        // a here-string fed to an interpreter is script text, like `python3 -c` text
        if interp(&w) && herestr.iter().any(|s| allow_word(s) || pass_word(s, &ctx.cwd, &self.tmpvars)) {
            self.deny("guard-pass", R_PASS)?;
        }
        // and so is what echo/printf pipes into an interpreter that reads its stdin (no script operand, or `-`)
        let pt = if ctx.piped_in { ctx.pipe_text.as_deref() } else { None };
        if interp(&w)
            && k.is_none()
            && text.is_none()
            && pt.is_some_and(|p| allow_word(p) || pass_word(p, &ctx.cwd, &self.tmpvars))
        {
            self.deny("guard-pass", R_PASS)?;
        }
        // and only f8-allow writes passes: a command that is not read-only must not name the pass directory or the
        // state directory as a whole; the other files there (the decision log) only take no positive write. A plain
        // sed `s|…|…|` script is pattern text, not a file operand.
        let pats = if w == "sed" { sed_scripts(&rest) } else { Vec::new() };
        let ro_state = has(STATE_RO, &w) && (!matches!(w.as_str(), "find" | "xxd") || is_ro(&w, &rest));
        if writes.iter().any(|t| pass_word(t, &ctx.cwd, &self.tmpvars))
            || (!ro_state && alltok.iter().any(|t| !pats.contains(t) && pass_word(t, &ctx.cwd, &self.tmpvars)))
        {
            self.deny("guard-pass", R_PASS)?;
        }
        let sw = state_writes(&w, &rest);
        if writes.iter().chain(sw.iter().filter(|t| !pats.contains(t))).any(|t| state_word(t, &ctx.cwd)) {
            self.deny("guard-pass", R_PASS)?;
        }
        if has(SHELLS, &w) && (!herestr.is_empty() || ctx.piped_in) {
            // what it may read from stdin, for extra_checks
            let seg = if ctx.piped_in { Some(&ctx.pipe_seg) } else { None };
            let made = rest.iter().chain(&herestr).map(|s| s.chars().count()).sum();
            let q = self.queued || queued;
            self.queue(|| Extra::Stdin(w, rest, herestr, seg.cloned()), on_device, depth + 1, q, made)?;
        }
        Ok(())
    }

    fn catastrophic(&mut self, w: &str, rest: &[String], raw_rest: &[String], ctx: &Ctx, on_device: bool, writes: &[String]) -> R {
        let helped = raw_rest.iter().any(|a| matches!(a.as_str(), "--help" | "-h" | "--version"));
        if w == "gh" && !helped {
            let pos = positional(raw_rest, GH_VALUED);
            let p2 = |a: &str, b: &str| pos.len() >= 2 && pos[0] == a && pos[1] == b;
            if p2("repo", "delete") {
                self.deny("repo-delete", R_REPO_DEL)?;
            }
            if pos.first().is_some_and(|x| x == "api") && pos.len() > 1 {
                let mut ep = pos[1].as_str();
                for pre in ["https://api.github.com/", "/"] {
                    if let Some(r) = ep.strip_prefix(pre) {
                        ep = r;
                    }
                }
                let segs: Vec<&str> = ep.trim_end_matches('/').split('/').collect();
                if segs.len() == 3 && segs[0] == "repos" && segs.iter().all(|s| !s.is_empty()) {
                    let method = gh_method(raw_rest).unwrap_or_default().to_uppercase();
                    if method == "DELETE" {
                        self.deny("repo-delete", R_REPO_DEL)?;
                    }
                    if method == "PATCH" && gh_fields(raw_rest).iter().any(|f| f == "private=false" || f == "visibility=public") {
                        self.deny("make-public", R_PUBLIC)?;
                    }
                }
            }
            let public = raw_rest.iter().any(|a| a == "--public" || a == "--public=true");
            if (p2("repo", "create") && public) || (p2("gist", "create") && (public || raw_rest.iter().any(|a| a == "-p"))) {
                self.deny("make-public", R_PUBLIC)?;
            }
            if p2("repo", "edit")
                && raw_rest.iter().enumerate().any(|(k, a)| {
                    a == "--visibility=public" || (a == "--visibility" && raw_rest.get(k + 1).is_some_and(|n| n == "public"))
                })
            {
                self.deny("make-public", R_PUBLIC)?;
            }
            if p2("pr", "create") {
                for (k, a) in raw_rest.iter().enumerate() {
                    let v = if (a == "-R" || a == "--repo") && k + 1 < raw_rest.len() {
                        raw_rest[k + 1].clone()
                    } else if let Some(v) = a.strip_prefix("--repo=") {
                        v.to_string()
                    } else if a.starts_with("-R") && a.chars().count() > 2 {
                        a[2..].to_string()
                    } else {
                        continue;
                    };
                    let mut v = v.to_lowercase();
                    for pre in ["https://", "http://", "github.com/"] {
                        if let Some(r) = v.strip_prefix(pre) {
                            v = r.to_string();
                        }
                    }
                    let mut v = v.trim_end_matches('/').to_string();
                    if v.ends_with(".git") {
                        v.truncate(v.len() - 4);
                    }
                    if v == "termux/termux-x11" {
                        self.deny("make-public", R_PUBLIC)?;
                    }
                }
            }
        }
        if w == "npm"
            && !helped
            && positional(raw_rest, &[]).first().is_some_and(|x| x == "publish")
            && !raw_rest.iter().any(|a| a == "--dry-run")
        {
            self.deny("make-public", R_PUBLIC)?;
        }
        // recursive deletes of a root, and deletes of the guard
        let cwd = ctx.cwd.clone();
        let mut dels: Vec<(String, bool)> = Vec::new();
        if w == "rm" {
            let (mut end, mut opts) = (false, Vec::new());
            for a in rest {
                if !end && a == "--" {
                    end = true;
                } else if !end && a.starts_with('-') && a != "-" {
                    opts.push(a);
                } else {
                    dels.push((a.clone(), false));
                }
            }
            let rec = opts.iter().any(|a| {
                *a == "--recursive"
                    || a.strip_prefix('-').is_some_and(|r| {
                        !r.is_empty() && r.chars().all(|c| c.is_ascii_alphabetic()) && r.contains(['r', 'R'])
                    })
            });
            for x in dels.iter_mut() {
                x.1 = rec;
            }
        } else if w == "rmdir" || w == "unlink" {
            dels = rest.iter().filter(|a| !a.starts_with('-')).map(|a| (a.clone(), false)).collect();
        } else if w == "find" && rest.iter().any(|a| a == "-delete") && !any_in(FIND_TESTS, rest) {
            // a filtered find is a targeted delete
            let mut k = 0;
            while k < rest.len() && matches!(rest[k].as_str(), "-H" | "-L" | "-P") {
                k += 1;
            }
            while k < rest.len() && !(rest[k].starts_with('-') || rest[k].starts_with('(') || rest[k].starts_with('!')) {
                dels.push((rest[k].clone(), true));
                k += 1;
            }
        } else if w == "rsync" && rest.iter().any(|a| a == "--del" || a.starts_with("--delete")) {
            dels = vec![(dest(rest), true)];
        }
        for (t, rec) in &dels {
            let p = resolve(t, &cwd);
            if *rec && del_root(&p) {
                self.deny("delete-root", R_DEL_ROOT)?;
            }
            if guard_target(&p, *rec) {
                self.deny("guard-delete", R_GUARD)?;
            }
            if *rec && state_target(&p) {
                self.deny_zh("guard-delete", R_GUARD_STATE.into(), ZH_GUARD_STATE.into(), String::new())?;
            }
        }
        if w == "mv" {
            let d = dest(rest);
            for a in rest {
                if !a.starts_with('-') && *a != d && guard_target(&resolve(a, &cwd), true) {
                    self.deny("guard-delete", R_GUARD)?;
                }
                if !a.starts_with('-') && *a != d && state_target(&resolve(a, &cwd)) {
                    self.deny_zh("guard-delete", R_GUARD_STATE.into(), ZH_GUARD_STATE.into(), String::new())?;
                }
            }
        }
        // cp, cat/tee/echo > onto a disk
        let cp_dest = if w == "cp" { vec![dest(rest)] } else { vec![] };
        if ((w.starts_with("mkfs") || has(DISK_TOOLS, w)) && !helped)
            || (w == "dd" && rest.iter().any(|a| a.strip_prefix("of=").is_some_and(block_dev)))
            || writes.iter().chain(&cp_dest).any(|t| raw_dev(&resolve(t, &cwd)))
        {
            self.deny("disk-device", R_DISK)?;
        }
        // an external agent CLI on low memory
        if !on_device && !helped {
            let p0 = subcommand(rest, if w == "codex" { &["exec"] } else { &["chat"] });
            let ext = (w == "hermes" && p0 == Some("chat"))
                || (w == "codex" && p0 == Some("exec"))
                || (w == "agy" && rest.iter().any(|a| a == "-p" || a == "--prompt" || a.starts_with("--prompt=")))
                || (w == "claude" && rest.iter().any(|a| a == "-p" || a == "--print"));
            if ext {
                if let Some(kb) = mem_kb() {
                    let v = env_str("F8_REDLINE_EXT_MIN_MB").unwrap_or_default();
                    let mb = if !v.is_empty() && v.len() <= 9 && v.chars().all(|c| c.is_ascii_digit()) {
                        v.parse::<u64>().unwrap_or(EXT_MIN_MB)
                    } else {
                        EXT_MIN_MB
                    };
                    if kb < mb * 1024 {
                        self.deny_zh(
                            "mem-external",
                            format!("MemAvailable {} MB < {mb} MB: an external agent CLI (about 2.6 GB at cold start) now could get all of Termux killed by lmkd.", kb / 1024),
                            format!(
                                "現在可用記憶體只有 {} MB（門檻 {mb} MB），再啟動外部代理程式（Hermes、AGY、Codex 或 Claude）可能讓系統把整個 Termux 關掉。",
                                kb / 1024
                            ),
                            String::new(),
                        )?;
                    }
                }
            }
        }
        Ok(())
    }
}

/// Python allow_hint: the f8-allow command an agent tried to run itself, for the user to run instead ("" when not clear).
fn allow_hint(rest: &[String]) -> String {
    let head = &rest[..rest.len().saturating_sub(1)];
    let val = |k: &str| head.iter().position(|a| a == k).map(|i| rest[i + 1].clone());
    let rule = val("--rule");
    let mut dur = val("--for").unwrap_or_else(|| "3h".into());
    let cs: Vec<char> = dur.chars().collect();
    let ok = cs.len() >= 2 && "smhd".contains(cs[cs.len() - 1]) && cs[..cs.len() - 1].iter().all(|c| c.is_ascii_digit());
    // f8-allow refuses 0 and more than 24 h (Python's int has no overflow: one that overflows u64 is too long)
    let unit: u64 = match cs.last() {
        Some('s') => 1,
        Some('m') => 60,
        Some('h') => 3600,
        _ => 86400,
    };
    let secs = ok.then(|| cs[..cs.len() - 1].iter().collect::<String>().parse::<u64>().ok()).flatten();
    if !secs.and_then(|n| n.checked_mul(unit)).is_some_and(|s| 0 < s && s <= 24 * 3600) {
        dur = "3h".into();
    }
    let shas: Vec<String> = rest
        .iter()
        .filter(|a| a.chars().count() == 12 && a.chars().all(|c| c.is_ascii_hexdigit()))
        .map(|a| a.to_ascii_lowercase())
        .collect();
    match rule {
        // f8-allow refuses these with --rule
        Some(r) if has(NEVER_PASS, &r) || has(NO_RULE, &r) || r == "unknown-client" => NO_HINT.to_string(),
        Some(r) if has(RULE_IDS, &r) => format!("放行幾小時：f8-allow --rule {r} --for {dur}"),
        None if shas.len() == 1 => format!("只放行這一次：f8-allow {}", shas[0]),
        _ => String::new(),
    }
}

/// The f8-allow invocations an agent may run: exactly --list, --help or -h (Python ALLOW_INFO).
fn allow_info(a: &[String]) -> bool {
    a.len() == 1 && matches!(a[0].as_str(), "--list" | "--help" | "-h")
}

/// A command that runs script text or its stdin as code: python*, perl, node, ruby, deno, bun, php, lua (Python:
/// interp).
fn interp(w: &str) -> bool {
    matches!(w, "perl" | "node" | "nodejs" | "ruby" | "deno" | "bun" | "php" | "lua")
        || w.strip_prefix("python").is_some_and(|r| r.chars().all(|c| c.is_ascii_digit() || c == '.'))
}

/// One sed `s` command with no w/e flag (`s|old|new|g`): pattern text, not a file it writes or runs.
fn plain_subst(s: &str) -> bool {
    let c: Vec<char> = s.chars().collect();
    if c.len() < 2 || c[0] != 's' || c[1] == '\\' || c[1] == '\n' {
        return false;
    }
    let (d, mut i, mut n) = (c[1], 2, 0);
    while i < c.len() && n < 2 {
        if c[i] == '\\' {
            i += 2;
            continue;
        }
        if c[i] == d {
            n += 1;
        }
        i += 1;
    }
    n == 2 && c[i.min(c.len())..].iter().all(|x| "gpiImM0123456789".contains(*x))
}

/// The script words of a sed command (`-e X`, `--expression=X`, else the first operand) that are one plain `s`
/// command (Judge.sed_scripts).
fn sed_scripts(rest: &[String]) -> Vec<String> {
    let (mut out, mut k, mut explicit, mut first): (Vec<String>, usize, bool, Option<String>) = (Vec::new(), 0, false, None);
    while k < rest.len() {
        let a = rest[k].as_str();
        if matches!(a, "-e" | "--expression" | "-f" | "--file") {
            explicit = true;
            if matches!(a, "-e" | "--expression") && k + 1 < rest.len() {
                out.push(rest[k + 1].clone());
            }
            k += 2;
        } else if a.starts_with("--expression=") || a.starts_with("--file=") {
            explicit = true;
            if let Some(v) = a.strip_prefix("--expression=") {
                out.push(v.to_string());
            }
            k += 1;
        } else if a == "-l" || a == "--line-length" {
            k += 2;
        } else if a.starts_with('-') && a != "-" {
            k += 1;
        } else {
            if first.is_none() {
                first = Some(a.to_string());
            }
            k += 1;
        }
    }
    if !explicit {
        out.extend(first);
    }
    out.into_iter().filter(|s| plain_subst(s)).collect()
}

/// The text without the bodies of here-docs fed to an interpreter, for pgrep-loop and regex-bomb (Judge.shell_text).
fn shell_text(text: &str) -> String {
    let (main, bodies) = heredocs(text, false);
    let fed = |h: &str| lex(h).iter().any(|w| interp(basename(w)));
    if !bodies.iter().any(|(h, _)| fed(h)) {
        return text.to_string();
    }
    let mut out = main;
    for (h, b) in &bodies {
        if !fed(h) {
            out.push('\n');
            out.push_str(b);
        }
    }
    out
}

/// re.match(r'^(-[a-zA-Z0-9]*i|--in-place)', a): an in-place edit flag of sed, perl or ruby (`-i`, `-pi`, `-0pi`).
fn in_place(a: &str) -> bool {
    a.starts_with("--in-place")
        || a.strip_prefix('-').is_some_and(|r| r.chars().take_while(|c| c.is_ascii_alphanumeric()).any(|c| c == 'i'))
}

/// An interpreter's or `source`'s script: (index in rest of the script operand, inline text), as Judge.script_of.
/// plus: a shell's `+x`/`+o posix` is an option too (extra_checks only).
fn script_of(w: &str, rest: &[String], plus: bool) -> (Option<usize>, Option<String>) {
    if w == "source" || w == "." {
        return (if rest.is_empty() { None } else { Some(0) }, None);
    }
    if w == "deno" {
        // `deno eval TEXT`; any other subcommand (run, test, ...) names a script
        if rest.first().is_some_and(|a| a == "eval") {
            let t = rest[1..].join(" ");
            return (None, if t.is_empty() { None } else { Some(t) });
        }
        return (if rest.is_empty() { None } else { Some(0) }, None);
    }
    let python = w.strip_prefix("python").is_some_and(|r| r.chars().all(|c| c.is_ascii_digit() || c == '.'));
    let (inline, valued): (&str, &str) = if python {
        ("cm", "WX")
    } else if has(SHELLS, w) {
        ("cs", "oO")
    } else if let Some(&(_, i, v)) = INTERP.iter().find(|x| x.0 == w) {
        (i, v)
    } else {
        return (None, None);
    };
    let mut k = 0;
    while k < rest.len() {
        let a = rest[k].as_str();
        if a == "--" {
            k += 1;
            break;
        }
        if a == "-" || (!a.starts_with('-') && !(plus && has(SHELLS, w) && a.starts_with('+'))) {
            break;
        }
        if a.starts_with("--") {
            let key = a.split('=').next().unwrap_or(a);
            let n = INTERP_LONG.iter().find(|x| x.0 == key).map_or(0, |x| x.1);
            if n == 2 {
                let text = match a.split_once('=') {
                    Some((_, v)) => Some(v.to_string()),
                    None => rest.get(k + 1).cloned(),
                };
                return (None, text);
            }
            k += if n == 1 && !a.contains('=') { 2 } else { 1 };
            continue;
        }
        let cs: Vec<char> = a.chars().collect();
        for j in 1..cs.len() {
            let tail: String = cs[j + 1..].iter().collect();
            if inline.contains(cs[j]) {
                return (None, if tail.is_empty() { rest.get(k + 1).cloned() } else { Some(tail) });
            }
            if valued.contains(cs[j]) {
                if tail.is_empty() {
                    k += 1;
                }
                break;
            }
        }
        k += 1;
    }
    if k < rest.len() && rest[k] != "-" { (Some(k), None) } else { (None, None) }
}

/// Values of an option: `-o v`, `-ov`, `--output v`, `--output=v` (Judge.opt_values).
fn opt_values(rest: &[String], short: &str, long: Option<&str>) -> Vec<String> {
    let mut out = Vec::new();
    for (k, a) in rest.iter().enumerate() {
        if a == short || Some(a.as_str()) == long {
            if let Some(v) = rest.get(k + 1) {
                out.push(v.clone());
            }
        } else if let Some(v) = long.and_then(|l| a.strip_prefix(l)).and_then(|r| r.strip_prefix('=')) {
            out.push(v.to_string());
        } else if a.starts_with(short) && !a.starts_with("--") && a.len() > short.len() {
            out.push(a[short.len()..].to_string());
        }
    }
    out
}

/// tar -x, --extract, --get, a short cluster with x (`-xzf`) or an old-style first word with x (`xf`) (Python:
/// Judge.tar_extracts).
fn tar_extracts(rest: &[String]) -> bool {
    let letters_x = |r: &str| r.chars().all(|c| c.is_ascii_alphabetic()) && r.contains('x');
    rest.iter().enumerate().any(|(k, a)| {
        matches!(a.as_str(), "-x" | "--extract" | "--get")
            || a.strip_prefix('-').is_some_and(letters_x)
            || (k == 0 && letters_x(a))
    })
}

/// Files a command positively writes or removes, for the decision log (wider than write_targets).
fn state_writes(w: &str, rest: &[String]) -> Vec<String> {
    let mut out = write_targets(w, rest, false);
    if w == "ln" || (matches!(w, "perl" | "ruby") && rest.iter().any(|a| in_place(a))) {
        out.extend(rest.iter().filter(|a| !a.starts_with('-')).cloned());
    }
    match w {
        "tar" => out.extend(opt_values(rest, "-C", Some("--directory"))),
        "unzip" => out.extend(opt_values(rest, "-d", None)),
        "curl" => out.extend(opt_values(rest, "-o", Some("--output"))),
        "wget" => out.extend(opt_values(rest, "-O", Some("--output-document"))),
        _ => {}
    }
    out
}

/// The -f/-F/--field/--raw-field values of a gh api call (pflag clusters read like gh_method).
fn gh_fields(rest: &[String]) -> Vec<String> {
    let mut out = Vec::new();
    for (k, a) in rest.iter().enumerate() {
        let nxt = rest.get(k + 1).cloned().unwrap_or_default();
        if a == "--field" || a == "--raw-field" {
            out.push(nxt);
        } else if let Some(v) = a.strip_prefix("--field=").or_else(|| a.strip_prefix("--raw-field=")) {
            out.push(v.to_string());
        } else if a.starts_with('-') && !a.starts_with("--") {
            let cs: Vec<char> = a.chars().collect();
            for i in 1..cs.len() {
                let c = cs[i];
                if c == 'f' || c == 'F' {
                    let att: String = cs[i + 1..].iter().collect();
                    out.push(if att.is_empty() { nxt.clone() } else { att.strip_prefix('=').map_or(att.clone(), |x| x.to_string()) });
                    break;
                }
                if "XRHqtpA".contains(c) {
                    break;
                }
            }
        }
    }
    out
}

/// The first word that is not an option or an option's value; a word in `subs` is never taken as a value.
fn subcommand<'a>(rest: &'a [String], subs: &[&str]) -> Option<&'a str> {
    let mut k = 0;
    while k < rest.len() {
        let a = &rest[k];
        if !a.starts_with('-') {
            return Some(a);
        }
        k += if !a.contains('=') && k + 1 < rest.len() && !rest[k + 1].starts_with('-') && !has(subs, &rest[k + 1]) {
            2
        } else {
            1
        };
    }
    None
}

/// Files a command positively writes or removes (redirections are handled separately).
fn write_targets(w: &str, rest: &[String], dest_only: bool) -> Vec<String> {
    let pos = || rest.iter().filter(|a| !a.starts_with('-')).cloned().collect::<Vec<_>>();
    match w {
        "cp" | "rsync" | "install" | "ln" => vec![dest(rest)],
        "mv" if dest_only => vec![dest(rest)],
        "mv" | "tee" | "touch" | "truncate" => pos(),
        "sed" | "awk" | "gawk" | "mawk" if !is_ro(w, rest) => pos(),
        "dd" => rest.iter().filter_map(|a| a.strip_prefix("of=")).map(String::from).collect(),
        _ if dest_only => vec![],
        "rm" | "rmdir" | "unlink" | "shred" | "chmod" | "chown" | "chgrp" => pos(),
        "find" if rest.iter().any(|a| a == "-delete") => pos(),
        _ => vec![],
    }
}

// rule 17 (heavy-direct): memory each class H1-H5 needs, in MB; mirrors HEAVY_NEED_MB in f8-redline.py (a test checks)
const HEAVY_NEED_MB: [u64; 5] = [3000, 1500, 1500, 1500, 1500];
const HEAVY_FLOOR_MB: u64 = 1500;
const HEAVY_RAMP_S: i64 = 120; // a job f8-heavy admitted less than this long ago is not visible in MemAvailable yet
const HEAVY_LOCK: &str = "/tmp/f8-heavy.lock"; // admissions are in <lock>.info and <lock>.2.info: "<epoch> <need MB>"
const HEAVY_QUEUE: &[&str] = &["f8-heavy", "f8-shot"];
const R_HEAVY: &str = ": run it as f8-heavy <cmd>, or f8-heavy bash -c '<cmds>' when it has cd, VAR=, a pipe or &&. It waits for memory up to 900 s, so use run_in_background; exit 75 = retry later.";
const CARGO_VALUED: &[&str] = &["-C", "--config", "-Z", "--color", "--manifest-path", "--target-dir", "-j", "--jobs"];
const TEST_VALUED: &[&str] = &["-t", "--testNamePattern", "-c", "--config", "-r", "--root", "--dir", "--project", "--outputFile"];

/// The package runners and their options that take a value (Python JS_RUN).
fn js_run(w: &str) -> Option<&'static [&'static str]> {
    Some(match w {
        "npx" => &["-p", "--package", "-w", "--workspace", "-c", "--call"],
        "npm" => &["-w", "--workspace", "--prefix", "-C", "--loglevel"],
        "pnpm" => &["-C", "--dir", "-F", "--filter", "--filter-prod", "--reporter", "--loglevel", "--workspace-concurrency"],
        "yarn" => &["--cwd"],
        _ => return None,
    })
}

/// The index of the first word of rest[k..] that is not an option or the value of one in `valued`.
fn operand(rest: &[String], mut k: usize, valued: &[&str]) -> Option<usize> {
    while k < rest.len() {
        if !rest[k].starts_with('-') {
            return Some(k);
        }
        k += if has(valued, &rest[k]) { 2 } else { 1 };
    }
    None
}

/// A word that names one file: its last component is `name.ext` (also `name.ext:12`) without a glob, or holds a
/// variable the guard cannot see (`"$f"`, `"$@"`; nearly always a short list in practice).
fn file_operand(a: &str) -> bool {
    let mut b = basename(a);
    if a.contains(['*', '?', '[']) {
        return false;
    }
    if b.contains('$') {
        return true;
    }
    while let Some((l, _)) = b.rsplit_once(':').filter(|(_, r)| !r.is_empty() && r.bytes().all(|c| c.is_ascii_digit())) {
        b = l;
    }
    let Some((stem, ext)) = b.rsplit_once('.') else { return false };
    !a.contains('{')
        && !stem.trim_matches('.').is_empty()
        && ext.starts_with(|c: char| c.is_ascii_alphabetic())
        && ext.bytes().all(|c| c.is_ascii_alphanumeric())
}

/// A test or build narrowed to 1-5 files. A word right after an option may be its value, so it counts only when it
/// names a file; any other word (a directory, a glob, a name filter) can stand for many files.
fn few_files(rest: &[String]) -> bool {
    let (mut n, mut k, mut opt) = (0, 0, false);
    while k < rest.len() {
        let a = &rest[k];
        if a.starts_with('-') {
            opt = a != "--" && !a.contains('=') && !has(TEST_VALUED, a); // the value of one in TEST_VALUED is skipped here
            k += if has(TEST_VALUED, a) { 2 } else { 1 };
            continue;
        }
        if file_operand(a) {
            n += 1;
        } else if !opt {
            return false;
        }
        opt = false;
        k += 1;
    }
    (1..=5).contains(&n)
}

/// The class (0-4 = H1-H5) of a simple command (w = its real first word's basename), as Python heavy_class.
fn heavy_class(w: &str, rest: &[String]) -> Option<usize> {
    if rest.iter().any(|a| a == "--help" || a == "-h" || a == "--version") {
        return None;
    }
    let (mut w, mut rest) = (w, rest);
    if w == "corepack" {
        // `corepack pnpm@9 build` runs pnpm; only here, so no other rule sees a different command word
        let k = operand(rest, 0, &[])?;
        w = rest[k].split('@').next().unwrap_or("");
        js_run(w)?; // corepack enable, prepare, use, ...
        rest = &rest[k + 1..];
    }
    if w == "cargo" {
        let k = operand(rest, usize::from(rest.first().is_some_and(|a| a.starts_with('+'))), CARGO_VALUED)?;
        return matches!(rest[k].as_str(), "build" | "test" | "check" | "clippy").then_some(4);
    }
    if let Some(valued) = js_run(w) {
        let mut k = operand(rest, 0, valued)?;
        if w != "npx" {
            let sub = rest[k].as_str();
            let exec = sub == "exec" || sub == "dlx";
            if sub == "run" || (w == "pnpm" && exec) {
                k = operand(rest, k + 1, valued)?;
            }
            if !exec && (rest[k] == "build" || rest[k] == "test" || rest[k].starts_with("test:")) {
                return (!few_files(&rest[k + 1..])).then_some(1);
            }
            if w == "npm" || (w == "pnpm" && !exec && sub != "playwright") {
                return None;
            }
        }
        w = basename(&rest[k]).split('@').next().unwrap_or(""); // `npx eslint@9 .`
        rest = &rest[k + 1..];
    }
    if matches!(rest, [v] if v == "-v" || v == "-V") {
        return None; // --version
    }
    let k = operand(rest, 0, &[]);
    let opt = |o: &str| rest.iter().take_while(|a| *a != "--").any(|a| a == o);
    match w {
        "playwright" => k.filter(|&k| rest[k] == "test" && !opt("--list")).map(|_| 0),
        "tsc" => (!opt("--init")).then_some(2),
        "eslint" => (!opt("--print-config")).then_some(2),
        "vitest" if rest.first().is_some_and(|a| a == "list") => None, // elsewhere: an option's value or a name filter
        "vitest" => {
            let mut args = rest.to_vec();
            if let Some(k) = k.filter(|&k| has(&["run", "watch", "dev", "related", "bench"], &args[k])) {
                args.remove(k);
            }
            (!few_files(&args)).then_some(3)
        }
        _ => None,
    }
}

/// Only f8-heavy/f8-shot runs the here-doc on this line (lexed): it runs the shell that is the here-doc's own command, or,
/// when that command is no shell (`cat <<E | f8-heavy bash`, `cat >x <<E && f8-heavy bash x`), every shell on the line. A
/// shell is run by the queue when the queue comes first in its simple command.
fn heredoc_queued(toks: &[String]) -> bool {
    let shell = |x: &str| has(SHELLS, x) || x == "su" || x == "eval";
    // for each simple command with a shell: is it queued
    let (mut seg, mut shells, mut own): (Vec<&str>, Vec<bool>, Option<bool>) = (Vec::new(), Vec::new(), None);
    for t in toks.iter().map(String::as_str).chain([";"]) {
        if (!t.is_empty() && all_punct(t) && !t.contains(['<', '>'])) || t == "<(" || t == ">(" {
            if seg.iter().any(|x| shell(basename(x))) {
                let queued = seg.iter().map(|x| basename(x)).find(|x| has(HEAVY_QUEUE, x) || shell(x)).is_some_and(|x| has(HEAVY_QUEUE, x));
                shells.push(queued);
                if own.is_none() && seg.iter().any(|x| x.starts_with("<<") && *x != "<<<") {
                    own = Some(queued);
                }
            }
            seg.clear();
        } else {
            seg.push(t);
        }
    }
    own.unwrap_or_else(|| shells.iter().all(|&q| q))
}

const PIPE_WRAPPERS: &[&str] = &[
    "command", "exec", "nohup", "time", "builtin", "f8-heavy", "f8-shot", "rtk", "env", "sudo", "nice", "stdbuf", "setsid",
    "ionice", "chrt", "taskset", "timeout", "xargs",
];

/// A simple command on this line (lexed) that may run a script read from the pipe: its command word, after assignments
/// and keywords, is a shell, su or eval, or a wrapper (`env`, `timeout`, `time -p`, `xargs`, a launcher, ...) with one
/// among its words. A shell named as an argument (`grep -c bash`, `: bash`) is not. A command word bash makes when it
/// runs (`$(…)`, `` `…` ``, `$X`, also after a wrapper) or an assignment of another form (`a+=1`, `a[0]=1`) falls back to
/// base's rule for an operator line: any word on the line. As Python pipe_shell.
fn pipe_shell(toks: &[String]) -> bool {
    let shell = |x: &str| has(SHELLS, x) || x == "su" || x == "eval";
    let mut seg: Vec<&str> = Vec::new();
    for t in toks.iter().map(String::as_str).chain([";"]) {
        if (!t.is_empty() && all_punct(t) && !t.contains(['<', '>'])) || t == "<(" || t == ">(" {
            let words: Vec<&str> = seg
                .iter()
                .copied()
                .skip_while(|x| assign_split(x).is_some() || (has(KEYWORDS, x) && *x != "time"))
                .collect();
            let names: Vec<&str> = words.iter().map(|x| basename(x)).collect();
            let wrap = names.first().is_some_and(|w| has(PIPE_WRAPPERS, w) || has(LAUNCHERS, w));
            let first = if wrap { &words[..] } else { &words[..words.len().min(1)] };
            if ((words.is_empty() || wrap) && t.contains('`'))
                || first.iter().any(|x| x.starts_with(['$', '`']))
                || words.first().is_some_and(|w| other_assign(w))
            {
                return toks.iter().any(|x| shell(basename(x)));
            }
            if names.first().is_some_and(|&w| shell(w) || (wrap && names.iter().any(|&x| shell(x)))) {
                return true;
            }
            seg.clear();
        } else {
            seg.push(t);
        }
    }
    false
}

/// ansi_c may read text otherwise than the first reading does (a `$'`, `$"`, backslash-newline or `#`). As Python
/// decodes.
fn decodes(text: &str) -> bool {
    text.contains("$'") || text.contains("$\"") || text.contains("\\\n") || text.contains('#')
}

/// The options of a `time` that take a value (time(1)); the keyword's `-p` and `--` take none. The command word is
/// the first word after its options. As time_opts.
const TIME_OPTS: &[&str] = &["-o", "-f", "--output", "--format"];
const NEST_DELIM: &str = " \t\n;&|()<>";
const NEST_CMD: &[&str] = &["then", "do", "else", "elif", "if", "while", "until", "{", "!", "time"]; // a command word follows

/// What nest_view is inside: 'C' a command text (the whole text, a `$(...)` body, or `$((...))` with arith), 'D' a
/// "..." string, 'B' a `${...}`. dq: the first reading's lexer is inside double quotes here. As NestFrame.
struct NestFrame {
    kind: char,
    dq: bool,
    sp: bool,                      // holds a quote, backslash, parenthesis, backtick, comment or here-doc
    q: bool,                       // C: a `$(...)` inside double quotes
    arith: bool,                   // C: `$((...))`
    par: usize,                    // C: open `(`
    cs: Vec<char>,                 // C: `case` states: W before `in`, P in a pattern, B in a branch
    cmd: bool,                     // C: a command word is next
    ws: bool,                      // C: a word starts here
    hd: VecDeque<(Vec<char>, bool)>, // C: here-docs not yet read: (end line, `<<-`)
    o0: usize,                     // C: where its `$(` is in the output
    b0: usize,                     // C: where its body starts in the text
    adj: bool,                     // C: its `$(` comes right after the opening quote of the string
    tr: bool,                      // D: its quotes are dropped (a "..." in a `${...}` in a "...")
    oq: isize,                     // D: where its (last) opening quote is in the output (-1: none)
    re: bool,                      // D: that quote was put there after a hoisted `$(...)`
    tm: u8,                        // C: the last word was `time` (1) or `time -p` (2), with only blanks since
}

impl NestFrame {
    fn new(kind: char, dq: bool) -> Self {
        NestFrame {
            kind,
            dq,
            sp: false,
            q: false,
            arith: false,
            par: 0,
            cs: Vec::new(),
            cmd: true,
            ws: true,
            hd: VecDeque::new(),
            o0: 0,
            b0: 0,
            adj: false,
            tr: false,
            oq: -1,
            re: false,
            tm: 0,
        }
    }
}

/// The text with the quotes inside a `$(...)` that is itself inside double quotes read as bash reads them: there `"`
/// starts a string of its own, while the first reading's lexer ends the outer one at it. -> (view, ok).
/// hoist: every such substitution that holds a quote, backslash, parenthesis, backtick, comment or here-doc is taken
/// out of its string, at every depth, so the lexer reads the body flat. not hoist: the outermost ones stay, with
/// each `"`, and each backslash before a `"` or a backslash, of the body escaped; ok is false when the text has
/// anything not supported there. As nest_view (the rules are spelled out there).
fn nest_view(text: &str, hoist: bool) -> (String, bool) {
    if !text.contains('"') || !text.contains("$(") && !text.contains('`') {
        return (text.to_string(), true);
    }
    let mut ok = hoist || !(text.contains("<<") || text.contains("\\\n") || text.contains('`') || text.contains("$'"));
    let c: Vec<char> = text.chars().collect();
    let n = c.len();
    let s = |a: usize, b: usize| -> String { c[a.min(n)..b.min(n)].iter().collect() };
    let find = |x: char, from: usize| -> Option<usize> { c[from.min(n)..].iter().position(|&y| y == x).map(|p| from + p) };
    // the end of a backtick substitution or a $'...' whose text starts at j: after the next `close` not escaped
    let skip = |mut j: usize, close: char| -> usize {
        while j < n && c[j] != close {
            j += if c[j] == '\\' { 2 } else { 1 };
        }
        (j + 1).min(n)
    };
    let (mut i, mut qn) = (0usize, 0usize);
    let mut out: Vec<String> = Vec::new();
    let mut lines: Option<[HashMap<&[char], Vec<usize>>; 2]> = None;
    let mut stack = vec![NestFrame::new('C', false)];
    // at `$(`
    macro_rules! push_sub {
        () => {{
            let p = stack.len() - 1;
            stack[p].sp = true;
            let mut f = NestFrame::new('C', false);
            if starts_at(&c, i, "$((") {
                f.arith = true;
                f.dq = stack[p].dq;
                f.par = 1;
                ok = ok && hoist;
                out.push("$((".into());
                i += 3;
            } else {
                f.q = stack[p].dq;
                f.o0 = out.len();
                f.b0 = i + 2;
                f.adj = stack[p].kind == 'D' && !stack[p].tr && stack[p].oq == out.len() as isize - 1;
                qn += f.q as usize;
                out.push("$(".into());
                i += 2;
            }
            stack.push(f);
        }};
    }
    // '...'
    macro_rules! skip_sq {
        ($top:expr) => {{
            let j = match find('\'', i + 1) {
                Some(j) => j,
                None => {
                    ok = false;
                    n - 1
                }
            };
            out.push(s(i, j + 1));
            i = j + 1;
            stack[$top].sp = true;
        }};
    }
    // a backtick substitution (close '`', from i + 1) or $'...' (close '\'', from i + 2)
    macro_rules! skip_to {
        ($top:expr, $from:expr, $close:expr) => {{
            let j = skip($from, $close);
            out.push(s(i, j));
            i = j;
            ok = false;
            stack[$top].sp = true;
        }};
    }
    while i < n {
        let top = stack.len() - 1;
        let ch = c[i];
        let kind = stack[top].kind;
        if ch == '\\' {
            out.push(s(i, i + 2));
            i += 2;
            let f = &mut stack[top];
            (f.sp, f.ws, f.cmd) = (true, false, false);
        } else if ch == '`' {
            skip_to!(top, i + 1, '`');
            (stack[top].ws, stack[top].cmd) = (false, false);
            let last = out.last_mut().unwrap();
            if hoist && stack[top].dq && last.contains('"') && last.len() > 1 && last.ends_with('`') {
                *last = format!("\"{last}\""); // as a `$(...)` that holds a quote
            }
        } else if kind == 'D' {
            if ch == '"' {
                let f = stack.pop().unwrap();
                stack[top - 1].sp = true;
                if f.re && f.oq == out.len() as isize - 1 {
                    out[f.oq as usize] = String::new(); // nothing after a hoisted `$(...)`: no empty string is left
                } else if !f.tr {
                    out.push("\"".into());
                }
                i += 1;
            } else if starts_at(&c, i, "$(") {
                push_sub!();
            } else if starts_at(&c, i, "${") {
                out.push("${".into());
                i += 2;
                stack.push(NestFrame::new('B', true));
            } else {
                let mut e = i;
                while e < n && !matches!(c[e], '\\' | '"' | '$' | '`') {
                    e += 1;
                }
                let e = e.max(i + 1);
                out.push(s(i, e));
                i = e;
            }
        } else if kind == 'B' {
            let dq = stack[top].dq;
            if ch == '}' {
                let f = stack.pop().unwrap();
                stack[top - 1].sp |= f.sp;
                out.push("}".into());
                i += 1;
            } else if ch == '"' {
                stack[top].sp = true;
                let mut d = NestFrame::new('D', true);
                if dq {
                    d.tr = true;
                    ok = false;
                } else {
                    out.push("\"".into());
                    d.oq = out.len() as isize - 1;
                }
                stack.push(d);
                i += 1;
            } else if ch == '\'' && !dq {
                skip_sq!(top);
            } else if starts_at(&c, i, "$(") {
                push_sub!();
            } else if starts_at(&c, i, "${") {
                out.push("${".into());
                i += 2;
                stack.push(NestFrame::new('B', dq));
            } else if starts_at(&c, i, "$'") && !dq {
                skip_to!(top, i + 2, '\'');
            } else {
                let mut e = i;
                while e < n && !matches!(c[e], '\\' | '"' | '\'' | '$' | '`' | '}') {
                    e += 1;
                }
                let e = e.max(i + 1);
                out.push(s(i, e));
                i = e;
            }
        } else if ch == '\'' {
            skip_sq!(top);
            (stack[top].ws, stack[top].cmd) = (false, false);
        } else if ch == '"' {
            let f = &mut stack[top];
            (f.sp, f.ws, f.cmd) = (true, false, false);
            out.push("\"".into());
            let mut d = NestFrame::new('D', true);
            d.oq = out.len() as isize - 1;
            stack.push(d);
            i += 1;
        } else if ch == '$' {
            if starts_at(&c, i, "$(") {
                push_sub!();
            } else if starts_at(&c, i, "${") {
                out.push("${".into());
                i += 2;
                let dq = stack[top].dq;
                stack.push(NestFrame::new('B', dq));
            } else if starts_at(&c, i, "$'") {
                skip_to!(top, i + 2, '\'');
            } else {
                ok = ok && !starts_at(&c, i, "$\"");
                out.push("$".into());
                i += 1;
            }
            (stack[top].ws, stack[top].cmd) = (false, false);
        } else if ch == '#' && stack[top].ws && !stack[top].arith {
            // a comment
            let e = find('\n', i).unwrap_or(n);
            out.push(s(i, e));
            i = e;
            stack[top].sp = true;
        } else if ch == '<' && starts_at(&c, i, "<<") && !stack[top].arith {
            if starts_at(&c, i, "<<<") {
                out.push("<<<".into());
                i += 3;
            } else {
                // a here-doc: its body starts after the next newline of this command text
                let mut k = i + 2;
                let tabs = c.get(k) == Some(&'-');
                k += tabs as usize;
                while k < n && matches!(c[k], ' ' | '\t') {
                    k += 1;
                }
                let (mut d, mut got): (Vec<char>, bool) = (Vec::new(), false);
                while k < n && !NEST_DELIM.contains(c[k]) {
                    let x = c[k];
                    if x == '\\' {
                        d.extend(c.get(k + 1));
                        k += 2;
                    } else if x == '\'' || x == '"' {
                        let Some(e) = find(x, k + 1) else { break };
                        d.extend(&c[k + 1..e]);
                        k = e + 1;
                    } else {
                        d.push(x);
                        k += 1;
                    }
                    got = true;
                }
                let k = k.min(n);
                if got {
                    stack[top].hd.push_back((d, tabs));
                }
                out.push(s(i, k));
                i = k;
                stack[top].sp = true;
            }
            (stack[top].ws, stack[top].tm) = (true, 0);
        } else if ch == '\n' {
            out.push("\n".into());
            i += 1;
            (stack[top].ws, stack[top].cmd, stack[top].tm) = (true, true, 0);
            if !stack[top].hd.is_empty() && lines.is_none() {
                // line -> where it starts, built once: an unterminated `<<X` per line is linear
                let (mut m, mut k): ([HashMap<&[char], Vec<usize>>; 2], usize) = (Default::default(), 0);
                for ln in c.split(|&x| x == '\n') {
                    m[0].entry(ln).or_default().push(k);
                    let t = ln.iter().position(|&x| x != '\t').unwrap_or(ln.len());
                    m[1].entry(&ln[t..]).or_default().push(k);
                    k += ln.len() + 1;
                }
                lines = Some(m);
            }
            while let Some((d, tabs)) = stack[top].hd.pop_front() {
                let idx = lines.as_ref().and_then(|m| m[tabs as usize].get(d.as_slice()));
                let k = idx.and_then(|v| v.get(v.partition_point(|&x| x < i)).copied());
                let Some(k) = k else {
                    stack[top].hd.clear(); // no end line: nothing is skipped
                    break;
                };
                let e = find('\n', k).map_or(n, |e| e + 1);
                out.push(s(i, e));
                i = e;
                stack[top].sp = true;
            }
        } else if NEST_DELIM.contains(ch) {
            let st = stack[top].cs.last().copied().unwrap_or(' ');
            let mut e = i + 1;
            if ch == '(' {
                stack[top].par += (st != 'P') as usize;
                stack[top].sp = true;
            } else if ch == ')' {
                if st == 'P' {
                    *stack[top].cs.last_mut().unwrap() = 'B';
                    stack[top].sp = true;
                } else if stack[top].par > 0 {
                    stack[top].par -= 1;
                    stack[top].sp = true;
                } else if top == 0 {
                    ok = false;
                } else {
                    // the end of this `$(...)`
                    let f = stack.pop().unwrap();
                    let p = top - 1;
                    stack[p].sp = true;
                    out.push(")".into());
                    i += 1;
                    if f.q {
                        qn -= 1;
                        if !f.sp {
                        } else if hoist {
                            let flat = stack[p].kind == 'D' && !stack[p].tr;
                            if f.adj {
                                out[stack[p].oq as usize] = String::new();
                            } else {
                                out[f.o0] = "\"$(".into();
                            }
                            out.push("\"".into());
                            if flat {
                                stack[p].oq = out.len() as isize - 1;
                                stack[p].re = true;
                            }
                        } else if qn > 0 {
                            ok = false;
                        } else {
                            let body = &c[f.b0..i - 1];
                            let mut d = 1i64;
                            for &x in body {
                                // substs ends the body where its count of parentheses does
                                d += (x == '(') as i64 - (x == ')') as i64;
                                if d == 0 {
                                    break;
                                }
                            }
                            ok = ok && d == 1;
                            out.truncate(f.o0 + 1);
                            let mut esc = String::new();
                            for (k, &x) in body.iter().enumerate() {
                                if x == '"' || (x == '\\' && matches!(body.get(k + 1), Some('\\' | '"'))) {
                                    esc.push('\\');
                                }
                                esc.push(x);
                            }
                            esc.push(')');
                            out.push(esc);
                        }
                    }
                    continue;
                }
            } else if ch == ';' && st == 'B' && matches!(c.get(i + 1), Some(';' | '&')) {
                *stack[top].cs.last_mut().unwrap() = 'P';
                e = i + 2;
            }
            out.push(s(i, e));
            i = e;
            let f = &mut stack[top];
            f.ws = true;
            f.cmd = f.cmd || !matches!(ch, ' ' | '\t' | '<' | '>');
            if !matches!(ch, ' ' | '\t') {
                f.tm = 0;
            }
        } else {
            let mut e = i;
            while e < n && !(NEST_DELIM.contains(c[e]) || matches!(c[e], '\'' | '"' | '\\' | '$' | '`')) {
                e += 1;
            }
            let w = s(i, e);
            let f = &mut stack[top];
            if f.ws && !f.arith && (e == n || NEST_DELIM.contains(c[e])) {
                // a whole plain word
                let st = f.cs.last().copied().unwrap_or(' ');
                if w == "case" {
                    // wherever it is: bash reads it as the keyword after `coproc [NAME]`, `function NAME` too
                    ok = ok && hoist;
                }
                if w == "case" && f.cmd {
                    f.cs.push('W');
                } else if w == "in" && st == 'W' {
                    *f.cs.last_mut().unwrap() = 'P';
                } else if w == "esac" && (st == 'P' || st == 'B' && f.cmd) {
                    f.cs.pop();
                }
                // `time [-p] [--]`: bash reads these two as options of the keyword, and a command word follows them
                let opt = f.cmd && (f.tm == 1 && w == "-p" || f.tm > 0 && w == "--");
                f.tm = if opt && w == "-p" {
                    2
                } else if f.cmd && w == "time" {
                    1
                } else {
                    0
                };
                f.cmd = opt || NEST_CMD.contains(&w.as_str());
            } else {
                (f.cmd, f.tm) = (false, 0);
            }
            out.push(w);
            i = e;
            f.ws = false;
        }
    }
    if stack.len() > 1 || stack[0].par > 0 || !stack[0].cs.is_empty() {
        ok = false;
    }
    (out.concat(), ok)
}

// ---------- brace expansion: bash 5.2 braces.c, for the brace reading of extra_checks (as the Python section) ----------
/// Python BraceBig: a brace expansion past its cap of words and characters, or nested past its depth.
struct BraceBig;

const INTMAX: i128 = i64::MAX as i128;
const INTMIN: i128 = i64::MIN as i128;
const BRACE_BS: char = '\0'; // a backslash a letter sequence made (bash cannot hold a NUL in a command)
const BRACE_DELIM: &str = " \t\n;&|()<>";
/// Python REDIR_OPS: the redirection operators, longest first.
const REDIR_OPS: [&str; 12] = ["<<<", "<<-", "&>>", "<<", "<&", "<>", ">>", ">&", ">|", "&>", "<", ">"];
const SH_DEPTH: u32 = 64; // nesting of quotes and substitutions sh_part_end follows; deeper, the rest is one part
const BRACE_DEPTH: u32 = 200; // brace groups brace_expand follows (each recurses); more: BraceBig
/// Python BRACE_STEPS, BRACE_MADE: one brace_view's budget of characters its scans pass over, and of words and
/// characters brace_expand makes in all. Past either: the view is None (big-var).
const BRACE_STEPS: i64 = 10 * WORK_MAX as i64;
const BRACE_MADE: i64 = 2 * WORK_MAX as i64;
thread_local! {
    /// Python brace_left: [steps, made] left, for all the brace readings of one command (decide sets it).
    static BRACE_LEFT: std::cell::Cell<(i64, i64)> = const { std::cell::Cell::new((BRACE_STEPS, BRACE_MADE)) };
}

/// Python brace_spend: spends k scan steps; false once they are spent (the scans then end at once).
fn brace_spend(k: usize) -> bool {
    BRACE_LEFT.with(|c| {
        let (s, m) = c.get();
        c.set((s - k as i64, m));
        s - (k as i64) >= 0
    })
}

fn brace_spent() -> bool {
    BRACE_LEFT.with(|c| c.get().0 < 0)
}

/// Python brace_make: spends k of the words and characters brace_expand may make; BraceBig past them.
fn brace_make(k: u128) -> Result<(), BraceBig> {
    BRACE_LEFT.with(|c| {
        let (s, m) = c.get();
        let m = m.saturating_sub(k.min(i64::MAX as u128) as i64);
        c.set((s, m));
        if m < 0 { Err(BraceBig) } else { Ok(()) }
    })
}

/// Python ASSIGN_WORD.match: `[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?\+?=` at the start.
fn assign_word(w: &[char]) -> bool {
    if !w.first().is_some_and(|&c| c == '_' || c.is_ascii_alphabetic()) {
        return false;
    }
    let mut k = 1;
    while k < w.len() && (w[k] == '_' || w[k].is_ascii_alphanumeric()) {
        k += 1;
    }
    let after = |k: usize| {
        let k = if w.get(k) == Some(&'+') { k + 1 } else { k };
        w.get(k) == Some(&'=')
    };
    if after(k) {
        return true;
    }
    if w.get(k) == Some(&'[') {
        if let Some(p) = w[k + 1..].iter().position(|&c| c == ']') {
            return after(k + 1 + p + 1);
        }
    }
    false
}

fn find_char(t: &[char], c: char, from: usize) -> Option<usize> {
    t.get(from..).and_then(|s| s.iter().position(|&x| x == c)).map(|p| from + p)
}

/// Python sh_part_end: the index after the part of a word t[i] opens, None when it opens none.
fn sh_part_end(t: &[char], i: usize, d: u32) -> Option<usize> {
    let (n, c) = (t.len(), t[i]);
    if d > SH_DEPTH {
        return Some(n);
    }
    let nx = t.get(i + 1).copied();
    if c == '\\' {
        return Some((i + 2).min(n));
    }
    if c == '\'' {
        return Some(find_char(t, '\'', i + 1).map_or(n, |j| j + 1));
    }
    if c == '"' {
        let mut j = i + 1;
        while j < n && t[j] != '"' {
            if t[j] == '\\' {
                j += 2;
            } else if t[j] == '`' || t[j] == '$' && matches!(t.get(j + 1), Some('(') | Some('{')) {
                j = sh_part_end(t, j, d + 1).unwrap_or(j + 1);
            } else {
                j += 1;
            }
        }
        return Some((j + 1).min(n));
    }
    if c == '`' || c == '$' && nx == Some('\'') {
        let (q, mut j) = if c == '`' { ('`', i + 1) } else { ('\'', i + 2) };
        while j < n && t[j] != q {
            j += if t[j] == '\\' { 2 } else { 1 };
        }
        return Some((j + 1).min(n));
    }
    if "$<>".contains(c) && nx == Some('(') {
        if c == '$' && t.get(i + 2) == Some(&'(') {
            // $((..)): arithmetic when the inner ( closes right before a )
            let e = sh_close(t, i + 3, '(', ')', d + 1, false);
            if t.get(e) == Some(&')') {
                return Some(e + 1);
            }
        }
        return Some(sh_close(t, i + 2, '(', ')', d + 1, true));
    }
    if c == '$' && nx == Some('{') {
        return Some(sh_close(t, i + 2, '{', '}', d + 1, true));
    }
    if c == '$' && nx == Some('[') {
        // $[..], old arithmetic: a `<<` in it is a shift
        return Some(sh_close(t, i + 2, '[', ']', d + 1, false));
    }
    None
}

/// Python sh_close: the index after the `close` that ends the body starting at j, len(t) when none does.
/// cmt false: an arithmetic body, where a `#` or `<<` is no comment or here-doc.
fn sh_close(t: &[char], mut j: usize, opn: char, close: char, d: u32, cmt: bool) -> usize {
    let (n, mut depth, mut ws, j0) = (t.len(), 1, true, j);
    let mut hd: Vec<(Vec<char>, bool)> = Vec::new();
    if d > SH_DEPTH || brace_spent() {
        return n;
    }
    while j < n {
        let c = t[j];
        if c == close {
            depth -= 1;
            if depth == 0 {
                brace_spend(j + 2 - j0);
                return j + 1;
            }
            j += 1;
        } else if c == opn {
            depth += 1;
            j += 1;
        } else if c == '#' && ws && close == ')' && cmt {
            j = find_char(t, '\n', j).unwrap_or(n);
        } else if c == '<' && close == ')' && cmt && starts_at(t, j, "<<") && !starts_at(t, j, "<<<") {
            let (end, tabs, e) = heredoc_word(t, j, d + 1);
            if !end.is_empty() {
                hd.push((end, tabs));
            }
            j = e;
        } else if c == '\n' && !hd.is_empty() {
            // a `)` after the end word ends the here-doc too (heredoc_skip)
            j = heredoc_skip(t, j + 1, &hd, 1);
            hd.clear();
        } else {
            let e = if "\\'\"`$<>".contains(c) { sh_part_end(t, j, d + 1) } else { None };
            j = e.unwrap_or(j + 1);
        }
        ws = BRACE_DELIM.contains(c);
    }
    brace_spend(n + 1 - j0);
    n
}

/// Python heredoc_word: t[i..] starts `<<` or `<<-` (not `<<<`): (end line, tabs stripped, index after the word).
fn heredoc_word(t: &[char], i: usize, d: u32) -> (Vec<char>, bool, usize) {
    let (n, tabs) = (t.len(), starts_at(t, i, "<<-"));
    let mut k = i + if tabs { 3 } else { 2 };
    while k < n && (t[k] == ' ' || t[k] == '\t') {
        k += 1;
    }
    let mut j = k;
    while j < n && !BRACE_DELIM.contains(t[j]) {
        let p = if "\\'\"`$".contains(t[j]) { sh_part_end(t, j, d) } else { None };
        j = p.unwrap_or(j + 1);
    }
    (heredoc_unquote(&t[k..j]), tabs, j)
}

/// Python heredoc_unquote: bash's quote removal on a here-doc's word.
fn heredoc_unquote(s: &[char]) -> Vec<char> {
    let (n, mut i, mut out) = (s.len(), 0usize, Vec::new());
    while i < n {
        let c = s[i];
        if c == '\\' {
            if i + 1 >= n {
                out.push(c);
            } else if s[i + 1] != '\n' {
                out.push(s[i + 1]);
            }
            i += 2;
        } else if c == '\'' {
            let e = find_char(s, '\'', i + 1).unwrap_or(n);
            out.extend(&s[i + 1..e]);
            i = e + 1;
        } else if starts_at(s, i, "$'") {
            let mut j = i + 2;
            while j < n && s[j] != '\'' {
                j += if s[j] == '\\' { 2 } else { 1 };
            }
            out.extend(&s[i + 2..j.min(n)]);
            i = j + 1;
        } else if c == '"' || starts_at(s, i, "$\"") {
            let mut j = i + if c == '$' { 2 } else { 1 };
            while j < n && s[j] != '"' {
                if s[j] == '\\' && j + 1 < n && "$`\"\\\n".contains(s[j + 1]) {
                    if s[j + 1] != '\n' {
                        out.push(s[j + 1]);
                    }
                    j += 2;
                } else {
                    out.push(s[j]);
                    j += 1;
                }
            }
            i = j + 1;
        } else {
            out.push(c);
            i += 1;
        }
    }
    out
}

/// Python heredoc_skip: t[i] starts the line after one with the here-docs hd: the index after their bodies.
/// eof 1: in a substitution, a line starting with the end word with a `)` after it ends it too, and the index is
/// that rest's; eof 2: as 1, and the substitution's `)` comes right after the end of t.
fn heredoc_skip(t: &[char], mut i: usize, hd: &[(Vec<char>, bool)], eof: u8) -> usize {
    let (n, i0) = (t.len(), i);
    if brace_spent() {
        return n;
    }
    for (dl, tabs) in hd {
        while i < n {
            let e = find_char(t, '\n', i).unwrap_or(n);
            let ln = &t[i..e];
            let mut s = ln;
            if *tabs {
                while s.first() == Some(&'\t') {
                    s = &s[1..];
                }
            }
            if s == dl.as_slice() {
                i = e + 1;
                break;
            }
            if eof > 0 && s.starts_with(dl) && (s[dl.len()..].contains(&')') || eof == 2 && e == n) {
                i += ln.len() - s.len() + dl.len();
                break;
            }
            i = e + 1;
        }
    }
    brace_spend(i.min(n) + 1 - i0);
    i.min(n)
}

/// Python brace_gobble (bash brace_gobbler): -> (index, found).
fn brace_gobble(t: &[char], mut i: usize, satisfy: char, n: usize) -> (usize, bool) {
    let i0 = i;
    let (mut level, mut quoted, mut nxt) = (0usize, '\0', false);
    let mut commas = if satisfy == '}' { 0 } else { 1 };
    if brace_spent() {
        return (n, false);
    }
    while i < n {
        let c = t[i];
        let nx = t.get(i + 1).copied();
        if nxt {
            nxt = false;
            i += 1;
            continue;
        }
        if c == '\\' && matches!(quoted, '\0' | '"' | '`') {
            nxt = true;
            i += 1;
            continue;
        }
        if c == '$' && nx == Some('{') && quoted != '\'' {
            // ${...} reads as \{...}
            nxt = true;
            i += 1;
            if quoted == '\0' {
                level += 1;
            }
            continue;
        }
        if quoted != '\0' {
            if c == quoted {
                quoted = '\0';
            }
            if quoted == '"' && c == '$' && nx == Some('(') {
                // a substitution inside double quotes
                i = sh_close(t, i + 2, '(', ')', 0, true).min(n);
                continue;
            }
            i += 1;
            continue;
        }
        if c == '"' || c == '\'' || c == '`' {
            quoted = c;
            i += 1;
            continue;
        }
        if "$<>".contains(c) && nx == Some('(') {
            // command and process substitutions pass through unchanged
            i = sh_close(t, i + 2, '(', ')', 0, true).min(n);
            continue;
        }
        if c == satisfy && level == 0 && commas > 0 {
            // an open brace with a blank before it (or the start) and a blank or close brace after it is not one
            if c == '{' && (i == 0 || " \t\n".contains(t[i - 1])) && matches!(nx, Some(' ' | '\t' | '\n' | '}')) {
                i += 1;
                continue;
            }
            brace_spend(i + 1 - i0);
            return (i, true);
        }
        if c == '{' {
            level += 1;
        } else if c == '}' && level > 0 {
            level -= 1;
        } else if satisfy == '}' && c == ',' && level == 0 {
            commas += 1;
        } else if satisfy == '}' && c == '.' && nx == Some('.') && t.get(i + 2) != Some(&'}') && level == 0 {
            commas += 1;
        }
        i += 1;
    }
    brace_spend(i + 1 - i0);
    (i, false)
}

/// C strtoimax(s + k, &end, 10): (value, end, overflow); end == k when no digits were read.
fn brace_strtoimax(s: &[char], k: usize) -> (i128, usize, bool) {
    let mut j = k;
    while j < s.len() && " \t\n\x0b\x0c\r".contains(s[j]) {
        j += 1;
    }
    let sign = j < s.len() && (s[j] == '+' || s[j] == '-');
    let d = j + sign as usize;
    let mut e = d;
    while e < s.len() && s[e].is_ascii_digit() {
        e += 1;
    }
    if e == d {
        return (0, k, false);
    }
    let mut v: i128 = 0;
    let mut over = false;
    for &c in &s[d..e] {
        v = v * 10 + (c as i128 - '0' as i128);
        if v > INTMAX + 1 {
            over = true;
            v = INTMAX + 2; // stays out of range
        }
    }
    if s[j] == '-' {
        v = -v;
    }
    (v, e, over || !(INTMIN..=INTMAX).contains(&v))
}

/// Python brace_seq (bash expand_seqterm and mkseq): the words of `x..y[..incr]`, None when it is not one.
fn brace_seq(amble: &[char], cap: usize) -> Result<Option<Vec<String>>, BraceBig> {
    let Some(k) = amble.windows(2).position(|w| w == ['.', '.']) else { return Ok(None) };
    let (lhs, rhs) = (&amble[..k], &amble[k + 2..]);
    if lhs.is_empty() || rhs.is_empty() {
        return Ok(None);
    }
    let (tl, e, over) = brace_strtoimax(lhs, 0);
    let lhs_t = if e > 0 && !over && lhs[e..].iter().all(|&c| c == ' ' || c == '\t') {
        Some('i')
    } else if lhs[0].is_ascii_alphabetic() && lhs.len() == 1 {
        Some('c')
    } else {
        None
    };
    let (mut tr, mut end) = (0i128, 0usize);
    let mut rhs_t = None;
    if rhs[0].is_ascii_digit() || (rhs[0] == '+' || rhs[0] == '-') && rhs.get(1).is_some_and(|c| c.is_ascii_digit()) {
        let (v, en, over) = brace_strtoimax(rhs, 0);
        (tr, end) = (v, en);
        rhs_t = if over || end < rhs.len() && rhs[end] != '.' { None } else { Some('i') };
    } else if rhs[0].is_ascii_alphabetic() && (rhs.len() == 1 || rhs[1] == '.') {
        (rhs_t, end) = (Some('c'), 1);
    }
    let (mut incr, rhs_l) = (1i128, end);
    if rhs_t.is_some() {
        if rhs.get(end) == Some(&'.') && rhs.get(end + 1) == Some(&'.') && end + 2 < rhs.len() {
            let (v, en, over) = brace_strtoimax(rhs, end + 2);
            (incr, end) = (v, en);
            if over {
                rhs_t = None;
            }
        }
        if end < rhs.len() {
            rhs_t = None;
        }
    }
    if lhs_t != rhs_t || lhs_t.is_none() {
        return Ok(None);
    }
    let chars = lhs_t == Some('c');
    let mut width = 0usize;
    let (start, stop) = if chars {
        (lhs[0] as i128, rhs[0] as i128)
    } else {
        let lhs_l = lhs.len();
        let mut z = false;
        if lhs_l > 1 && lhs[0] == '0' || lhs_l > 2 && lhs[0] == '-' && lhs[1] == '0' {
            (width, z) = (lhs_l, true);
        }
        if (rhs_l > 1 && rhs[0] == '0' || rhs_l > 2 && rhs[0] == '-' && rhs[1] == '0') && width < rhs_l {
            (width, z) = (rhs_l, true);
        }
        width = if z { width.max(lhs_l).max(rhs_l) } else { 0 };
        (tl, tr)
    };
    // mkseq
    if incr == 0 {
        incr = 1;
    }
    if start > stop && incr > 0 || start < stop && incr < 0 {
        incr = -incr;
    }
    if !(INTMIN + 3..=INTMAX - 2).contains(&(stop - start)) {
        return Ok(None);
    }
    if ((stop - start).abs() / incr.abs() + 1) * (width.max(1) as i128) > cap as i128 {
        // each word is at least width characters
        return Err(BraceBig);
    }
    let (mut out, mut x) = (Vec::new(), start);
    loop {
        if chars {
            // a backslash made here escapes what follows it (BRACE_BS); a backtick is a character
            let ch = char::from_u32(x as u32).unwrap_or('\0');
            out.push(match ch {
                '`' => "\\`".to_string(),
                '\\' => BRACE_BS.to_string(),
                _ => ch.to_string(),
            });
        } else if width > 0 {
            let a = (x + (1 << 31)).rem_euclid(1 << 32) - (1 << 31); // printf("%0*d", width, (int)n)
            out.push(format!("{:0width$}", a, width = width));
        } else {
            out.push(x.to_string());
        }
        if !(INTMIN..=INTMAX).contains(&(x + incr)) {
            break;
        }
        x += incr;
        if incr < 0 && x < stop || incr > 0 && x > stop {
            break;
        }
    }
    brace_make(out.len() as u128 + chars_len(&out))?;
    Ok(Some(out))
}

fn chars_len(v: &[String]) -> u128 {
    v.iter().map(|x| x.chars().count() as u128).sum()
}

/// Python brace_cat (bash array_concat).
fn brace_cat(a: Vec<String>, b: Vec<String>, cap: usize) -> Result<Vec<String>, BraceBig> {
    if a.is_empty() {
        return Ok(b);
    }
    if b.is_empty() {
        return Ok(a);
    }
    let (la, lb) = (a.len() as u128, b.len() as u128);
    let k = la * lb + lb * chars_len(&a) + la * chars_len(&b);
    if k > cap as u128 {
        return Err(BraceBig);
    }
    brace_make(k)?;
    Ok(a.iter().flat_map(|x| b.iter().map(move |y| format!("{x}{y}"))).collect())
}

/// Python brace_expand (bash brace_expand): the words one word's raw text makes.
fn brace_expand(t: &[char], cap: usize, d: u32) -> Result<Vec<String>, BraceBig> {
    if d > BRACE_DEPTH || brace_spent() {
        return Err(BraceBig);
    }
    let whole = || vec![t.iter().collect::<String>()];
    let n = t.len();
    let mut i = 0;
    loop {
        // the first `{` that starts a brace expression with a matching `}`
        let (k, found) = brace_gobble(t, i, '{', n);
        if !found {
            return Ok(whole());
        }
        i = k;
        if brace_gobble(t, i + 1, '}', n).1 {
            break;
        }
        i += 1;
    }
    let (pre, start): (String, usize) = (t[..i].iter().collect(), i + 1);
    let (i, found) = brace_gobble(t, start, '}', n);
    if !found {
        return Ok(whole());
    }
    // the postamble first: bash's order of the words is kept below, and a level holds no amble words while the
    // levels under it expand
    let post = if i + 1 < n { Some(brace_expand(&t[i + 1..], cap, d + 1)?) } else { None };
    let amble = &t[start..i];
    let mut j = 0;
    while j < amble.len() && amble[j] != ',' {
        j += if amble[j] == '\\' { 2 } else { 1 };
    }
    let tack = if j >= amble.len() {
        // no comma: a sequence, or the braces as they are and the rest expanded
        match brace_seq(amble, cap)? {
            Some(v) => v,
            None if i + 1 >= n => return Ok(whole()),
            None => vec![t[start - 1..i + 1].iter().collect()],
        }
    } else {
        let (mut tack, mut k, mut s): (Vec<String>, usize, usize) = (Vec::new(), start, start);
        loop {
            // expand_amble: each comma-separated part, expanded
            let (kk, found) = brace_gobble(t, k, ',', i);
            k = kk;
            let part = brace_expand(&t[s..k], cap, d + 1)?;
            if (tack.len() + part.len()) as u128 + chars_len(&tack) + chars_len(&part) > cap as u128 {
                return Err(BraceBig);
            }
            tack.extend(part);
            if !found {
                break;
            }
            k += 1;
            s = k;
        }
        tack
    };
    let mut res = brace_cat(vec![pre], tack, cap)?;
    if let Some(post) = post {
        res = brace_cat(res, post, cap)?;
    }
    Ok(res)
}

/// Python brace_word: a word brace_expand made, written so that it lexes as bash reads it.
fn brace_word(w: &str) -> String {
    if let Some(s) = w.strip_suffix(BRACE_BS) {
        let r = s.replace(BRACE_BS, "\\");
        return if r.is_empty() { "''".into() } else { r };
    }
    let w = w.replace(BRACE_BS, "\\");
    let k = w.len() - w.trim_end_matches('\\').len();
    if k % 2 == 1 {
        w + "\\"
    } else {
        w
    }
}

/// Python brace_subst: the word with the body of each command and process substitution in it read by brace_view.
fn brace_subst(w: &[char], cap: usize, d: u32) -> Result<String, BraceBig> {
    if !w.iter().any(|&c| c == '(' || c == '`') {
        return Ok(w.iter().collect());
    }
    if d > 8 {
        return Err(BraceBig);
    }
    let (n, mut i, mut out, mut dq) = (w.len(), 0usize, String::new(), false);
    let at = |i: usize, s: &str| starts_at(w, i, s);
    while i < n {
        let c = w[i];
        let nx = w.get(i + 1).copied();
        // where `$((` ends as arithmetic (one scan, as Python's walrus)
        let ar = if at(i, "$((") { Some(sh_close(w, i + 3, '(', ')', 0, false)) } else { None };
        if c == '\\' {
            out.extend(&w[i..(i + 2).min(n)]);
            i += 2;
        } else if c == '"' {
            dq = !dq;
            out.push(c);
            i += 1;
        } else if ar.is_some_and(|e| w.get(e) == Some(&')')) {
            // arithmetic: the ( after $( closes right before a ) (`$((cmd) )` is a substitution)
            let e = ar.unwrap_or(n);
            out.push_str("$((");
            out.push_str(&brace_subst(&w[i + 3..e - 1], cap, d + 1)?);
            out.push_str("))");
            i = e + 1;
        } else if !dq && (c == '\'' || at(i, "$'")) || at(i, "${") {
            let e = sh_part_end(w, i, 0).unwrap_or(i + 1);
            out.extend(&w[i..e]);
            i = e;
        } else if (c == '$' || "<>".contains(c) && !dq) && nx == Some('(') || c == '`' {
            let e = sh_part_end(w, i, 0).unwrap_or(i + 1);
            let k = i + if c == '`' { 1 } else { 2 };
            let closer = if c == '`' { '`' } else { ')' };
            let b = if e >= k + 1 && w[e - 1] == closer { e - 1 } else { e };
            let body: String = w[k.min(b)..b].iter().collect();
            let Some(v) = brace_view(&body, cap, d + 1, if c == '`' { 0 } else if b < e { 2 } else { 1 }) else {
                return Err(BraceBig);
            };
            out.extend(&w[i..k.min(b)]);
            out.push_str(&v);
            out.extend(&w[b..e]);
            i = e;
        } else {
            out.push(c);
            i += 1;
        }
    }
    Ok(out)
}

/// Python brace_view: the text with the brace expansion of every word done as bash does it before running it.
fn brace_view(text: &str, cap: usize, d: u32, eof: u8) -> Option<String> {
    if d > 8 {
        return None;
    }
    let t: Vec<char> = text.chars().collect();
    if !brace_spend(t.len() + 1) {
        return None;
    }
    let v = brace_view_in(&t, cap, d, eof).ok()?;
    if brace_spent() { None } else { Some(v) }
}

fn brace_view_in(t: &[char], cap: usize, d: u32, eof: u8) -> Result<String, BraceBig> {
    let n = t.len();
    let (mut i, mut out, mut size) = (0usize, String::new(), 0i128);
    // here-docs to skip at the next newline, inside [[ ]], a redirection's word is next, a comment may start, the
    // next word is in command position
    let (mut hd, mut test, mut opword, mut ws, mut cmd): (Vec<(Vec<char>, bool)>, bool, &str, bool, bool) =
        (Vec::new(), false, "", true, true);
    while i < n {
        let c = t[i];
        if c == '\n' && !hd.is_empty() {
            // the here-doc bodies start on the next line
            let e = heredoc_skip(t, i + 1, &hd, eof);
            out.extend(&t[i..e]);
            if t[e - 1] != '\n' {
                // ended inside a line (eof): the rest of it starts a command, as bash reads it
                out.push('\n');
                size += 1;
            }
            (i, hd, ws, cmd) = (e, Vec::new(), true, true);
            continue;
        }
        if (c == '<' || c == '>') && t.get(i + 1) != Some(&'(') || c == '&' && t.get(i + 1) == Some(&'>') {
            // a redirection operator
            let op_s = REDIR_OPS.iter().find(|o| starts_at(t, i, o)).copied().unwrap_or("<");
            let e = i + op_s.chars().count();
            let op = &t[i..e];
            if starts_at(op, 0, "<<") && !starts_at(op, 0, "<<<") {
                // a here-doc: its word names the end line
                let (dl, tabs, j) = heredoc_word(t, i, 0);
                if !dl.is_empty() {
                    hd.push((dl, tabs));
                }
                out.extend(&t[i..j]);
                (i, ws) = (j, false);
                continue;
            }
            if (op_s == "<&" || op_s == ">&") && t.get(e) == Some(&'-') {
                // `2>&-` closes: the next word is no target
                out.extend(op);
                out.push('-');
                (i, ws) = (e + 1, true);
                continue;
            }
            out.extend(op);
            (i, ws, opword) = (e, true, op_s);
            continue;
        }
        if ws && starts_at(t, i, "((") {
            // `((x=1<<2))`, `for ((..))`: arithmetic when the inner ( closes right before a )
            let e = sh_close(t, i + 2, '(', ')', 0, false);
            if t.get(e) == Some(&')') {
                let mut w = String::from("((");
                w.push_str(&brace_subst(&t[i + 2..e - 1], cap, d + 1)?);
                w.push_str("))");
                size += w.chars().count() as i128 - (e + 1 - i) as i128;
                out.push_str(&w);
                if size > cap as i128 {
                    return Err(BraceBig);
                }
                (i, ws, cmd, opword) = (e + 1, false, false, "");
                continue;
            }
        }
        if BRACE_DELIM.contains(c) && !((c == '<' || c == '>') && t.get(i + 1) == Some(&'(')) {
            // `<(..)` starts a word
            out.push(c);
            (i, ws) = (i + 1, true);
            if c != ' ' && c != '\t' {
                (cmd, test) = (true, false);
            }
            continue;
        }
        if c == '#' && ws {
            // a comment
            let e = find_char(t, '\n', i).unwrap_or(n);
            out.extend(&t[i..e]);
            i = e;
            continue;
        }
        let mut j = i;
        while j < n && (!BRACE_DELIM.contains(t[j]) || (t[j] == '<' || t[j] == '>') && t.get(j + 1) == Some(&'(')) {
            let p = if "\\'\"`$<>".contains(t[j]) { sh_part_end(t, j, 0) } else { None };
            j = p.unwrap_or(j + 1);
        }
        let w: Vec<char> = brace_subst(&t[i..j], cap, d)?.chars().collect();
        let mut keep = test || opword == "<<<";
        if !opword.is_empty() {
        } else if test {
            test = w != [']', ']'];
        } else if cmd {
            if w == ['[', '['] {
                (test, cmd) = (true, false);
            } else if assign_word(&w) {
                keep = true;
            } else if !NEST_CMD.contains(&w.iter().collect::<String>().as_str()) {
                cmd = false;
            }
        }
        if keep || !w.contains(&'{') {
            size += w.len() as i128 - (j - i) as i128;
            out.extend(&w);
        } else {
            // a made word starting with `#` is no comment to bash: escaped so that it is none when read again
            let mut words: Vec<String> = brace_expand(&w, cap, 0)?
                .iter()
                .map(|x| brace_word(x))
                .map(|x| if x.starts_with('#') { format!("\\{x}") } else { x })
                .collect();
            if !opword.is_empty() {
                // a redirection's word: one word, or bash fails on it
                words.retain(|x| !x.is_empty());
                if words.len() != 1 {
                    words = vec![w.iter().collect()];
                }
            }
            size += words.len() as i128 + chars_len(&words) as i128 - (j - i) as i128;
            out.push_str(&words.join(" "));
        }
        if size > cap as i128 {
            return Err(BraceBig);
        }
        (opword, ws, i) = ("", false, j);
    }
    Ok(out)
}

/// `re.match(r'\w+(\[[^]]*\])?\+?=', w)`: an assignment of another form (`a+=1`, `a[0]=1`)
fn other_assign(w: &str) -> bool {
    let c: Vec<char> = w.chars().collect();
    let mut i = 0;
    while i < c.len() && is_word(c[i]) {
        i += 1;
    }
    if i == 0 {
        return false;
    }
    if c.get(i) == Some(&'[') {
        if let Some(p) = c[i + 1..].iter().position(|&x| x == ']') {
            i += p + 2;
        }
    }
    if c.get(i) == Some(&'+') {
        i += 1;
    }
    c.get(i) == Some(&'=')
}

/// A test override of rule 17. Only read when F8_MEMINFO is set too, so it can switch nothing off that F8_MEMINFO
/// (which the older memory rules read) does not already decide.
fn heavy_env(k: &str) -> Option<std::ffi::OsString> {
    std::env::var_os("F8_MEMINFO").and_then(|_| std::env::var_os(k))
}

/// An ASCII number of at most 12 digits.
fn small_num(b: &[u8]) -> Option<i64> {
    ((1..=12).contains(&b.len()) && b.iter().all(u8::is_ascii_digit)).then(|| b.iter().fold(0, |n, d| n * 10 + i64::from(d - b'0')))
}

fn heavy_now() -> i64 {
    heavy_env("F8_REDLINE_NOW").and_then(|v| v.to_str().and_then(|v| small_num(v.as_bytes()))).unwrap_or(now_f64() as i64)
}

/// The need of the jobs f8-heavy admitted less than HEAVY_RAMP_S ago (f8-heavy reserves the same).
fn heavy_ramp(now: i64) -> u64 {
    let lock = heavy_env("F8_HEAVY_LOCK").filter(|l| !l.is_empty()).unwrap_or_else(|| HEAVY_LOCK.into());
    let need = |suffix: &str| -> Option<i64> {
        let mut p = lock.clone();
        p.push(suffix);
        if !std::fs::metadata(&p).ok()?.is_file() {
            return None; // reading a fifo would block
        }
        let mut b = Vec::new();
        std::fs::File::open(&p).ok()?.take(64).read_to_end(&mut b).ok()?;
        let line = b.split(|&c| c == b'\n').next()?;
        let x: Vec<&[u8]> = line.split(|c| b" \t\r\x0b\x0c".contains(c)).filter(|x| !x.is_empty()).collect();
        let [t, n] = x[..] else { return None };
        let (t, n) = (small_num(t)?, small_num(n)?);
        (now - t < HEAVY_RAMP_S).then_some(n)
    };
    [".info", ".2.info"].iter().filter_map(|s| need(s)).sum::<i64>() as u64
}

/// The rows of one command in heavy.jsonl, next to the decision log (an empty F8_REDLINE_LOG turns it off too); never
/// the command text; a failure to write changes nothing. Only a regular file is written: opening a fifo would block.
fn heavy_log(rows: &str) {
    use std::os::unix::ffi::{OsStrExt, OsStringExt};
    use std::os::unix::fs::OpenOptionsExt;
    const O_NONBLOCK: i32 = 0o4000; // Linux, aarch64 and x86_64
    let path = log_path();
    if path.is_empty() {
        return;
    }
    let mut b = path.as_bytes()[..path.as_bytes().iter().rposition(|&c| c == b'/').map_or(0, |i| i + 1)].to_vec();
    if !b.is_empty() {
        let _ = std::fs::create_dir_all(std::ffi::OsStr::from_bytes(&b));
    }
    b.extend(b"heavy.jsonl");
    let f = std::fs::OpenOptions::new().append(true).create(true).custom_flags(O_NONBLOCK).open(std::ffi::OsString::from_vec(b));
    if let Ok(mut f) = f {
        if f.metadata().is_ok_and(|m| m.is_file()) {
            let _ = f.write_all(rows.as_bytes());
        }
    }
}

/// `git config` (after git's own options), as Judge.config_words: (options, operands). The form without a
/// subcommand stops reading options at its first operand, so in `git config core.hooksPath --comment x` the words
/// after the key are its value; with a subcommand (get, set, unset…) options may come anywhere.
fn config_words(rest: &[String]) -> (Vec<String>, Vec<String>) {
    let mut k = 0;
    while k < rest.len() && rest[k].starts_with('-') {
        k += if has(GIT_VALUED, &rest[k]) { 2 } else { 1 };
    }
    let (mut opts, mut pos): (Vec<String>, Vec<String>) = (Vec::new(), Vec::new());
    k += 1;
    while k < rest.len() {
        let a = &rest[k];
        if pos.first().is_some_and(|p| !has(CONFIG_SUBCMDS, p)) || !a.starts_with('-') {
            pos.push(a.clone());
        } else {
            opts.push(a.clone());
            k += if config_valued(a) { 2 } else { 1 };
            continue;
        }
        k += 1;
    }
    (opts, pos)
}

/// The option words, without the values of options in `valued` (`--repo -n` is a repository named -n).
fn options<'a>(rest: &'a [String], valued: &[&str]) -> Vec<&'a str> {
    let (mut out, mut k) = (Vec::new(), 0);
    while k < rest.len() {
        if rest[k].starts_with('-') {
            out.push(rest[k].as_str());
            k += if has(valued, &rest[k]) { 2 } else { 1 };
        } else {
            k += 1;
        }
    }
    out
}

/// Positional words, skipping the values of options in `valued`.
fn positional(rest: &[String], valued: &[&str]) -> Vec<String> {
    let (mut pos, mut k) = (Vec::new(), 0);
    while k < rest.len() {
        if rest[k].starts_with('-') {
            k += if has(valued, &rest[k]) { 2 } else { 1 };
            continue;
        }
        pos.push(rest[k].clone());
        k += 1;
    }
    pos
}

/// The method of a gh api call (-X/--method, also in a pflag short cluster), as Judge.gh_method.
fn gh_method(rest: &[String]) -> Option<String> {
    let mut method = None;
    for (k, a) in rest.iter().enumerate() {
        let nxt = rest.get(k + 1).cloned().unwrap_or_default();
        if a == "--method" {
            method = Some(nxt);
        } else if let Some(v) = a.strip_prefix("--method=") {
            method = Some(v.to_string());
        } else if a.starts_with('-') && !a.starts_with("--") {
            let cs: Vec<char> = a.chars().collect();
            for i in 1..cs.len() {
                let c = cs[i];
                if c == 'X' {
                    let att: String = cs[i + 1..].iter().collect();
                    method = Some(if att.is_empty() { nxt.clone() } else { att.strip_prefix('=').map_or(att.clone(), |x| x.to_string()) });
                    break;
                }
                if "fFRHqtpA".contains(c) {
                    break;
                }
            }
        }
    }
    method
}

fn dest(rest: &[String]) -> String {
    for (k, a) in rest.iter().enumerate() {
        if (a == "-t" || a == "--target-directory") && k + 1 < rest.len() {
            return rest[k + 1].clone();
        }
        if let Some(v) = a.strip_prefix("--target-directory=") {
            return v.to_string();
        }
    }
    rest.iter().filter(|a| !a.starts_with('-')).last().cloned().unwrap_or_default()
}

/// git push (not --dry-run/-n/--help), gh pr merge, or a gh api call that writes. Mirrors Judge.publishes.
/// git that turns the pre-push hook off: core.hooksPath set inline or by `git config`, or a push (not a dry run,
/// not to a local path) with --no-verify or with a GIT_CONFIG* variable (GIT_CONFIG_GLOBAL=/dev/null drops the
/// global core.hooksPath, so unlike rule 7 no value is exempt).
fn hooks_off(rest: &[String], git_env: bool) -> bool {
    let opts = options(rest, GIT_VALUED);
    if opts.iter().any(|a| *a == "--help" || *a == "-h") {
        return false;
    }
    let low: Vec<String> = rest.iter().map(|a| a.to_ascii_lowercase()).collect();
    let key = "core.hookspath";
    if low.iter().enumerate().any(|(k, a)| {
        a.starts_with("-ccore.hookspath")
            || a.starts_with("--config-env=core.hookspath")
            || ((a == "-c" || a == "--config-env") && low.get(k + 1).is_some_and(|n| n.starts_with(key)))
    }) {
        return true;
    }
    let pos = positional(rest, GIT_VALUED);
    if pos.first().is_some_and(|p| p == "config") {
        let (copts, cpos) = config_words(rest);
        let lo: Vec<String> = copts.iter().map(|a| a.to_ascii_lowercase()).collect();
        let lp: Vec<String> = cpos.iter().map(|a| a.to_ascii_lowercase()).collect();
        if (cpos.first().is_some_and(|p| p == "remove-section" || p == "rename-section")
            || lo.iter().any(|a| a.len() > 4 && ("--remove-section".starts_with(a.as_str()) || "--rename-section".starts_with(a.as_str()))))
            && lp.iter().any(|p| p == "core")
        {
            return true;
        }
        let reading = cpos.first().is_some_and(|p| p == "get" || p == "list")
            || lo.iter().any(|a| a.starts_with("--get") || a == "--list" || a == "-l");
        // `git config core.hooksPath` alone prints it: a write has a value, a set/unset word or --unset*. The key is
        // matched in any operand: the value of an option this guard does not know must not hide it
        return !reading && lp.iter().any(|k| k == key) && (cpos.len() > 1 || lo.iter().any(|a| a.starts_with("--unset")));
    }
    if !pos.first().is_some_and(|p| p == "push")
        || pos.get(1).is_some_and(|d| ["/", "./", "../", "file://"].iter().any(|p| d.starts_with(p)))
    {
        return false;
    }
    // re.fullmatch(r'-[A-Za-mp-z]*n[A-Za-z]*', a): -n in a cluster, not after -o (-on is -o n)
    let dry = |a: &str| {
        a == "--dry-run"
            || a.strip_prefix('-').is_some_and(|r| {
                r.chars().all(|c| c.is_ascii_alphabetic()) && r.find(['n', 'o']).is_some_and(|i| r.as_bytes()[i] == b'n')
            })
    };
    if opts.iter().any(|a| dry(a)) {
        return false;
    }
    git_env || opts.iter().any(|a| a.starts_with("--no-veri") && "--no-verify".starts_with(a))
}
/// scut: the last word was cut by an unquoted $(…); tick: by an opening backtick; spread: the words an expansion inside
/// them split into more. Each adds words the shell sees and this reading does not. xrepl: the replace string of
/// `xargs -I`.
#[allow(clippy::too_many_arguments)]
fn publishes(w: &str, rest: &[String], opaque: bool, xargs: bool, scut: bool, tick: bool, spread: &[String], xrepl: &str) -> bool {
    let valued = if w == "git" { GIT_VALUED } else { GH_VALUED };
    // positional words and where they stand, skipping the values of options that take one
    let (mut pos, mut at): (Vec<&str>, Vec<usize>) = (Vec::new(), Vec::new());
    let mut k = 0;
    while k < rest.len() {
        let a = rest[k].as_str();
        if a.starts_with('-') {
            k += if has(valued, a) { 2 } else { 1 };
            continue;
        }
        pos.push(a);
        at.push(k);
        k += 1;
    }
    let spread_any = !spread.is_empty();
    if options(rest, valued).iter().any(|a| *a == "--help" || *a == "-h") {
        return false;
    }
    // the subcommand word cut (`git pu$(echo sh)`) or split by an expansion (`gh pr mer$x`). A backtick leaves no
    // mark on the word before it, glued or not (`gh pr mer\`echo ge\``, `gh pr view \`…\``): there, only a last word
    // that could still grow into a publishing subcommand counts
    let sub = if w == "git" { 1 } else { 2 };
    if (scut && pos.len() <= sub && pos.first() != Some(&"api")) || (spread_any && pos.iter().take(sub).any(|a| py_split(a).len() != 1)) {
        return true;
    }
    if tick && pos.len() <= sub {
        if w == "git" || pos.len() < 2 {
            let grow: &[&str] = if w == "git" { &["push", "config"] } else { &["pr", "repo", "alias", "api"] };
            if pos.is_empty() || grow.iter().any(|x| x.starts_with(pos[0])) {
                return true;
            }
        } else if pos[0] == "alias"
            || (pos[0] == "pr" && "merge".starts_with(pos[1]))
            || (pos[0] == "repo" && ["create", "edit", "sync"].iter().any(|x| x.starts_with(pos[1])))
        {
            return true;
        }
    }
    if w == "git" {
        if (opaque || xargs) && pos.is_empty() {
            return true; // xargs or a backtick supplies the subcommand
        }
        // an alias can stand for push: -c alias.x=push, --config-env=alias.x=V, git config alias.x push
        let low: Vec<String> = rest.iter().map(|a| a.to_ascii_lowercase()).collect();
        let inline = low.iter().enumerate().any(|(k, a)| {
            a.starts_with("-calias.")
                || a.starts_with("--config-env=alias.")
                || ((a == "-c" || a == "--config-env") && low.get(k + 1).is_some_and(|n| n.starts_with("alias.")))
        });
        let reading = matches!(pos.get(1), Some(&"get") | Some(&"list"))
            || low.iter().any(|a| a.starts_with("--get") || a == "--list" || a == "-l");
        if inline || (pos.first() == Some(&"config") && !reading && low.iter().any(|a| a.starts_with("alias."))) {
            return true;
        }
        if pos.first() != Some(&"push") {
            return false;
        }
        // a local path publishes nothing
        if pos.get(1).is_some_and(|d| ["/", "./", "../", "file://"].iter().any(|p| d.starts_with(p))) {
            return false;
        }
        // re.fullmatch(r'-[A-Za-mp-z]*n[A-Za-z]*', a): -n in a cluster, not after -o (-on is -o n)
        let dry = |a: &str| {
            a == "--dry-run"
                || a.strip_prefix('-').is_some_and(|r| {
                    r.chars().all(|c| c.is_ascii_alphabetic()) && r.find(['n', 'o']).is_some_and(|i| r.as_bytes()[i] == b'n')
                })
        };
        return !options(rest, valued).iter().any(|a| dry(a));
    }
    // xargs -I with the replace string inside the endpoint only, after its first character: a read stays a read
    let xread = !xrepl.is_empty()
        && pos.len() > 1
        && rest.iter().filter(|a| a.contains(xrepl)).count() == 1
        && pos[1].chars().skip(1).collect::<String>().contains(xrepl)
        && !pos[1].starts_with(xrepl);
    if (opaque || xargs)
        && (pos.is_empty()
            || pos[0] == "alias"
            || (pos[0] == "api" && xargs && !xread)
            || (pos[0] == "pr" && (pos.len() < 2 || pos[1] == "merge"))
            || (pos[0] == "repo" && (pos.len() < 2 || ["create", "edit", "sync"].contains(&pos[1]))))
    {
        return true; // words added unseen
    }
    if pos.len() >= 2 && pos[0] == "pr" && pos[1] == "merge" {
        // only `pr merge [<pr>] --disable-auto [-R x]` stops an auto-merge without merging
        let (mut k, mut other): (usize, Vec<&str>) = (0, Vec::new());
        while k < rest.len() {
            if rest[k] == "-R" || rest[k] == "--repo" {
                k += 2;
                continue;
            }
            if !rest[k].starts_with("--repo=") {
                other.push(rest[k].as_str());
            }
            k += 1;
        }
        for t in ["pr", "merge", "--disable-auto"] {
            match other.iter().position(|a| *a == t) {
                Some(n) => {
                    other.remove(n);
                }
                None => return true,
            }
        }
        return !(other.len() <= 1 && !other.iter().any(|a| a.starts_with('-')));
    }
    if pos.len() >= 2 && pos[0] == "repo" && pos[1] == "edit" {
        return rest.iter().any(|a| a == "--default-branch" || a.starts_with("--default-branch="));
    }
    if pos.len() >= 2 && pos[0] == "repo" && pos[1] == "create" {
        return rest.iter().any(|a| a == "--push" || a.starts_with("--push="));
    }
    if pos.len() >= 2 && pos[0] == "alias" && (pos[1] == "set" || pos[1] == "import") {
        return true; // an alias can hide `pr merge`
    }
    if pos.len() >= 2 && pos[0] == "repo" && pos[1] == "sync" {
        return pos.len() > 2; // with a destination it updates a remote branch
    }
    if pos.first() != Some(&"api") {
        return false;
    }
    let (mut method, mut fields, mut raw_input): (Option<String>, Vec<String>, bool) = (None, Vec::new(), false);
    for (k, a) in rest.iter().enumerate() {
        let nxt = rest.get(k + 1).cloned().unwrap_or_default();
        if a == "--method" {
            method = Some(nxt);
        } else if let Some(v) = a.strip_prefix("--method=") {
            method = Some(v.to_string());
        } else if a == "--field" || a == "--raw-field" {
            fields.push(nxt);
        } else if a.starts_with("--field=") || a.starts_with("--raw-field=") {
            fields.push(a.split_once('=').map(|(_, v)| v.to_string()).unwrap_or_default());
        } else if a == "--input" || a.starts_with("--input=") {
            raw_input = true;
        } else if a.starts_with('-') && !a.starts_with("--") {
            // pflag short cluster: -X POST, -XPOST, -X=POST, -iXDELETE, -fq=x
            let cs: Vec<char> = a.chars().collect();
            for i in 1..cs.len() {
                let c = cs[i];
                if c == 'X' || c == 'f' || c == 'F' {
                    let att: String = cs[i + 1..].iter().collect();
                    let v = if att.is_empty() { nxt.clone() } else { att.strip_prefix('=').map_or(att.clone(), |x| x.to_string()) };
                    if c == 'X' {
                        method = Some(v);
                    } else {
                        fields.push(v);
                    }
                    break;
                }
                if "RHqtpA".contains(c) {
                    break;
                }
            }
        }
    }
    let endpoint = pos.get(1).copied().unwrap_or("");
    let gql = endpoint == "graphql" || endpoint == "/graphql";
    // `pulls/1/merg$(echo e -X PUT)`, `repos/o/r -f d=$(echo x -X DELETE)`, `merg$x`: bash adds words this reading
    // does not see, read or not. Only after the endpoint, on a REST path that every method may write (not the
    // repository itself, not git/refs, never graphql), do the checks below go on: what hidden words can change there
    // is allowed anyway (a second endpoint is an error of gh's). A cut endpoint fails the path check itself. Before
    // the endpoint they can make it the value of an option and a later word the endpoint
    // (`--include$x repos/o/r/labels --include$x -t repos/o/r/pulls/1/merge`, x=' --jq').
    let free = !gql && rest_governance(endpoint, "POST", false, &[]);
    let brace = |a: &String| brace_expansion(&a.chars().collect::<Vec<char>>());
    let late = |hid: &dyn Fn(&String) -> bool| rest.iter().enumerate().all(|(k, a)| !hid(a) || k > at[1]);
    if (scut || tick || spread_any) && !(free && late(&|a| spread.contains(a))) {
        return true;
    }
    if method.as_ref().is_some_and(|m| {
        let m = m.to_uppercase();
        m == "GET" || m == "HEAD"
    }) {
        return false;
    }
    if method.is_none() && fields.is_empty() && !raw_input {
        return false; // without -X, gh POSTs only when it has fields or --input
    }
    if pos.len() > 2 {
        return true; // gh api takes one endpoint: another positional is a word the shell split off
    }
    if rest.iter().any(|a| a.to_ascii_lowercase().contains("method-override")) {
        return true; // X-HTTP-Method-Override would change the method judged below
    }
    if opaque || xargs || (raw_input && gql) {
        return true;
    }
    // a brace expansion left unquoted adds words too, and `--jq '{name,color}'` reads the same here
    if rest.iter().any(brace) && !(free && late(&brace)) {
        return true;
    }
    let key = |f: &String| f.split_once('=').map_or(f.clone(), |(k, _)| k.to_string());
    if fields.iter().any(|f| !field_key(&key(f))) {
        return true; // a key shaped by the shell
    }
    if gql {
        // every document is walked, read or not: operationName and extra query fields cannot hide a mutation
        return !graphql_governance(&fields);
    }
    let keys: Vec<String> = fields.iter().map(key).collect();
    !rest_governance(endpoint, &method.unwrap_or_else(|| "POST".into()).to_uppercase(), raw_input, &keys)
}

/// FIELD_KEY.fullmatch: [A-Za-z_][A-Za-z0-9_\[\]]*
fn field_key(k: &str) -> bool {
    let mut cs = k.chars();
    cs.next().is_some_and(|c| c == '_' || c.is_ascii_alphabetic()) && cs.all(|c| c == '_' || c == '[' || c == ']' || c.is_ascii_alphanumeric())
}

/// BRACE.search, \{[^{}\s]*(?:,|\.\.)[^{}\s]*\}: a brace run with no space or brace that holds , or ..
fn brace_expansion(cs: &[char]) -> bool {
    for (k, &c) in cs.iter().enumerate() {
        if c != '{' {
            continue;
        }
        let mut j = k + 1;
        while j < cs.len() && cs[j] != '{' && cs[j] != '}' && !is_space(cs[j]) {
            j += 1;
        }
        if cs.get(j) == Some(&'}') {
            let run = &cs[k + 1..j];
            if run.contains(&',') || run.windows(2).any(|w| w == ['.', '.']) {
                return true;
            }
        }
    }
    false
}

fn ascii_word(c: char) -> bool {
    c == '_' || c.is_ascii_alphanumeric()
}

/// Python pgrep_wait: PGREP_LOOP, PGREP_F and LOOP_DONE all match (ASCII word boundaries).
fn pgrep_wait(cmd: &str) -> bool {
    let cs: Vec<char> = cmd.chars().collect();
    let at = |i: usize, w: &str| {
        let wc: Vec<char> = w.chars().collect();
        cs.len() >= i + wc.len() && cs[i..i + wc.len()] == wc[..]
    };
    let bounded = |i: usize, n: usize| (i == 0 || !ascii_word(cs[i - 1])) && !cs.get(i + n).is_some_and(|&c| ascii_word(c));
    let lp = (0..cs.len()).any(|i| ["while", "until"].iter().any(|w| at(i, w) && bounded(i, 5)));
    // pgrep(?:\s+-[A-Za-z]+)*\s+-[A-Za-z]*f (read only after the loop word, as Python's `and` does)
    let pf = lp && (0..cs.len()).any(|i| {
        if !(at(i, "pgrep") && bounded(i, 5)) {
            return false;
        }
        let mut k = i + 5;
        loop {
            let mut j = k;
            while j < cs.len() && is_space(cs[j]) {
                j += 1;
            }
            if j == k || cs.get(j) != Some(&'-') {
                return false;
            }
            j += 1;
            let start = j;
            while j < cs.len() && cs[j].is_ascii_alphabetic() {
                j += 1;
            }
            if cs[start..j].contains(&'f') {
                return true;
            }
            if j == start {
                return false;
            }
            k = j;
        }
    });
    // [;\n]\s*done(?!\w): a newline inside the spaces read after an earlier `;`/newline ends at the same place, so each
    // run of spaces is read once (60000 newlines took 9 s read from every one)
    let mut end = 0;
    let dn = pf && (0..cs.len()).any(|i| {
        if cs[i] != ';' && cs[i] != '\n' || i < end {
            return false;
        }
        let mut j = i + 1;
        while j < cs.len() && is_space(cs[j]) {
            j += 1;
        }
        end = j;
        at(j, "done") && !cs.get(j + 4).is_some_and(|&c| ascii_word(c))
    });
    lp && pf && dn
}

/// REGEX_TOOL.search: a grep/egrep/sed/awk/gawk word.
fn regex_tool(cs: &[char]) -> bool {
    let edge = |c: char| ascii_word(c) || c == '-';
    (0..cs.len()).any(|i| {
        (i == 0 || !edge(cs[i - 1]))
            && ["egrep", "grep", "sed", "awk", "gawk"].iter().any(|w| {
                let wc: Vec<char> = w.chars().collect();
                cs.len() >= i + wc.len() && cs[i..i + wc.len()] == wc[..] && !cs.get(i + wc.len()).is_some_and(|&c| edge(c))
            })
    })
}

/// The `{` of each `\x{…}` code point in the single-quoted word after a grep's letter-only options, one of them with P
/// (GREP_ARG, HEX_POINT): in PCRE it is no repeat; in ERE, sed and awk `\x{3000}` repeats `x` 3000 times. Not when the
/// word holds a `"` or an odd number of them stands before the grep: that text is inside double quotes.
fn pcre_points(cs: &[char]) -> Vec<usize> {
    let edge = |c: char| ascii_word(c) || c == '-';
    let mut out = Vec::new();
    let mut i = 0;
    while i + 4 <= cs.len() {
        if cs[i..i + 4] == ['g', 'r', 'e', 'p'] && (i == 0 || !edge(cs[i - 1])) && !cs.get(i + 4).is_some_and(|&c| edge(c)) {
            // (?:\s+-[A-Za-z]+)*\s+'
            let (mut j, mut p, mut quote) = (i + 4, false, false);
            loop {
                let s = j;
                while j < cs.len() && is_space(cs[j]) {
                    j += 1;
                }
                if j == s || j >= cs.len() {
                    break;
                }
                if cs[j] == '\'' {
                    quote = true;
                    break;
                }
                let mut l = j + 1;
                while l < cs.len() && cs[l].is_ascii_alphabetic() {
                    l += 1;
                }
                if cs[j] != '-' || l == j + 1 {
                    break;
                }
                p = p || cs[j + 1..l].contains(&'P');
                j = l;
            }
            if let Some(n) = cs.get(j + 1..).filter(|_| quote).and_then(|t| t.iter().position(|&c| c == '\'')) {
                let end = j + 1 + n;
                let mut q = j + 1;
                let plain = !cs[q..end].contains(&'"') && cs[..i].iter().filter(|&&c| c == '"').count() % 2 == 0;
                while p && plain && q < end {
                    if cs[q] != '\\' {
                        q += 1;
                        continue;
                    }
                    let run = q;
                    while q < end && cs[q] == '\\' {
                        q += 1;
                    }
                    // an odd run of backslashes, then x{hex}
                    if (q - run) % 2 == 1 && q + 1 < end && cs[q] == 'x' && cs[q + 1] == '{' {
                        let mut h = q + 2;
                        while h < end && cs[h].is_ascii_hexdigit() {
                            h += 1;
                        }
                        if h > q + 2 && h < end && cs[h] == '}' {
                            out.push(q + 1);
                            q = h + 1;
                        }
                    }
                }
                i = end + 1;
                continue;
            }
        }
        i += 1;
    }
    out
}

/// Python regex_bomb: a grep/sed/awk word and a {n,m} repeat with a count of 1000 or more.
fn regex_bomb(cmd: &str) -> bool {
    let cs: Vec<char> = cmd.chars().collect();
    if !regex_tool(&cs) {
        return false;
    }
    let points = pcre_points(&cs);
    let big = |d: &[char]| {
        let n = d.iter().skip_while(|&&c| c == '0').count();
        n >= 4
    };
    let mut i = 0;
    while i < cs.len() {
        if cs[i] == '{' {
            let mut j = i + 1;
            let a0 = j;
            while j < cs.len() && cs[j].is_ascii_digit() {
                j += 1;
            }
            let a = &cs[a0..j];
            if cs.get(j) == Some(&',') {
                j += 1;
            }
            let b0 = j;
            while j < cs.len() && cs[j].is_ascii_digit() {
                j += 1;
            }
            let b = &cs[b0..j];
            if cs.get(j) == Some(&'}') {
                if (big(a) || big(b)) && !points.contains(&i) {
                    return true;
                }
                i = j + 1;
                continue;
            }
        }
        i += 1;
    }
    false
}

/// Mirrors Judge.rest_governance: the endpoint, written out literally, is on GOV_REPO / GOV_ROOT.
fn rest_governance(endpoint: &str, method: &str, raw_input: bool, keys: &[String]) -> bool {
    let segs: Vec<&str> = endpoint.strip_prefix('/').unwrap_or(endpoint).split('/').collect();
    for t in &segs {
        if *t == "{owner}" || *t == "{repo}" {
            continue;
        }
        if t.is_empty() || *t == "." || *t == ".." || !t.chars().all(|c| c.is_ascii_alphanumeric() || "_.-".contains(c)) {
            return false;
        }
    }
    fn matches(pat: &str, ss: &[&str]) -> bool {
        let ps: Vec<&str> = if pat.is_empty() { Vec::new() } else { pat.split('/').collect() };
        if ps.last() == Some(&"**") {
            return ss.len() >= ps.len() && ps[..ps.len() - 1].iter().zip(ss).all(|(p, x)| *p == "*" || p == x);
        }
        ss.len() == ps.len() && ps.iter().zip(ss).all(|(p, x)| *p == "*" || p == x)
    }
    if segs.len() == 3 && segs[0] == "repos" {
        return method == "PATCH" && !raw_input && !keys.iter().any(|k| k == "default_branch");
    }
    if segs.len() >= 3 && segs[0] == "repos" {
        if matches("git/refs/heads/**", &segs[3..]) {
            return method == "DELETE" && !raw_input && keys.is_empty() && segs[6..] != ["main"] && segs[6..] != ["master"];
        }
        return GOV_REPO.iter().any(|p| matches(p, &segs[3..]));
    }
    GOV_ROOT.iter().any(|p| matches(p, &segs))
}

fn gql_name_char(c: char) -> bool {
    c == '_' || c.is_ascii_alphanumeric()
}

/// Mirrors Judge.graphql_governance: every query document is plain text whose mutations select only GOV_GQL fields.
fn graphql_governance(fields: &[String]) -> bool {
    let docs: Vec<&str> = fields.iter().filter_map(|f| f.strip_prefix("query=")).collect();
    if docs.is_empty() {
        return false;
    }
    for d in docs {
        if d.starts_with('@') || d.contains('`') {
            return false;
        }
        let cs: Vec<char> = d.chars().collect();
        // re.search(r'[{:](?:owner|repo|branch)(?![A-Za-z0-9_])', d)
        for (k, &c) in cs.iter().enumerate() {
            if c != '{' && c != ':' {
                continue;
            }
            for w in ["owner", "repo", "branch"] {
                let wc: Vec<char> = w.chars().collect();
                if cs.len() >= k + 1 + wc.len() && cs[k + 1..k + 1 + wc.len()] == wc[..] && !cs.get(k + 1 + wc.len()).is_some_and(|&c| gql_name_char(c)) {
                    return false;
                }
            }
        }
        if brace_expansion(&cs) {
            return false;
        }
        // every $name is a declared variable: re.search(r'\$' + name + r'\s*:', d)
        for (k, &c) in cs.iter().enumerate() {
            if c != '$' {
                continue;
            }
            let start = k + 1;
            if !cs.get(start).is_some_and(|c| c.is_ascii_alphabetic() || *c == '_') {
                return false;
            }
            let mut end = start;
            while cs.get(end).is_some_and(|&c| gql_name_char(c)) {
                end += 1;
            }
            let name = &cs[start..end];
            let declared = (0..cs.len()).any(|j| {
                if cs[j] != '$' || cs.len() < j + 1 + name.len() || cs[j + 1..j + 1 + name.len()] != *name {
                    return false;
                }
                let mut q = j + 1 + name.len();
                while q < cs.len() && is_space(cs[q]) {
                    q += 1;
                }
                cs.get(q) == Some(&':')
            });
            if !declared {
                return false;
            }
        }
        match gql_tokens(&cs) {
            Some(toks) if gql_mutations_ok(&toks) => {}
            _ => return false,
        }
    }
    true
}

/// Mirrors Judge.gql_tokens: names, punctuators and "..." (strings, numbers, commas, comments dropped).
fn gql_tokens(d: &[char]) -> Option<Vec<String>> {
    let starts = |k: usize, p: &str| {
        let pc: Vec<char> = p.chars().collect();
        d.len() >= k + pc.len() && d[k..k + pc.len()] == pc[..]
    };
    let (mut out, mut k) = (Vec::new(), 0);
    while k < d.len() {
        let c = d[k];
        if " \t\n\r,\u{feff}".contains(c) {
            k += 1;
        } else if c == '#' {
            while k < d.len() && d[k] != '\n' && d[k] != '\r' {
                k += 1;
            }
        } else if starts(k, "\"\"\"") {
            k += 3;
            while !starts(k, "\"\"\"") {
                if k >= d.len() {
                    return None;
                }
                k += if starts(k, "\\\"\"\"") { 4 } else { 1 };
            }
            k += 3;
        } else if c == '"' {
            k += 1;
            while k < d.len() && d[k] != '"' {
                if d[k] == '\n' || d[k] == '\r' {
                    return None;
                }
                k += if d[k] == '\\' { 2 } else { 1 };
            }
            if k >= d.len() {
                return None;
            }
            k += 1;
        } else if starts(k, "...") {
            out.push("...".to_string());
            k += 3;
        } else if "{}()[]:=@!$|&".contains(c) {
            out.push(c.to_string());
            k += 1;
        } else if c == '_' || c.is_ascii_alphabetic() {
            let j = k;
            while k < d.len() && gql_name_char(d[k]) {
                k += 1;
            }
            out.push(d[j..k].iter().collect());
        } else if c == '-' || c.is_ascii_digit() {
            k += 1;
            while k < d.len() && ("+-.eE".contains(d[k]) || d[k].is_ascii_digit()) {
                k += 1;
            }
        } else {
            return None;
        }
    }
    Some(out)
}

/// Mirrors Judge.gql_mutations_ok: inside each mutation's top-level selection set every field is in GOV_GQL.
fn gql_mutations_ok(toks: &[String]) -> bool {
    let skip = |mut i: usize, o: &str, c: &str| -> Option<usize> {
        let mut depth: i64 = 0;
        while i < toks.len() {
            depth += (toks[i] == o) as i64 - (toks[i] == c) as i64;
            i += 1;
            if depth == 0 {
                return Some(i);
            }
        }
        None
    };
    let name = |t: &str| t.chars().next().is_some_and(|c| c == '_' || c.is_ascii_alphabetic());
    // `mutation` only ever opens a definition: anywhere else it is a document glued by a brace expansion
    let mut starts: std::collections::VecDeque<usize> = (0..toks.len()).filter(|&k| toks[k] == "mutation").collect();
    let mut i = 0;
    while i < toks.len() {
        let t = toks[i].as_str();
        if t == "mutation" && starts.front() == Some(&i) {
            starts.pop_front();
        }
        if t == "{" {
            match skip(i, "{", "}") {
                Some(n) => i = n,
                None => return false,
            }
        } else if ["query", "subscription", "fragment", "mutation"].contains(&t) {
            let m = t == "mutation";
            while i < toks.len() && toks[i] != "{" {
                if toks[i] == "(" {
                    match skip(i, "(", ")") {
                        Some(n) => i = n,
                        None => return false,
                    }
                } else {
                    i += 1;
                }
            }
            if i >= toks.len() {
                return false;
            }
            if !m {
                match skip(i, "{", "}") {
                    Some(n) => i = n,
                    None => return false,
                }
                continue;
            }
            i += 1;
            while i < toks.len() && toks[i] != "}" {
                if !name(&toks[i]) {
                    return false;
                }
                let mut field = toks[i].as_str();
                i += 1;
                if i < toks.len() && toks[i] == ":" {
                    if i + 1 >= toks.len() || !name(&toks[i + 1]) {
                        return false;
                    }
                    field = toks[i + 1].as_str();
                    i += 2;
                }
                if !GOV_GQL.contains(&field) {
                    return false;
                }
                if i < toks.len() && toks[i] == "(" {
                    match skip(i, "(", ")") {
                        Some(n) => i = n,
                        None => return false,
                    }
                }
                while i < toks.len() && toks[i] == "@" {
                    i += 2;
                    if i < toks.len() && toks[i] == "(" {
                        match skip(i, "(", ")") {
                            Some(n) => i = n,
                            None => return false,
                        }
                    }
                }
                if i < toks.len() && toks[i] == "{" {
                    match skip(i, "{", "}") {
                        Some(n) => i = n,
                        None => return false,
                    }
                }
            }
            if i >= toks.len() {
                return false;
            }
            i += 1;
        } else {
            return false;
        }
    }
    starts.is_empty()
}

fn is_ro(w: &str, rest: &[String]) -> bool {
    match w {
        _ if has(RO, w) => true,
        "sed" => !rest.iter().any(|a| in_place(a)),
        "awk" | "gawk" | "mawk" => !rest.iter().any(|a| a == "-i" || a == "--inplace" || a.starts_with("-i")),
        "xxd" => !rest.iter().any(|x| x.starts_with("-r")),
        "find" => !any_in(&["-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls"], rest),
        "git" => {
            let mut k = 0;
            while k < rest.len() && rest[k].starts_with('-') {
                k += if rest[k] == "-C" || rest[k] == "-c" { 2 } else { 1 };
            }
            k < rest.len() && has(RO_GIT, &rest[k])
        }
        _ => false,
    }
}

// ---------- entry ----------

/// Python's sys.stdin uses errors='surrogateescape' when the LC_CTYPE locale is C/POSIX or
/// a coercion target, else 'strict' (then invalid UTF-8 makes json.load fail -> allow).
fn stdin_surrogateescape() -> bool {
    use std::os::raw::{c_char, c_int};
    extern "C" {
        fn setlocale(category: c_int, locale: *const c_char) -> *mut c_char;
    }
    const LC_CTYPE: c_int = 0; // glibc/musl/bionic
    // SAFETY: valid NUL-terminated argument; the returned string is copied before any other libc call.
    let name = unsafe {
        let p = setlocale(LC_CTYPE, c"".as_ptr());
        if p.is_null() {
            return true; // setlocale failed: Python stays in "C" -> UTF-8 mode
        }
        std::ffi::CStr::from_ptr(p).to_bytes().to_vec()
    };
    matches!(&name[..], b"C" | b"POSIX" | b"C.UTF-8" | b"C.utf8" | b"UTF-8")
}

fn decode_stdin(b: &[u8]) -> Option<String> {
    if let Ok(s) = std::str::from_utf8(b) {
        return Some(s.to_string());
    }
    if !stdin_surrogateescape() {
        return None;
    }
    let (mut out, mut rest) = (String::new(), b);
    loop {
        match std::str::from_utf8(rest) {
            Ok(s) => {
                out.push_str(s);
                return Some(out);
            }
            Err(e) => {
                let v = e.valid_up_to();
                out.push_str(std::str::from_utf8(&rest[..v]).unwrap_or(""));
                let bad = e.error_len().unwrap_or(rest.len() - v);
                out.extend(rest[v..v + bad].iter().map(|&x| pyjson::surrogate_char(0xDC00 + x as u32)));
                rest = &rest[v + bad..];
            }
        }
    }
}

/// re.search(r'^MemAvailable:\s+(\d+)', text, re.M) then int(); None = Python's `return`.
fn mem_available_kb(text: &str) -> Option<u64> {
    let starts = std::iter::once(0).chain(text.match_indices('\n').map(|(i, _)| i + 1));
    for p in starts {
        let Some(r) = text[p..].strip_prefix("MemAvailable:") else { continue };
        let after = r.trim_start_matches(is_space);
        if after.len() == r.len() {
            continue;
        }
        let digits: Vec<u32> = after.chars().map_while(decimal_value).collect();
        if digits.is_empty() {
            continue;
        }
        if digits.len() > 4300 {
            return None; // int() digit limit -> ValueError
        }
        return Some(digits.iter().fold(0u64, |acc, &d| acc.saturating_mul(10).saturating_add(d as u64)));
    }
    None
}

/// Python mem_kb(): MemAvailable in kB from /proc/meminfo (F8_MEMINFO overrides); None when it cannot be read.
fn mem_kb() -> Option<u64> {
    let path = std::env::var_os("F8_MEMINFO").unwrap_or_else(|| "/proc/meminfo".into());
    let text = std::fs::read(path).ok().and_then(|b| String::from_utf8(b).ok())?;
    // open() in text mode: universal newlines
    let text = text.replace("\r\n", "\n").replace('\r', "\n");
    mem_available_kb(&text)
}

/// A deny: (rule id, reason, cmd_sha, word, sentence override, f8-allow hint)
type Denied = (String, String, String, String, String, String);

/// What decide() judges for one item: the command, the file path or the code ("" for other tools).
fn judged_of(d: &[(String, J)]) -> String {
    let tool = match dict_get(d, "tool_name") {
        Some(J::Str(s)) => s.as_str(), // a non-str tool_name never equals a tool name
        _ => "",
    };
    let Some(J::Dict(ti)) = dict_get(d, "tool_input").filter(|v| v.truthy()) else { return String::new() };
    let truthy = |k: &str| dict_get(ti, k).filter(|v| v.truthy());
    match tool {
        "Write" | "Edit" | "MultiEdit" | "NotebookEdit" => {
            truthy("file_path").or_else(|| truthy("notebook_path")).map(J::py_str).unwrap_or_default()
        }
        "Bash" | "Monitor" | "mcp__terminal__run_in_terminal" => truthy("command").map(J::py_str).unwrap_or_default(),
        "F8Code" => truthy("code").map(J::py_str).unwrap_or_default(),
        _ => String::new(),
    }
}

/// The cwd the item runs in: the payload's `cwd`, or the terminal tool's absolute `tool_input.cwd` (its new tab).
fn cwd_of(d: &[(String, J)], tool: &str, ti: &[(String, J)]) -> String {
    match dict_get(ti, "cwd") {
        Some(J::Str(c)) if tool == "mcp__terminal__run_in_terminal" && c.starts_with('/') => c.clone(),
        _ => str_or_empty(dict_get(d, "cwd")),
    }
}
/// The cmd_sha of one Claude-shaped item, as decide() computes it ("" fields when the input is malformed).
fn item_sha(d: &[(String, J)], client: &str) -> String {
    let tool = match dict_get(d, "tool_name") {
        Some(J::Str(s)) => s.as_str(),
        _ => "",
    };
    let ti = match dict_get(d, "tool_input").filter(|v| v.truthy()) {
        Some(J::Dict(t)) => &t[..],
        _ => &[],
    };
    cmd_sha(client, tool, &cwd_of(d, tool, ti), &judged_of(d))
}

/// Python `decide(d)`: one Claude-shaped hook input (already a dict); None = allow.
fn decide(d: &[(String, J)], client: &str, ps: &mut Passes) -> Option<Denied> {
    BRACE_LEFT.with(|c| c.set((BRACE_STEPS, BRACE_MADE)));
    let tool = match dict_get(d, "tool_name") {
        Some(J::Str(s)) => s.as_str(),
        _ => "",
    };
    let empty = J::Dict(Vec::new());
    let ti = dict_get(d, "tool_input").filter(|v| v.truthy()).unwrap_or(&empty);
    let J::Dict(ti) = ti else { return None };
    let judged = judged_of(d);
    let cwd0 = cwd_of(d, tool, ti);
    let sha = cmd_sha(client, tool, &cwd0, &judged);
    let mut j = Judge::new(ps, sha, cwd0, client);
    match judge(&mut j, tool, ti, &judged) {
        Ok(()) => None,
        Err(e) => Some((e.rid.to_string(), e.msg, j.sha.clone(), j.word.clone(), e.zh, e.hint)),
    }
}

impl<'a> Judge<'a> {
    fn new(ps: &'a mut Passes, sha: String, cwd0: String, client: &str) -> Self {
        Judge {
            ps,
            sha,
            word: String::new(),
            vars: HashMap::new(),
            procvars: HashSet::new(),
            tmpvars: HashSet::new(),
            allowvars: HashSet::new(),
            cfg_home: false,
            head: None,
            cwd0,
            seg_end: String::new(),
            tick_open: false,
            spread: Vec::new(),
            splitting: false,
            client: client.to_string(),
            queued: false,
            heavy: Vec::new(),
            extra: VecDeque::new(),
            snap: Rc::new(Snap { cost: 1, ..Snap::default() }),
            serial: 0,
            vars_dirty: false,
            read: HashSet::new(),
            counting: false,
            work: 0,
            spent: false,
            hv: None,
            alog: Vec::new(),
            tainted: Rc::default(),
            leak: false,
            scoped: false,
            root: None,
        }
    }
}

/// Every rule for a shell command text. As bash_rules.
fn bash_rules(j: &mut Judge, judged: &str) -> R {
    let shell = shell_text(judged); // a python/perl/node/ruby here-doc body is not a shell command
    if pgrep_wait(&shell) {
        j.deny("pgrep-loop", R_PGREP)?;
    }
    if regex_bomb(&shell) {
        j.deny("regex-bomb", R_REGEX)?;
    }
    if shell.contains("${F8_SHIP_SCAN=") || shell.contains("${F8_SHIP_SCAN:=") {
        // rule 18: an expansion that assigns it
        j.deny("scan-off", R_SCAN_OFF)?;
    }
    j.root = Some(judged.to_string());
    j.evaluate(judged, false, 0, false)?;
    j.heavy_direct()?;
    j.extra_checks()
}

fn judge(j: &mut Judge, tool: &str, ti: &[(String, J)], judged: &str) -> R {
    match tool {
        "Agent" | "Task" | "Workflow" => {
            if let Some(kb) = mem_kb() {
                if kb < 1536000 {
                    j.deny(
                        "mem-floor",
                        format!("MemAvailable {} MB < 1500 MB; lmkd may kill all of Termux. Do not start a subagent now: finish or stop other work and wait for memory to recover.", kb / 1024),
                    )?;
                }
            }
        }
        "Write" | "Edit" | "MultiEdit" | "NotebookEdit" => {
            if fz(judged) {
                j.deny("frozen", R_FROZEN)?;
            }
            if lv(judged) {
                j.deny("live-direct", R_LIVE)?;
            }
            if pass_target(&resolve(judged, "")) {
                j.deny("guard-pass", R_PASS)?;
            }
            if scan_tool(&resolve(judged, "")) {
                j.deny("scan-off", R_SCAN_OFF)?;
            }
            let p = resolve(judged, &j.cwd0);
            if guard_file(&p) || settings_off(&p, tool, ti) {
                j.deny_zh("guard-delete", R_GUARD_EDIT.into(), ZH_GUARD_EDIT.into(), String::new())?;
            }
        }
        "Bash" | "Monitor" | "mcp__terminal__run_in_terminal" => {
            bash_rules(j, judged)?;
        }
        "F8Code" => code_check(j, judged)?,
        _ => {}
    }
    Ok(())
}

// ---------- other agents (--client): map their PreToolUse input onto Claude-shaped items ----------
// AGY tool names are not documented: every tool is hooked, known readers are read-only and
// anything else carrying a path-like argument counts as a write.
const AGY_READ: &[&str] = &[
    "view_file", "view_file_outline", "view_code_item", "view_content_chunk", "list_dir", "list_directory",
    "list_resources", "grep_search", "find", "find_by_name", "codebase_search", "code_search", "internal_search",
    "read_url_content", "read_resource", "read_terminal", "read_notebook", "read_browser_page", "search_web",
    "command_status", "trajectory_search", "retrieve_memory", "retrieve_content", "tool_search", "lint_diff",
    "find_all_references", "directory_rules", "conversation_history", "knowledge_artifacts", "list_browser_pages",
    "capture_browser_screenshot", "browser_get_dom",
];
const AGY_SHELL: &[&str] = &["run_command", "shell_exec"];
const AGY_AGENT: &[&str] = &["invoke_subagent", "browser_subagent"];

/// `str(v or "")`
fn str_or_empty(v: Option<&J>) -> String {
    v.filter(|v| v.truthy()).map(J::py_str).unwrap_or_default()
}
/// `_cmd(v)`: a list is joined with spaces (even when empty), anything else is `str(v or "")`
fn cmd_of(v: Option<&J>) -> String {
    match v {
        Some(J::List(xs)) => xs.iter().map(J::py_str).collect::<Vec<_>>().join(" "),
        _ => str_or_empty(v),
    }
}
/// posixpath.normpath
fn normpath(path: &str) -> String {
    if path.is_empty() {
        return ".".into();
    }
    // one or 3+ leading slashes collapse to "/", exactly two are kept (POSIX)
    let lead = path.len() - path.trim_start_matches('/').len();
    let initial = match lead {
        0 => "",
        2 => "//",
        _ => "/",
    };
    let mut comps: Vec<&str> = Vec::new();
    for c in path[lead..].split('/') {
        if c.is_empty() || c == "." {
            continue;
        }
        if c != ".." || (initial.is_empty() && comps.is_empty()) || comps.last() == Some(&"..") {
            comps.push(c);
        } else {
            comps.pop();
        }
    }
    let out = format!("{initial}{}", comps.join("/"));
    if out.is_empty() { ".".into() } else { out }
}
/// `_at(cwd, p)` with p already `str()`-ed; only the joined relative result is normalised
fn at(cwd: &str, p: String) -> String {
    if starts_abs(&p) || cwd.is_empty() {
        p
    } else {
        normpath(&format!("{}/{p}", cwd.trim_end_matches('/')))
    }
}
fn item(tool: &str, input: Vec<(String, J)>, cwd: Option<&str>) -> J {
    let mut d = vec![("tool_name".to_string(), J::Str(tool.into())), ("tool_input".to_string(), J::Dict(input))];
    if let Some(c) = cwd {
        d.push(("cwd".to_string(), J::Str(c.into())));
    }
    J::Dict(d)
}
fn bash_item(c: String, cwd: String) -> J {
    item("Bash", vec![("command".into(), J::Str(c))], Some(&cwd))
}
fn write_item(p: String, cwd: &str) -> J {
    item("Write", vec![("file_path".into(), J::Str(at(cwd, p)))], Some(cwd))
}
fn agent_item() -> J {
    item("Agent", vec![], None)
}

/// Python's re.I folding for the ASCII letters used below: U+0130/U+0131 match 'i', U+017F 's',
/// U+212A 'k' (probed exhaustively over all code points for every letter involved). Under re.I,
/// `[a-z]` holds exactly the chars whose fold is an ASCII lowercase letter.
fn fold(c: char) -> char {
    match c {
        '\u{130}' | '\u{131}' => 'i',
        '\u{17f}' => 's',
        '\u{212a}' => 'k', // KELVIN SIGN
        c => c.to_ascii_lowercase(),
    }
}
/// PATH_KEY = re.compile(r'(file|filename|path|dir|directory|destination|dest)$|^(source|target)$', re.I).search(k)
/// (`$` also matches before a final "\n")
fn path_key(k: &str) -> bool {
    let f: String = strip_one_nl(k).chars().map(fold).collect();
    ["file", "filename", "path", "dir", "directory", "destination", "dest"].iter().any(|w| f.ends_with(w))
        || f == "source"
        || f == "target"
}
/// MCP_WRITE = re.compile(r'replace|insert|rename|delete|write|create|edit|move', re.I).search
fn mcp_write(n: &str) -> bool {
    let f: String = n.chars().map(fold).collect();
    ["replace", "insert", "rename", "delete", "write", "create", "edit", "move"].iter().any(|w| f.contains(w))
}
/// `_path_writes`: path-like string arguments as writes; nested objects (MCP `Arguments`, also as
/// a JSON string, parsed like json.loads) too, up to depth 8.
fn path_writes(args: &[(String, J)], cwd: &str, depth: u32) -> Vec<J> {
    let mut out = Vec::new();
    for (k, v) in args {
        match v {
            J::Str(v) if !v.is_empty() => {
                if path_key(k) {
                    out.push(write_item(v.clone(), cwd));
                } else if v.starts_with('{') && depth < 8 {
                    if let Some(J::Dict(sub)) = pyjson::loads(&v.chars().collect::<Vec<_>>()) {
                        out.extend(path_writes(&sub, cwd, depth + 1));
                    }
                }
            }
            J::Dict(sub) if depth < 8 => out.extend(path_writes(sub, cwd, depth + 1)),
            _ => {}
        }
    }
    out
}

/// PATCH_HDR.findall: r'(?m)^\s*\*\*\*\s*(?:(?:Add|Update|Delete)\s+File|Move\s+(?:to|File))\s*:\s*(.+?)\s*$'
/// Hand-run backtracking (validated against Python's re on random strings):
/// - `^\s*` from a line start skips all whitespace (newlines too) and needs "***" there;
/// - after ':', greedy `\s*` (may cross lines) then the lazy group + `\s*$` = rest of that line
///   right-stripped; if only whitespace remains to the end of text, `\s*` backs off and the group is
///   the last non-'\n' char of it (no match if there is none);
/// - the match ends at the end of text or at the last '\n' of the trailing whitespace run.
fn patch_hdr(text: &str) -> Vec<String> {
    let c: Vec<char> = text.chars().collect();
    let n = c.len();
    let skip_ws = |mut i: usize| {
        while i < n && is_space(c[i]) {
            i += 1;
        }
        i
    };
    let word = |i: usize, w: &str| starts_at(&c, i, w).then(|| i + w.chars().count());
    let ws1 = |i: usize| (i < n && is_space(c[i])).then(|| skip_ws(i));
    // after "***": the keyword alternatives in order; returns the index after the keyword
    let keyword = |i: usize| -> Option<usize> {
        for k in ["Add", "Update", "Delete"] {
            if let Some(e) = word(i, k).and_then(ws1).and_then(|e| word(e, "File")) {
                return Some(e);
            }
        }
        let m = word(i, "Move").and_then(ws1)?;
        word(m, "to").or_else(|| word(m, "File"))
    };
    let (mut out, mut pos, mut ws_memo) = (Vec::new(), 0usize, (usize::MAX, 0usize));
    let mut p = 0usize;
    while p <= n {
        let line_start = p == 0 || c[p - 1] == '\n';
        if p >= pos && line_start {
            // line starts inside one whitespace run all land on the same position
            let a = if p >= ws_memo.0 && p < ws_memo.1 { ws_memo.1 } else { skip_ws(p) };
            ws_memo = (p, a);
            let m = word(a, "***").map(skip_ws).and_then(keyword).map(skip_ws).filter(|&i| c.get(i) == Some(&':'));
            if let Some(colon) = m {
                let e = skip_ws(colon + 1);
                let found = if e < n {
                    let le = c[e..].iter().position(|&x| x == '\n').map_or(n, |k| e + k);
                    let mut g = le;
                    while g > e && is_space(c[g - 1]) {
                        g -= 1;
                    }
                    Some((c[e..g].iter().collect::<String>(), g))
                } else {
                    (colon + 1..n).rev().find(|&q| c[q] != '\n').map(|q| (c[q].to_string(), q + 1))
                };
                if let Some((g, gend)) = found {
                    out.push(g);
                    let r = skip_ws(gend);
                    pos = if r == n { n } else { (gend..r).rev().find(|&j| c[j] == '\n').unwrap_or(gend) };
                    if pos == n {
                        break;
                    }
                    p = pos;
                    continue;
                }
            }
        }
        p += 1;
    }
    out
}

/// patch_paths: headers, with `a -> b` (renames) split into both sides
fn patch_paths(text: &str) -> Vec<String> {
    let mut out = Vec::new();
    for m in patch_hdr(text) {
        if m.contains("->") {
            out.extend(m.split("->").map(py_strip).filter(|x| !x.is_empty()).map(String::from));
        } else {
            out.push(m);
        }
    }
    out
}

// ---------- code-running tools (Codex node_repl/cua_repl `js`, Hermes execute_code, AGY run_extension_code) ----------
// The guard cannot follow code, so it refuses process spawning and checks string literals passed to
// file-writing APIs. Each function below is one of the Python CODE_* regexes, matched by hand.

/// `\b` before a word char at byte i (Python's Unicode \w)
fn boundary_before(s: &str, i: usize) -> bool {
    s[..i].chars().next_back().is_none_or(|c| !is_word(c))
}
fn any_bounded(s: &str, w: &str) -> bool {
    s.match_indices(w).any(|(i, _)| boundary_before(s, i))
}

/// CODE_TOOL, re.I: `(^|[^a-z])repl([^a-z]|$)|__js$|javascript|execute_code|run_extension_code|execute_notebook`
fn code_tool(name: &str) -> bool {
    let c: Vec<char> = name.chars().map(fold).collect();
    let az = |i: usize| c.get(i).is_some_and(|x| x.is_ascii_lowercase());
    let repl = (0..c.len()).any(|i| starts_at(&c, i, "repl") && (i == 0 || !az(i - 1)) && !az(i + 4));
    let f: String = c.iter().collect();
    repl
        || strip_one_nl(&f).ends_with("__js")
        || ["javascript", "execute_code", "run_extension_code", "execute_notebook"].iter().any(|w| f.contains(w))
}

/// CODE_SPAWN
fn code_spawn(s: &str) -> bool {
    ["child_process", "execSync", "spawnSync", "execFileSync", "subprocess", "os.system", "os.popen", "pty.spawn", "os.execl", "os.execv"]
        .iter()
        .any(|w| s.contains(w))
        || ["spawn(", "execFile(", "fork(", "Popen("].iter().any(|w| any_bounded(s, w))
}

/// CODE_WRITE; the last alternative `\bopen\([^)]*['"][rbt]*[wax+]` needs any quote before the
/// next ')' that is followed by a mode with w/a/x/+.
fn code_write(s: &str) -> bool {
    let plain = [
        "writeFile", "appendFile", "createWriteStream", "unlink", "rmdir", "rename", "copyFile", "mkdir", "truncate",
        "symlink", "chmod", "chown", "write_text", "write_bytes", "shutil.", "os.remove", "os.replace", "os.makedirs",
    ];
    if plain.iter().any(|w| s.contains(w)) || ["rm(", "rmSync(", "cp(", "cpSync("].iter().any(|w| any_bounded(s, w)) {
        return true;
    }
    let mode_quote = |q: usize| {
        let mut k = q + 1;
        while matches!(s.as_bytes().get(k), Some(b'r' | b'b' | b't')) {
            k += 1;
        }
        matches!(s.as_bytes().get(k), Some(b'w' | b'a' | b'x' | b'+'))
    };
    // regions already scanned without a hit: a later `open(` inside one ends at the same ')'
    let mut clean_until = 0;
    for (o, m) in s.match_indices("open(") {
        if !boundary_before(s, o) {
            continue;
        }
        let k = o + m.len();
        if k < clean_until {
            continue;
        }
        let end = s[k..].find(')').map_or(s.len(), |r| k + r);
        if s.as_bytes()[k..end].iter().enumerate().any(|(r, &b)| (b == b'\'' || b == b'"') && mode_quote(k + r)) {
            return true;
        }
        clean_until = end;
    }
    false
}

/// CODE_STR.findall: r"'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"|`(?:[^`\\]|\\.)*`"
/// Items never start with the quote, so a literal matches iff the greedy scan stops on its quote.
fn code_strs(s: &str) -> Vec<String> {
    let c: Vec<char> = s.chars().collect();
    let (mut out, mut i) = (Vec::new(), 0);
    while i < c.len() {
        let q = c[i];
        if matches!(q, '\'' | '"' | '`') {
            let mut j = i + 1;
            let end = loop {
                match c.get(j) {
                    None => break None,
                    Some(&x) if x == q => break Some(j),
                    Some('\\') if c.get(j + 1).is_some_and(|&y| y != '\n') => j += 2,
                    Some('\\') => break None,
                    Some('\n') if q != '`' => break None,
                    Some(_) => j += 1,
                }
            };
            if let Some(e) = end {
                out.push(c[i..=e].iter().collect());
                i = e + 1;
                continue;
            }
        }
        i += 1;
    }
    out
}

fn code_check(j: &mut Judge, code: &str) -> R {
    if code_spawn(code) {
        j.deny("code-tool", R_CODE)?;
    }
    if code_write(code) {
        for lit in code_strs(code) {
            let n = lit.chars().count();
            let p = at(&j.cwd0, lit.chars().skip(1).take(n - 2).collect());
            if fz(&p) {
                j.deny("frozen", R_FROZEN)?;
            }
            if lv(&p) {
                j.deny("live-direct", R_LIVE)?;
            }
            if pass_target(&resolve(&p, "")) {
                j.deny("guard-pass", R_PASS)?;
            }
            if scan_tool(&resolve(&p, "")) {
                j.deny("scan-off", R_SCAN_OFF)?;
            }
        }
    }
    Ok(())
}

fn code_item(v: String, cwd: &str) -> J {
    item("F8Code", vec![("code".into(), J::Str(v))], Some(cwd))
}
/// `_code_of`: the string values, in order, one per line
fn code_of(ti: &[(String, J)]) -> String {
    ti.iter().filter_map(|(_, v)| if let J::Str(s) = v { Some(s.as_str()) } else { None }).collect::<Vec<_>>().join("\n")
}

/// Python `to_claude(client, d)`; None = an exception Python swallows (allow).
fn to_claude(client: &str, d: &J) -> Option<Vec<J>> {
    let J::Dict(d) = d else { return None }; // d.get on a non-dict raises
    if client == "agy" {
        let tc = match dict_get(d, "toolCall").filter(|v| v.truthy()) {
            None => &[][..],
            Some(J::Dict(tc)) => &tc[..],
            Some(_) => return None, // tc.get raises
        };
        let name = str_or_empty(dict_get(tc, "name"));
        let cwd = match (dict_get(d, "cwd").filter(|v| v.truthy()), dict_get(d, "workspacePaths")) {
            (Some(c), _) => c.py_str(),
            (None, Some(J::List(ws))) if !ws.is_empty() => ws[0].py_str(),
            _ => String::new(),
        };
        let args: &[(String, J)] = match dict_get(tc, "args").filter(|v| v.truthy()) {
            None => &[],
            Some(J::Dict(a)) => a,
            Some(_) => return Some(vec![]),
        };
        let str_values = || -> Vec<J> {
            args.iter()
                .filter_map(|(_, v)| match v {
                    J::Str(v) if !v.is_empty() => Some(bash_item(v.clone(), cwd.clone())),
                    _ => None,
                })
                .collect()
        };
        return Some(if has(AGY_SHELL, &name) && dict_get(args, "CommandLine").is_none() {
            // argument names are undocumented: judge every string as a command
            str_values()
        } else if has(AGY_SHELL, &name) {
            vec![bash_item(cmd_of(dict_get(args, "CommandLine")), at(&cwd, str_or_empty(dict_get(args, "Cwd"))))]
        } else if name == "send_command_input" {
            str_values()
        } else if has(AGY_AGENT, &name) {
            vec![agent_item()]
        } else if code_tool(&name) {
            vec![code_item(code_of(args), &cwd)]
        } else if has(AGY_READ, &name) {
            vec![]
        } else {
            path_writes(args, &cwd, 0)
        });
    }
    let tn = str_or_empty(dict_get(d, "tool_name"));
    let cwd = str_or_empty(dict_get(d, "cwd"));
    let ti: &[(String, J)] = match dict_get(d, "tool_input").filter(|v| v.truthy()) {
        None => &[],
        Some(J::Dict(t)) => t,
        Some(_) => return Some(vec![]),
    };
    let get = |k: &str| dict_get(ti, k);
    let truthy = |k: &str| get(k).filter(|v| v.truthy());
    let shell = || vec![bash_item(cmd_of(get("command")), at(&cwd, str_or_empty(get("workdir"))))];
    Some(match (client, tn.as_str()) {
        ("codex", "Bash" | "exec_command" | "shell" | "local_shell") | ("hermes", "terminal") => shell(),
        ("codex", "apply_patch") => {
            let patch = truthy("command").or_else(|| truthy("patch")).or_else(|| truthy("input"));
            patch_paths(&cmd_of(patch)).into_iter().map(|m| write_item(m, &cwd)).collect()
        }
        ("hermes", "write_file" | "patch") => {
            let mut paths: Vec<String> = truthy("path").map(J::py_str).into_iter().collect();
            paths.extend(patch_paths(&cmd_of(get("patch"))));
            paths.into_iter().map(|p| write_item(p, &cwd)).collect()
        }
        ("hermes", "process" | "process_manage") if matches!(str_or_empty(get("action")).as_str(), "write" | "submit") => {
            vec![bash_item(cmd_of(get("data")), cwd.clone())]
        }
        ("codex", "spawn_agent" | "Agent") | ("hermes", "delegate_task") => vec![agent_item()],
        ("codex", t) if t.starts_with("mcp__") && code_tool(t) => vec![code_item(code_of(ti), &cwd)],
        ("hermes", "execute_code") => vec![code_item(code_of(ti), &cwd)],
        ("hermes", t) if t.starts_with("mcp_") && code_tool(t) => vec![code_item(code_of(ti), &cwd)],
        ("codex", t) if t.starts_with("mcp__") && mcp_write(t) => path_writes(ti, &cwd, 0),
        ("hermes", t) if t.starts_with("mcp_") && mcp_write(t) => path_writes(ti, &cwd, 0),
        _ => vec![],
    })
}

const R_PANIC: &str = "redline hook internal error (panic); split the command into simpler commands and retry.";

/// The judgement of one stdin: the deny (if any), and the passes that let earlier denies through.
struct Outcome {
    deny: Option<Denied>,
    used: Vec<(String, String, String, String)>,
    consume: Vec<(String, Denied)>,
    tool: String,
}

/// Python tool_of: the client's own tool name, for the decision log
fn tool_of(client: &str, d: &J) -> String {
    let J::Dict(d) = d else { return String::new() };
    let t = if client == "agy" {
        match dict_get(d, "toolCall") {
            Some(J::Dict(tc)) => dict_get(tc, "name"),
            _ => None,
        }
    } else {
        dict_get(d, "tool_name")
    };
    match t {
        Some(J::Str(s)) => s.clone(),
        _ => String::new(),
    }
}

/// Parse stdin and judge every item: the first deny no pass covers wins. None = nothing to judge.
fn run(input: &[u8], client: &str) -> Option<Outcome> {
    let text = decode_stdin(input)?;
    let chars: Vec<char> = text.chars().collect();
    let d = pyjson::loads(&chars)?;
    let tool = tool_of(client, &d);
    let items = if client.is_empty() {
        if !matches!(d, J::Dict(_)) {
            return None; // d.get("tool_name") raises on a non-dict
        }
        vec![d]
    } else {
        to_claude(client, &d)?
    };
    let mut ps = Passes::default();
    let mut deny = None;
    for it in &items {
        let J::Dict(it) = it else { continue };
        // a bug while judging one item must not silently allow (Python: per-item internal error -> deny)
        let r = match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| decide(it, client, &mut ps))) {
            Ok(r) => r,
            Err(_) => {
                let sha = item_sha(it, client);
                let den = ("internal-error".to_string(), R_PANIC.to_string(), sha.clone(), String::new(), String::new(), String::new());
                if ps.lift("internal-error", &sha, "", den.clone()) {
                    None
                } else {
                    Some(den)
                }
            }
        };
        if r.is_some() {
            deny = r;
            break;
        }
    }
    Some(Outcome { deny, used: ps.used, consume: ps.consume, tool })
}

fn tag(rid: &str, sha: &str) -> String {
    format!("{} [{rid} sha={sha}]", if rid == "guard-pass" { NO_RERUN } else if has(CATASTROPHIC, rid) { NO_RETRY } else { "" })
}

/// Python render: one English line; a catastrophic deny adds the user's sentence and how to lift it.
fn render(rid: &str, msg: &str, sha: &str, zh: &str, hint: &str) -> String {
    let mut out = vec![format!("F8 redline: {msg}{}", tag(rid, sha))];
    if has(CATASTROPHIC, rid) {
        let say = if zh.is_empty() { ZH.iter().find(|(k, _)| *k == rid).map_or("", |(_, v)| *v) } else { zh };
        out.push(format!("{}{say}", if rid == "guard-pass" { ZH_ASK_PASS } else { ZH_ASK }));
        if rid == "guard-pass" {
            out.push(if hint.is_empty() { "放行只能由使用者在自己的終端機執行 f8-allow。".to_string() } else { hint.to_string() });
        } else if has(NEVER_PASS, rid) {
            out.push(NO_HINT.into());
        } else {
            out.push(format!("放行幾小時：f8-allow --rule {rid} --for 3h"));
            out.push(format!("只放行這一次：f8-allow {sha}"));
        }
    }
    out.join("\n")
}

fn log_path() -> std::ffi::OsString {
    std::env::var_os("F8_REDLINE_LOG").unwrap_or_else(|| format!("{}{STATE_REL}/decisions.jsonl", home()).into())
}

/// One decision-log line (never the command text); a failure to write changes nothing.
#[allow(clippy::too_many_arguments)]
fn log(client: &str, tool: &str, rid: &str, sha: &str, word: &str, decision: &str, pass: Option<&str>) {
    let path = log_path();
    if path.is_empty() {
        return;
    }
    let ts = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs());
    let class = if has(CATASTROPHIC, rid) { "catastrophic" } else { "reroute" };
    let mut line = format!(
        "{{\"ts\": {ts}, \"client\": {}, \"tool\": {}, \"id\": {}, \"class\": {}, \"cmd_sha\": {}, \"word\": {}, \"decision\": {}",
        json_str(client),
        json_str(tool),
        json_str(rid),
        json_str(class),
        json_str(sha),
        json_str(word),
        json_str(decision)
    );
    if let Some(n) = pass {
        line.push_str(&format!(", \"pass\": {}", json_str(n)));
    }
    // how the guard was run: "hook" from the configured hook commands, "direct" otherwise (ad-hoc test scripts)
    let via = std::env::var("F8_REDLINE_VIA").ok().filter(|v| !v.is_empty());
    line.push_str(&format!(", \"via\": {}}}\n", json_str(via.as_deref().unwrap_or("direct"))));
    let p = std::path::Path::new(&path);
    if let Some(d) = p.parent().filter(|d| !d.as_os_str().is_empty()) {
        let _ = std::fs::create_dir_all(d);
    }
    if let Ok(mut f) = std::fs::OpenOptions::new().append(true).create(true).open(p) {
        let _ = f.write_all(line.as_bytes());
    }
}

/// The Python hook these rules were ported from, as of this build.
const PY_REFERENCE: &[u8] = include_bytes!(concat!(env!("CARGO_MANIFEST_DIR"), "/../f8-redline.py"));

/// Drift guard: if the live Python hook no longer matches the one this binary was built from,
/// these rules are stale, so let Python judge (same argv and stdin, its stdout and exit code relayed).
/// Unreadable reference or python3 not runnable -> keep the Rust judgement.
fn stale_reference() -> Option<std::ffi::OsString> {
    let path = std::env::var_os("F8_REDLINE_PY").unwrap_or_else(|| "/root/.claude/hooks/f8-redline.py".into());
    (std::fs::read(&path).ok()? != PY_REFERENCE).then_some(path)
}

fn delegate(path: &std::ffi::OsStr, input: &[u8]) -> Option<i32> {
    eprintln!("f8-redline: Rust build is stale ({} changed since build); judged by python3 instead. Rebuild with install.sh.", path.to_string_lossy());
    let mut child = std::process::Command::new("python3")
        .arg("-I")
        .arg(&path)
        .args(std::env::args_os().skip(1))
        .stdin(std::process::Stdio::piped())
        .spawn()
        .ok()?;
    if let Some(mut si) = child.stdin.take() {
        let _ = si.write_all(input); // dropped here: Python sees EOF
    }
    let status = child.wait().ok()?;
    Some(status.code().unwrap_or(1))
}

fn main() {
    std::panic::set_hook(Box::new(|_| {}));
    let stale = stale_reference();
    // client = argv[2] if len(argv) > 2 and argv[1] == "--client" else ""; extra argv is ignored
    let argv: Vec<std::ffi::OsString> = std::env::args_os().collect();
    if argv.get(1).is_some_and(|a| a == "--brace-view") {
        // brace_diff.py: for each NUL-ended text on stdin, its brace_view (\x02 for None) and the budget left,
        // \x01-separated and NUL-ended. A text gets a fresh budget, as decide gives one to each command, unless it
        // starts with \x03: then it goes on with the budget the text before it left, as the texts of one command do
        let mut s = String::new();
        if std::io::stdin().read_to_string(&mut s).is_err() {
            std::process::exit(2);
        }
        let mut out = String::new();
        for t in s.split_terminator('\0') {
            let t = match t.strip_prefix('\x03') {
                Some(rest) => rest,
                None => {
                    BRACE_LEFT.with(|c| c.set((BRACE_STEPS, BRACE_MADE)));
                    t
                }
            };
            let v = brace_view(t, WORK_MAX, 0, 0).unwrap_or_else(|| "\x02".to_string());
            let (st, md) = BRACE_LEFT.with(|c| c.get());
            out.push_str(&format!("{v}\x01{st}\x01{md}\0"));
        }
        let _ = std::io::stdout().write_all(out.as_bytes());
        return;
    }
    let client = match argv.get(1..3) {
        Some([flag, c]) if flag == "--client" => c.to_string_lossy().into_owned(),
        _ => String::new(),
    };
    let read_stdin = || {
        let mut input = Vec::new();
        std::io::stdin().read_to_end(&mut input).ok().map(|_| input)
    };
    let mut input = None;
    if let Some(path) = stale {
        let Some(bytes) = read_stdin() else { return };
        if let Some(code) = delegate(&path, &bytes) {
            std::process::exit(code);
        }
        input = Some(bytes); // python3 not runnable: judge with these (stale) rules
    }
    // a typo in a hook config must not silently allow; Python checks this before reading stdin.
    // A non-UTF-8 name can't equal a known one, and lossy text keeps it non-empty.
    if !client.is_empty() && !matches!(client.as_str(), "codex" | "hermes" | "agy") {
        let sha = cmd_sha("unknown", "", "", "");
        log("unknown", "", "unknown-client", &sha, "", "deny", None);
        let reason = render("unknown-client", R_CLIENT, &sha, "", "");
        let _ = writeln!(
            std::io::stdout(),
            "{{\"hookSpecificOutput\": {{\"hookEventName\": \"PreToolUse\", \"permissionDecision\": \"deny\", \"permissionDecisionReason\": {}}}}}",
            json_str(&reason)
        );
        let _ = std::io::stdout().flush();
        eprintln!("{reason}");
        std::process::exit(2);
    }
    let Some(input) = input.or_else(read_stdin) else {
        return; // Python: json.load raises -> nothing to judge
    };
    let client2 = client.clone();
    let panicked = |c: &str| {
        Some(Outcome {
            deny: Some(("internal-error".into(), R_PANIC.into(), cmd_sha(c, "", "", ""), String::new(), String::new(), String::new())),
            used: Vec::new(),
            consume: Vec::new(),
            tool: String::new(),
        })
    };
    // JSON may nest 9997 levels; recurse on a roomy stack instead of the main one.
    let outcome = std::thread::Builder::new()
        .stack_size(64 << 20)
        .spawn(move || std::panic::catch_unwind(|| run(&input, &client2)).unwrap_or_else(|_| panicked(&client2)))
        .ok()
        .and_then(|h| h.join().ok())
        .unwrap_or_else(|| panicked(&client));
    let Some(o) = outcome else { return };
    let cl = if client.is_empty() { "claude" } else { client.as_str() };
    let mut deny = o.deny;
    if deny.is_none() {
        // One-time passes are used up first; one that cannot be removed (another call took it) lifts nothing.
        for (n, den) in o.consume {
            if std::fs::remove_file(std::path::Path::new(&allow_dir()).join(n)).is_err() {
                deny = Some(den);
                break;
            }
        }
    }
    let Some((rid, msg, sha, word, zh, hint)) = deny else {
        // allowed; the passes that let a deny through are logged
        for (rid, name, sha, word) in &o.used {
            log(cl, &o.tool, rid, sha, word, "allow-by-pass", Some(name));
        }
        return;
    };
    log(cl, &o.tool, &rid, &sha, &word, "deny", None);
    let reason = json_str(&render(&rid, &msg, &sha, &zh, &hint));
    let mut out = std::io::stdout();
    match client.as_str() {
        "agy" => {
            let _ = writeln!(out, "{{\"decision\": \"deny\", \"reason\": {reason}}}");
        }
        "hermes" => {
            // Hermes blocks on exit 2
            let _ = writeln!(out, "{{\"decision\": \"block\", \"reason\": {reason}}}");
            let _ = out.flush();
            std::process::exit(2);
        }
        _ => {
            // Claude; Codex takes the same shape
            let _ = writeln!(
                out,
                "{{\"hookSpecificOutput\": {{\"hookEventName\": \"PreToolUse\", \"permissionDecision\": \"deny\", \"permissionDecisionReason\": {reason}}}}}"
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// STATE_LIT is what Python builds from STATE_REL.
    #[test]
    fn state_lit_ends_with_state_rel() {
        assert!(STATE_LIT.iter().zip(["~", "$HOME", "${HOME}"]).all(|(l, h)| *l == format!("{h}{STATE_REL}")));
    }

    /// RULE_IDS (the ids a guard-pass hint may name) are the keys of the Python reference's ZH table.
    #[test]
    fn rule_ids_match_python_zh() {
        let py = std::str::from_utf8(PY_REFERENCE).unwrap();
        let body = &py[py.find("\nZH = {\n").unwrap()..];
        let body = &body[..body.find("\n}\n").unwrap()];
        let keys: Vec<&str> = body
            .lines()
            .filter_map(|l| l.strip_prefix("    \"").and_then(|r| r.split_once("\": (")).map(|(k, _)| k))
            .collect();
        assert_eq!(keys, RULE_IDS);
    }

    /// The H1-H5 needs are the Python reference's table.
    #[test]
    fn heavy_needs_match_python() {
        let want: Vec<String> = HEAVY_NEED_MB.iter().enumerate().map(|(i, n)| format!("\"H{}\": {n}", i + 1)).collect();
        let py = std::str::from_utf8(PY_REFERENCE).unwrap();
        assert!(py.contains(&format!("\nHEAVY_NEED_MB = {{{}}}\n", want.join(", "))));
    }

    /// internal-error is never lifted by a rule pass, but a one-time sha pass naming it works (same as
    /// test_f8_allow.py's check of the Python Passes; a guard bug cannot be triggered from the case runners).
    #[test]
    fn internal_error_takes_a_sha_pass_not_a_rule_pass() {
        let d = std::env::temp_dir().join(format!("f8rl-passes-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        std::env::set_var("F8_REDLINE_ALLOW_DIR", &d);
        let until = now_f64() as u64 + 99;
        std::fs::write(d.join("a.json"), format!("{{\"id\": \"internal-error\", \"until\": {until}}}")).unwrap();
        assert_eq!(Passes::default().check("internal-error", "ab12cd34ef56", ""), None);
        std::fs::write(d.join("b.json"), format!("{{\"sha\": \"ab12cd34ef56\", \"id\": \"internal-error\", \"until\": {until}}}"))
            .unwrap();
        assert_eq!(Passes::default().check("internal-error", "ab12cd34ef56", ""), Some(("b.json".into(), true)));
        assert_eq!(Passes::default().check("internal-error", "000000000000", ""), None);
        assert_eq!(Passes::default().check("kill", "ab12cd34ef56", ""), None);
        std::fs::remove_dir_all(&d).unwrap();
    }

    /// Cross-check against CPython: `python3 -I tools/gen_fixture.py > F; F8_PY_FIXTURE=F cargo test`.
    /// Lines: kind<TAB>json(input)<TAB>json(expected); skipped when F8_PY_FIXTURE is unset.
    #[test]
    fn matches_python_fixture() {
        let Some(path) = std::env::var_os("F8_PY_FIXTURE") else { return };
        let text = std::fs::read_to_string(path).unwrap();
        let s = |j: &str| match pyjson::loads(&j.chars().collect::<Vec<_>>()) {
            Some(J::Str(s)) => s,
            _ => panic!("bad fixture string {j}"),
        };
        let (mut n, mut bad) = (0, 0);
        for line in text.lines() {
            let [kind, inp, want] = line.splitn(3, '\t').collect::<Vec<_>>()[..] else { panic!("bad line") };
            let (inp, want) = (s(inp), s(want));
            let got = match kind {
                "patch" => patch_paths(&inp).join("\u{0}"),
                "norm" => normpath(&inp),
                "ctool" => code_tool(&inp).to_string(),
                "spawn" => code_spawn(&inp).to_string(),
                "write" => code_write(&inp).to_string(),
                "strs" => code_strs(&inp).join("\u{0}"),
                _ => panic!("kind {kind}"),
            };
            n += 1;
            if got != want {
                bad += 1;
                if bad < 10 {
                    eprintln!("{kind} {inp:?}: rust {got:?} python {want:?}");
                }
            }
        }
        assert_eq!(bad, 0, "{bad}/{n} mismatches");
        eprintln!("fixture cases: {n}");
    }
}
