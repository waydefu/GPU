#!/usr/bin/env python3
"""F8 redline guard (Claude Code PreToolUse hook).

Seatbelt against agent mistakes, not an adversary sandbox: it judges the literal command
text, not what a called script does. Sources: GPU加速 AGENTS.md,
.claude/rules/gpu-structure.md, mem:global/f8-workstation.

Design: shlex-tokenise (quotes, here-docs, comments handled), split into simple commands,
strip shell keywords / env assignments / wrappers, recurse into `bash -c`, `eval`,
`adb shell` and here-doc bodies, then judge each command by its real first word.
The outcome is allow or deny, never ask (unattended runs, VISION principle 8). Every deny has a stable
id and a class: `catastrophic` (irreversible, not retried, logged for the user) or `reroute` (the message
names the right way). Bad input -> allow (nothing to judge); internal error -> deny `internal-error`.
Every deny appends one line to the decision log (F8_REDLINE_LOG; never the command text). A user-made pass
in the allow directory (f8-allow) lets a deny through, except the never-overridable ids.
Tests: f8-redline.test.sh with f8-redline.cases.tsv.
"""
import bisect, hashlib, json, os, posixpath, re, shlex, stat, sys, time

FROZEN = re.compile(r'(^|/)gate-a-a1(/|$)')
EVID_PARENT = re.compile(r'(^|/)evidence(/session)?/?$')
LIVE_PATH = re.compile(r'proot-fast/(out8|shard2)(/|$)|(^|/)(usr/local/bin|usr/bin|\$\{?PREFIX\}?/bin)/(f8desk[\w-]*|f8-shard)$')
LIVE_DIR = re.compile(r'(^|/)(usr/local/bin|usr/bin|\$\{?PREFIX\}?/bin)/?$|proot-fast/(out8|shard2)(/|$)')
LIVE_NAME = re.compile(r'^(f8desk[\w-]*|f8-shard|proot-fast8|shard-daemon\.sh)$')
STABLE = re.compile(r'(^|[^\w.])com\.termux\.x11($|[^\w.])')
P5037 = re.compile(r'(^|[^0-9])5037($|[^0-9])')
GLOB = re.compile(r'\{[^}]*\}|[*?\[\]]')


def fz(t):  # frozen path, also through globs/braces (gate-a-a1{,.bak}, gate-a-*/x)
    return bool(FROZEN.search(GLOB.sub('', t)) or re.search(r'evidence/session/[^/\s]*[*?\[{]', t))


def lv(t):
    return bool(LIVE_PATH.search(GLOB.sub('', t)))

R_STABLE = "Stable com.termux.x11 is not touched without the user's pass; only read-only queries (dumpsys/pidof/logcat/pm list|path) are allowed. Experiments use com.waydefu.x11gpu."
R_DISP = "Stable display :1 is not started, stopped or restarted from here without the user's pass (this session's default DISPLAY is :1). Experiments use DISPLAY=:3."
R_GPU = "Stable display :1 takes GPU clients only with the user's pass (this session's default DISPLAY is :1). Pass DISPLAY=:3 for experiments, or DISPLAY= for a headless query."
R_SESSION = "this ends the whole desktop session on the daily display :1 (closing one program is allowed)."
R_KILL = "no broad kill (pkill/killall/xargs kill/kill $(pgrep)/kill -1/fuser -k). Kill one exact pid and record pid+cmdline as construction."
R_ADB = "adb/scrcpy must name the 5038 server (adb -P 5038 ...); bare adb auto-starts 5037, and 5037 is never touched."
R_FROZEN = "evidence under gate-a-a1 is frozen: never rewritten, re-judged or re-run. Read-only commands only."
R_BIG = "a variable expands past 64 KiB, too large to judge. Put the data in a file and pass the file name, or split the command."
R_WORK = ("the command is too large for the checks after the first reading to judge (more than 400000 characters "
          "to read, or a here-string or echo/printf output past 64 KiB fed to a shell). Put the data in a file and "
          "pass the file name, or split the command.")
WORK_MAX = 400000  # characters extra_checks may read (texts it judges and the words they expand to)
R_TTY = "an interactive shell (no command given) lets later stdin writes bypass this check; pass the command with -c or as arguments."
R_CD = "this agent keeps the shell cwd across commands and its hook cannot see it: do not leave the shell inside frozen/live directories (end with `cd` back out, or use absolute paths)."
R_ENV = "this agent keeps shell variables across commands and its hook cannot see them later: do not put frozen/live paths in variables; write the path out in each command."
R_CLIENT = "unknown --client; expected codex, hermes or agy. The guard is not running: fix the hook config."
R_CODE = "code tools (JS/Python REPLs) must not start processes: the guard cannot read those commands. Run shell commands through the shell tool instead."
R_LIVE = ("this writes live proot-fast8/auto-shard/f8desk artifacts. Deployment goes only through "
          "core-src/f8-proot-fast/deploy (deploy-proot-candidate.sh, rollback-to-fast8.sh, release-files.sh).")
R_REPO_DEL = "deleting a GitHub repository cannot be undone."
R_PUBLIC = ("this makes code public (a public repo, gist or npm package, or a PR to termux/termux-x11); "
            "publishing something new is the user's decision.")
R_DEL_ROOT = ("recursive delete of a root directory (/, home, /root/projects or a project in it, an agent config "
              "directory, a .git, Termux files/home/usr, shared storage). Delete the subdirectory you mean instead.")
R_DISK = "this writes a filesystem or raw data onto a block device."
R_GUARD = ("this deletes the redline guard or the f8 git hooks. Replacing the guard binary (cp/install/mv onto it) is "
           "allowed; removing them is not.")
R_GUARD_STATE = ("this deletes the directory that holds the redline guard's state (its decision log and the user's "
                 "passes). Delete the subdirectory you mean instead.")
ZH_GUARD_STATE = "這條指令會刪掉守門程式的紀錄和你設的放行。"
R_GUARD_EDIT = ("this edits the installed redline guard (~/.claude/hooks/bin/f8-redline*, ~/.claude/hooks/f8-redline.py) "
                "or turns it off in a Claude settings file (disableAllHooks, or dropping the f8-redline hook). The guard "
                "is installed by f8-redline-rs/install.sh; other settings edits are allowed.")
ZH_GUARD_EDIT = "這個修改會改掉或關掉守門程式本身。"
R_SCAN_OFF = ("this turns off or replaces the leak scan that runs before every push (F8_SHIP_SCAN, core.hooksPath, "
              "git push --no-verify or git config from the environment, or a write to the installed f8-ship, "
              "f8-prepush-scan or git hooks); a pushed secret cannot be recalled. If the scan stopped on a false "
              "positive, add a `SECRET <glob>` or `TOO_LARGE <glob>` line to .f8-prepush-allow on the pushed branch; "
              "the installed tools are updated by their install scripts.")
R_PASS = ("only the user grants passes. Tell the user the sha of the denied command (from its [id sha=...] tag); "
          "they can run f8-allow <sha> in their own terminal. If you were only editing or reading a file whose text "
          "mentions f8-allow or the pass directory, do it with the Edit or Write tool (or a script file) instead of "
          "inline interpreter code; no pass is needed for that.")
R_INTERNAL = "redline hook internal error ({}); split the command into simpler commands and retry."
EXT_MIN_MB = 4100  # an external agent CLI takes about 2.6 GB at cold start; F8_REDLINE_EXT_MIN_MB overrides
CATASTROPHIC = {"stable", "display", "desktop-session", "frozen", "live-direct", "repo-delete", "make-public", "delete-root",
                "disk-device", "guard-delete", "mem-external", "guard-pass", "scan-off"}
NEVER_PASS = {"frozen", "guard-pass"}  # no user pass overrides these
NO_RULE = {"internal-error"}  # a rule pass (f8-allow --rule) never lifts these; a one-time sha pass can
PASS_AHEAD = 24 * 3600 + 300  # a pass whose `until` is further ahead than f8-allow ever writes is ignored
NO_RETRY = " Do not retry: this is logged for the user to decide."
NO_RERUN = " Do not run this command again as it is."  # guard-pass: the same edit may go through Edit/Write
# rule id -> (short label, sentence for the user), in Traditional Chinese: a catastrophic deny hands the agent the
# sentence to relay and the f8-allow command that lifts it; f8-allow prints the labels (test_f8_allow.py checks
# that its copy agrees). Sentences with {mb}/{thr} are filled at the deny.
ZH = {
    "repo-delete": ("刪除 GitHub 倉庫", "這條指令會刪除整個 GitHub 倉庫，刪了救不回來。"),
    "make-public": ("把內容公開到網路上", "這條指令會把內容公開到網路上，公開後收不回來。"),
    "delete-root": ("刪掉整個資料夾", "這條指令會刪掉整個資料夾（專案、設定或 .git），刪了救不回來。"),
    "disk-device": ("覆寫儲存裝置", "這條指令會直接覆寫儲存裝置，上面的資料會全毀。"),
    "guard-delete": ("刪掉守門程式", "這條指令會刪掉守門程式本身。"),
    "scan-off": ("關掉推送前的外洩掃描", "這條指令會關掉或換掉推送前的外洩掃描，金鑰可能跟著被推上網路，推出去就收不回來。"),
    "live-direct": ("改寫正在使用的 proot-fast8、shard 或 f8desk",
                    "這條指令會直接改寫正在使用的 proot-fast8、shard 或 f8desk，寫壞了整個工作環境會當掉。"),
    "mem-external": ("記憶體不足時啟動外部代理程式",
                     "現在可用記憶體只有 {mb} MB（門檻 {thr} MB），再啟動外部代理程式（Hermes、AGY、Codex 或 Claude）"
                     "可能讓系統把整個 Termux 關掉。"),
    "mem-floor": ("記憶體不足時開子代理", "現在可用記憶體只有 {mb} MB（門檻 1500 MB），再開子代理可能讓系統把整個 Termux 關掉。"),
    "kill": ("一次關掉一批程式", "這條指令會一次關掉一批程式，可能連 Termux 和代理自己一起關掉。"),
    "desktop-session": ("結束日常桌面的工作階段", "這條指令會結束日常桌面的工作階段，所有開著的程式都會關掉。"),
    "stable": ("動到日常使用的桌面（Stable :1）", "這條指令會動到日常使用的桌面（Stable :1）；只有確定出事後桌面小工具能重開、或可以復原時才放行。"),
    "display": ("動到日常使用的桌面（Stable :1）", "這條指令會動到日常使用的桌面（Stable :1）；只有確定出事後桌面小工具能重開、或可以復原時才放行。"),
    "gpu-client": ("在日常桌面（Stable :1）跑 GPU 測試", "這條指令會在日常使用的桌面（Stable :1）跑 GPU 程式；只有確定出事後桌面小工具能重開、或可以復原時才放行。"),
    "frozen": ("改動已凍結的證據", "這條指令會改動已凍結的證據，這是永不做的紅線。"),
    "guard-pass": ("代理替自己放行", "代理不能替自己放行，放行只能由你執行。"),
    "adb-port": ("不走 5038 的 adb", ""),
    "ship": ("不經 f8-ship 的發布", ""),
    "pgrep-loop": ("pgrep -f 等待迴圈", ""),
    "regex-bomb": ("重複次數過大的正規表示式", ""),
    "heavy-direct": ("不經 f8-heavy 的重指令", ""),
    "cd-state": ("把 shell 留在受保護的目錄", ""),
    "env-state": ("把受保護的路徑存進變數", ""),
    "big-var": ("超過 64 KiB 的變數", ""),
    "tty": ("沒有指令的互動式 shell", ""),
    "code-tool": ("程式碼工具啟動程序", ""),
    "internal-error": ("守門程式內部錯誤", ""),
    "unknown-client": ("hook 設定裡的未知 client", ""),
}
ZH_ASK = "給使用者（請用繁體中文白話轉述；不要重試，也不要自己放行）："
ZH_ASK_PASS = "給使用者（請用繁體中文白話轉述；不要原樣重跑，也不要自己放行）："  # guard-pass
TERMUX = "/data/data/com.termux/files"
AGENT_DIRS = (".claude", ".codex", ".gemini", ".hermes", ".serena", ".local")
BLOCK_DEV = ("block/", "sd", "hd", "vd", "xvd", "nvme", "mmcblk", "loop", "dm-", "md", "mapper/", "disk/", "mtd",
             "ram", "zram", "sr")
RAW_DEV = ("block/", "sd", "mmcblk", "nvme")  # copy/redirect destinations that are disks (/dev/null etc. are not)
DISK_TOOLS = {"mke2fs", "mkswap", "wipefs", "blkdiscard"}
STATE_REL = "/.local/state/f8-redline"  # the guard's state directory under the home directory (passes, decision log)
PASS_NAME = "allow"  # the pass directory in it
STATE_LIT = tuple(h + STATE_REL for h in ("~", "$HOME", "${HOME}"))
STATE_RO = {"ls", "cat", "head", "tail", "stat", "wc", "grep", "find", "jq", "test", "[", "[[", "echo", "printf",
            "sha256sum", "md5sum", "diff", "cmp", "file", "od", "xxd", "realpath", "readlink", "tree", "rg", "less",
            "more", "du"}
NO_HINT = "這一類不能放行。"  # the guard-pass hint when the agent's f8-allow names an id f8-allow refuses
ALLOW_INFO = (["--list"], ["--help"], ["-h"])  # the only f8-allow invocations an agent may run
LAUNCHERS = {"watch", "strace", "ltrace", "flock", "proot-distro", "parallel", "script", "unbuffer"}
FIND_RUN = {"-exec", "-execdir", "-ok", "-okdir"}
# interpreter -> (option letters after which the script is inline text, option letters that take a value)
INTERP = {"perl": ("eE", "IMm"), "node": ("ep", "r"), "nodejs": ("ep", "r"), "ruby": ("e", "Ir"), "bun": ("ep", "r"),
          "lua": ("e", "l"), "php": ("rBRE", "cdztSF")}  # deno: `deno eval TEXT` (see Judge.script_of)
AWKS = {"awk", "gawk", "mawk", "nawk"}
INTERP_LONG = {"--eval": 2, "--print": 2, "--require": 1, "--import": 1, "--rcfile": 1, "--init-file": 1}
SHA12 = re.compile(r'[0-9a-f]{12}')
FIND_TESTS = {"-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex", "-newer",
              "-mtime", "-mmin", "-atime", "-amin", "-ctime", "-cmin", "-size", "-empty", "-user", "-group", "-perm",
              "-links", "-inum", "-samefile", "-lname", "-ilname"}


def home():
    return os.environ.get("HOME") or "/root"


def allow_dir():
    d = os.environ.get("F8_REDLINE_ALLOW_DIR")
    return d if d is not None else home() + STATE_REL + "/" + PASS_NAME


def norm(p):
    p = posixpath.normpath(p)
    return '/' + p.lstrip('/') if p.startswith('//') else p


def resolve(t, cwd):
    """A word as a normalised path: ~, $HOME and $PREFIX expanded, a relative one joined to cwd (if known)."""
    if not t:
        return ""
    h, usr = home(), TERMUX + "/usr"
    for pre, rep in (("~", h), ("$HOME", h), ("${HOME}", h), ("$PREFIX", usr), ("${PREFIX}", usr)):
        if t == pre or t.startswith(pre + "/"):
            t = rep + t[len(pre):]
            break
    if not t.startswith('/') and cwd:
        t = cwd.rstrip('/') + '/' + t
    return norm(t)


def under(p, d):  # p is d or inside it
    return p == d or p.startswith(d.rstrip('/') + '/')


def protected():
    return ["/root", home(), "/root/projects", TERMUX, TERMUX + "/home", TERMUX + "/usr", "/sdcard",
            "/storage/emulated/0"] + [b + "/" + d for b in ("/root", home()) for d in AGENT_DIRS]


def scratch_repo(d):
    """A repository directory under /tmp, $TMPDIR or a `scratchpad` directory: its .git is scratch."""
    if not d.startswith('/'):
        return False
    t = os.environ.get("TMPDIR") or ""
    return under(d, "/tmp") or (t.startswith('/') and norm(t) != "/" and under(d, norm(t))) or \
        "scratchpad" in d.split('/')


def root_target(p):
    """A path whose recursive delete is catastrophic: a protected root, an ancestor of one, or a .git
    (except a scratch repository's)."""
    d, b = posixpath.split(p)
    if b == ".git" and not scratch_repo(d):
        return True
    if not p.startswith('/'):
        return False
    return d == "/root/projects" or any(under(q, p) for q in protected())


def glob_match(pat, s):
    """Shell pattern match: `*`, `?` and `[...]` classes (`!`/`^` negation, `a-z` ranges); no `[` closer = literal."""
    toks, i = [], 0
    while i < len(pat):
        c = pat[i]
        j = pat.find(']', i + 2) if c == '[' else -1
        if c == '[' and j > 0:
            body, neg = pat[i + 1:j], pat[i + 1] in "!^"
            toks.append(("set", neg, body[1:] if neg else body))
            i = j + 1
        else:
            toks.append(("*",) if c == '*' else ("?",) if c == '?' else ("lit", c))
            i += 1

    def one(t, ch):
        if t[0] == "?":
            return True
        if t[0] == "lit":
            return t[1] == ch
        body, k, hit = t[2], 0, False
        while k < len(body):
            if k + 2 < len(body) and body[k + 1] == '-':
                hit = hit or body[k] <= ch <= body[k + 2]
                k += 3
            else:
                hit = hit or body[k] == ch
                k += 1
        return hit != t[1]
    ti = si = 0
    star, mark = -1, 0
    while si < len(s):
        if ti < len(toks) and toks[ti][0] != "*" and one(toks[ti], s[si]):
            ti += 1; si += 1
        elif ti < len(toks) and toks[ti][0] == "*":
            star, mark = ti, si; ti += 1
        elif star >= 0:
            ti, mark = star + 1, mark + 1; si = mark
        else:
            return False
    while ti < len(toks) and toks[ti][0] == "*":
        ti += 1
    return ti == len(toks)


def match_all(b):
    """A last segment made only of glob characters and dots (`*`, `.*`, `?*`, `.[!.]*`): it can match everything."""
    return any(c in b for c in "*?[") and not re.sub(r'\[[^\]]*\]|[*?.]', '', b)


def del_root(p):
    """A recursive delete of p (resolved) is catastrophic. A match-all last segment stands for its directory; a glob
    with a literal part (`*.egg-info`, `build*`) is a child path, caught when it can match a protected child."""
    d, b = posixpath.split(p)
    if match_all(b):
        return root_target(d)
    if not any(c in b for c in "*?["):
        return root_target(p)
    if glob_match(b, ".git") and not scratch_repo(d):
        return True
    if not d.startswith('/'):
        return False
    pre = d.rstrip('/') + '/'
    return d == "/root/projects" or any(q.startswith(pre) and glob_match(b, q[len(pre):].split('/')[0])
                                        for q in protected())


def wild(pat, s):
    """fnmatch with `*` and `?` only."""
    i = j = 0
    star, mark = -1, 0
    while j < len(s):
        if i < len(pat) and (pat[i] == '?' or pat[i] == s[j]):
            i += 1; j += 1
        elif i < len(pat) and pat[i] == '*':
            star, mark = i, j; i += 1
        elif star >= 0:
            i, mark = star + 1, mark + 1; j = mark
        else:
            return False
    while i < len(pat) and pat[i] == '*':
        i += 1
    return i == len(pat)


def guard_target(p, recursive):
    """The redline binary/client or an f8 git hook, or (recursive) a directory holding them."""
    if not p:
        return False
    for b in ("/root", home()):
        bindir, gh = b + "/.claude/hooks/bin", b + "/.local/share/f8-git-hooks"
        d, base = posixpath.split(p)
        if d == bindir and (base.startswith("f8-redline") or wild(base, "f8-redline") or wild(base, "f8-redline-client")):
            return True
        if under(p, gh) or recursive and (under(bindir, p) or under(gh, p)):
            return True
    return False


def guard_file(p):
    """The installed guard as a Write/Edit target: the binary/client, or the reference .py the binary defers to when
    the two differ (so writing it turns the guard into that text)."""
    return any(posixpath.dirname(p) == b + "/.claude/hooks/bin" and posixpath.basename(p).startswith("f8-redline") or
               p == b + "/.claude/hooks/f8-redline.py" for b in ("/root", home()))


def settings_off(p, tool, ti):
    """A Write/Edit/MultiEdit of a Claude settings file (`.claude/settings.json` or `settings.local.json`, any project)
    that turns hooks off (`disableAllHooks` in the new text), or of the home ones that drops the redline hook (an old
    text naming f8-redline; a whole settings.json without `hooks/bin/f8-redline`)."""
    d, base = posixpath.split(p)
    if base not in ("settings.json", "settings.local.json") or posixpath.basename(d) != ".claude":
        return False
    if tool == "MultiEdit":
        es = [e for e in ti.get("edits") if isinstance(e, dict)] if isinstance(ti.get("edits"), list) else []
    else:
        es = [ti]
    # JSON `\uXXXX` decoded: `"\u0064isableAllHooks"` is the same key
    new = [re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), x) if isinstance(x, str) else x
           for x in (e.get("content" if tool == "Write" else "new_string") for e in es)]
    old = [e.get("old_string") for e in es] if tool in ("Edit", "MultiEdit") else []
    if any(isinstance(x, str) and "disableAllHooks" in x for x in new):
        return True
    if d not in (b + "/.claude" for b in ("/root", home())):
        return False
    if any(isinstance(x, str) and "f8-redline" in x for x in old):
        return True
    c = ti.get("content")
    return tool == "Write" and base == "settings.json" and not (isinstance(c, str) and "hooks/bin/f8-redline" in c)


def scan_tool(p):
    """An installed leak-scan file: the global git hooks directory or anything in it, f8-ship, or the scanner
    link next to it (f8-ship runs the f8-prepush-scan beside itself)."""
    return bool(p) and any(under(p, b + "/.local/share/f8-git-hooks") or
                           p in (b + "/.local/bin/f8-ship", b + "/.local/bin/f8-prepush-scan")
                           for b in ("/root", home()))


def lead_opts(args):
    """The option words a bash builtin reads: those before its first operand or `--`."""
    out = []
    for x in args:
        if x == "--" or len(x) < 2 or x[0] not in "-+":
            break
        out.append(x)
    return out


def config_valued(a):
    """A `git config` option that takes the next word as its value: git also takes a unique prefix of a long option
    (`--fil x` is `--file x`); a prefix shared with a flag is ambiguous, so git refuses it."""
    return a in CONFIG_VALUED or (len(a) > 2 and a.startswith("--") and "=" not in a and
                                  any(v.startswith(a) for v in CONFIG_VALUED if v.startswith("--")) and
                                  not any(f.startswith(a) for f in CONFIG_FLAGS))


def scan_name(t):
    """F8_SHIP_SCAN or an element of it (`F8_SHIP_SCAN[0]` is the scalar's value)."""
    return t == "F8_SHIP_SCAN" or t.startswith("F8_SHIP_SCAN[")


def scan_var(t):
    """An export/declare/local/readonly/typeset word that sets F8_SHIP_SCAN or points at it: the name or an element,
    alone or with `=`/`+=` a value, or a nameref or value `r=F8_SHIP_SCAN`."""
    return scan_name(t) or t.startswith(("F8_SHIP_SCAN=", "F8_SHIP_SCAN+=")) or \
        bool(re.match(r'^[A-Za-z_]\w*=', t)) and t.split('=', 1)[1] == "F8_SHIP_SCAN"


def getopt_words(rest, takes, name=""):
    """A bash builtin's words, as its getopts reads them: (values of option `name`, operands). A letter in `takes`
    takes the rest of its cluster or the next word; the first operand or `--` ends the options."""
    named, pos, k = [], [], 0
    while k < len(rest):
        a = rest[k]
        if pos or a == "-" or not a.startswith('-'):
            pos.append(a)
        elif a == "--":
            pos += rest[k + 1:]
            break
        else:
            for i in range(1, len(a)):
                if a[i] in takes:
                    if i + 1 < len(a):
                        v = a[i + 1:]
                    else:
                        v = rest[k + 1] if k + 1 < len(rest) else ""
                        k += 1
                    if a[i] == name:
                        named.append(v)
                    break
        k += 1
    return named, pos


def scan_copy(w, rest, cwd):
    """`cp f8-ship ~/.local/bin/`: a scan tool's name copied, moved or linked into the directory it is installed in."""
    if w not in ("cp", "mv", "rsync", "install", "ln"):
        return False
    dt = Judge.dest(rest)
    d = resolve(dt, cwd)
    return any(d == b + "/.local/bin" for b in ("/root", home())) and any(
        posixpath.basename(a.rstrip('/')) in ("f8-ship", "f8-prepush-scan") for a in rest
        if not a.startswith('-') and a != dt)


def pass_target(p):
    return any(p and under(p, norm(d)) for d in (allow_dir(), home() + STATE_REL + "/" + PASS_NAME,
                                                 "/root" + STATE_REL + "/" + PASS_NAME) if d)


def state_word(t, cwd):
    """A word that names the guard's state directory (passes, decision log) or anything under it: as a path
    (`~`, `$HOME`, `..` and the cwd resolved), or written out inside a longer word (`of=…`, `python -c '…'`)."""
    if not t:
        return False
    ds = [norm(d) for d in (home() + STATE_REL, "/root" + STATE_REL, allow_dir())
          if d.startswith('/')]
    r = resolve(t, cwd)
    if any(under(r, d) for d in ds):
        return True
    for s in ds + list(STATE_LIT):
        i = t.find(s)
        while i >= 0:
            j = i + len(s)
            if j == len(t) or not (t[j].isascii() and (t[j].isalnum() or t[j] in "_.-")):
                return True
            i = t.find(s, i + 1)
    return False


def pass_tails():
    """The pass directory's distinctive tails, matched in a word whatever precedes them (`Path.home() / ".local/
    state/f8-redline/allow"`, `cd ~ && … ".local/state/…"`): (text, the state directory as a whole, the component
    lists a path written right before the tail may end with; see tail_here). They are the state directory's last
    two components with the pass directory name, those two alone, and the last two components of
    F8_REDLINE_ALLOW_DIR when it is set."""
    st = '/'.join(STATE_REL.split('/')[-2:])
    pre = [[x for x in norm(h + STATE_REL).split('/') if x][:-2] for h in (home(), "/root")]
    out = [(st + "/" + PASS_NAME, False, pre), (st, True, pre)]
    d = os.environ.get("F8_REDLINE_ALLOW_DIR")
    c = [x for x in norm(d).split('/') if x] if d and d.startswith('/') else []
    if len(c) >= 2:
        out.append(('/'.join(c[-2:]), False, [c[:-2]]))
    return out


def norm_run(s):
    """A run of path characters and slashes, normalised lexically like posixpath.normpath (but a leading `//` is
    `/` and a trailing `/` stays): `a//b`, `a/./b` and `a/x/../b` are `a/b`. A leading `..` stays, also after a
    leading `/`: the run may continue a word (`$(…)/../x`), so it is not known to start at the root."""
    out = []
    for c in s.split('/'):
        if c in ('', '.'):
            continue
        if c == '..' and out and out[-1] != '..':
            out.pop()
        else:
            out.append(c)
    r = ('/' if s.startswith('/') else '') + '/'.join(out)
    if out and s.endswith('/'):
        r += '/'
    return r or '.'


def norm_text(t):
    """t with every run of path characters and slashes that holds a slash normalised (norm_run): script text
    spells a path with `/./`, `//` or `x/../` as easily as a shell word does."""
    return re.sub(r'[A-Za-z0-9_.\-/]+', lambda m: norm_run(m.group(0)) if '/' in m.group(0) else m.group(0), t)


def ident(c):
    return c.isascii() and (c.isalnum() or c == '_')


def mktemp_end(t, k, close):
    """t[k:] is `mktemp` (after blanks) with only options and a template up to `close`: the index of `close`, else
    -1. Another command, an operator, a redirection or a substitution in it (`mktemp -d; echo ~`) is not."""
    while k < len(t) and t[k] in ' \t':
        k += 1
    if not t.startswith("mktemp", k):
        return -1
    e = t.find(close, k + 6)
    body = t[k + 6:e]
    if e < 0 or body and body[0] not in ' \t' or any(c in body for c in ';|&<>$`()\n\\'):
        return -1
    return e


def tmp_vars(text):
    """Variables that hold a fresh mktemp directory: assigned once in text (every `name=` and `name+=` counts) and
    that by a substitution of only mktemp (`d=$(mktemp -d)`, `d="$(mktemp)"`, d=`mktemp`)."""
    seen, clean, n, i = {}, set(), len(text), 0
    while i < n:
        c = text[i]
        if not (c.isascii() and (c.isalpha() or c == '_')) or i and ident(text[i - 1]):
            i += 1
            continue
        j = i
        while j < n and ident(text[j]):
            j += 1
        k = j + 1 if text[j:j + 1] == '+' else j
        if text[k:k + 1] == '=':
            name = text[i:j]
            seen[name] = seen.get(name, 0) + 1
            v = k + 2 if text[k + 1:k + 2] == '"' else k + 1
            if k == j and (text.startswith('$(', v) and mktemp_end(text, v + 2, ')') >= 0 or
                           text[v:v + 1] == '`' and mktemp_end(text, v + 1, '`') >= 0):
                clean.add(name)
        i = j
    out = {x for x in clean if seen[x] == 1}
    if clean - out:  # a mktemp variable assigned again: its quoted value expands to `$(mktemp …)` (see tmp_prefix)
        out.add('$(')
    return out


def tmp_prefix(t, k, p, tmp):
    """The path text p = t[k:…] before a tail starts in a fresh temporary directory: `$d/…` or `${d}/…` with d
    in tmp (see tmp_vars), or `$(mktemp …)/…` (see mktemp_end) unless a mktemp variable is assigned again in this
    command (`$(` in tmp). Never with a `..` after it."""
    if '..' in p.split('/'):
        return False
    if k and t[k - 1] == '$':
        return p.split('/')[0] in tmp
    if p.startswith('/') and t[:k].endswith('}'):
        j = t.rfind('${', 0, k)
        return j >= 0 and t[j + 2:k - 1] in tmp
    if p.startswith('/') and t[:k].endswith(')'):
        j = t.rfind('$(', 0, k)
        return '$(' not in tmp and j >= 0 and mktemp_end(t, j + 2, ')') == k - 1
    return False


def tail_here(t, i, pre, tmp):
    """A tail found at t[i:] (normalised text) can be the real directory: the path written right before it is empty
    (a string, a relative path) or can end where the real one does. Its components, after a leading `$VAR`, a glued
    option (`-o/…`) and leading `..`, must be the last components of one of `pre`: `/tmp/x/state/…` and
    `$d/x/state/…` are elsewhere, `~/.local/state/…`, `HOME + "/.local/state/…"` and `../state/…` can be it. A
    fresh mktemp directory never is; `/proc/<pid>/root/…` and `/proc/<pid>/cwd/…` always can be."""
    k = i
    while k and (path_char(t[k - 1]) or t[k - 1] == '/'):
        k -= 1
    p = t[k:i]
    if not p:
        return True
    c = p.split('/')
    if len(c) > 4 and c[0] == '' and c[1] == "proc" and (c[2].isdigit() or c[2] in ("self", "thread-self")) and \
            c[3] in ("root", "cwd"):  # /proc/self/cwd/…, /proc/1/root/…: any directory
        return True
    if tmp_prefix(t, k, p, tmp):
        return False
    c = p.split('/')
    if k and t[k - 1] == '$' or c[0].startswith('-'):
        c = c[1:]
    c = [x for x in c if x]
    while c and c[0] == '..':
        c = c[1:]
    return any(len(c) <= len(r) and r[len(r) - len(c):] == c for r in pre)


def pass_dirs():
    """The pass directory, absolute and normalised: F8_REDLINE_ALLOW_DIR (or the default) and the default under
    $HOME and /root."""
    return [norm(d) for d in (allow_dir(), home() + STATE_REL + "/" + PASS_NAME, "/root" + STATE_REL + "/" + PASS_NAME)
            if d.startswith('/')]


def pass_tree(d, b):
    """A tree placed in directory d (resolved) under the name b, or its contents (b None), can hold or be the pass
    directory: d is the pass directory or above it, and b can be the next component on the way (a glob counts)."""
    for p in pass_dirs():
        if not d.startswith('/') or not under(p, d):
            continue
        if b is None or p == d:
            return True
        c = p[len(d.rstrip('/')) + 1:].split('/')[0]
        if b == c or any(x in b for x in "*?[") and glob_match(b, c):
            return True
    return False


def state_target(p):
    """Above the guard's state directory (`~/.local/state`), or a glob there that can match the next component on
    the way: a recursive delete takes the decision log and the passes. The state directory itself is guard-pass."""
    for s in (norm(home() + STATE_REL), norm("/root" + STATE_REL)):
        if under(s, p) and p != s:
            return True
        d, b = posixpath.split(p)
        if any(c in b for c in "*?[") and under(s, d) and s != d and \
                glob_match(b, s[len(d.rstrip('/')) + 1:].split('/')[0]) and \
                not (d == posixpath.dirname(s) and not match_all(b)):  # `f8*` next to it: guard-pass (state_glob)
            return True
    return False


def state_glob(r):
    """A glob with a literal part next to the state directory that can match it (`~/.local/state/f8*`,
    `…/f8-red?ine`): it names the state directory (guard-pass). A match-all glob (`~/.local/state/*`) does not."""
    d, b = posixpath.split(r)
    return any(c in b for c in "*?[") and not match_all(b) and \
        any(d == posixpath.dirname(s) and glob_match(b, posixpath.basename(s))
            for s in (norm(home() + STATE_REL), norm("/root" + STATE_REL)))


def lit_end(t, j, whole):
    """The text at t[j:] ends a pass-directory literal: no more path characters; for the state directory as a whole
    (`whole`) a `/` must be followed by nothing, a non-path character or a glob component that can match `allow`."""
    a = t[j:j + 1]
    if not a:
        return True
    if path_char(a):
        return False
    if not whole or a != '/':
        return True
    k = j + 1
    while k < len(t) and (path_char(t[k]) or t[k] in "*?[]!^"):
        k += 1
    c = t[j + 1:k]
    if not c or not path_char(c[0]):
        return True
    return any(x in c for x in "*?[") and glob_match(c, PASS_NAME)


def pass_word(t, cwd, tmp=()):
    """A word that reaches the passes: the pass directory or anything in it, or the state directory as a whole
    (`<state>`, `<state>/`, `<state>/a*`), as a path or written out inside a longer word (its paths normalised, see
    norm_text), also by its tail only when what is written before the tail can end at the real directory (see
    pass_tails, tail_here; tmp: variables holding a fresh mktemp directory). Other files in the state directory (the
    decision log) are only guarded against a positive write (see Judge.state_writes)."""
    if not t:
        return False
    st = [norm(d) for d in (home() + STATE_REL, "/root" + STATE_REL)]
    pd = [norm(d) for d in (allow_dir(),) if d.startswith('/')] + [d + "/" + PASS_NAME for d in st]
    r = resolve(t, cwd)
    if r in st or any(under(r, d) for d in pd) or state_glob(r):
        return True
    for d in st:
        first = r[len(d) + 1:].split('/')[0] if under(r, d) and r != d else ""
        if any(c in first for c in "*?[") and glob_match(first, PASS_NAME):
            return True
    # inside a longer word: a full spelling not glued to a longer path (`/tmp/root/.local/…` is not it), or a tail
    lits = [(d, False, None) for d in pd + [x + "/" + PASS_NAME for x in STATE_LIT]] + \
        [(d, True, None) for d in st + list(STATE_LIT)] + pass_tails()
    t = norm_text(t)
    for s, whole, pre in lits:
        i = t.find(s)
        while i >= 0:
            a = t[i - 1:i]
            glued = a != '' and (path_char(a) if pre is not None else s.startswith('/') and (path_char(a) or a == '/'))
            if not glued and lit_end(t, i + len(s), whole) and (pre is None or tail_here(t, i, pre, tmp)):
                return True
            i = t.find(s, i + 1)
    return False


def path_char(c):
    return c.isascii() and (c.isalnum() or c in "_.-")


def interp(w):
    """A command that runs script text or its stdin as code: python*, perl, node, ruby, deno, bun, php, lua."""
    return w in ("perl", "node", "nodejs", "ruby", "deno", "bun", "php", "lua") or \
        re.fullmatch(r'python[0-9.]*', w) is not None


ESCAPES = {'a': '\a', 'b': '\b', 'e': '\x1b', 'E': '\x1b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t', 'v': '\v',
           '\\': '\\'}


def unescape(s, mode="ansi"):
    """Backslash escapes decoded as bash 5.2 does (measured): mode "ansi" inside $'...', "echo" for `echo -e`, "b" for
    a printf %b argument, "fmt" for a printf format. -> (text, whether a `\\c` ended all output (echo, b)).
    Only ansi and fmt decode `\\'`, `\\"` and `\\?`; octal is `\\0` and up to three digits in echo and b, a digit and up
    to two more in ansi, fmt and b; echo leaves `\\1`-`\\7` as they are. ansi `\\cX` is a control character (the first
    UTF-8 byte of X; `\\c\\\\` takes both backslashes), fmt keeps `\\c`. `\\u`/`\\U` above 0x7FFFFFFF give nothing.
    A NUL ends a $'...' string; b keeps it (printf counts it in the width, then drops it); elsewhere it is dropped (a
    shell reading it skips it)."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c != '\\' or i + 1 >= len(s):
            out.append(c); i += 1; continue
        e, i = s[i + 1], i + 2
        v = '\\' + e  # an unknown escape stays as it is
        if e in ESCAPES:
            v = ESCAPES[e]
        elif e in "'\"?" and mode in ("ansi", "fmt"):
            v = e
        elif e in '01234567' and (e == '0' or mode != "echo"):
            n, o = (3 if e == '0' and mode in ("echo", "b") else 2), int(e)
            while n and i < len(s) and s[i] in '01234567':
                o, i, n = o * 8 + int(s[i]), i + 1, n - 1
            v = chr(o & 0xFF)
        elif e in 'xuU':
            j = i
            while j < len(s) and j - i < {'x': 2, 'u': 4, 'U': 8}[e] and s[j] in '0123456789abcdefABCDEF':
                j += 1
            if j > i:
                o, i = int(s[i:j], 16), j
                # no surrogates (and not the top of plane 16, where the Rust port keeps lone surrogates); bash writes
                # bytes that are no character for those and for 0x110000-0x7FFFFFFF
                v = chr(o) if e == 'x' or o < 0xD800 or 0xDFFF < o < 0x10F800 else '' if o > 0x7FFFFFFF else '�'
        elif e == 'c' and mode in ("echo", "b"):
            return ''.join(out), True
        elif e == 'c' and mode == "ansi" and i < len(s):
            x, i = s[i], i + 1
            if x == '\\' and s[i:i + 1] == '\\':
                i += 1
            o = ord(x)
            b0 = o if o < 0x80 else 0xC0 | o >> 6 if o < 0x800 else 0xE0 | o >> 12 if o < 0x10000 else 0xF0 | o >> 18
            v = '\x7f' if x == '?' else chr(b0 & 31) + ('' if o < 0x80 else '�')
        if v[:1] == '\0':
            if mode == "ansi":
                break
            if mode != "b":
                v = v[1:]
        out.append(v)
    return ''.join(out), False


def ansi_c(text):
    """The text with bash's quoting read: `$'...'` outside quotes rewritten as the plain '...' string bash makes of
    it, `$"..."` as "...", a backslash-newline outside single quotes and comments removed (bash joins the lines), and
    a comment (a `#` that starts a word outside quotes, after what is written so far) dropped up to the newline. An
    unterminated `$'` leaves the rest as it is."""
    if '$' not in text and '\\\n' not in text and '#' not in text:
        return text
    out, sq, dq, i, last = [], False, False, 0, ''  # last: the last character written
    while i < len(text):
        c = text[i]
        if c == '\\' and not sq:
            if not text.startswith('\\\n', i):
                out.append(text[i:i + 2]); last = '\\'  # an escaped character starts no comment: `a\ #b` is `a #b`
            i += 2; continue
        if c == '$' and not sq:
            if text.startswith('$$', i):
                out.append('$$'); last = '$'; i += 2; continue
            if text.startswith("$'", i) and not dq:
                j = i + 2
                while j < len(text) and text[j] != "'":
                    j += 2 if text[j] == '\\' else 1
                if j >= len(text):
                    out.append(text[i:])
                    break
                out.append("'" + unescape(text[i + 2:j])[0].replace("'", "'\\''") + "'")
                i, last = j + 1, "'"
                continue
            if text.startswith('$"', i) and not dq:
                i += 1
                continue
        if c == "'" and not dq:
            sq = not sq
        elif c == '"' and not sq:
            dq = not dq
        elif c == '#' and not sq and not dq and (not last or last in ' \t\n;&|('):
            j = text.find('\n', i)
            i = len(text) if j < 0 else j
            continue
        out.append(c); last = c; i += 1
    return ''.join(out)


def num(a, cap=10 ** 6):
    """A printf width or precision written in the format (digits), capped: only the word boundaries matter here."""
    if not re.fullmatch(r'[-+]?[0-9]+', a):
        return 0
    d = a.lstrip('+-').lstrip('0')
    v = cap if len(d) > 7 else min(int(d or '0'), cap)
    return -v if a.startswith('-') else v


def bash_int(a):
    """An integer argument as bash's printf reads it: `'c`/`"c`, the character's code, or leading blanks, a sign, then
    0x hex, leading-0 octal or decimal (the longest valid prefix; none is 0); the magnitude capped at 2**64."""
    if a[:1] in ("'", '"'):
        return ord(a[1]) if len(a) > 1 else 0
    s = a.lstrip(' \t\n\r\f\v')
    m = re.match(r'([+-]?)(?:0[xX]([0-9a-fA-F]+)|(0[0-7]*)|([1-9][0-9]*))', s)
    if not m:
        return 0
    d, base = (m.group(2), 16) if m.group(2) else (m.group(3), 8) if m.group(3) else (m.group(4), 10)
    d = d.lstrip('0')
    v = 2 ** 64 if len(d) > 30 else min(int(d or '0', base), 2 ** 64)
    return -v if m.group(1) == '-' else v


def int_text(conv, v, flags, width, prec):
    """%d %i %u %o %x %X of bash_int's v as bash writes it: signed ones clamped to 64 bits, unsigned ones wrapped
    (a magnitude above 2**64-1 is 2**64-1); C's flags, a negative precision as none (zero padding and precision capped
    at 64 digits)."""
    prec = None if prec is not None and prec < 0 else prec
    if conv in "di":
        v = max(-2 ** 63, min(v, 2 ** 63 - 1))
        sign, digits = '-' if v < 0 else '+' if '+' in flags else ' ' if ' ' in flags else '', str(abs(v))
    else:
        v = 2 ** 64 - 1 if abs(v) > 2 ** 64 - 1 else v % 2 ** 64
        sign, digits = '', format(v, 'd' if conv == 'u' else conv)
    if prec is not None:
        digits = '' if prec == 0 and digits == '0' else digits.rjust(min(prec, 64), '0')
    if '#' in flags and conv == 'o' and not digits.startswith('0'):
        digits = '0' + digits
    elif '#' in flags and conv in 'xX' and v:
        digits = '0' + conv + digits
    if '0' in flags and '-' not in flags and prec is None and width > 0:
        digits = digits.rjust(min(width, 64) - len(sign), '0')
    return sign + digits


def printf_out(args):
    """What bash's printf writes for these arguments (None for -v, which writes a variable, or another option): the
    format's escapes decoded and each conversion filled from the next argument: %s, %q and %Q the argument as written,
    %b decoded, %c its first character, the integer ones parsed and printed as bash does, the floating ones as `0`,
    %(fmt)T its fmt with strftime's `%n` a newline, `%t` a tab (flags, width and E/O allowed before them) and the other
    `%X` dropped, %n nothing; width, precision (a `*` read like an integer argument) and flags applied, a NUL (%c of an
    empty argument, `\\0` in %b) taking its place in the width and then dropped. The format is reused while arguments
    remain. An invalid conversion or a `\\c` in a %b argument ends the output. Past 64 KiB (every character written
    counts, `%%` too) the output stops: the caller denies text that long."""
    if args[:1] == ["--"]:
        args = args[1:]
    elif args and len(args[0]) > 1 and args[0].startswith('-'):
        return None
    if not args:
        return ""
    fmt, rest = args[0], args[1:]
    # the format read once, so a long format reused per argument costs its conversions, not its length: literal text
    # (escapes decoded, `%%` as `%`) and conversions [flags, width, precision, conversion, %(fmt)T text] in turn, a
    # `*` width or precision kept as '*'; None where an invalid conversion ends the output
    parts, lit_text, i, lit = [], [], 0, 0
    while i <= len(fmt):
        if i < len(fmt) and fmt[i] != '%':
            i += 1
            continue
        lit_text.append(unescape(fmt[lit:i], "fmt")[0])
        if i == len(fmt):
            parts.append(''.join(lit_text))
            break
        if fmt.startswith('%%', i):
            lit_text.append('%'); i += 2; lit = i
            continue
        parts.append(''.join(lit_text))
        lit_text = []
        j, flags, width, prec = i + 1, "", 0, None
        while j < len(fmt) and fmt[j] in "-+ #0'":
            flags += fmt[j]; j += 1
        if fmt[j:j + 1] == '*':
            width, j = '*', j + 1
        else:
            k = j
            while j < len(fmt) and fmt[j] in '0123456789':
                j += 1
            width = num(fmt[k:j])
        if fmt[j:j + 1] == '.':
            j += 1
            if fmt[j:j + 1] == '*':
                prec, j = '*', j + 1
            else:
                k = j
                while j < len(fmt) and fmt[j] in '0123456789':
                    j += 1
                prec = num(fmt[k:j])
        while j < len(fmt) and fmt[j] in "hlLjzt":
            j += 1
        conv, a = fmt[j:j + 1], ""
        if conv == '(':  # %(datefmt)T: the text of datefmt; its other %X fields are digits or names
            k = fmt.find(')T', j)
            if k < 0:
                parts.append(None)
                break
            a = re.sub(r'%[-_0^#]*[0-9]*[EO]?(.)', lambda m: {'%': '%', 'n': '\n', 't': '\t'}.get(m.group(1), ''),
                       fmt[j + 1:k], flags=re.S)
            conv, j = 'T', k + 1
        elif not conv or conv not in "diouxXeEfFgGaAcsbqQn":
            parts.append(None)
            break
        parts.append((flags, width, prec, conv, a))
        i = lit = j + 1
    out, size, off = [], 0, 0  # size: characters in out, for the 64 KiB cap; off: the arguments used by earlier rounds

    def star(u):  # a `*` width or precision: an integer argument clamped to C's int
        return max(-2 ** 31, min(bash_int(rest[off + u] if off + u < len(rest) else ""), 2 ** 31 - 1))
    while True:
        used = 0
        for p in parts:
            if p is None:
                return ''.join(out)
            if isinstance(p, str):
                a, stop = p, False
            else:
                flags, width, prec, conv, a = p
                if width == '*':
                    width, used = star(used), used + 1
                if prec == '*':
                    prec, used = star(used), used + 1
                arg = rest[off + used] if off + used < len(rest) else ""
                used += 1
                stop = False
                if conv == 'n':
                    continue
                if conv == 'b':
                    a, stop = unescape(arg, "b")
                elif conv == 'c':
                    a = arg[:1] or '\0'
                elif conv in "diouxX":
                    a = int_text(conv, bash_int(arg), flags, width, prec)
                elif conv in "eEfFgGaA":
                    a = '0'
                elif conv != 'T':
                    a = arg
                if conv in "sbqQT" and prec is not None and prec >= 0:
                    a = a[:prec]
                pad = ' ' * min(max(abs(width) - len(a), 0), 64)
                a = (a + pad if width < 0 or '-' in flags else pad + a).replace('\0', '')
            out.append(a)
            size += len(a)
            if stop or size > 65536:
                return ''.join(out)
        if not used or len(rest) - off <= used:
            return ''.join(out)
        off += used


def redir_op(t):
    return bool(t) and all(c in '<>&|' for c in t) and ('<' in t or '>' in t)


def echo_out(seg):
    """What an echo/printf segment writes into a pipe, as a shell reading it may get it ([] for another command;
    leading assignments and redirections skipped). echo drops its own options; its text counts as bash's echo writes
    it and, since dash's and zsh's echo decode escapes by default, also decoded (the %b table). printf as printf_out."""
    k = 0
    while k < len(seg):
        if re.match(r'[A-Za-z_]\w*=', seg[k]):
            k += 1
        elif redir_op(seg[k]):
            k += 2
        elif seg[k].isdigit() and k + 1 < len(seg) and redir_op(seg[k + 1]):
            k += 1
        else:
            break
    seg = seg[k:]
    if seg[:1] == ["printf"]:
        o = printf_out(seg[1:])
        return [] if o is None else [o]
    if seg[:1] != ["echo"]:
        return []
    k, esc = 1, False
    while k < len(seg) and re.fullmatch(r'-[neE]+', seg[k]):
        for ch in seg[k][1:]:
            esc = True if ch == 'e' else False if ch == 'E' else esc
        k += 1
    text = ' '.join(seg[k:])
    outs = [unescape(text, "echo")[0] if esc else text, unescape(text, "b")[0].replace('\0', '')]
    return outs[:1] if outs[0] == outs[1] else outs


def plain_subst(s):
    """One sed `s` command with no w/e flag (`s|old|new|g`): pattern text, not a file it writes or runs."""
    if len(s) < 2 or s[0] != 's' or s[1] in '\\\n':
        return False
    d, i, n = s[1], 2, 0
    while i < len(s) and n < 2:
        if s[i] == '\\':
            i += 2
            continue
        if s[i] == d:
            n += 1
        i += 1
    return n == 2 and all(c in "gpiImM0123456789" for c in s[i:])


def allow_word(t):
    """`f8-allow` as a whole word inside script text (python -c, perl -e, node -e)."""
    i = t.find("f8-allow")
    while i >= 0:
        a, b = t[i - 1:i], t[i + 8:i + 9]
        if not any(c and c.isascii() and (c.isalnum() or c in "_.-") for c in (a, b)):
            return True
        i = t.find("f8-allow", i + 1)
    return False


def awk_programs(rest):
    """The program texts of an awk command: `-e`/`--source` values (gawk), else the first operand unless `-f`
    names a program file."""
    out, k, files = [], 0, False
    while k < len(rest):
        a = rest[k]
        if a == "--":
            k += 1
            break
        if a in ("-e", "--source"):
            out += rest[k + 1:k + 2]
            k += 2
        elif a.startswith("--source="):
            out.append(a[9:])
            k += 1
        elif a in ("-f", "--file"):
            files, k = True, k + 2
        elif a.startswith(("-f", "--file=")):
            files, k = True, k + 1
        elif a in ("-F", "-v", "--field-separator", "--assign"):
            k += 2
        elif a == "-" or not a.startswith('-'):
            break
        else:
            k += 1
    if not out and not files and k < len(rest):
        out.append(rest[k])
    return out


def awk_str_end(p, i):
    """The index after the awk string literal that starts at p[i] == '"' (len(p) when it is not closed)."""
    k = i + 1
    while k < len(p):
        if p[k] == '\\':
            k += 2
        elif p[k] == '"':
            return k + 1
        else:
            k += 1
    return len(p)


def awk_runs_allow(p):
    """awk program text that runs f8-allow: a whole word f8-allow inside `system(…)`, or in a string next to a `|`
    (`print … | "f8-allow …"`, `"f8-allow …" | getline`)."""
    i = p.find("system")
    while i >= 0:
        k, nxt = i + 6, i + 1
        while k < len(p) and p[k] in " \t":
            k += 1
        if not (i and (p[i - 1].isascii() and p[i - 1].isalnum() or p[i - 1] == '_')) and p[k:k + 1] == '(':
            j, depth = k + 1, 1
            while j < len(p) and depth:
                if p[j] == '"':
                    j = awk_str_end(p, j)
                    continue
                depth += (p[j] == '(') - (p[j] == ')')
                j += 1
            if allow_word(p[k + 1:j]):
                return True
            nxt = j  # a system( inside this one is part of the text just judged
        i = p.find("system", nxt)
    i = 0
    while i < len(p):
        if p[i] != '"':
            i += 1
            continue
        j = awk_str_end(p, i)
        if allow_word(p[i + 1:j]):
            b = i - 1
            while b >= 0 and p[b] in " \t\r\n":
                b -= 1
            a = j
            while a < len(p) and p[a] in " \t\r\n":
                a += 1
            if b >= 0 and (p[b] == '|' or p[b] == '&' and b and p[b - 1] == '|') or p[a:a + 1] == '|':
                return True
        i = j
    return False


# rule 17 (heavy-direct): memory each class of heavy command needs, in MB (docs/F8-ROUTE-DESIGN-20261210.md 7.3). The
# one table: the Rust port mirrors it and the f8-route drift test reads it. Floor, ramp and paths are f8-heavy's.
HEAVY_NEED_MB = {"H1": 3000, "H2": 1500, "H3": 1500, "H4": 1500, "H5": 1500}
HEAVY_FLOOR_MB = 1500
HEAVY_RAMP_S = 120  # a job f8-heavy admitted less than this long ago is not visible in MemAvailable yet
HEAVY_LOCK = "/tmp/f8-heavy.lock"  # admissions are in <lock>.info and <lock>.2.info: "<epoch> <need MB>"
HEAVY_QUEUE = {"f8-heavy", "f8-shot"}
R_HEAVY = ("MemAvailable {mb} MB < {thr} MB: run it as f8-heavy <cmd>, or f8-heavy bash -c '<cmds>' when it has cd, VAR=, a "
           "pipe or &&. It waits for memory up to 900 s, so use run_in_background; exit 75 = retry later.")
# the package runners and their options that take a value
JS_RUN = {"npx": {"-p", "--package", "-w", "--workspace", "-c", "--call"},
          "npm": {"-w", "--workspace", "--prefix", "-C", "--loglevel"},
          "pnpm": {"-C", "--dir", "-F", "--filter", "--filter-prod", "--reporter", "--loglevel", "--workspace-concurrency"},
          "yarn": {"--cwd"}}
CARGO_VALUED = {"-C", "--config", "-Z", "--color", "--manifest-path", "--target-dir", "-j", "--jobs"}
TEST_VALUED = {"-t", "--testNamePattern", "-c", "--config", "-r", "--root", "--dir", "--project", "--outputFile"}


def operand(rest, k, valued=()):
    """The index of the first word of rest[k:] that is not an option or the value of one in `valued`; None if none."""
    while k < len(rest):
        if not rest[k].startswith('-'):
            return k
        k += 2 if rest[k] in valued else 1
    return None


def file_operand(a):
    """A word that names one file: its last component is `name.ext` (also `name.ext:12`) without a glob, or holds a
    variable the guard cannot see (`"$f"`, `"$@"`; nearly always a short list in practice)."""
    b = a.split('/')[-1]
    if any(c in a for c in "*?["):
        return False
    if '$' in b:
        return True
    stem, _, ext = re.sub(r'(:[0-9]+)+\Z', '', b).rpartition('.')
    return '{' not in a and stem.strip('.') != "" and ext.isascii() and ext.isalnum() and ext[0].isalpha()


def few_files(rest):
    """A test or build narrowed to 1-5 files. A word right after an option may be its value, so it counts only when it
    names a file; any other word (a directory, a glob, a name filter) can stand for many files."""
    n, k, opt = 0, 0, False
    while k < len(rest):
        a = rest[k]
        if a.startswith('-'):
            opt = a != "--" and '=' not in a and a not in TEST_VALUED  # the value of one in TEST_VALUED is skipped here
            k += 2 if a in TEST_VALUED else 1
            continue
        if file_operand(a):
            n += 1
        elif not opt:
            return False
        opt = False
        k += 1
    return 1 <= n <= 5


def heavy_class(w, rest):
    """The H1-H5 class of a simple command (w = its real first word's basename), or None."""
    if any(a in ("--help", "-h", "--version") for a in rest):
        return None
    if w == "corepack":  # `corepack pnpm@9 build` runs pnpm; only here, so no other rule sees a different command word
        k = operand(rest, 0)
        w = rest[k].split('@')[0] if k is not None else ""
        if w not in JS_RUN:  # corepack enable, prepare, use, ...
            return None
        rest = rest[k + 1:]
    if w == "cargo":
        k = operand(rest, 1 if rest[:1] and rest[0].startswith('+') else 0, CARGO_VALUED)
        return "H5" if k is not None and rest[k] in ("build", "test", "check", "clippy") else None
    if w in JS_RUN:
        valued = JS_RUN[w]
        k = operand(rest, 0, valued)
        if w != "npx" and k is not None:
            sub = rest[k]
            if sub == "run" or w == "pnpm" and sub in ("exec", "dlx"):
                k = operand(rest, k + 1, valued)
            if k is not None and sub not in ("exec", "dlx") and (rest[k] in ("build", "test") or rest[k].startswith("test:")):
                return None if few_files(rest[k + 1:]) else "H2"
            if w == "npm" or w == "pnpm" and sub not in ("exec", "dlx", "playwright"):
                return None
        if k is None:
            return None
        w, rest = os.path.basename(rest[k]).split('@')[0], rest[k + 1:]  # `npx eslint@9 .`
    if rest in (["-v"], ["-V"]):  # --version
        return None
    k, opts = operand(rest, 0), rest[:rest.index("--")] if "--" in rest else rest
    if w == "playwright":
        return "H1" if k is not None and rest[k] == "test" and "--list" not in opts else None
    if w in ("tsc", "eslint"):
        return None if ("--init" if w == "tsc" else "--print-config") in opts else "H3"
    if w == "vitest":
        if rest[:1] == ["list"]:  # anywhere else it may be an option's value or a name filter
            return None
        if k is not None and rest[k] in ("run", "watch", "dev", "related", "bench"):
            rest = rest[:k] + rest[k + 1:]
        return None if few_files(rest) else "H4"
    return None


def heredoc_queued(toks):
    """Only f8-heavy/f8-shot runs the here-doc on this line (lexed): it runs the shell that is the here-doc's own command,
    or, when that command is no shell (`cat <<E | f8-heavy bash`, `cat >x <<E && f8-heavy bash x`), every shell on the
    line. A shell is run by the queue when the queue comes first in its simple command."""
    seg, shells, own = [], [], None  # for each simple command with a shell: is it queued
    for t in toks + [';']:
        if t and all(c in PUNCT for c in t) and not ('<' in t or '>' in t) or t in ('<(', '>('):
            names = [os.path.basename(x) for x in seg]
            first = next((x for x in names if x in HEAVY_QUEUE or x in SHELLS | {"su", "eval"}), None)
            if any(x in SHELLS | {"su", "eval"} for x in names):
                shells.append(first in HEAVY_QUEUE)
                if own is None and any(x.startswith('<<') and x != '<<<' for x in seg):
                    own = shells[-1]
            seg = []
        else:
            seg.append(t)
    return all(shells) if own is None else own


PIPE_WRAPPERS = {"command", "exec", "nohup", "time", "builtin", "f8-heavy", "f8-shot", "rtk", "env", "sudo", "nice",
                 "stdbuf", "setsid", "ionice", "chrt", "taskset", "timeout", "xargs"} | LAUNCHERS


def decodes(text):
    """ansi_c may read text otherwise than the first reading does (a `$'`, `$"`, backslash-newline or `#`)."""
    return "$'" in text or '$"' in text or '\\\n' in text or '#' in text


NEST_DELIM = ' \t\n;&|()<>'
NEST_CMD = {"then", "do", "else", "elif", "if", "while", "until", "{", "!", "time"}  # a command word follows
NEST_WORD = re.compile(r'[^ \t\n;&|()<>\'"\\$`]+')
NEST_QUOTED = re.compile(r'[^\\"$`]+')  # inside "..."
NEST_BRACE = re.compile(r'[^\\"\'$`}]+')  # inside ${...}


class NestFrame:
    """What nest_view is inside: C a command text (the whole text, a `$(...)` body, or `$((...))` with arith),
    D a "..." string, B a `${...}`. dq: the first reading's lexer is inside double quotes here."""
    __slots__ = ("kind", "dq", "sp", "q", "arith", "par", "cs", "cmd", "ws", "hd", "o0", "b0", "adj", "tr", "oq", "re",
                 "tm")

    def __init__(self, kind, dq):
        self.kind, self.dq = kind, dq
        self.sp = False  # holds a quote, backslash, parenthesis, backtick, comment or here-doc
        self.q = self.arith = False  # C: a `$(...)` inside double quotes; `$((...))`
        self.par, self.cs, self.cmd, self.ws, self.hd = 0, [], True, True, []  # C: open `(`, `case` states (W before
        # `in`, P in a pattern, B in a branch), a command word is next, a word starts here, here-docs not yet read
        self.tm = 0  # C: the last word was `time` (1) or `time -p` (2), with only blanks since: `-p`, `--` are its options
        self.o0 = self.b0 = 0  # C: where its `$(` is in the output, where its body starts in the text
        self.adj = False  # C: its `$(` comes right after the opening quote of the string
        self.tr, self.oq, self.re = False, -1, False  # D: its quotes are dropped (a "..." in a `${...}` in a "..."),
        # where its (last) opening quote is in the output, and whether that one was put there after a hoisted `$(...)`


def nest_view(text, hoist):
    """The text with the quotes inside a `$(...)` that is itself inside double quotes read as bash reads them: there
    `"` starts a string of its own, while the first reading's lexer ends the outer one at it. -> (view, ok).
    hoist: every such substitution that holds a quote, backslash, parenthesis, backtick, comment or here-doc is taken
    out of its string (`"a $(b "c d") e"` becomes `"a "$(b "c d")" e"`, `x="$(b "c")"` becomes `x=$(b "c")`), at every
    depth, so the first reading's lexer reads the body flat, as it reads an unquoted `$(...)`; so is a backtick
    substitution inside double quotes that holds a `"` (its body is not read further). The end of a body is
    found as bash finds it: quotes, `$'..'`, backticks, `${..}`, `$((..))`, `( )`, comments, here-doc bodies and
    `case` patterns do not end it. A `"` inside a `${...}` inside double quotes is dropped.
    not hoist: the outermost such substitutions stay where they are, with each `"`, and each backslash before a `"`
    or a backslash, of the body escaped, so that the lexer makes one word of the string with the body in it as bash
    has it. ok says that this is the whole of what bash reads otherwise: False when the text has anything not
    supported there (`<<`, a backslash-newline, a backtick, `$'`, `$"`, `$((`, `case`, a `"` inside a `${...}`
    inside double quotes, such a substitution with quotes inside another one, a body whose parentheses do not pair up
    the way Judge.substs counts them, or a quote, `$(`, `${` or `(` left open)."""
    if '"' not in text or '$(' not in text and '`' not in text:
        return text, True
    ok = hoist or not ('<<' in text or '\\\n' in text or '`' in text or "$'" in text)
    n, i, out, qn, lines = len(text), 0, [], 0, None
    stack = [NestFrame('C', False)]

    def push_sub(p):  # at `$(`
        nonlocal i, qn, ok
        p.sp = True
        f = NestFrame('C', False)
        if text.startswith('$((', i):
            f.arith, f.dq, f.par, ok = True, p.dq, 1, ok and hoist
            out.append('$((')
            i += 3
        else:
            f.q, f.o0, f.b0 = p.dq, len(out), i + 2
            f.adj = p.kind == 'D' and not p.tr and p.oq == len(out) - 1
            qn += f.q
            out.append('$(')
            i += 2
        stack.append(f)

    def skip_tick(f):  # a backtick substitution: up to the next backtick that is not escaped
        nonlocal i, ok
        j = i + 1
        while j < n and text[j] != '`':
            j += 2 if text[j] == '\\' else 1
        j = min(j + 1, n)
        out.append(text[i:j])
        i, ok, f.sp = j, False, True

    def skip_ansi(f):  # $'...'
        nonlocal i, ok
        j = i + 2
        while j < n and text[j] != "'":
            j += 2 if text[j] == '\\' else 1
        j = min(j + 1, n)
        out.append(text[i:j])
        i, ok, f.sp = j, False, True

    def skip_sq(f):  # '...'
        nonlocal i, ok
        j = text.find("'", i + 1)
        if j < 0:
            j, ok = n - 1, False
        out.append(text[i:j + 1])
        i, f.sp = j + 1, True

    while i < n:
        f, c = stack[-1], text[i]
        if c == '\\':
            out.append(text[i:i + 2])
            i, f.sp, f.ws, f.cmd = i + 2, True, False, False
        elif c == '`':
            skip_tick(f)
            f.ws = f.cmd = False
            if hoist and f.dq and '"' in out[-1] and out[-1].endswith('`', 1):  # as a `$(...)` that holds a quote
                out[-1] = '"' + out[-1] + '"'
        elif f.kind == 'D':
            if c == '"':
                stack.pop()
                p = stack[-1]
                p.sp = True
                if f.re and f.oq == len(out) - 1:  # nothing after a hoisted `$(...)`: no empty string is left
                    out[f.oq] = ''
                elif not f.tr:
                    out.append('"')
                i += 1
            elif text.startswith('$(', i):
                push_sub(f)
            elif text.startswith('${', i):
                out.append('${')
                i += 2
                stack.append(NestFrame('B', True))
            else:
                m = NEST_QUOTED.match(text, i)
                e = m.end() if m else i + 1
                out.append(text[i:e])
                i = e
        elif f.kind == 'B':
            if c == '}':
                stack.pop()
                stack[-1].sp |= f.sp
                out.append('}')
                i += 1
            elif c == '"':
                f.sp = True
                d = NestFrame('D', True)
                if f.dq:
                    d.tr, ok = True, False
                else:
                    out.append('"')
                    d.oq = len(out) - 1
                stack.append(d)
                i += 1
            elif c == "'" and not f.dq:
                skip_sq(f)
            elif text.startswith('$(', i):
                push_sub(f)
            elif text.startswith('${', i):
                out.append('${')
                i += 2
                stack.append(NestFrame('B', f.dq))
            elif text.startswith("$'", i) and not f.dq:
                skip_ansi(f)
            else:
                m = NEST_BRACE.match(text, i)
                e = m.end() if m else i + 1
                out.append(text[i:e])
                i = e
        elif c == "'":
            skip_sq(f)
            f.ws = f.cmd = False
        elif c == '"':
            f.sp, f.ws, f.cmd = True, False, False
            out.append('"')
            d = NestFrame('D', True)
            d.oq = len(out) - 1
            stack.append(d)
            i += 1
        elif c == '$':
            if text.startswith('$(', i):
                push_sub(f)
            elif text.startswith('${', i):
                out.append('${')
                i += 2
                stack.append(NestFrame('B', f.dq))
            elif text.startswith("$'", i):
                skip_ansi(f)
            else:
                ok = ok and not text.startswith('$"', i)
                out.append('$')
                i += 1
            f.ws = f.cmd = False
        elif c == '#' and f.ws and not f.arith:  # a comment
            e = text.find('\n', i)
            e = n if e < 0 else e
            out.append(text[i:e])
            i, f.sp = e, True
        elif c == '<' and text.startswith('<<', i) and not f.arith:
            if text.startswith('<<<', i):
                out.append('<<<')
                i += 3
            else:  # a here-doc: its body starts after the next newline of this command text
                k = i + 2
                tabs = text.startswith('-', k)
                k += tabs
                while k < n and text[k] in ' \t':
                    k += 1
                d = []
                while k < n and text[k] not in NEST_DELIM:
                    ch = text[k]
                    if ch == '\\':
                        d.append(text[k + 1:k + 2]); k += 2
                    elif ch in '\'"':
                        e = text.find(ch, k + 1)
                        if e < 0:
                            break
                        d.append(text[k + 1:e]); k = e + 1
                    else:
                        d.append(ch); k += 1
                k = min(k, n)
                if d:
                    f.hd.append((''.join(d), tabs))
                out.append(text[i:k])
                i, f.sp = k, True
            f.ws, f.tm = True, 0
        elif c == '\n':
            out.append(c)
            i, f.ws, f.cmd, f.tm = i + 1, True, True, 0
            if f.hd and lines is None:  # line -> where it starts, built once: an unterminated `<<X` per line is linear
                lines, k = ({}, {}), 0
                for ln in text.split('\n'):
                    lines[0].setdefault(ln, []).append(k)
                    lines[1].setdefault(ln.lstrip('\t'), []).append(k)
                    k += len(ln) + 1
            while f.hd:
                d, tabs = f.hd.pop(0)
                idx = lines[tabs].get(d, [])
                k = bisect.bisect_left(idx, i)
                if k == len(idx):  # no end line: nothing is skipped
                    f.hd = []
                    break
                e = text.find('\n', idx[k])
                e = n if e < 0 else e + 1
                out.append(text[i:e])
                i, f.sp = e, True
        elif c in NEST_DELIM:
            st = f.cs[-1] if f.cs else ''
            e = i + 1
            if c == '(':
                f.par += st != 'P'
                f.sp = True
            elif c == ')':
                if st == 'P':
                    f.cs[-1], f.sp = 'B', True
                elif f.par:
                    f.par, f.sp = f.par - 1, True
                elif len(stack) == 1:
                    ok = False
                else:  # the end of this `$(...)`
                    stack.pop()
                    p = stack[-1]
                    p.sp = True
                    out.append(')')
                    i += 1
                    if f.q:
                        qn -= 1
                        if not f.sp:
                            pass
                        elif hoist:
                            flat = p.kind == 'D' and not p.tr
                            if f.adj:
                                out[p.oq] = ''
                            else:
                                out[f.o0] = '"$('
                            out.append('"')
                            if flat:
                                p.oq, p.re = len(out) - 1, True
                        elif qn:
                            ok = False
                        else:
                            body, d = text[f.b0:i - 1], 1
                            for ch in body:  # Judge.substs ends the body where its count of parentheses does
                                d += (ch == '(') - (ch == ')')
                                if not d:
                                    break
                            ok = ok and d == 1
                            del out[f.o0 + 1:]
                            out.append(re.sub(r'\\(?=[\\"])|"', lambda m: '\\' + m.group(), body) + ')')
                    continue
            elif c == ';' and st == 'B' and text[i + 1:i + 2] in (';', '&'):
                f.cs[-1], e = 'P', i + 2
            out.append(text[i:e])
            i, f.ws = e, True
            f.cmd = f.cmd or c not in ' \t<>'
            if c not in ' \t':
                f.tm = 0
        else:
            m = NEST_WORD.match(text, i)
            w, e = m.group(), m.end()
            if f.ws and not f.arith and (e == n or text[e] in NEST_DELIM):  # a whole plain word
                st = f.cs[-1] if f.cs else ''
                if w == "case":  # wherever it is: bash reads it as the keyword after `coproc [NAME]`, `function NAME` too
                    ok = ok and hoist
                if w == "case" and f.cmd:
                    f.cs.append('W')
                elif w == "in" and st == 'W':
                    f.cs[-1] = 'P'
                elif w == "esac" and (st == 'P' or st == 'B' and f.cmd):
                    f.cs.pop()
                # `time [-p] [--]`: bash reads these two as options of the keyword, and a command word follows them
                opt = f.cmd and (f.tm == 1 and w == "-p" or f.tm and w == "--")
                f.tm = 2 if opt and w == "-p" else 1 if f.cmd and w == "time" else 0
                f.cmd = opt or w in NEST_CMD
            else:
                f.cmd, f.tm = False, 0
            out.append(w)
            i, f.ws = e, False
    if len(stack) > 1 or stack[0].par or stack[0].cs:
        ok = False
    return ''.join(out), ok


# ---------- brace expansion: bash 5.2 braces.c, for the brace reading of extra_checks ----------
class BraceBig(Exception):
    """A brace expansion that makes more than its cap of words and characters (brace_view)."""


INTMAX, INTMIN = 2 ** 63 - 1, -2 ** 63
BRACE_BS = '\0'  # a backslash a letter sequence made (bash cannot hold a NUL in a command)
BRACE_DELIM = ' \t\n;&|()<>'
ASSIGN_WORD = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?\+?=')


REDIR_OPS = ('<<<', '<<-', '&>>', '<<', '<&', '<>', '>>', '>&', '>|', '&>', '<', '>')  # longest first
SH_DEPTH = 64  # nesting of quotes and substitutions sh_part_end follows; deeper, the rest of the text is one part
# One brace_view's budget (bash scans as these do, and some rescan: an unclosed `$((` is tried as arithmetic, then as a
# command; each `{` with no match ends a scan to the end of the word): the characters its scans may pass over, and
# the words and characters brace_expand may make in all, the levels it holds while deeper ones expand included.
# Past either: the view is None (big-var). One budget for all the brace readings of one command (decide sets it),
# so that many texts that each spend most of it add up to no more.
BRACE_STEPS, BRACE_MADE = 10 * WORK_MAX, 2 * WORK_MAX
brace_left = [BRACE_STEPS, BRACE_MADE]  # [steps, made] left


def brace_spend(k):
    """Spends k scan steps of brace_left: False once they are spent (the scans then end at once)."""
    brace_left[0] -= k
    return brace_left[0] >= 0


def brace_make(k):
    """Spends k of the words and characters brace_expand may make; BraceBig past them."""
    brace_left[1] -= k
    if brace_left[1] < 0:
        raise BraceBig


def sh_part_end(t, i, d=0):
    """t[i] opens a part of a word that a delimiter does not end (a backslash pair, '..', "..", `..`, $'..', $(..),
    $((..)), $[..], <(..), >(..), ${..}): the index after it as bash's parser finds it, len(t) when it is not closed or is
    nested deeper than SH_DEPTH. None: t[i] opens none."""
    n, c = len(t), t[i]
    if d > SH_DEPTH:
        return n
    if c == '\\':
        return min(i + 2, n)
    if c == "'":
        j = t.find("'", i + 1)
        return n if j < 0 else j + 1
    if c == '"':
        j = i + 1
        while j < n and t[j] != '"':
            if t[j] == '\\':
                j += 2
            elif t[j] == '`' or t[j] == '$' and t[j + 1:j + 2] in ('(', '{'):
                j = sh_part_end(t, j, d + 1)
            else:
                j += 1
        return min(j + 1, n)
    if c == '`':
        j = i + 1
        while j < n and t[j] != '`':
            j += 2 if t[j] == '\\' else 1
        return min(j + 1, n)
    if t.startswith("$'", i):
        j = i + 2
        while j < n and t[j] != "'":
            j += 2 if t[j] == '\\' else 1
        return min(j + 1, n)
    if c in '$<>' and t[i + 1:i + 2] == '(':
        if c == '$' and t[i + 2:i + 3] == '(':  # $((..)): arithmetic when the inner ( closes right before a )
            e = sh_close(t, i + 3, '(', ')', d + 1, False)
            if t[e:e + 1] == ')':
                return e + 1
        return sh_close(t, i + 2, '(', ')', d + 1)
    if c == '$' and t[i + 1:i + 2] == '{':
        return sh_close(t, i + 2, '{', '}', d + 1)
    if c == '$' and t[i + 1:i + 2] == '[':  # $[..], old arithmetic: a `<<` in it is a shift
        return sh_close(t, i + 2, '[', ']', d + 1, False)
    return None


def sh_close(t, j, opn, close, d=0, cmt=True):
    """The index after the `close` that ends the body starting at j (open parentheses or braces pair up; quotes,
    substitutions and, in a command body, comments and here-docs with their bodies are skipped), len(t) when none
    does. A `case` pattern's `)` ends it early. cmt=False: an arithmetic body (`((..))`, `$((..))`, `$[..]`): a `#`
    or `<<` there is no comment or here-doc."""
    n, depth, ws, hd, j0 = len(t), 1, True, [], j
    if d > SH_DEPTH or brace_left[0] < 0:
        return n
    while j < n:
        c = t[j]
        if c == close:
            depth -= 1
            if not depth:
                brace_spend(j + 2 - j0)
                return j + 1
            j += 1
        elif c == opn:
            depth += 1
            j += 1
        elif c == '#' and ws and close == ')' and cmt:
            e = t.find('\n', j)
            j = n if e < 0 else e
        elif c == '<' and close == ')' and cmt and t.startswith('<<', j) and not t.startswith('<<<', j):
            end, tabs, j = heredoc_word(t, j, d + 1)
            if end:
                hd.append((end, tabs))
        elif c == '\n' and hd:  # a `)` after the end word ends the here-doc too (heredoc_skip)
            j, hd = heredoc_skip(t, j + 1, hd, 1), []
        else:
            e = sh_part_end(t, j, d + 1) if c in '\\\'"`$<>' else None
            j = j + 1 if e is None else e
        ws = c in BRACE_DELIM
    brace_spend(n + 1 - j0)
    return n


def heredoc_word(t, i, d=0):
    """t[i:] starts `<<` or `<<-` (not `<<<`): (the end line of the here-doc, its leading tabs stripped, the index
    after the word). Quotes go as bash removes them (heredoc_unquote)."""
    n, tabs = len(t), t.startswith('<<-', i)
    k = i + (3 if tabs else 2)
    while k < n and t[k] in ' \t':
        k += 1
    j = k
    while j < n and t[j] not in BRACE_DELIM:
        p = sh_part_end(t, j, d) if t[j] in '\\\'"`$' else None
        j = j + 1 if p is None else p
    return heredoc_unquote(t[k:j]), tabs, j


def heredoc_unquote(s):
    """bash's quote removal on a here-doc's word: '..' and $'..' keep what is in them, ".." and $".." drop a backslash
    only before $ ` " \\ or a newline, an unquoted backslash escapes the next character, a backslash-newline goes."""
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c == '\\':
            if i + 1 >= n:
                out.append(c)
            elif s[i + 1] != '\n':
                out.append(s[i + 1])
            i += 2
        elif c == "'":
            e = s.find("'", i + 1)
            e = n if e < 0 else e
            out.append(s[i + 1:e])
            i = e + 1
        elif s.startswith("$'", i):
            j = i + 2
            while j < n and s[j] != "'":
                j += 2 if s[j] == '\\' else 1
            out.append(s[i + 2:min(j, n)])
            i = j + 1
        elif c == '"' or s.startswith('$"', i):
            j = i + (2 if c == '$' else 1)
            while j < n and s[j] != '"':
                if s[j] == '\\' and j + 1 < n and s[j + 1] in '$`"\\\n':
                    if s[j + 1] != '\n':
                        out.append(s[j + 1])
                    j += 2
                else:
                    out.append(s[j])
                    j += 1
            i = j + 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def heredoc_skip(t, i, hd, eof=0):
    """t[i] starts the line after one with the here-docs hd [(end line, tabs stripped)]: the index after their
    bodies. eof 1: t is in a command or process substitution, where bash also ends a here-doc at a line that starts
    with the end word and has a `)` after it (`E)`, `Ex )`), and reads the rest of that line again as code: the index
    is then that rest's. eof 2: as 1, and the substitution's `)` comes right after the end of t."""
    n, i0 = len(t), i
    if brace_left[0] < 0:
        return n
    for end, tabs in hd:
        while i < n:
            e = t.find('\n', i)
            e = n if e < 0 else e
            ln = t[i:e]
            s = ln.lstrip('\t') if tabs else ln
            if s == end:
                i = e + 1
                break
            if eof and s.startswith(end) and (')' in s[len(end):] or eof == 2 and e == n):
                i += len(ln) - len(s) + len(end)
                break
            i = e + 1
    brace_spend(min(i, n) + 1 - i0)
    return min(i, n)


def brace_gobble(t, i, satisfy, n=None):
    """bash brace_gobbler: from i, the first `satisfy` ('{', '}' or ',') that is not quoted, escaped, in a `${..}` or
    a substitution, at brace level 0 and (for '}') after a comma or `..` at that level, before n (default: the end).
    -> (index, found)."""
    n, level, quoted, nxt, i0 = len(t) if n is None else n, 0, '', False, i
    commas = 0 if satisfy == '}' else 1
    if brace_left[0] < 0:
        return n, False
    while i < n:
        c = t[i]
        if nxt:
            nxt = False
            i += 1
            continue
        if c == '\\' and quoted in ('', '"', '`'):
            nxt = True
            i += 1
            continue
        if c == '$' and t[i + 1:i + 2] == '{' and quoted != "'":  # ${...} reads as \{...}
            nxt = True
            i += 1
            if not quoted:
                level += 1
            continue
        if quoted:
            if c == quoted:
                quoted = ''
            if quoted == '"' and c == '$' and t[i + 1:i + 2] == '(':  # a substitution inside double quotes
                i = min(sh_close(t, i + 2, '(', ')'), n)
                continue
            i += 1
            continue
        if c in '"\'`':
            quoted = c
            i += 1
            continue
        if c in '$<>' and t[i + 1:i + 2] == '(':  # command and process substitutions pass through unchanged
            i = min(sh_close(t, i + 2, '(', ')'), n)
            continue
        if c == satisfy and level == 0 and commas > 0:
            # an open brace with a blank before it (or the start) and a blank or close brace after it is not one
            if c == '{' and (i == 0 or t[i - 1] in ' \t\n') and t[i + 1:i + 2] in (' ', '\t', '\n', '}'):
                i += 1
                continue
            brace_spend(i + 1 - i0)
            return i, True
        if c == '{':
            level += 1
        elif c == '}' and level:
            level -= 1
        elif satisfy == '}' and c == ',' and level == 0:
            commas += 1
        elif satisfy == '}' and t.startswith('..', i) and t[i + 2:i + 3] != '}' and level == 0:
            commas += 1
        i += 1
    brace_spend(i + 1 - i0)
    return i, False


def brace_strtoimax(s, k):
    """C strtoimax(s + k, &end, 10): (value, end, overflow); end == k when no digits were read."""
    j = k
    while j < len(s) and s[j] in ' \t\n\v\f\r':
        j += 1
    sign = j < len(s) and s[j] in '+-'
    d = j + sign
    e = d
    while e < len(s) and '0' <= s[e] <= '9':
        e += 1
    if e == d:
        return 0, k, False
    v = int(s[d:e]) * (-1 if s[j] == '-' else 1)
    return v, e, not INTMIN <= v <= INTMAX


def brace_seq(amble, cap):
    """bash expand_seqterm: the words of `x..y[..incr]` (integers or single letters), None when it is not one."""
    k = amble.find('..')
    if k < 0:
        return None
    lhs, rhs = amble[:k], amble[k + 2:]
    if not lhs or not rhs:
        return None
    alpha = lambda ch: ch.isascii() and ch.isalpha()
    v, e, over = brace_strtoimax(lhs, 0)
    lhs_t = 'int' if e > 0 and not over and not lhs[e:].strip(' \t') else 'char' if alpha(lhs[0]) and len(lhs) == 1 \
        else None
    tl, end = v, None
    if rhs[0].isascii() and rhs[0].isdigit() or rhs[0] in '+-' and rhs[1:2].isascii() and rhs[1:2].isdigit():
        tr, end, over = brace_strtoimax(rhs, 0)
        rhs_t = None if over or end < len(rhs) and rhs[end] != '.' else 'int'
    elif alpha(rhs[0]) and (len(rhs) == 1 or rhs[1] == '.'):
        rhs_t, end = 'char', 1
    else:
        rhs_t = None
    incr, rhs_l = 1, end
    if rhs_t:
        if rhs[end:end + 2] == '..' and end + 2 < len(rhs):
            incr, end, over = brace_strtoimax(rhs, end + 2)
            if over:
                rhs_t = None
        if end < len(rhs):
            rhs_t = None
    if lhs_t != rhs_t or not lhs_t:
        return None
    width = 0
    if lhs_t == 'char':
        start, stop = ord(lhs), ord(rhs[0])
    else:
        start, stop, lhs_l = tl, tr, len(lhs)
        z = False
        if lhs_l > 1 and lhs[0] == '0' or lhs_l > 2 and lhs[:2] == '-0':
            width, z = lhs_l, True
        if (rhs_l > 1 and rhs[0] == '0' or rhs_l > 2 and rhs[:2] == '-0') and width < rhs_l:
            width, z = rhs_l, True
        if z:
            width = max(width, lhs_l, rhs_l)
        else:
            width = 0
    # mkseq
    if incr == 0:
        incr = 1
    if start > stop and incr > 0 or start < stop and incr < 0:
        incr = -incr
    if not INTMIN + 3 <= stop - start <= INTMAX - 2:
        return None
    if (abs(stop - start) // abs(incr) + 1) * max(width, 1) > cap:  # each word is at least width characters
        raise BraceBig
    out, x = [], start
    while True:
        if lhs_t == 'char':
            ch = chr(x)  # a backslash made here escapes what follows it (BRACE_BS); a backtick is a character
            out.append('\\`' if ch == '`' else BRACE_BS if ch == '\\' else ch)
        elif width:
            a = (x + 2 ** 31) % 2 ** 32 - 2 ** 31  # printf("%0*d", width, (int)n)
            out.append('%0*d' % (width, a))
        else:
            out.append(str(x))
        if not INTMIN <= x + incr <= INTMAX:
            break
        x += incr
        if incr < 0 and x < stop or incr > 0 and x > stop:
            break
    brace_make(len(out) + sum(map(len, out)))
    return out


def brace_cat(a, b, cap):
    """bash array_concat: every word of a followed by every word of b, in that order."""
    if not a:
        return list(b)
    if not b:
        return list(a)
    k = len(a) * len(b) + len(b) * sum(map(len, a)) + len(a) * sum(map(len, b))
    if k > cap:
        raise BraceBig
    brace_make(k)
    return [x + y for x in a for y in b]


BRACE_DEPTH = 200  # brace groups brace_expand follows (each recurses); more: BraceBig


def brace_expand(t, cap, d=0):
    """bash brace_expand: the words one word's raw text (quotes kept) makes. BraceBig past cap or BRACE_DEPTH."""
    if d > BRACE_DEPTH or brace_left[0] < 0:
        raise BraceBig
    n, i = len(t), 0
    while True:  # the first `{` that starts a brace expression with a matching `}`
        i, found = brace_gobble(t, i, '{')
        if not found:
            return [t]
        if brace_gobble(t, i + 1, '}')[1]:
            break
        i += 1
    pre, start = t[:i], i + 1
    i, found = brace_gobble(t, start, '}')
    if not found:
        return [t]
    # the postamble first: bash's order of the words is kept below, and a level holds no amble words while the
    # levels under it expand
    post = brace_expand(t[i + 1:], cap, d + 1) if i + 1 < n else None
    amble, j = t[start:i], 0
    while j < len(amble) and amble[j] != ',':
        j += 2 if amble[j] == '\\' else 1
    if j >= len(amble):  # no comma: a sequence, or the braces as they are and the rest expanded
        tack = brace_seq(amble, cap)
        if tack is None:
            if i + 1 >= n:
                return [t]
            tack = [t[start - 1:i + 1]]
    else:
        tack, k, s = [], start, start
        while True:  # expand_amble: each comma-separated part, expanded
            k, found = brace_gobble(t, k, ',', i)
            part = brace_expand(t[s:k], cap, d + 1)
            if len(tack) + len(part) + sum(map(len, tack)) + sum(map(len, part)) > cap:
                raise BraceBig
            tack += part
            if not found:
                break
            k += 1
            s = k
    res = brace_cat([pre], tack, cap)
    if post is not None:
        res = brace_cat(res, post, cap)
    return res


def brace_word(w):
    """A word brace_expand made, written so that it lexes as bash reads it: a backslash a letter sequence made
    (`{Z..a}`) escapes the next character and is dropped at the end (an empty word that leaves is ''), and one the
    text ended with (`a{b,c}\\` at the end of the command) stays a backslash."""
    if w.endswith(BRACE_BS):
        return w[:-1].replace(BRACE_BS, '\\') or "''"
    w = w.replace(BRACE_BS, '\\')
    return w + '\\' if (len(w) - len(w.rstrip('\\'))) % 2 else w


def brace_subst(w, cap, d):
    """The word with the body of each command and process substitution in it (`$(..)`, `<(..)`, `>(..)`, `..`) read by
    brace_view: the first reading's lexer reads an unquoted one as words of the text. `$((..))` is arithmetic, as bash
    reads it, only when the `(` after `$(` closes right before a `)` (`$((cmd) )` is a substitution); the
    substitutions inside it are read the same way."""
    if '(' not in w and '`' not in w:
        return w
    if d > 8:
        raise BraceBig
    n, i, out, dq = len(w), 0, [], False
    while i < n:
        c = w[i]
        if c == '\\':
            out.append(w[i:i + 2])
            i += 2
        elif c == '"':
            dq = not dq
            out.append(c)
            i += 1
        elif w.startswith('$((', i) and w[(e := sh_close(w, i + 3, '(', ')', 0, False)):e + 1] == ')':  # arithmetic
            out.append('$((' + brace_subst(w[i + 3:e - 1], cap, d + 1) + '))')
            i = e + 1
        elif not dq and (c == "'" or w.startswith("$'", i)) or w.startswith('${', i):
            e = sh_part_end(w, i)
            out.append(w[i:e])
            i = e
        elif (c == '$' or c in '<>' and not dq) and w[i + 1:i + 2] == '(' or c == '`':
            e = sh_part_end(w, i)
            k = i + (1 if c == '`' else 2)
            b = e - 1 if e - 1 >= k and w[e - 1] == (')' if c != '`' else '`') else e
            v = brace_view(w[k:b], cap, d + 1, 0 if c == '`' else 2 if b < e else 1)
            if v is None:
                raise BraceBig
            out.append(w[i:k] + v + w[b:e])
            i = e
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def brace_view(text, cap, d=0, eof=0):
    """The text with the brace expansion of every word done as bash does it before running it (`{a,b}`, `x{1..3}`):
    the words it makes are written out with a blank between them and their quotes kept. A redirection's word that
    makes one word is that word (`> {f,}` writes f); one that makes none or two is kept, as bash fails on it. Not
    expanded, as bash does not: here-doc bodies and words, a here-string, comments, and before the command word an
    assignment (`x={a,b} cmd`) and the words of `[[ ... ]]`. The bodies of command and process substitutions are read
    the same way (brace_subst), in every word (eof: heredoc_skip). A `case` pattern is expanded, which bash does not
    do. -> the text, or None when it would make more than cap characters more than the text (BraceBig), nests
    substitutions more than 8 deep or spends brace_left."""
    if d > 8:
        return None
    n, i, out, size = len(text), 0, [], 0
    if not brace_spend(n + 1):
        return None
    # here-docs to skip at the next newline, inside [[ ]], a redirection's word is next, a comment may start, the
    # next word is in command position
    hd, test, opword, ws, cmd = [], False, False, True, True
    try:
        while i < n:
            c = text[i]
            if c == '\n' and hd:  # the here-doc bodies start on the next line
                e = heredoc_skip(text, i + 1, hd, eof)
                out.append(text[i:e])
                if text[e - 1] != '\n':  # ended inside a line (eof): the rest of it starts a command, as bash reads it
                    out.append('\n')
                    size += 1
                i, hd, ws, cmd = e, [], True, True
                continue
            if c in '<>' and text[i + 1:i + 2] != '(' or c == '&' and text[i + 1:i + 2] == '>':  # a redirection
                op = next(o for o in REDIR_OPS if text.startswith(o, i))
                e = i + len(op)
                if op.startswith('<<') and not op.startswith('<<<'):  # a here-doc: its word names the end line
                    end, tabs, j = heredoc_word(text, i)
                    if end:
                        hd.append((end, tabs))
                    out.append(text[i:j])
                    i, ws = j, False
                    continue
                if op in ('<&', '>&') and text[e:e + 1] == '-':  # `2>&-` closes: the next word is no target
                    out.append(op + '-')
                    i, ws = e + 1, True
                    continue
                out.append(op)
                i, ws, opword = e, True, op
                continue
            if ws and text.startswith('((', i):  # `((x=1<<2))`, `for ((..))`: arithmetic when the inner ( closes before a )
                e = sh_close(text, i + 2, '(', ')', 0, False)
                if text[e:e + 1] == ')':
                    w = '((' + brace_subst(text[i + 2:e - 1], cap, d + 1) + '))'
                    out.append(w)
                    size += len(w) - (e + 1 - i)
                    if size > cap:
                        raise BraceBig
                    i, ws, cmd, opword = e + 1, False, False, False
                    continue
            if c in BRACE_DELIM and not (c in '<>' and text[i + 1:i + 2] == '('):  # `<(..)` starts a word
                out.append(c)
                i, ws = i + 1, True
                if c not in ' \t':
                    cmd, test = True, False
                continue
            if c == '#' and ws:  # a comment
                e = text.find('\n', i)
                e = n if e < 0 else e
                out.append(text[i:e])
                i = e
                continue
            j = i
            while j < n and (text[j] not in BRACE_DELIM or text[j] in '<>' and text[j + 1:j + 2] == '('):
                p = sh_part_end(text, j) if text[j] in '\\\'"`$<>' else None
                j = j + 1 if p is None else p
            w, keep = brace_subst(text[i:j], cap, d), test or opword == '<<<'
            if opword:
                pass
            elif test:
                test = w != ']]'
            elif cmd:
                if w == '[[':
                    test, cmd = True, False
                elif ASSIGN_WORD.match(w):
                    keep = True
                elif w not in NEST_CMD:
                    cmd = False
            if keep or '{' not in w:
                out.append(w)
                size += len(w) - (j - i)
            else:
                # a made word starting with `#` is no comment to bash: escaped so that it is none when read again
                words = ['\\' + x if x.startswith('#') else x for x in map(brace_word, brace_expand(w, cap))]
                if opword:  # a redirection's word: one word, or bash fails on it
                    words = [x for x in words if x]
                    words = words if len(words) == 1 else [w]
                size += len(words) + sum(map(len, words)) - (j - i)
                out.append(' '.join(words))
            if size > cap:
                raise BraceBig
            opword, ws, i = False, False, j
    except BraceBig:
        return None
    return None if brace_left[0] < 0 else ''.join(out)


def pipe_shell(toks):
    """A simple command on this line (lexed) that may run a script read from the pipe: its command word, after
    assignments and keywords, is a shell, su or eval, or a wrapper (`env`, `timeout`, `time -p`, `xargs`, a launcher,
    ...) with one among its words. A shell named as an argument (`grep -c bash`, `: bash`) is not. A command word bash
    makes when it runs (`$(…)`, `` `…` ``, `$X`, also after a wrapper) or an assignment of another form (`a+=1`,
    `a[0]=1`) falls back to base's rule for an operator line: any word on the line."""
    sh, seg = SHELLS | {"su", "eval"}, []
    for t in toks + [';']:
        if t and all(c in PUNCT for c in t) and not ('<' in t or '>' in t) or t in ('<(', '>('):
            k = 0
            while k < len(seg) and (re.match(r'[A-Za-z_]\w*=', seg[k]) or seg[k] in KEYWORDS and seg[k] != "time"):
                k += 1
            words = seg[k:]
            names = [os.path.basename(x) for x in words]
            wrap = bool(names) and names[0] in PIPE_WRAPPERS
            if (not words or wrap) and '`' in t or any(x.startswith(('$', '`')) for x in (words if wrap else words[:1])) \
                    or words and re.match(r'\w+(\[[^]]*\])?\+?=', words[0]):
                return any(os.path.basename(x) in sh for x in toks)
            if names and (names[0] in sh or wrap and any(x in sh for x in names)):
                return True
            seg = []
        else:
            seg.append(t)
    return False


def time_opts(args):
    """args without the options of a `time` before them: the keyword's `-p` and `--`, time(1)'s (`-o`, `-f` take a
    value). The command word is the first word after them."""
    while args and args[0].startswith('-'):
        args = args[2:] if args[0] in ('-o', '-f', '--output', '--format') else args[1:]
    return args


def heavy_env(k):
    """A test override of rule 17. Only read when F8_MEMINFO is set too, so it can switch nothing off that F8_MEMINFO
    (which the older memory rules read) does not already decide."""
    return os.environ.get(k) if "F8_MEMINFO" in os.environ else None


def heavy_now():
    v = heavy_env("F8_REDLINE_NOW") or ""
    return int(v) if v.isascii() and v.isdigit() and len(v) <= 12 else int(time.time())


def heavy_ramp(now):
    """The need of the jobs f8-heavy admitted less than HEAVY_RAMP_S ago (f8-heavy reserves the same)."""
    lock, total = heavy_env("F8_HEAVY_LOCK") or HEAVY_LOCK, 0
    for p in (lock + ".info", lock + ".2.info"):
        try:
            if not stat.S_ISREG(os.stat(p).st_mode):  # reading a fifo would block
                continue
            with open(p, 'rb') as f:
                x = f.read(64).split(b'\n')[0].split()
        except Exception:
            continue
        if len(x) == 2 and all(v.isdigit() and len(v) <= 12 for v in x) and now - int(x[0]) < HEAVY_RAMP_S:
            total += int(x[1])
    return total


def heavy_log(rows):
    """One line per match in heavy.jsonl, next to the decision log (an empty F8_REDLINE_LOG turns it off too); never the
    command text; a failure to write changes nothing. Only a regular file is written: opening a fifo would block."""
    path = log_path()
    if not path:
        return
    path = path[:path.rfind('/') + 1] + "heavy.jsonl"
    try:
        if '/' in path:
            os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NONBLOCK, 0o666), "a") as f:
            if stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                f.write("".join(json.dumps(r) + "\n" for r in rows))
    except Exception:
        pass


def block_dev(v):
    return v.startswith("/dev/") and v[5:].startswith(BLOCK_DEV)
R_SHIP = "publish through f8-ship (f8-ship push | pr | merge): it scans for leaks, refuses force pushes and the default branch, and records merges that need review. Direct git push, gh pr merge, gh repo create --push gh alias set and gh api writes outside the governance allow-list (repo settings, branch protection, rulesets, labels, issues, PR reviews and comments, Actions config) are blocked. Delete merged branches with f8-ship too (f8-ship push --delete origin <branch>). In a gh api read keep $(...) off the line: x=$(...) first, then $x. A gh api write names its repository and path literally, without a variable."

# rule 8 (was no-pgrep-wait.py): `while pgrep -f X; do sleep; done` matches its own command line and never ends
R_PGREP = ("a while/until loop around `pgrep -f` matches its own command line and never exits. Run the command in "
           "the foreground with a timeout (f8-heavy ... with Bash timeout up to 600000), or run_in_background and wait "
           "for the completion notification, or Monitor the output file. Stop any background task you started before "
           "reporting.")
# rule 9 (was no-regex-bomb.py): GNU grep expands {n,m} into its automaton; {0,4000} took 559 MB on a 2 MB file
REGEX_LIMIT = 1000
R_REGEX = (f"a regex repeat count of {REGEX_LIMIT} or more (like `{{0,4000}}`) makes grep/sed/awk use gigabytes of "
           "memory, and low memory gets all of Termux killed. Parse the file in Python instead (for JSONL: json.loads "
           "per line), or drop the upper bound (`*` instead of `{0,N}`).")
W = r'[A-Za-z0-9_]'  # ASCII word characters, so the Rust port draws the same boundaries
PGREP_LOOP = re.compile(r'(?<!' + W + r')(?:while|until)(?!' + W + r')')
PGREP_F = re.compile(r'(?<!' + W + r')pgrep(?!' + W + r')(?:\s+-[A-Za-z]+)*\s+-[A-Za-z]*f')
LOOP_DONE = re.compile(r'[;\n]\s*done(?!' + W + r')')  # a real loop body, not prose that only mentions one
REGEX_TOOL = re.compile(r'(?<![A-Za-z0-9_-])(?:e?grep|sed|awk|gawk)(?![A-Za-z0-9_-])')
REPEAT = re.compile(r'\{([0-9]*),?([0-9]*)\}')
# `grep -nP '[\x{2190}-\x{21FF}]'`: in PCRE \x{…} is a code point. Only in the single-quoted word after grep's
# letter-only options, one of them with P: in ERE, sed and awk `\x{3000}` repeats `x` 3000 times (mawk 1.3.4). Not
# when the word holds a `"` or an odd number of them stands before the grep: that text is inside double quotes
GREP_ARG = re.compile(r"(?<![A-Za-z0-9_-])grep(?![A-Za-z0-9_-])((?:\s+-[A-Za-z]+)*)\s+'([^']*)'")
HEX_POINT = re.compile(r'(?<!\\)(?:\\\\)*\\x(\{)[0-9A-Fa-f]+\}')


def pgrep_wait(cmd):
    return bool(PGREP_LOOP.search(cmd) and PGREP_F.search(cmd) and LOOP_DONE.search(cmd))


def regex_bomb(cmd):
    if not REGEX_TOOL.search(cmd):
        return False
    points = {m.start(2) + h.start(1) for m in GREP_ARG.finditer(cmd)
              if 'P' in m.group(1) and '"' not in m.group(2) and cmd.count('"', 0, m.start()) % 2 == 0
              for h in HEX_POINT.finditer(m.group(2))}
    return any(int(n) >= REGEX_LIMIT for m in REPEAT.finditer(cmd) if m.start() not in points
               for n in m.groups() if n)


# gh api writes are allowed only on these governance endpoints (settings, protection, rulesets, labels, issues,
# reviews, Actions config); every other write, and any endpoint not written out literally, goes through f8-ship.
# `*` is one path segment, `**` one or more; paths are case-sensitive, after an optional leading `/`. The repository
# itself takes only PATCH (no default_branch, no --input); `git/refs/heads/**` only a bodiless DELETE.
GOV_REPO = ("topics", "labels", "labels/*", "milestones", "milestones/*", "issues", "issues/*", "issues/*/comments",
            "issues/*/labels", "issues/*/labels/*", "issues/*/assignees", "issues/*/lock", "issues/*/reactions",
            "issues/comments/*", "issues/comments/*/reactions", "pulls", "pulls/*", "pulls/*/comments",
            "pulls/*/comments/*/replies", "pulls/*/reviews", "pulls/*/reviews/**", "pulls/*/requested_reviewers",
            "pulls/comments/*", "pulls/comments/*/reactions", "branches/*/protection", "branches/*/protection/**",
            "rulesets", "rulesets/*", "actions/**", "environments/**", "hooks", "hooks/**", "vulnerability-alerts",
            "automated-security-fixes", "private-vulnerability-reporting", "autolinks", "autolinks/*", "pages",
            "pages/**", "collaborators/*", "invitations/*", "properties/values", "subscription", "dependabot/**",
            "code-scanning/default-setup", "interaction-limits", "notifications", "forks", "generate")
BRACE = re.compile(r'\{[^{}\s]*(?:,|\.\.)[^{}\s]*\}')  # a bash brace expansion left unquoted
FIELD_KEY = re.compile(r'[A-Za-z_][A-Za-z0-9_\[\]]*')
GOV_ROOT = ("user/repos", "orgs/*/repos", "notifications", "notifications/threads/*")
GOV_GQL = frozenset("""updateRepository createRepository cloneTemplateRepository archiveRepository unarchiveRepository
updateTopics createBranchProtectionRule updateBranchProtectionRule deleteBranchProtectionRule createRepositoryRuleset
updateRepositoryRuleset deleteRepositoryRuleset addComment updateIssueComment deleteIssueComment minimizeComment
unminimizeComment createIssue updateIssue closeIssue reopenIssue deleteIssue pinIssue unpinIssue transferIssue
addLabelsToLabelable removeLabelsFromLabelable clearLabelsFromLabelable createLabel updateLabel deleteLabel
addAssigneesToAssignable removeAssigneesFromAssignable updatePullRequest closePullRequest reopenPullRequest
markPullRequestReadyForReview convertPullRequestToDraft requestReviews addPullRequestReview
addPullRequestReviewComment addPullRequestReviewThread addPullRequestReviewThreadReply submitPullRequestReview
updatePullRequestReview deletePullRequestReview dismissPullRequestReview updatePullRequestReviewComment
deletePullRequestReviewComment resolveReviewThread unresolveReviewThread disablePullRequestAutoMerge
dequeuePullRequest addReaction removeReaction lockLockable unlockLockable addProjectV2ItemById
updateProjectV2ItemFieldValue deleteProjectV2Item archiveProjectV2Item createDiscussion updateDiscussion
addDiscussionComment updateDiscussionComment markDiscussionCommentAsAnswer addStar removeStar
updateSubscription""".split())

RO = set("""grep rg egrep fgrep echo printf cat zcat zstdcat xzcat bzcat less more head tail wc ls stat file
sha256sum sha1sum md5sum b3sum diff cmp man which type pgrep ps pidof cd pwd tree true false test [ [[ strings
readelf objdump nm jq du df realpath readlink basename dirname read sort uniq cut tr column od hexdump date
env printenv id whoami uname nproc free getprop dumpsys logcat""".split())
RO_ANDROID = {"dumpsys", "pidof", "logcat", "getprop", "ps", "top", "cat", "ls", "grep"}
RO_GIT = {"log", "diff", "show", "status", "ls-files", "blame", "grep", "add", "commit", "push", "fetch",
          "rev-parse", "branch", "remote", "describe", "shortlog", "cat-file", "ls-tree", "reflog"}
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "fi", "done", "esac"}
BLOCK_OPEN, BLOCK_CLOSE = {"while", "until", "for", "if", "select", "case"}, {"done", "fi", "esac"}
SKIP_SEG = {"for", "select", "case", "function"}
X11_GPU = {"glxgears", "glxinfo", "eglinfo", "es2gears", "es2_info", "vkcube", "vulkaninfo", "glmark2", "glmark2-es2",
           "vkmark", "f8-gpu"}
X11_SESSION = {"xfce4-session-logout"}  # ends the desktop session; xkill closes one program
SHELLS = {"bash", "sh", "zsh", "dash", "ash"}
GIT_VALUED = {"-C", "-c", "--attr-source", "--git-dir", "--work-tree", "--namespace", "--config-env", "-o", "--push-option", "--repo", "--receive-pack", "--exec"}
# git config options that take a value (`git config --file x core.hooksPath` reads it)
CONFIG_VALUED = {"-f", "-t", "--file", "--blob", "--type", "--default", "--comment", "--value", "--url"}
# long `git config` options without a value, git 2.43-2.47: a prefix shared with one of these is not a valued option
CONFIG_FLAGS = ("--global", "--system", "--local", "--worktree", "--get", "--get-all", "--get-regexp", "--get-urlmatch",
                "--replace-all", "--add", "--unset", "--unset-all", "--rename-section", "--remove-section", "--list",
                "--fixed-value", "--edit", "--get-color", "--get-colorbool", "--bool", "--int", "--bool-or-int", "--path",
                "--expiry-date", "--no-type", "--null", "--name-only", "--includes", "--no-includes", "--show-origin",
                "--show-scope", "--show-names", "--all", "--regexp", "--append")
CONFIG_SUBCMDS = {"get", "set", "unset", "list", "edit", "rename-section", "remove-section", "get-color", "get-colorbool"}
GH_VALUED = {"-R", "--repo", "-X", "--method", "-f", "-F", "--field", "--raw-field", "-H", "--header", "--input", "-q", "--jq", "-t", "--template", "--cache", "-p", "--preview", "--hostname", "--match-head-commit", "-A", "--author-email", "--subject"}
PATCHERS = {"apply_patch", "applypatch"}
# Codex apply_patch and Hermes V4A headers, leniently (indent, spacing, `Move File: a -> b`)
PATCH_HDR = re.compile(r'(?m)^\s*\*\*\*\s*(?:(?:Add|Update|Delete)\s+File|Move\s+(?:to|File))\s*:\s*(.+?)\s*$')


def patch_paths(text):
    out = []
    for m in PATCH_HDR.findall(text):
        out.extend([x.strip() for x in m.split('->') if x.strip()] if '->' in m else [m])
    return out
MSG_FLAGS = {"-m", "--message", "-b", "--body", "-t", "--title", "--notes", "--subject"}
PUNCT = ';&|()<>\n`'


class Deny(Exception):
    def __init__(self, rid, r, zh="", hint=""):
        super().__init__(r)
        self.rid, self.r, self.zh, self.hint = rid, r, zh, hint


def allow_hint(rest):
    """The f8-allow command an agent tried to run itself, for the user to run instead ("" when not clear)."""
    rule = rest[rest.index("--rule") + 1] if "--rule" in rest[:-1] else None
    dur = rest[rest.index("--for") + 1] if "--for" in rest[:-1] else "3h"
    m = re.fullmatch(r'([0-9]+)([smhd])', dur)
    if not m or not 0 < int(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)] <= 24 * 3600:
        dur = "3h"  # f8-allow refuses 0 and more than 24 h
    shas = [a.lower() for a in rest if re.fullmatch(r'[0-9a-fA-F]{12}', a)]
    if rule in NEVER_PASS or rule in NO_RULE or rule == "unknown-client":
        return NO_HINT  # f8-allow refuses these with --rule
    if rule is not None and rule in ZH:
        return f"放行幾小時：f8-allow --rule {rule} --for {dur}"
    if rule is None and len(shas) == 1:
        return f"只放行這一次：f8-allow {shas[0]}"
    return ""


def render(rid, msg, sha, zh="", hint=""):
    """The deny reason: one English line; a catastrophic deny adds the user's sentence and how to lift it."""
    out = ["F8 redline: " + msg + tag(rid, sha)]
    if rid in CATASTROPHIC:
        out.append((ZH_ASK_PASS if rid == "guard-pass" else ZH_ASK) + (zh or ZH[rid][1]))
        if rid == "guard-pass":
            out.append(hint or "放行只能由使用者在自己的終端機執行 f8-allow。")
        elif rid in NEVER_PASS:
            out.append("這一類不能放行。")
        else:
            out += [f"放行幾小時：f8-allow --rule {rid} --for 3h", f"只放行這一次：f8-allow {sha}"]
    return "\n".join(out)


def sha12(s):
    return hashlib.sha256(s.encode('utf-8', 'surrogatepass')).hexdigest()[:12]


def cmd_sha(client, tool, cwd, judged):
    """cmd_sha: the client, the tool, the cwd and the judged text; the same command elsewhere is another sha."""
    return sha12("\0".join((client or "claude", tool, cwd, judged)))


class Passes:
    """User passes (f8-allow) in allow_dir(): {"sha": <12 hex>, "id": <rule id>, "until": t} lifts that rule's deny
    of one command once; {"id": <rule id>, "until": t} every deny of that rule until t. Expired, too far ahead,
    malformed or non-regular files are ignored, and so is a sha pass without an id."""
    def __init__(self):
        self.entries = None
        self.used = []  # (rule id, pass file, cmd_sha, word) applied while judging
        self.consume = []  # (pass file, deny) of the one-time passes applied, in order: used up before an allow

    def load(self):
        if self.entries is None:
            self.entries, now, d = [], time.time(), allow_dir()
            try:
                names = sorted(os.listdir(d)) if d else []
            except Exception:
                names = []
            for n in names:
                if not n.endswith(".json"):
                    continue
                p = os.path.join(d, n)
                try:
                    st = os.lstat(p)
                    if not stat.S_ISREG(st.st_mode):  # a symlink, directory or fifo is not a pass
                        continue
                    with open(p, 'rb') as f:
                        fs = os.fstat(f.fileno())
                        if (fs.st_dev, fs.st_ino) != (st.st_dev, st.st_ino):
                            continue
                        b = f.read(65537)
                    if len(b) > 65536:
                        continue
                    o = json.loads(b.decode('utf-8'))
                except Exception:
                    continue
                if not isinstance(o, dict):
                    continue
                u = o.get("until")
                if isinstance(u, bool) or not isinstance(u, (int, float)) or not now < u <= now + PASS_AHEAD:
                    continue
                if "sha" in o:
                    if isinstance(o["sha"], str) and SHA12.fullmatch(o["sha"]) and isinstance(o.get("id"), str):
                        self.entries.append((n, o["sha"], o["id"]))
                elif isinstance(o.get("id"), str):
                    self.entries.append((n, None, o["id"]))
        return self.entries

    def check(self, rid, sha, word):
        """The pass that lifts this deny: (file, one-time) or None."""
        if rid in NEVER_PASS:
            return None
        for n, s, pid in self.load():
            if pid == rid and (s == sha if s is not None else rid not in NO_RULE):
                if (rid, n, sha, word) not in self.used:
                    self.used.append((rid, n, sha, word))
                return n, s is not None
        return None

    def lift(self, rid, sha, word, den):
        """True when a pass lifts the deny `den` (rule id, reason, sha, word, sentence, hint); a one-time pass is
        queued to be used up."""
        hit = self.check(rid, sha, word)
        if hit and hit[1] and all(hit[0] != c[0] for c in self.consume):
            self.consume.append((hit[0], den))
        return hit is not None


# vars, procvars, tmpvars, allowvars, cfg_home, serial number, cost (Judge.snapshot)
EMPTY_SNAP = ({}, frozenset(), frozenset(), frozenset(), False, 0, 1)


class Judge:
    def __init__(self, passes=None, sha=""):
        self.vars = {}
        self.procvars = set()
        self.tmpvars = set()  # variables assigned a fresh `$(mktemp …)` directory (see tail_here)
        self.allowvars = set()
        self.cfg_home = False  # HOME or a GIT_CONFIG* variable exported in an earlier segment (rule 18)
        self.head = None
        self.seg_end = ""
        self.tick_open = False  # the segment ended at an opening backtick: its output adds words
        self.spread = []  # the words expand gave that an expansion split into more (`merg$x`, x='e -X PUT')
        self.splitting = False  # in the second reading of a command word a variable splits (command)
        self.cwd0 = ""  # the session's cwd from the hook input; commands without a `cd` run there
        self.client = ""  # set for Codex/Hermes/AGY input (see to_claude)
        self.passes = passes or Passes()
        self.sha = sha  # cmd_sha of what is judged
        self.word = ""  # real first word of the simple command being judged (for the decision log)
        self.queued = False  # inside the `bash -c`/eval text or here-doc of an f8-heavy/f8-shot command
        self.heavy = []  # (H1-H5, word) of the heavy commands not run through f8-heavy
        self.extra = []  # what extra_checks judges: (kind, what, on_device, depth, queued, variables then)
        self.snap = EMPTY_SNAP  # the variables as last copied or restored (snapshot)
        self.serial = 0  # of the last snapshot
        self.vars_dirty = False  # a variable was assigned since self.snap (see pristine)
        self.read = set()  # (text, depth, on_device, snapshot serial, mode) extra_checks read (evaluate)
        self.counting = False  # extra_checks is running: evaluate and expand count their characters in work
        self.work = 0  # characters extra_checks read, and made for its queue (past WORK_MAX: big-var)
        self.spent = False  # work passed WORK_MAX: nothing more is read
        self.hv = None  # heavy_direct ran: (MemAvailable kB, now, ramp MB), read and logged once per command
        self.alog = []  # the names of the shell variables given a new value, in order
        self.tainted = set()  # names a subshell gave a value that is still there after it (evaluate, nested)
        self.leak = False  # a tainted variable was read: the command is judged again scoped (extra_checks, scope)
        self.scoped = False  # that second judgment is running: each subshell works on a copy of the variables
        self.root = None  # the command text, until it is queued for it

    def deny(self, rid, r, zh="", hint=""):
        if not self.passes.lift(rid, self.sha, self.word, (rid, r, self.sha, self.word, zh, hint)):
            raise Deny(rid, r, zh, hint)

    # ---------- lexing ----------
    @staticmethod
    def lex(text):
        lx = shlex.shlex(text, posix=True, punctuation_chars=PUNCT)
        lx.whitespace, lx.whitespace_split, lx.commenters = ' \t\r', True, ''
        try:
            toks = list(lx)
        except ValueError:  # unbalanced quotes: fall back to a crude split
            toks = re.findall(r'[;&|()<>\n`]+|[^\s;&|()<>`]+', text.replace('"', ' ').replace("'", ' '))
        # shlex glues adjacent operators (`)>`, `;>`, `\n>`): split so the redirect is seen as one
        out = []
        for t in toks:
            if t and all(c in PUNCT for c in t) and ('<' in t or '>' in t):
                out.extend(re.findall(r'<\(|>\(|&?[<>]+[&|]?|[^<>]+', t))
            else:
                out.append(t)
        return out

    @staticmethod
    def strip_comments(text):
        """Remove '# ...' outside quotes when '#' starts a word (bash semantics)."""
        out, sq, dq, i = [], False, False, 0
        while i < len(text):
            c = text[i]
            if c == '\\' and not sq:
                out.append(text[i:i + 2]); i += 2; continue
            if c == "'" and not dq:
                sq = not sq
            elif c == '"' and not sq:
                dq = not dq
            elif c == '#' and not sq and not dq and (i == 0 or text[i - 1] in ' \t\n;&|('):
                j = text.find('\n', i)
                i = len(text) if j < 0 else j
                continue
            out.append(c); i += 1
        return ''.join(out)

    @staticmethod
    def substs(t):
        """Bodies of $(...) and `...` inside one token (outermost only)."""
        res, i = [], 0
        while i < len(t):
            if t.startswith('$(', i) and not t.startswith('$((', i):
                d, j = 1, i + 2
                while j < len(t) and d:
                    d += {'(': 1, ')': -1}.get(t[j], 0); j += 1
                res.append(t[i + 2:j - 1]); i = j
            elif t[i] == '`':
                j = t.find('`', i + 1)
                if j < 0: break
                res.append(t[i + 1:j]); i = j + 1
            else:
                i += 1
        return res

    @staticmethod
    def heredocs(text, carry=False):
        """Split here-doc bodies out. Returns (main_text, [(heredoc_line, body)]).
        carry (a nest view, see extra_checks): a quote left open at the end of a line is still open on the next one
        and a comment holds no quote, where the first reading takes every line as starting outside quotes."""
        lines, main, bodies, i = text.split('\n'), [], [], 0
        st = [False, False] if carry else None
        exact, loose = {}, {}  # line -> indices, built once: an unterminated `<<X` per line is linear, not quadratic
        for k, ln in enumerate(lines):
            exact.setdefault(ln, []).append(k)
            loose.setdefault(ln.strip(), []).append(k)  # `<<-`: lstrip('\t') then strip() == strip()
        while i < len(lines):
            line = lines[i]
            pos = Judge._heredoc_pos(line, st)
            if pos is None:
                main.append(line); i += 1; continue
            m = re.match(r'<<(-?)\s*([\'"]?)([^\s\'";|&)<>]+)\2', line[pos:])
            end = None
            if m:
                idx = (loose if m.group(1) else exact).get(m.group(3), [])
                k = bisect.bisect_right(idx, i)
                end = idx[k] if k < len(idx) else None
            if end is None:
                main.append(line); i += 1; continue
            main.append(line)
            bodies.append((line, '\n'.join(lines[i + 1:end])))  # whole line: `cat <<EOF | bash` feeds bash
            i = end + 1
        return '\n'.join(main), bodies

    @staticmethod
    def shell_text(text):
        """The text without the bodies of here-docs fed to an interpreter (for pgrep-loop and regex-bomb)."""
        main, bodies = Judge.heredocs(text)
        if not any(interp(os.path.basename(w)) for h, _ in bodies for w in Judge.lex(h)):
            return text
        return main + ''.join('\n' + b for h, b in bodies if not any(interp(os.path.basename(w)) for w in Judge.lex(h)))

    @staticmethod
    def _heredoc_pos(line, st=None):
        """Where the first `<<` outside quotes is. st: [in '..', in ".."] at the start of the line, updated to the end
        of the line (heredocs with carry)."""
        sq, dq = st or (False, False)
        arith, found = 0, None
        i = 0
        while i < len(line):
            c = line[i]
            if c == '\\' and not sq:
                i += 2; continue
            if st is not None and c == '#' and not sq and not dq and (i == 0 or line[i - 1] in ' \t;&|('):
                break
            if c == "'" and not dq:
                sq = not sq
            elif c == '"' and not sq:
                dq = not dq
            elif not sq and not dq:
                if line.startswith('$((', i):
                    arith += 1; i += 3; continue
                if arith and line.startswith('))', i):
                    arith -= 1; i += 2; continue
                if not arith and line.startswith('<<', i) and not line.startswith('<<<', i) and (i == 0 or line[i - 1] != '<'):
                    if st is None:
                        return i
                    if found is None:
                        found = i
            i += 1
        if st is not None:
            st[:] = sq, dq
        return found

    def heavy_direct(self):
        """Rule 17, after every other rule has let the command through (a catastrophic deny must not hide behind a
        reroute). The neediest match decides for the whole command; memory is read only when there is one."""
        if not self.heavy:
            return
        first = self.hv is None
        if first:
            now = heavy_now()
            self.hv = (mem_kb(), now, heavy_ramp(now))
        kb, now, ramp = self.hv
        mb = None if kb is None else kb // 1024
        cls, word = max(self.heavy, key=lambda x: HEAVY_NEED_MB[x[0]])  # the first of equals
        thr, verdict = HEAVY_FLOOR_MB + HEAVY_NEED_MB[cls] + ramp, "pass"
        try:
            if mb is not None and mb < thr:
                self.word = word
                self.deny("heavy-direct", R_HEAVY.format(mb=mb, thr=thr))
        except Deny:
            verdict = "deny"
            raise
        finally:
            if first:
                heavy_log([{"ts": now, "client": self.client or "claude", "class": c, "need": HEAVY_NEED_MB[c], "mem_mb": mb,
                            "ramp_mb": ramp, "verdict": verdict, "cmd_sha": self.sha} for c, _ in self.heavy])

    # ---------- evaluation ----------
    def nested(self, text, on_device, depth, queued, same=False):
        """evaluate text that an f8-heavy/f8-shot command runs (queued) or that inherits the caller's state.
        same: the shell that runs it is the caller's (eval). Any other text (a `$(...)` or backtick body, a child
        shell's script) runs in a shell of its own, whose variables do not reach the caller (sub_end)."""
        old, self.queued = self.queued, self.queued or queued
        n, own = len(self.alog), self.scoped and not same
        if own:
            self.spend(1 + len(self.vars))
            saved = dict(self.vars)
        self.evaluate(text, on_device, depth)
        self.queued = old
        if not same:
            self.sub_end(n, saved if own else None)

    def sub_end(self, n, saved):
        """A subshell ends: what it assigned (the names logged since n) does not reach the text after it. Read scoped,
        the variables are again the copy made at its start (saved); otherwise those names are tainted."""
        if n != len(self.alog):
            if saved is not None:
                self.vars, self.vars_dirty = saved, True
            elif not self.scoped:
                self.tainted.update(self.alog[n:])

    def var(self, name, dflt):
        if name in self.tainted:
            self.leak = True
        return self.vars.get(name, dflt)

    def extra_checks(self):
        """The checks added after 88c01f5, run only once its evaluation (evaluate without view, unchanged) has let
        the command through. That evaluation only queues what they read (self.extra); each judges more text nested,
        so it can only add a deny, never take a line away from the first reading.
        view: a text read as bash reads it (ansi_c: `$'..'` decoded, a backslash-newline removed, comments dropped,
        `\\ #` no comment) where that may differ from the first reading; its here-docs are then cut again.
        stdin: a shell that reads its script from stdin (no -c text, no script operand, or /dev/stdin; `-s`, `+x`,
        `+o posix` are options) runs a here-string and what an echo/printf pipes in.
        pipe: a here-doc whose operator line ends in a pipe (`cat <<Q |`) feeds its body to the pipeline that goes on
        after the body: judged when a command word of that line is a shell (pipe_shell), as a body is when its own
        line names one.
        nest: a text with every `$(...)` that is inside double quotes and holds quotes taken out of its string
        (nest_view), read as the first reading reads any text, but with its here-docs cut by a scan that keeps the
        quotes open from line to line (heredocs with carry; its view, cview, likewise): the first reading ends the
        outer string at the first quote of the body and leaves the rest of the body in a word nobody judges.
        brace: the text with its brace expansions done as bash does them (brace_view): the first reading's lexer drops
        the quotes, so it cannot tell `--jq '{a,b}'` from `{-XPUT,-fa=b}`, which bash makes two words of.
        scope: the command text once more, when a reading above read a variable whose value a subshell assigned (the
        parentheses of `( )`, `$( )`, `<( )`, `>( )` as the lexer pairs them, a backtick body, a child shell's script;
        the readings above keep such a value after the subshell, bash does not). This second judgment gives each
        subshell a copy of the variables, and so does every text it queues. Not seen: a `case` pattern's `)` inside
        a subshell (it ends the subshell here), a pipeline stage, a `&` job.
        Each text is judged from the variables, and the tainted names, as they were when it was queued (the first
        reading's later assignments, which bash may read otherwise, do not reach it). Past WORK_MAX characters read:
        big-var (spend)."""
        self.counting = True
        self.spend(0)  # what the queue holds may be past it already
        self.rescope()
        for kind, x, on_device, depth, queued, st, scoped, tainted in self.extra:  # judging queues more: read too
            if self.spent:
                break
            texts = []  # (text, queued, view, carry)
            if kind in ("view", "cview"):
                v = ansi_c(x)
                if v != x.replace('\\\n', ' ') or re.search(r'\\[ \t;&|(]#', x):
                    texts = [(v, queued, True, kind == "cview")]
            elif kind == "nest":
                texts = [(x, queued, False, True)]
            elif kind == "brace":
                v = brace_view(x, WORK_MAX)
                if v is None:  # more words than can be read: a pass that lifts it leaves the rest of the queue read
                    self.deny("big-var", R_WORK)
                elif v != x:
                    texts = [(v, queued, False, False)]
            elif kind == "scope":
                texts = [(x, queued, False, False)]
            elif kind == "stdin":
                w, rest, herestr, seg = x
                k = self.script_of(w, rest, True)[0]
                if k is None or rest[k] in ("/dev/stdin", "/dev/fd/0", "/proc/self/fd/0"):
                    texts = [(s, queued, False, False) for s in herestr + ([] if seg is None else echo_out(seg))]
            else:
                main, bodies = x
                lines, b = main.split('\n'), 0  # each body's operator line is the next line of main equal to it
                for i, ln in enumerate(lines):
                    if b == len(bodies):
                        break
                    if ln != bodies[b][0]:
                        continue
                    b += 1
                    ptoks = self.lex(self.strip_comments(ln))
                    if ptoks[-1:] not in (['|'], ['|&']):
                        continue
                    j = i + 1  # the pipeline goes on at the next line with a word
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    ctoks = self.lex(self.strip_comments(lines[j])) if j < len(lines) else []
                    if pipe_shell(ctoks):
                        texts.append((bodies[b - 1][1], queued or heredoc_queued(ptoks + ctoks), False, False))
            for s, q, view, carry in texts:
                if kind == "stdin" and len(s) > 65536:  # printf's format reuse multiplies; too large to judge
                    self.deny("big-var", R_WORK)
                    continue
                if self.spent:
                    break
                self.restore(st)
                old, self.queued = self.queued, q
                self.scoped, self.tainted = scoped, set(tainted)
                self.evaluate(s, on_device, depth, view, carry)
                self.queued, self.scoped = old, False
            self.rescope()
        self.spend(0)

    def spend(self, n):
        """Count n characters of work; past WORK_MAX, while extra_checks runs, deny big-var once (a pass that lifts it
        leaves the rest unread)."""
        self.work += n
        if self.counting and self.work > WORK_MAX and not self.spent:
            self.spent = True
            self.deny("big-var", R_WORK)

    def pristine(self):
        """The variables are those of self.snap: none assigned since, and procvars, tmpvars and allowvars only grow,
        so equal sizes are equal sets."""
        s = self.snap
        return not self.vars_dirty and self.cfg_home == s[4] and len(self.procvars) == len(s[1]) and \
            len(self.tmpvars) == len(s[2]) and len(self.allowvars) == len(s[3])

    def snapshot(self):
        """The variables now: self.snap while pristine (work 1), else a new copy, counted as one plus the number of
        variables plus the characters of the names in the sets (what copying it costs; values are shared)."""
        if self.pristine():
            self.spend(1)
            return self.snap
        cost = 1 + len(self.vars) + sum(map(len, self.procvars)) + sum(map(len, self.tmpvars)) + \
            sum(map(len, self.allowvars))
        self.spend(cost)
        self.serial += 1
        self.snap = (dict(self.vars), frozenset(self.procvars), frozenset(self.tmpvars), frozenset(self.allowvars),
                     self.cfg_home, self.serial, cost)
        self.vars_dirty = False
        return self.snap

    def restore(self, st):
        """Make the variables those of snapshot st: nothing to do (work 1) when they are already, else its cost."""
        if st is self.snap and self.pristine():
            self.spend(1)
            return
        self.spend(st[6])
        self.vars, self.procvars, self.tmpvars, self.allowvars, self.cfg_home = \
            dict(st[0]), set(st[1]), set(st[2]), set(st[3]), st[4]
        self.snap, self.vars_dirty = st, False

    def queue(self, kind, x, on_device, depth, queued, made=0):
        """Queue x for extra_checks with the variables now. made: the characters made for it (expanded words), counted
        as work so that the queue holds no more than WORK_MAX of them."""
        self.work += made + len(self.tainted)
        if self.work <= WORK_MAX:
            self.extra.append((kind, x, on_device, depth, queued, self.snapshot(), self.scoped,
                               frozenset(self.tainted)))

    def rescope(self):
        """Queue the second judgment (extra_checks, scope) once a tainted variable was read."""
        if self.leak and self.root is not None:
            self.extra.append(("scope", self.root, False, 0, False, EMPTY_SNAP, True, frozenset()))
            self.root = None

    def evaluate(self, text, on_device=False, depth=0, view=False, carry=False):
        if depth > 4 or not text.strip():
            return
        if self.counting:  # extra_checks reads it, once per text, depth and variables
            if not self.spent:
                self.spend(len(text))
            if self.spent:
                return
            if self.pristine():  # a text that decodes alike is read alike as a view and not (mode None)
                key = (text, depth, on_device, self.snap[5], view if decodes(text) else None, carry, self.scoped)
                if key in self.read:
                    return
                self.read.add(key)
        if view:  # extra_checks: the text as bash reads it
            hmain, bodies = self.heredocs(text, carry)
            main = ansi_c(hmain)  # quotes read again without the here-doc bodies
        else:
            if decodes(text):
                self.queue("cview" if carry else "view", text, on_device, depth, self.queued)
            flat = nest_view(text, True)[0]
            if flat != text:
                self.queue("nest", flat, on_device, depth, self.queued)
            if '{' in text and '}' in text:  # bash expands `{a,b}` before it runs the words (brace_view)
                self.queue("brace", text, on_device, depth, self.queued)
            text = text.replace('\\\n', ' ')
            hmain, bodies = self.heredocs(text, carry)
            main = self.strip_comments(hmain)
        # variables filled from a process listing, for `pids=$(pgrep x); kill $pids`
        # `(?<!\w)[^\WA-Za-z_]*` starts each try at a word's start (the name is the word from its first letter or `_`, as
        # the plain `([A-Za-z_]\w*)=` finds it), so a long word costs one try, not one per character
        for m in re.finditer(r'(?<!\w)[^\WA-Za-z_]*([A-Za-z_]\w*)=["\']?(\$\(|`)\s*(pgrep|pidof|ps)\b', main):
            self.procvars.add(m.group(1))
        self.tmpvars |= tmp_vars(main)
        # variables filled from a substitution that names f8-allow, for `X=$(which f8-allow); "$X" --rule r`
        for m in re.finditer(r'(?<!\w)[^\WA-Za-z_]*([A-Za-z_]\w*)=["\']?(\$\(|`)', main):
            body = main[m.end():]
            end = body.find(')' if m.group(2) == '$(' else '`')
            if allow_word(body if end < 0 else body[:end]):
                self.allowvars.add(m.group(1))
        toks = self.lex(main)
        # kill $(pgrep ...) / kill `ps ... | awk ...`
        active = False  # one pass: every open `kill` scan sees the same tokens up to the same separator
        for u in toks:
            if active and not (u in ('$', '`', '(') or u.startswith('$(')):
                if os.path.basename(u) in ('pgrep', 'pidof', 'ps') or re.search(r'\b(pgrep|pidof|ps)\b', u):
                    self.deny("kill", R_KILL)
                if u and all(c in PUNCT for c in u) and u not in ('(', '`'):  # '' is an argument, not a separator
                    active = False
            if os.path.basename(u) == 'kill':
                active = True
        here = not on_device and self.cwd0
        ctx = {"cwd_frozen": bool(here and fz(self.cwd0)),
               "cwd_live": bool(here and LIVE_DIR.search(GLOB.sub('', self.cwd0))), "pipe_frozen": False,
               "blk_frozen": 0, "cd_seen": False, "piped_in": False, "cwd": self.cwd0 if here else "",
               "pipe_text": None, "pipe_seg": []}
        seg, piped = [], False
        # an unquoted $(…) or `…` in command position: [closer, open depth, names f8-allow]; `args` then holds
        # True while the words after it (its arguments) are collected
        sub, args, ticks = None, False, 0
        par = []  # per open `(` or backtick: len(self.alog) at it, the variables then when read scoped, which it is
        for t in toks + [';']:
            if t and all(c in PUNCT for c in t) and not ('<' in t or '>' in t) or t in ('<(', '>('):
                ctx["piped_in"] = piped  # this segment's stdin comes from a pipe
                self.seg_end = t  # a word cut by a backtick continues with output not known before the shell runs
                # opening: the stack as the separator's characters before its first backtick leave it (`)\`` closes)
                kinds = [p[2] for p in par]
                for c in t.partition('`')[0]:
                    if c == ')' and kinds and kinds[-1] != '`':
                        kinds.pop()
                    elif c == '(':
                        kinds.append(c)
                self.tick_open = '`' in t and not (kinds and kinds[-1] == '`')
                self.head = None
                self.command(seg, ctx, on_device, depth)
                for c in t:  # a subshell's variables are its own (nested)
                    if c not in '()`':
                        continue
                    if c != '(' and par and (par[-1][2] == '`') == (c == '`'):  # the innermost one ends here
                        n, saved, _ = par.pop()
                        self.sub_end(n, saved)
                    elif c != ')':
                        if self.scoped:
                            self.spend(1 + len(self.vars))
                        par.append((len(self.alog), dict(self.vars) if self.scoped else None, c))
                # what an echo/printf writes into a pipe: script text when the next command is an interpreter
                ctx["pipe_text"] = ' '.join(seg[1:]) if seg[:1] in (["echo"], ["printf"]) else None
                ctx["pipe_seg"] = seg  # and what it writes into a shell (echo_out, in command)
                if args:
                    args = False
                    if seg not in ALLOW_INFO:
                        self.deny("guard-pass", R_PASS, hint=allow_hint(seg))
                if sub is not None:
                    sub[1] += t.count('(') - t.count(')') if sub[0] == ')' else -t.count('`')
                    if sub[1] <= 0:
                        if sub[2] and t == sub[0]:
                            args = True
                        elif sub[2]:
                            self.deny("guard-pass", R_PASS)
                        sub = None
                elif self.head == '$' and t.startswith('('):
                    sub = [')', t.count('(') - t.count(')'), False]
                elif self.head == "" and t.startswith('`') and ticks % 2 == 0 and not (seg and seg[-1].endswith('=')):
                    sub = ['`', 1, False] if t.count('`') == 1 else None
                ticks += t.count('`')
                seg = []
                core = t.replace('\n', '')
                if core in ('|', '|&'):
                    piped = True
                elif core == '' and piped:  # newline right after a pipe continues the pipeline
                    pass
                else:
                    piped = False
                    ctx["pipe_frozen"] = False
            else:
                seg.append(t)
                if sub is not None and allow_word(t):
                    sub[2] = True
        if any('|' in h for h, _ in bodies):  # with the variables as the bodies below are judged
            self.queue("pipe", (hmain, bodies), on_device, depth + 1, self.queued)
        for hline, body in bodies:
            ptoks = self.lex(hline)
            words = [os.path.basename(w) for w in ptoks]
            # a body fed to python/perl/node/ruby is script text, judged like `python3 -c` text (rule 16)
            if any(interp(w) for w in words) and (allow_word(body) or pass_word(body, ctx["cwd"], self.tmpvars)):
                self.deny("guard-pass", R_PASS)
            if any(w in SHELLS | {"su", "eval"} for w in words):
                self.nested(body, on_device, depth + 1, heredoc_queued(ptoks))
            elif ("adb" in words or "f8-adb" in words) and "shell" in ptoks:
                self.evaluate(body, True, depth + 1)
            if any(w in PATCHERS for w in words):
                self.patch_check(patch_paths(body), ctx)
        if depth == 0 and self.client == "hermes" and ctx["cd_seen"]:  # a one-off workdir does not move the session
            if ctx["cwd_frozen"]:
                self.deny("cd-state", R_CD)
            if ctx["cwd_live"]:
                self.deny("cd-state", R_CD)

    def var_check(self, values):
        """Hermes keeps shell variables between commands: a protected path stored now is used unseen later."""
        if self.client != "hermes":
            return
        for v in values:
            if fz(v):
                self.deny("env-state", R_ENV)
            if lv(v) or LIVE_DIR.search(GLOB.sub('', v)):
                self.deny("env-state", R_ENV)

    def patch_check(self, paths, ctx):
        for p in paths:
            rel = not p.startswith(('/', '~'))
            if fz(p) or (ctx["cwd_frozen"] and rel):
                self.deny("frozen", R_FROZEN)
            r = resolve(p, ctx["cwd"])
            if lv(p) or lv(r):
                self.deny("live-direct", R_LIVE)
            if pass_target(r):
                self.deny("guard-pass", R_PASS)
            if scan_tool(r):
                self.deny("scan-off", R_SCAN_OFF)

    def expand(self, toks):
        def val(m):
            name, dflt = m.group(1), m.group(2)
            return self.var(name, dflt if dflt is not None else m.group(0))
        ref = r'\$\{(\w+)(?::?-([^}]*))?\}|\$(\w+)'
        sub = lambda t: re.sub(ref, lambda m: val(m) if m.group(1) else self.var(m.group(3), m.group(0)), t)
        out = []
        for t in toks:
            if len(sub(t)) > 65536:  # `A=$A$A` repeated doubles each time; stop before memory runs out
                self.deny("big-var", R_BIG)
                out.append(t)
                continue
            if re.fullmatch(ref, t):
                v = sub(t)
                out.extend(v.split() if v != t else [t])
                continue
            v = sub(t)
            if len(v.split()) > len(t.split()):  # bash splits it unquoted; read as one word here (rule 7 only)
                self.spread.append(v)
            out.append(v)
        if self.counting:  # extra_checks reads the words
            self.spend(sum(map(len, out)))
        return out

    def time_read(self, toks, ctx, on_device, depth):
        """The second reading of a command with a `time` that has options, or with a command word a variable splits
        (`gh$x`, read with the words it splits into): what it denies, queues and counts stays;
        what it assigns, exports, evals or cds to does not reach the first reading (88c01f5 reads none of it, and a
        later command it denies must stay denied): ctx is a copy, the variables are put back."""
        st = (self.vars.copy(), set(self.procvars), set(self.tmpvars), set(self.allowvars), self.cfg_home,
              set(self.tainted), self.head, self.word)
        n, dirty, serial = len(self.alog), self.vars_dirty, self.serial
        done = False
        try:
            self.command(toks, dict(ctx), on_device, depth, True)
            done = True
        finally:
            word = self.word  # a deny raised here logs the word of the command it denied
            self.vars, self.procvars, self.tmpvars, self.allowvars, self.cfg_home, self.tainted, self.head, \
                self.word = st
            if not done:
                self.word = word
            del self.alog[n:]
            self.vars_dirty = dirty or self.serial != serial  # a snapshot it took is not of these variables

    def command(self, toks, ctx, on_device, depth, topt=False):
        """topt: the second reading of a command with a `time` that has options (see there)."""
        toks0, timed = toks, False
        if not toks:
            self.head = ""
            return
        cut = '`' in self.seg_end  # read before the substitutions below evaluate (and reset it)
        # the last word was cut by an unquoted $(…): `a$` before the `(`; the rest of it and the words after are unseen
        scut = '(' in self.seg_end and toks[-1].endswith('$')
        tick = self.tick_open  # an opening backtick: unlike `cut`, not the end of `x=\`gh pr list\``
        wrapped = any(os.path.basename(t) in HEAVY_QUEUE for t in toks)
        for t in toks:  # $(...) / `...` inside quoted tokens still run
            for inner in self.substs(t):
                # rule 17 skips them when f8-heavy may run them (`f8-heavy bash -c '… $(npm test)'`), and quoted
                # backticks: here they look the same as Markdown in a message (`--body "\`npm test\` passes"`)
                self.nested(inner, on_device, depth + 1, wrapped or '`' in t)
        self.head = None  # the command word once wrappers are stripped ("" when none): see evaluate
        raw0 = toks[0]
        frozen_ctx = ctx["pipe_frozen"] or ctx["blk_frozen"] > 0
        if topt:  # the first reading counted the block
            pass
        elif raw0 in BLOCK_OPEN or raw0 in SKIP_SEG:
            if frozen_ctx or (raw0 in SKIP_SEG and any(fz(t) for t in toks)): ctx["blk_frozen"] += 1
        elif raw0 in BLOCK_CLOSE:
            ctx["blk_frozen"] = max(0, ctx["blk_frozen"] - 1)
        self.spread = []
        toks = self.expand(toks)
        spread = self.spread
        # redirections
        args, writes, herestr = [], [], []
        stdin_in = ctx["piped_in"]  # input from a pipe, file or here-doc: not an interactive shell
        i = 0
        while i < len(toks):
            t = toks[i]
            if t and all(c in '<>&|' for c in t) and ('<' in t or '>' in t):
                if '<' in t:
                    stdin_in = True
                if args and args[-1].isdigit():
                    args.pop()
                tgt = toks[i + 1] if i + 1 < len(toks) else ''
                if t == '<<<':
                    herestr.append(tgt)
                if '>' in t and not tgt.isdigit() and tgt != '-':  # `>&2`/`>&-` are dups, `>& f` writes f
                    writes.append(tgt)
                i += 2
                continue
            args.append(t)
            i += 1
        # a redirect writes even with no command word or an early-return one (`> f`, `X=1 > f`, `export X=1 > f`)
        if any(not t.startswith(('/dev/', '/tmp/')) for t in writes):
            if any(fz(t) for t in writes) or frozen_ctx or ctx["cwd_frozen"]:
                self.deny("frozen", R_FROZEN)
            if any(lv(t) or lv(resolve(t, ctx["cwd"])) for t in writes):
                self.deny("live-direct", R_LIVE)
            if any(pass_target(resolve(t, ctx["cwd"])) for t in writes):
                self.deny("guard-pass", R_PASS)
        # keywords, assignments, wrappers
        env, in_xargs, queued, home_off, xrepl, xopts = {}, False, False, False, "", []
        args0, split_read = args, False
        while args:
            if not self.splitting and not split_read and args[0] in spread and len(args[0].split()) > 1:
                # `gh$x`, x=' api': bash runs the words it splits into. Read a second time with them, on copies
                # (time_read), so that reading only adds denies: this one goes on with the word whole (88c01f5).
                # That reading expands the words again (a `$y` in the value too: more denies only) and splits
                # none: `x=' nice$x'; nice$x` would split for ever. Once a command: each would read it all again
                self.splitting = split_read = True
                try:
                    self.time_read(args0[:len(args0) - len(args)] + args[0].split() + args[1:], ctx, on_device, depth)
                finally:
                    self.splitting = False
            a, b = args[0], os.path.basename(args[0])
            if b == "time" and args[1:2] and args[1].startswith('-'):
                # bash runs the word after time's options. 88c01f5 goes on with the option as the command word (below):
                # the command is read a second time with the options skipped, on copies (time_read), so that
                # reading only adds denies
                if topt:
                    args = time_opts(args[1:])
                    continue
                if not timed:
                    timed = True
                    self.time_read(toks0, ctx, on_device, depth)
            if a in KEYWORDS:
                args = args[1:]
            elif a in SKIP_SEG:
                if a in ("for", "select") and len(args) > 1 and scan_name(args[1]):  # `set -a` exports the loop variable
                    self.deny("scan-off", R_SCAN_OFF)
                return
            elif a.startswith(("F8_SHIP_SCAN+=", "F8_SHIP_SCAN[")):  # rule 18: += and an element set it too
                self.deny("scan-off", R_SCAN_OFF)
            elif re.match(r'^[A-Za-z_]\w*=', a):
                k, v = a.split('=', 1); env[k] = v; args = args[1:]
                if k == "F8_SHIP_SCAN" or v == "F8_SHIP_SCAN":  # rule 18: f8-ship would run this in place of the scanner
                    self.deny("scan-off", R_SCAN_OFF)
                if not args and k == "HOME":  # HOME is exported already: a later git reads another ~/.gitconfig
                    self.cfg_home = True
                if not args:  # a bare assignment sets a shell variable; a prefix one is per-command only
                    # `x=$(...)` is split by the lexer; a variable that names f8-allow stays a reference (rule 16)
                    self.vars_dirty = True
                    new = {k: v for k, v in env.items() if v not in ('$', '`') and k not in self.allowvars}
                    self.alog += [k for k, v in new.items() if self.vars.get(k) != v]
                    self.vars.update(new)
                    self.var_check(env.values())
            elif b in ("export", "local", "declare", "readonly", "typeset"):
                # `declare -p F8_SHIP_SCAN` prints it and `export -n F8_SHIP_SCAN` unexports it: the bare name passes
                # (`export -p NAME` exports it: only `export -n` is quiet there)
                # bash reads options only up to the first operand or `--`: `export F8_SHIP_SCAN -n` exports it
                quiet = any(re.fullmatch(r'-[A-Za-z]*' + ('n' if b == "export" else 'p') + r'[A-Za-z]*', x)
                            for x in lead_opts(args[1:]))
                if any(scan_var(x) and not (quiet and x == "F8_SHIP_SCAN") for x in args[1:]):
                    self.deny("scan-off", R_SCAN_OFF)
                if b == "export" or any(re.fullmatch(r'-[A-Za-z]*x[A-Za-z]*', x) for x in args[1:]):
                    if any(re.fullmatch(r'HOME|GIT_CONFIG\w*', x.split('=', 1)[0]) for x in args[1:]):
                        self.cfg_home = True
                for x in args[1:]:
                    if re.match(r'^[A-Za-z_]\w*=', x):
                        k, v = x.split('=', 1)
                        if k not in self.allowvars:
                            self.vars_dirty = True
                            if self.vars.get(k) != v:
                                self.alog.append(k)
                            self.vars[k] = v
                        self.var_check([v])
                return
            elif b == "unset":
                if "HOME" in args[1:]:  # a later git reads no ~/.gitconfig
                    self.cfg_home = True
                return
            elif b in ("command", "exec", "nohup", "time", "f8-heavy", "f8-shot", "builtin"):
                queued = queued or b in HEAVY_QUEUE
                args = args[1:]
            elif b == "rtk":
                args = args[2:] if len(args) > 1 and args[1] == "bypass" else args[1:]
            elif b in ("env", "sudo", "nice", "stdbuf", "setsid", "ionice", "chrt", "taskset"):
                args = args[1:]
                while args and args[0].startswith('-'):
                    o = args[0]
                    if b == "env" and (o in ("-S", "--split-string") or o.startswith(("--split-string=", "-S"))):
                        head = o.split('=', 1)[1] if o.startswith("--split-string=") else o[2:] if o.startswith("-S") else ""
                        # after xargs, env splits what xargs put into the string (`-I{} env -S'gh api x {}'`) into words
                        # of their own, and appends its words: read as xargs adding words. Its options are left out: none
                        # changes what runs, and joined back into text a value (`-d ' '`, `-E ''`) would eat a word
                        lead = ["xargs"] if in_xargs else []
                        return self.nested(' '.join(lead + ([head] if head else []) + args[1:]), on_device, depth + 1, queued)
                    if b == "env" and (o in ("-", "-i", "--ignore-environment", "-uHOME", "--unset=HOME") or
                                       o in ("-u", "--unset") and args[1:2] == ["HOME"]):
                        home_off = True  # git reads no ~/.gitconfig without HOME
                    args = args[2:] if o in ('-u', '--unset', '-n', '-g', '-c', '-C', '-p') else args[1:]
            elif b == "timeout":
                args = args[1:]
                while args and args[0].startswith('-'):
                    args = args[2:] if args[0] in ('-k', '-s') else args[1:]
                args = args[1:]  # duration
            elif b == "xargs":
                in_xargs, args, xopts = True, args[1:], []
                while args and args[0].startswith('-'):
                    n = 2 if args[0] in ('-n', '-I', '-P', '-L', '-d', '-s', '-a', '-E') else 1
                    xopts.append(args[:n]); args = args[n:]
                # `xargs -I{} gh api repos/o/r/actions/runs/{}/artifacts`: each input line replaces {} inside a word and
                # adds none. Only -I (once) with -r, -0 or -t: -n and -L after it turn it off
                ri = [o[1] if len(o) > 1 else o[0][2:] for o in xopts if o[0].startswith("-I")]
                if len(ri) == 1 and ri[0] and all(o[0].startswith("-I") or o[0] in ("-r", "-0", "-t") for o in xopts) \
                        and len(args) > 1 and ri[0] not in args[0]:
                    xrepl = ri[0]
            elif b == "eval":
                return self.nested(' '.join(args[1:]), on_device, depth + 1, queued, True)
            elif b in SHELLS | {"su"}:
                for k, o in enumerate(args[1:], 1):
                    if re.fullmatch(r'-[a-z]*c[a-z]*', o) and k + 1 < len(args):
                        return self.nested(args[k + 1], on_device, depth + 1, queued)
                break
            else:
                break
        if not args:
            self.head = ""
            return
        head = self.head = args[0]
        w, rest = os.path.basename(head), args[1:]
        self.word = w
        if w == "f8-adb":  # the f8-adb wrapper always talks to the 5038 server
            args = ["adb", "-P", "5038"] + rest
            w, rest = "adb", args[1:]
        if not (on_device or queued or self.queued):
            cls = heavy_class(w, rest + ["$"] if in_xargs else rest)  # xargs adds words the guard cannot see
            if cls:
                self.heavy.append((cls, w))
        allv = {**self.vars, **env}
        if "DISPLAY" in self.tainted or "ANDROID_ADB_SERVER_PORT" in self.tainted:  # what the rules below read of it
            self.leak = True
        if w in PATCHERS:
            self.patch_check(patch_paths('\n'.join(rest)), ctx)
        if self.client and w in SHELLS | {"su"} and not stdin_in and not [a for a in rest if not a.startswith('-')] \
                and not any(a in ('--version', '--help') for a in rest):
            self.deny("tty", R_TTY)

        raw_rest = rest  # rule 7 reads options before the message stripping below (`gh pr merge -m` is a flag)
        # message arguments of git/gh are prose ($(...) inside them was evaluated above)
        if w in ("git", "gh"):
            kept, skip = [], False
            for a in rest:
                if skip:
                    skip = False
                    continue
                if a in MSG_FLAGS:
                    skip = True; continue
                if '=' in a and a.split('=', 1)[0] in MSG_FLAGS:
                    continue
                # a short cluster ending in the message flag takes the next word (`git commit -am msg`); one
                # with text after it holds the message itself (`-m"msg"`, `-am"msg"`, gh `-t"title"`)
                lead = re.match(r'-[A-Za-z]*?[' + ('m' if w == "git" else 'bt') + ']', a)
                if lead:
                    skip = lead.end() == len(a)
                    continue
                kept.append(a)
            rest = kept
        alltok = [args[0]] + rest
        # rule 7: publishing goes through f8-ship (Claude only; other clients are out of scope)
        # git/gh config from the environment can define aliases (GIT_CONFIG_*, GH_CONFIG_DIR) the Judge cannot see
        cfg_env = any(k in ("GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GH_CONFIG_DIR") or k.startswith("GIT_CONFIG_KEY_")
                      or k in ("GIT_CONFIG", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM") and v != "/dev/null"
                      for k, v in env.items())
        ro = self.is_ro(w, rest)
        if w == "tee":  # tee is read-only except for the files it writes
            writes += [a for a in rest if not a.startswith('-')]; ro = True
        if w == "sort":
            for k, a in enumerate(rest):
                if a in ('-o', '--output') and k + 1 < len(rest): writes.append(rest[k + 1])
                elif a.startswith(('-o', '--output=')) and len(a) > 2: writes.append(a.split('=', 1)[-1] if '=' in a else a[2:])

        # catastrophic: GitHub, publishing, recursive deletes, block devices, the guard itself, memory. Judged before
        # the f8-ship reroute, so `gh api -X DELETE repos/o/r` is repo-delete, not ship.
        self.catastrophic(w, rest, raw_rest, ctx, on_device, writes)
        if not self.client and w in ("git", "gh") and (cfg_env or self.publishes(w, raw_rest, cut, in_xargs, scut, tick, spread, xrepl)):
            self.deny("ship", R_SHIP)
        # rule 18: git that turns the pre-push scan off (every client; a Claude push was denied as ship above)
        if w == "git" and self.hooks_off(raw_rest, self.cfg_home or home_off or
                                         any(k.startswith("GIT_CONFIG") or k == "HOME" for k in env)):
            self.deny("scan-off", R_SCAN_OFF)
        # the variables these builtins set: printf -v NAME, read [-a NAME] NAME..., mapfile/readarray [ARRAY]
        if w in ("printf", "read", "mapfile", "readarray"):
            named, pos = getopt_words(raw_rest, {"printf": "v", "read": "adinNptu"}.get(w, "dnOsuCc"),
                                      {"printf": "v", "read": "a"}.get(w, ""))
            if any(scan_name(x) for x in named + ([] if w == "printf" else pos)):
                self.deny("scan-off", R_SCAN_OFF)

        # rule 2: broad kill
        if not ro:
            bases = [os.path.basename(t) for t in alltok]
            if {"pkill", "killall", "killall5"} & set(bases):
                self.deny("kill", R_KILL)
            if "kill" in bases:
                k = bases.index("kill")
                ka = alltok[k + 1:]
                if in_xargs or any(re.search(r'pgrep|pidof', a) for a in ka):
                    self.deny("kill", R_KILL)
                if '-1' in ka and not any(a.isdigit() for a in ka[ka.index('-1') + 1:]):
                    self.deny("kill", R_KILL)
                if '0' in ka or any(re.fullmatch(r'\$\{?(\w+)\}?', a) and re.fullmatch(r'\$\{?(\w+)\}?', a).group(1) in self.procvars for a in ka):
                    self.deny("kill", R_KILL)
            if w == "fuser" and any(re.fullmatch(r'-[a-zA-Z]*k[a-zA-Z]*', a) for a in rest):
                self.deny("kill", R_KILL)

        # rule 1: Stable package / display :1
        if w == "am" and rest[:1] == ["kill-all"]:
            self.deny("stable", R_STABLE)
        is_adb = w in ("adb", "scrcpy")
        runs_cmd = w in ("watch", "strace", "ltrace", "flock", "proot-distro", "parallel", "script", "unbuffer") or \
            (w == "find" and {"-exec", "-execdir", "-ok", "-okdir"} & set(rest))
        if not is_adb and runs_cmd:  # wrappers that run their argument as a command
            for k, t in enumerate(rest):
                if os.path.basename(t) in ("adb", "scrcpy", "f8-adb"):
                    self.command(rest[k:], dict(ctx), on_device, depth + 1)
                    break
        if w.startswith("f8desk") and {"stop", "restart", "kill"} & set(rest):
            self.deny("desktop-session", R_DISP)
        if not is_adb and not ro and any(STABLE.search(t) for t in alltok):
            ok = w in RO_ANDROID or (w == "pm" and rest[:1] and rest[0] in ("list", "path", "dump")) or \
                (w == "cmd" and rest[:1] == ["package"] and len(rest) > 1 and rest[1] in ("list", "path", "dump", "resolve-activity"))
            if not ok:
                self.deny("stable", R_STABLE)
        if (w in X11_GPU or w in X11_SESSION) and not on_device:
            disp = allv.get("DISPLAY")
            for k, a in enumerate(rest):
                if a in ("--display", "-display", "-d") and k + 1 < len(rest):
                    disp = rest[k + 1]
                elif a.startswith("--display="):
                    disp = a.split('=', 1)[1]
            if disp is None or re.fullmatch(r'[\w.-]*:1(\.\d+)?', disp):
                if w in X11_GPU:
                    self.deny("gpu-client", R_GPU)
                else:
                    self.deny("desktop-session", R_SESSION)
        if w == "termux-x11" and any(re.fullmatch(r':1(\.\d+)?', a) for a in rest):
            self.deny("display", R_DISP)

        # rule 3: adb lane
        if is_adb and not on_device:
            if any(P5037.search(t) for t in rest) or P5037.search(allv.get("ANDROID_ADB_SERVER_PORT", "")):
                self.deny("adb-port", R_ADB)
            port_ok = allv.get("ANDROID_ADB_SERVER_PORT") == "5038"
            for k, a in enumerate(rest):
                nxt = rest[k + 1] if k + 1 < len(rest) else ''
                if (a == '-P' and nxt == '5038') or a == '-P5038' or \
                   (a == '-L' and re.fullmatch(r'tcp:((localhost|127\.0\.0\.1):)?5038', nxt)):
                    port_ok = True
            if not port_ok:
                self.deny("adb-port", R_ADB)
            if w == "adb":
                k, sub = 0, None
                while k < len(rest):  # skip global options
                    if rest[k] in ('-P', '-s', '-L', '-H', '-t'):
                        k += 2
                    elif rest[k].startswith('-'):
                        k += 1
                    else:
                        sub = rest[k]; break
                if sub in ("shell", "exec-out"):
                    inner = rest[k + 1:]
                    while inner and inner[0].startswith('-'):
                        inner = inner[1:]
                    if inner:
                        self.evaluate(' '.join(inner), True, depth + 1)  # adb joins args; the device shell re-parses
                    elif self.client and not stdin_in:
                        self.deny("tty", R_TTY)
                elif sub not in (None, "logcat", "devices", "get-state", "get-serialno", "version") and \
                        any(STABLE.search(t) for t in rest):
                    self.deny("stable", R_STABLE)

        # rule 5: frozen evidence
        if w in ("cd", "pushd"):
            ctx["cd_seen"] = True
            tgt = rest[0] if rest else "~"
            rel = not tgt.startswith(('/', '~')) and '..' not in tgt
            ctx["cwd_frozen"] = fz(tgt) or (ctx["cwd_frozen"] and rel)
            ctx["cwd_live"] = bool(LIVE_DIR.search(GLOB.sub('', tgt))) or (ctx["cwd_live"] and rel)
            ctx["cwd"] = "" if tgt == "-" else resolve(tgt, ctx["cwd"])
            return
        if w == "popd":
            ctx["cwd"] = ""
        if w in ("mv", "rm", "rmdir") and any(EVID_PARENT.search(a) for a in rest):
            self.deny("frozen", R_FROZEN)
        mentions_frozen = any(fz(t) for t in alltok + writes)
        if mentions_frozen or frozen_ctx or ctx["cwd_frozen"]:
            if mentions_frozen:
                ctx["pipe_frozen"] = True
            if w in ("cp", "rsync"):
                d = self.dest(rest)
                if fz(d) or (ctx["cwd_frozen"] and not d.startswith(('/', '~'))):
                    self.deny("frozen", R_FROZEN)
            elif not ro:
                self.deny("frozen", R_FROZEN)
            if any(not t.startswith(('/dev/', '/tmp/')) for t in writes):
                self.deny("frozen", R_FROZEN)

        # rule 4: a positively identified write to a live artifact. Mentioning or running one is fine, and so is
        # running the repo's deploy scripts (deploy-proot-candidate.sh, ...): running a script is not a write form.
        if any(lv(t) or lv(resolve(t, ctx["cwd"])) for t in self.write_targets(w, rest) + writes):
            self.deny("live-direct", R_LIVE)
        if w in ("cp", "rsync", "install", "ln"):
            d = self.dest(rest)
            srcs = [os.path.basename(a.rstrip('/')) for a in rest if not a.startswith('-') and a != d]
            if LIVE_DIR.search(GLOB.sub('', resolve(d, ctx["cwd"]))) and any(LIVE_NAME.match(s) for s in srcs):
                self.deny("live-direct", R_LIVE)
        if any(pass_target(resolve(t, ctx["cwd"])) for t in self.write_targets(w, rest, True) + writes):
            self.deny("guard-pass", R_PASS)
        # rule 18: a positively identified write to the installed leak-scan tools
        if any(scan_tool(resolve(t, ctx["cwd"])) for t in self.write_targets(w, rest) + writes) or \
                scan_copy(w, rest, ctx["cwd"]):
            self.deny("scan-off", R_SCAN_OFF)
        # a tree copied, moved or linked to where it can become the pass directory (`cp -r /tmp/f8-redline
        # ~/.local/state/`, `rsync -a /tmp/x/ ~/.local/state/`), or an archive extracted at or above it: its
        # contents are not known
        if w in ("cp", "mv", "rsync", "ln"):
            dt = self.dest(rest)
            d = resolve(dt, ctx["cwd"])
            for a in rest:
                if a.startswith('-') or a == dt:
                    continue
                b = None if w == "rsync" and a.endswith('/') else posixpath.basename(a.rstrip('/'))
                if pass_tree(d, None if b in (None, '', '.', '..') else b):
                    self.deny("guard-pass", R_PASS)
        if w == "tar" and self.tar_extracts(rest) or w == "unzip":
            xd = self.opt_values(rest, "-C", "--directory") if w == "tar" else self.opt_values(rest, "-d")
            if any(pass_tree(resolve(x, ctx["cwd"]), None) for x in xd or ([ctx["cwd"]] if w == "tar" else [])):
                self.deny("guard-pass", R_PASS)
        # rule 16: only the user runs f8-allow (except --list/--help/-h). A run is f8-allow as the command word, a
        # $(…)/`…` there or a variable that names it, the script of an interpreter or launcher, or a path-like
        # f8-allow inside python -c/perl -e/node -e text. Naming it as an argument (which, grep, git add) is no run.
        run, var = None, re.fullmatch(r'\$\{?(\w+)\}?', head)
        k, text = self.script_of(w, rest)
        if os.path.basename(head) == "f8-allow" or any(allow_word(s) for s in self.substs(head)) or \
                var and var.group(1) in self.allowvars:
            run = rest
        elif k is not None and os.path.basename(rest[k]) == "f8-allow":
            run = rest[k + 1:]
        elif text is not None and w not in SHELLS and allow_word(text):
            run = []
        elif w in AWKS and any(awk_runs_allow(p) for p in awk_programs(rest)):
            run = []
        elif w == "find" or w in LAUNCHERS:  # find -exec CMD, watch CMD, flock LOCK CMD, ...
            for i, a in enumerate(rest):
                if os.path.basename(a) == "f8-allow" and (w != "find" or i and rest[i - 1] in FIND_RUN):
                    run = rest[i + 1:]
                    break
        if run is not None and run not in ALLOW_INFO:
            self.deny("guard-pass", R_PASS, hint=allow_hint(run))
        # a here-string fed to an interpreter is script text, like `python3 -c` text
        if interp(w) and any(allow_word(s) or pass_word(s, ctx["cwd"], self.tmpvars) for s in herestr):
            self.deny("guard-pass", R_PASS)
        # and so is what echo/printf pipes into an interpreter that reads its stdin (no script operand, or `-`)
        pt = ctx["pipe_text"] if ctx["piped_in"] else None
        if interp(w) and pt is not None and k is None and text is None and \
                (allow_word(pt) or pass_word(pt, ctx["cwd"], self.tmpvars)):
            self.deny("guard-pass", R_PASS)
        # and only f8-allow writes passes: a command that is not read-only must not name the pass directory or the
        # state directory as a whole; the other files there (the decision log) only take no positive write. A plain
        # sed `s|…|…|` script is pattern text, not a file operand.
        pats = self.sed_scripts(rest) if w == "sed" else []
        ro_state = w in STATE_RO and (w not in ("find", "xxd") or self.is_ro(w, rest))
        if any(pass_word(t, ctx["cwd"], self.tmpvars) for t in writes) or \
                not ro_state and any(pass_word(t, ctx["cwd"], self.tmpvars) for t in alltok if t not in pats):
            self.deny("guard-pass", R_PASS)
        if any(state_word(t, ctx["cwd"]) for t in writes + [t for t in self.state_writes(w, rest) if t not in pats]):
            self.deny("guard-pass", R_PASS)
        if w in SHELLS and (herestr or ctx["piped_in"]):  # what it may read from stdin, for extra_checks
            seg = ctx["pipe_seg"] if ctx["piped_in"] else None
            self.queue("stdin", (w, rest, herestr, seg), on_device, depth + 1, self.queued or queued,
                       sum(map(len, rest + herestr)))

    @staticmethod
    def sed_scripts(rest):
        """The script words of a sed command (`-e X`, `--expression=X`, else the first operand) that are one plain
        `s` command (see plain_subst)."""
        out, k, explicit, first = [], 0, False, None
        while k < len(rest):
            a = rest[k]
            if a in ("-e", "--expression", "-f", "--file"):
                explicit = True
                if a in ("-e", "--expression") and k + 1 < len(rest):
                    out.append(rest[k + 1])
                k += 2
            elif a.startswith(("--expression=", "--file=")):
                explicit = True
                if a.startswith("--expression="):
                    out.append(a[13:])
                k += 1
            elif a in ("-l", "--line-length"):
                k += 2
            elif a.startswith('-') and a != '-':
                k += 1
            else:
                if first is None:
                    first = a
                k += 1
        if not explicit and first is not None:
            out.append(first)
        return [s for s in out if plain_subst(s)]

    @staticmethod
    def script_of(w, rest, plus=False):
        """An interpreter's or `source`'s script: (index in rest of the script operand or None, inline text or None).
        plus: a shell's `+x`/`+o posix` is an option too (extra_checks only)."""
        if w in ("source", "."):
            return (0 if rest else None), None
        if w == "deno":  # `deno eval TEXT`; any other subcommand (run, test, ...) names a script
            if rest[:1] == ["eval"]:
                return None, ' '.join(rest[1:]) or None
            return (0 if rest else None), None
        if re.fullmatch(r'python[0-9.]*', w):
            inline, valued = "cm", "WX"
        elif w in SHELLS:
            inline, valued = "cs", "oO"
        elif w in INTERP:
            inline, valued = INTERP[w]
        else:
            return None, None
        k = 0
        while k < len(rest):
            a = rest[k]
            if a == "--":
                k += 1
                break
            if a == "-" or not a.startswith('-') and not (plus and w in SHELLS and a.startswith('+')):
                break
            if a.startswith("--"):
                n = INTERP_LONG.get(a.split('=', 1)[0], 0)
                if n == 2:
                    return None, a.split('=', 1)[1] if '=' in a else rest[k + 1] if k + 1 < len(rest) else None
                k += 2 if n == 1 and '=' not in a else 1
                continue
            for j, c in enumerate(a[1:], 1):
                if c in inline:
                    return None, a[j + 1:] or (rest[k + 1] if k + 1 < len(rest) else None)
                if c in valued:
                    k += 0 if a[j + 1:] else 1
                    break
            k += 1
        return (k, None) if k < len(rest) and rest[k] != "-" else (None, None)

    @staticmethod
    def opt_values(rest, short, long=None):
        """Values of an option: `-o v`, `-ov`, `--output v`, `--output=v`."""
        out = []
        for k, a in enumerate(rest):
            if a == short or a == long:
                if k + 1 < len(rest):
                    out.append(rest[k + 1])
            elif long and a.startswith(long + '='):
                out.append(a[len(long) + 1:])
            elif a.startswith(short) and not a.startswith("--") and len(a) > len(short):
                out.append(a[len(short):])
        return out

    @staticmethod
    def tar_extracts(rest):
        """tar -x, --extract, --get, a short cluster with x (`-xzf`) or an old-style first word with x (`xf`)."""
        return any(a in ("-x", "--extract", "--get") or re.fullmatch(r'-[A-Za-z]*x[A-Za-z]*', a) or
                   k == 0 and re.fullmatch(r'[A-Za-z]*x[A-Za-z]*', a) for k, a in enumerate(rest))

    @staticmethod
    def state_writes(w, rest):
        """Files a command positively writes or removes, for the decision log (wider than write_targets)."""
        out = Judge.write_targets(w, rest)
        pos = [a for a in rest if not a.startswith('-')]
        if w == "ln" or w in ("perl", "ruby") and any(re.match(r'^(-[a-zA-Z0-9]*i|--in-place)', a) for a in rest):
            out += pos
        if w == "tar":
            out += Judge.opt_values(rest, "-C", "--directory")
        if w == "unzip":
            out += Judge.opt_values(rest, "-d")
        if w == "curl":
            out += Judge.opt_values(rest, "-o", "--output")
        if w == "wget":
            out += Judge.opt_values(rest, "-O", "--output-document")
        return out

    @staticmethod
    def write_targets(w, rest, dest_only=False):
        """Files a command positively writes or removes (redirections are handled separately)."""
        pos = [a for a in rest if not a.startswith('-')]
        if w in ("cp", "rsync", "install", "ln"):
            return [Judge.dest(rest)]
        if w == "mv":
            return [Judge.dest(rest)] if dest_only else pos
        if w in ("tee", "touch", "truncate"):
            return pos
        if w == "sed" and not Judge.is_ro(w, rest) or w in ("awk", "gawk", "mawk") and not Judge.is_ro(w, rest):
            return pos
        if w == "dd":
            return [a[3:] for a in rest if a.startswith("of=")]
        if dest_only:
            return []
        if w in ("rm", "rmdir", "unlink", "shred", "chmod", "chown", "chgrp"):
            return pos
        if w == "find" and "-delete" in rest:
            return pos
        return []

    @staticmethod
    def config_words(rest):
        """`git config` (after git's own options): (options, operands). The form without a subcommand stops reading
        options at its first operand (git's PARSE_OPT_STOP_AT_NON_OPTION), so in `git config core.hooksPath --comment
        x` the words after the key are its value; with a subcommand (get, set, unset…) options may come anywhere."""
        k = 0
        while k < len(rest) and rest[k].startswith('-'):
            k += 2 if rest[k] in GIT_VALUED else 1
        opts, pos, k = [], [], k + 1
        while k < len(rest):
            a = rest[k]
            if pos and pos[0] not in CONFIG_SUBCMDS or not a.startswith('-'):
                pos.append(a)
            else:
                opts.append(a)
                k += 2 if config_valued(a) else 1
                continue
            k += 1
        return opts, pos

    @staticmethod
    def options(rest, valued):
        """The option words, without the values of options in `valued` (`--repo -n` is a repository named -n)."""
        out, k = [], 0
        while k < len(rest):
            if rest[k].startswith('-'):
                out.append(rest[k])
                k += 2 if rest[k] in valued else 1
            else:
                k += 1
        return out

    @staticmethod
    def positional(rest, valued):
        pos, k = [], 0
        while k < len(rest):
            if rest[k].startswith('-'):
                k += 2 if rest[k] in valued else 1
                continue
            pos.append(rest[k])
            k += 1
        return pos

    def catastrophic(self, w, rest, raw_rest, ctx, on_device, writes):
        helped = any(a in ("--help", "-h", "--version") for a in raw_rest)
        if w == "gh" and not helped:
            pos = self.positional(raw_rest, GH_VALUED)
            if pos[:2] == ["repo", "delete"]:
                self.deny("repo-delete", R_REPO_DEL)
            if pos[:1] == ["api"] and len(pos) > 1:
                ep = pos[1]
                for pre in ("https://api.github.com/", "/"):
                    if ep.startswith(pre):
                        ep = ep[len(pre):]
                segs = ep.rstrip('/').split('/')
                if len(segs) == 3 and segs[0] == "repos" and all(segs):
                    method = (self.gh_method(raw_rest) or "").upper()
                    if method == "DELETE":
                        self.deny("repo-delete", R_REPO_DEL)
                    if method == "PATCH" and any(f in ("private=false", "visibility=public")
                                                 for f in self.gh_fields(raw_rest)):
                        self.deny("make-public", R_PUBLIC)
            pub = any(a in ("--public", "--public=true") for a in raw_rest)
            if pos[:2] == ["repo", "create"] and pub or pos[:2] == ["gist", "create"] and (pub or "-p" in raw_rest):
                self.deny("make-public", R_PUBLIC)
            if pos[:2] == ["repo", "edit"] and any(a == "--visibility=public" or a == "--visibility" and
                                                   raw_rest[k + 1:k + 2] == ["public"] for k, a in enumerate(raw_rest)):
                self.deny("make-public", R_PUBLIC)
            if pos[:2] == ["pr", "create"]:
                for k, a in enumerate(raw_rest):
                    v = raw_rest[k + 1] if a in ("-R", "--repo") and k + 1 < len(raw_rest) else \
                        a[7:] if a.startswith("--repo=") else a[2:] if a.startswith("-R") and len(a) > 2 else None
                    if v is None:
                        continue
                    v = v.lower()
                    for pre in ("https://", "http://", "github.com/"):
                        if v.startswith(pre):
                            v = v[len(pre):]
                    v = v.rstrip('/')
                    if v.endswith(".git"):
                        v = v[:-4]
                    if v == "termux/termux-x11":
                        self.deny("make-public", R_PUBLIC)
        if w == "npm" and not helped and self.positional(raw_rest, ())[:1] == ["publish"] and "--dry-run" not in raw_rest:
            self.deny("make-public", R_PUBLIC)
        # recursive deletes of a root, and deletes of the guard
        cwd = ctx["cwd"]
        dels = []  # (target, recursive)
        if w == "rm":
            end, opts = False, []
            for a in rest:
                if not end and a == "--":
                    end = True
                elif not end and a.startswith('-') and a != '-':
                    opts.append(a)
                else:
                    dels.append([a, False])
            rec = any(a == "--recursive" or re.fullmatch(r'-[A-Za-z]*[rR][A-Za-z]*', a) for a in opts)
            for x in dels:
                x[1] = rec
        elif w in ("rmdir", "unlink"):
            dels = [[a, False] for a in rest if not a.startswith('-')]
        elif w == "find" and "-delete" in rest and not FIND_TESTS & set(rest):  # a filtered find is a targeted delete
            k = 0
            while k < len(rest) and rest[k] in ("-H", "-L", "-P"):
                k += 1
            while k < len(rest) and not rest[k].startswith(('-', '(', '!')):
                dels.append([rest[k], True]); k += 1
        elif w == "rsync" and any(a == "--del" or a.startswith("--delete") for a in rest):
            dels = [[self.dest(rest), True]]
        for t, rec in dels:
            p = resolve(t, cwd)
            if rec and del_root(p):
                self.deny("delete-root", R_DEL_ROOT)
            if guard_target(p, rec):
                self.deny("guard-delete", R_GUARD)
            if rec and state_target(p):
                self.deny("guard-delete", R_GUARD_STATE, zh=ZH_GUARD_STATE)
        if w == "mv":
            d = self.dest(rest)
            for a in rest:
                if not a.startswith('-') and a != d and guard_target(resolve(a, cwd), True):
                    self.deny("guard-delete", R_GUARD)
                if not a.startswith('-') and a != d and state_target(resolve(a, cwd)):
                    self.deny("guard-delete", R_GUARD_STATE, zh=ZH_GUARD_STATE)
        dsts = writes + ([self.dest(rest)] if w == "cp" else [])  # cp, cat/tee/echo > onto a disk
        if ((w.startswith("mkfs") or w in DISK_TOOLS) and not helped) or \
                w == "dd" and any(a.startswith("of=") and block_dev(a[3:]) for a in rest) or \
                any(r.startswith("/dev/") and r[5:].startswith(RAW_DEV) for r in (resolve(t, cwd) for t in dsts)):
            self.deny("disk-device", R_DISK)
        # an external agent CLI on low memory
        if not on_device and not helped:
            p0 = [self.subcommand(rest, ("exec",) if w == "codex" else ("chat",))]
            ext = (w == "hermes" and p0 == ["chat"] or w == "codex" and p0 == ["exec"]
                   or w == "agy" and any(a in ("-p", "--prompt") or a.startswith("--prompt=") for a in rest)
                   or w == "claude" and any(a in ("-p", "--print") for a in rest))
            if ext:
                kb = mem_kb()
                if kb is not None:
                    v = os.environ.get("F8_REDLINE_EXT_MIN_MB", "")
                    mb = int(v) if v.isascii() and v.isdigit() and len(v) <= 9 else EXT_MIN_MB
                    if kb < mb * 1024:
                        self.deny("mem-external", f"MemAvailable {kb // 1024} MB < {mb} MB: an external agent CLI "
                                  "(about 2.6 GB at cold start) now could get all of Termux killed by lmkd.",
                                  zh=ZH["mem-external"][1].format(mb=kb // 1024, thr=mb))

    @staticmethod
    def gh_method(rest):
        method = None
        for k, a in enumerate(rest):
            nxt = rest[k + 1] if k + 1 < len(rest) else ""
            if a == "--method": method = nxt
            elif a.startswith("--method="): method = a[9:]
            elif a.startswith('-') and not a.startswith('--'):
                for i, c in enumerate(a[1:], 1):  # pflag short cluster: -X DELETE, -XDELETE, -X=DELETE, -iXDELETE
                    if c == "X":
                        att = a[i + 1:]
                        method = (att[1:] if att.startswith('=') else att) if att else nxt
                        break
                    if c in "fFRHqtpA":
                        break
        return method

    @staticmethod
    def gh_fields(rest):
        """The -f/-F/--field/--raw-field values of a gh api call (pflag clusters read like gh_method)."""
        out = []
        for k, a in enumerate(rest):
            nxt = rest[k + 1] if k + 1 < len(rest) else ""
            if a in ("--field", "--raw-field"):
                out.append(nxt)
            elif a.startswith(("--field=", "--raw-field=")):
                out.append(a.split('=', 1)[1])
            elif a.startswith('-') and not a.startswith('--'):
                for i, c in enumerate(a[1:], 1):
                    if c in "fF":
                        att = a[i + 1:]
                        out.append((att[1:] if att.startswith('=') else att) if att else nxt)
                        break
                    if c in "XRHqtpA":
                        break
        return out

    @staticmethod
    def subcommand(rest, subs):
        """The first word that is not an option or an option's value; a word in `subs` is never taken as a value."""
        k = 0
        while k < len(rest):
            a = rest[k]
            if not a.startswith('-'):
                return a
            k += 2 if '=' not in a and k + 1 < len(rest) and not rest[k + 1].startswith('-') and \
                rest[k + 1] not in subs else 1
        return None

    @staticmethod
    def dest(rest):
        for k, a in enumerate(rest):
            if a in ('-t', '--target-directory') and k + 1 < len(rest):
                return rest[k + 1]
            if a.startswith('--target-directory='):
                return a.split('=', 1)[1]
        pos = [a for a in rest if not a.startswith('-')]
        return pos[-1] if pos else ''

    @staticmethod
    def hooks_off(rest, git_env):
        """git that turns the pre-push hook off: core.hooksPath set inline or by `git config`, or a push (not a dry
        run, not to a local path) with --no-verify (or a prefix git accepts for it) or with HOME or a GIT_CONFIG*
        variable (GIT_CONFIG_GLOBAL=/dev/null or another HOME drops the global core.hooksPath, so unlike rule 7 no
        value is exempt). `git config --remove-section core` / `--rename-section core x` drop it too."""
        opts = Judge.options(rest, GIT_VALUED)
        if any(a in ("--help", "-h") for a in opts):
            return False
        low = [''.join(c.lower() if 'A' <= c <= 'Z' else c for c in a) for a in rest]
        key = "core.hookspath"
        if any(a.startswith(("-c" + key, "--config-env=" + key)) or a in ("-c", "--config-env")
               and k + 1 < len(low) and low[k + 1].startswith(key) for k, a in enumerate(low)):
            return True
        pos = Judge.positional(rest, GIT_VALUED)
        if pos[:1] == ["config"]:
            copts, cpos = Judge.config_words(rest)
            lo = [''.join(c.lower() if 'A' <= c <= 'Z' else c for c in a) for a in copts]
            lp = [''.join(c.lower() if 'A' <= c <= 'Z' else c for c in a) for a in cpos]
            if (cpos[:1] in (["remove-section"], ["rename-section"]) or
                    any(len(a) > 4 and ("--remove-section".startswith(a) or "--rename-section".startswith(a))
                        for a in lo)) and "core" in lp:
                return True
            reading = cpos[:1] in (["get"], ["list"]) or any(a.startswith("--get") or a in ("--list", "-l") for a in lo)
            # `git config core.hooksPath` alone prints it: a write has a value, a set/unset word or --unset*. The key
            # is matched in any operand: the value of an option this guard does not know must not hide it
            return not reading and key in lp and (len(cpos) > 1 or any(a.startswith("--unset") for a in lo))
        if pos[:1] != ["push"] or len(pos) > 1 and pos[1].startswith(("/", "./", "../", "file://")):
            return False
        if any(a == "--dry-run" or re.fullmatch(r'-[A-Za-mp-z]*n[A-Za-z]*', a) for a in opts):
            return False
        return git_env or any(a.startswith("--no-veri") and "--no-verify".startswith(a) for a in opts)

    @staticmethod
    def publishes(w, rest, opaque=False, xargs=False, scut=False, tick=False, spread=(), xrepl=""):
        """git push (not --dry-run/-n/--help), gh pr merge, or a gh api call that writes. scut: the last word was cut by an
        unquoted $(…); tick: by an opening backtick; spread: the words an expansion inside them split into more. Each
        adds words the shell sees and this reading does not. xrepl: the replace string of `xargs -I`."""
        pos, at, k = [], [], 0  # positional words and where they stand, skipping the values of options that take one
        valued = GIT_VALUED if w == "git" else GH_VALUED
        while k < len(rest):
            a = rest[k]
            if a.startswith('-'):
                k += 2 if a in valued else 1
                continue
            pos.append(a); at.append(k)
            k += 1
        if any(a in ("--help", "-h") for a in Judge.options(rest, valued)):
            return False
        # the subcommand word cut (`git pu$(echo sh)`) or split by an expansion (`gh pr mer$x`). A backtick leaves no
        # mark on the word before it, glued or not (`gh pr mer\`echo ge\``, `gh pr view \`…\``): there, only a last word
        # that could still grow into a publishing subcommand counts
        sub = 1 if w == "git" else 2
        if scut and len(pos) <= sub and pos[:1] != ["api"] or spread and any(len(a.split()) != 1 for a in pos[:sub]):
            return True
        if tick and len(pos) <= sub:
            if w == "git" or len(pos) < 2:
                grow = ("push", "config") if w == "git" else ("pr", "repo", "alias", "api")
                if not pos or any(x.startswith(pos[0]) for x in grow):
                    return True
            elif pos[0] == "alias" or pos[0] == "pr" and "merge".startswith(pos[1]) \
                    or pos[0] == "repo" and any(x.startswith(pos[1]) for x in ("create", "edit", "sync")):
                return True
        if w == "git":
            if (opaque or xargs) and not pos:  # xargs or a backtick supplies the subcommand
                return True
            low = [''.join(c.lower() if 'A' <= c <= 'Z' else c for c in a) for a in rest]
            # an alias can stand for push: -c alias.x=push, --config-env=alias.x=V, git config alias.x push
            inline = any(a.startswith(("-calias.", "--config-env=alias.")) or a in ("-c", "--config-env")
                         and k + 1 < len(low) and low[k + 1].startswith("alias.") for k, a in enumerate(low))
            reading = pos[1:2] in (["get"], ["list"]) or any(a.startswith("--get") or a in ("--list", "-l") for a in low)
            if inline or pos[:1] == ["config"] and not reading and any(a.startswith("alias.") for a in low):
                return True
            if not pos or pos[0] != "push":
                return False
            if len(pos) > 1 and pos[1].startswith(("/", "./", "../", "file://")):  # a local path publishes nothing
                return False
            # -n in a short cluster, but not after -o, whose value the rest of the cluster is (-on is -o n)
            return not any(a == "--dry-run" or re.fullmatch(r'-[A-Za-mp-z]*n[A-Za-z]*', a)
                           for a in Judge.options(rest, valued))
        # xargs -I with the replace string inside the endpoint only, after its first character: a read stays a read
        xread = bool(xrepl) and len(pos) > 1 and sum(xrepl in a for a in rest) == 1 and xrepl in pos[1][1:] \
            and not pos[1].startswith(xrepl)
        if (opaque or xargs) and (not pos or pos[0] == "alias" or pos[0] == "api" and xargs and not xread  # words added unseen
                                  or pos[0] == "pr" and (len(pos) < 2 or pos[1] == "merge")
                                  or pos[0] == "repo" and (len(pos) < 2 or pos[1] in ("create", "edit", "sync"))):
            return True
        if pos[:2] == ["pr", "merge"]:  # only `pr merge [<pr>] --disable-auto [-R x]` stops an auto-merge without merging
            k, other = 0, []
            while k < len(rest):
                if rest[k] in ("-R", "--repo"):
                    k += 2
                    continue
                if not rest[k].startswith("--repo="):
                    other.append(rest[k])
                k += 1
            for t in ("pr", "merge", "--disable-auto"):
                if t in other:
                    other.remove(t)
                else:
                    return True
            return not (len(other) <= 1 and not any(a.startswith('-') for a in other))
        if pos[:2] == ["repo", "edit"]:
            return any(a == "--default-branch" or a.startswith("--default-branch=") for a in rest)
        if pos[:2] == ["repo", "create"]:
            return any(a == "--push" or a.startswith("--push=") for a in rest)
        if pos[:2] in (["alias", "set"], ["alias", "import"]):  # an alias can hide `pr merge`
            return True
        if pos[:2] == ["repo", "sync"]:  # with a destination it updates a remote branch
            return len(pos) > 2
        if not pos or pos[0] != "api":
            return False
        method, fields, raw_input = None, [], False
        for k, a in enumerate(rest):
            nxt = rest[k + 1] if k + 1 < len(rest) else ""
            if a == "--method": method = nxt
            elif a.startswith("--method="): method = a[9:]
            elif a in ("--field", "--raw-field"): fields.append(nxt)
            elif a.startswith(("--field=", "--raw-field=")): fields.append(a.split('=', 1)[1])
            elif a == "--input" or a.startswith("--input="): raw_input = True
            elif a.startswith('-') and not a.startswith('--'):
                for i, c in enumerate(a[1:], 1):  # pflag short cluster: -X POST, -XPOST, -X=POST, -iXDELETE, -fq=x
                    if c in "XfF":
                        att = a[i + 1:]
                        v = (att[1:] if att.startswith('=') else att) if att else nxt
                        if c == "X": method = v
                        else: fields.append(v)
                        break
                    if c in "RHqtpA":  # other short options that take a value
                        break
        endpoint = pos[1] if len(pos) > 1 else ""
        gql = endpoint in ("graphql", "/graphql")
        # `pulls/1/merg$(echo e -X PUT)`, `repos/o/r -f d=$(echo x -X DELETE)`, `merg$x`: bash adds words this reading
        # does not see, read or not. Only after the endpoint, on a REST path that every method may write (not the
        # repository itself, not git/refs, never graphql), do the checks below go on: what hidden words can change there
        # is allowed anyway (a second endpoint is an error of gh's). A cut endpoint fails the path check itself. Before
        # the endpoint they can make it the value of an option and a later word the endpoint
        # (`--include$x repos/o/r/labels --include$x -t repos/o/r/pulls/1/merge`, x=' --jq').
        free = not gql and Judge.rest_governance(endpoint, "POST", False, set())
        late = lambda hid: all(k > at[1] for k, a in enumerate(rest) if hid(a))
        if (scut or tick or spread) and not (free and late(lambda a: a in spread)):
            return True
        if method is not None and method.upper() in ("GET", "HEAD"):
            return False
        if method is None and not fields and not raw_input:
            return False  # without -X, gh POSTs only when it has fields or --input
        if len(pos) > 2:  # gh api takes one endpoint: another positional is a word the shell split off
            return True
        if any("method-override" in ''.join(c.lower() if 'A' <= c <= 'Z' else c for c in a) for a in rest):
            return True  # X-HTTP-Method-Override would change the method judged below
        if opaque or xargs or raw_input and gql:
            return True
        # a brace expansion left unquoted adds words too, and `--jq '{name,color}'` reads the same here
        if any(BRACE.search(a) for a in rest) and not (free and late(BRACE.search)):
            return True
        if any(not FIELD_KEY.fullmatch(f.split('=', 1)[0]) for f in fields):  # a key shaped by the shell
            return True
        if gql:  # every document is walked, read or not: operationName and extra query fields cannot hide a mutation
            return not Judge.graphql_governance(fields)
        keys = {f.split('=', 1)[0] for f in fields}
        return not Judge.rest_governance(endpoint, (method or "POST").upper(), raw_input, keys)

    @staticmethod
    def rest_governance(endpoint, method, raw_input, keys):
        """True when the endpoint, written out literally, is on GOV_REPO / GOV_ROOT (with the method rules above)."""
        segs = (endpoint[1:] if endpoint.startswith('/') else endpoint).split('/')
        for t in segs:
            if t in ("{owner}", "{repo}"):  # gh fills these with names, which have no '/'
                continue
            if t in ("", ".", "..") or not re.fullmatch(r'[A-Za-z0-9_.-]+', t):
                return False

        def match(pat, ss):
            ps = pat.split('/') if pat else []
            if ps and ps[-1] == "**":
                return len(ss) >= len(ps) and all(p == "*" or p == x for p, x in zip(ps[:-1], ss))
            return len(ss) == len(ps) and all(p == "*" or p == x for p, x in zip(ps, ss))
        if len(segs) == 3 and segs[0] == "repos":
            return method == "PATCH" and not raw_input and "default_branch" not in keys
        if len(segs) >= 3 and segs[0] == "repos":
            if match("git/refs/heads/**", segs[3:]):
                return method == "DELETE" and not raw_input and not keys and segs[6:] not in (["main"], ["master"])
            return any(match(p, segs[3:]) for p in GOV_REPO)
        return any(match(p, segs) for p in GOV_ROOT)

    @staticmethod
    def graphql_governance(fields):
        """True when every query document is plain text whose mutations select only GOV_GQL fields at the top level.
        Not plain: @file, a backtick, gh placeholders ({owner}, :branch, ...), a brace expansion ({a,b}, {1..3}), or
        a $ not followed by a declared variable. Fragment spreads at the top of a mutation are refused."""
        docs = [f.split('=', 1)[1] for f in fields if f.startswith("query=")]
        if not docs:
            return False
        for d in docs:
            if d.startswith('@') or '`' in d or re.search(r'[{:](?:owner|repo|branch)(?![A-Za-z0-9_])', d) \
                    or re.search(r'\{[^{}\s]*(?:,|\.\.)[^{}\s]*\}', d):
                return False
            for m in re.finditer(r'\$', d):
                name = re.match(r'[A-Za-z_][A-Za-z0-9_]*', d[m.end():])
                if not name or not re.search(r'\$' + name.group(0) + r'\s*:', d):
                    return False
            toks = Judge.gql_tokens(d)
            if toks is None or not Judge.gql_mutations_ok(toks):
                return False
        return True

    @staticmethod
    def gql_tokens(d):
        """GraphQL lexer: names, punctuators and '...' (strings, numbers, commas, comments dropped); None on bad input."""
        out, k = [], 0
        while k < len(d):
            c = d[k]
            if c in " \t\n\r,\ufeff":
                k += 1
            elif c == '#':
                while k < len(d) and d[k] not in "\n\r":
                    k += 1
            elif d.startswith('"""', k):
                k += 3
                while not d.startswith('"""', k):
                    if k >= len(d):
                        return None
                    k += 4 if d.startswith('\\"""', k) else 1
                k += 3
            elif c == '"':
                k += 1
                while k < len(d) and d[k] != '"':
                    if d[k] in "\n\r":
                        return None
                    k += 2 if d[k] == '\\' else 1
                if k >= len(d):
                    return None
                k += 1
            elif d.startswith('...', k):
                out.append('...'); k += 3
            elif c in "{}()[]:=@!$|&":
                out.append(c); k += 1
            elif c == '_' or 'A' <= c <= 'Z' or 'a' <= c <= 'z':
                j = k
                while k < len(d) and (d[k] == '_' or 'A' <= d[k] <= 'Z' or 'a' <= d[k] <= 'z' or '0' <= d[k] <= '9'):
                    k += 1
                out.append(d[j:k])
            elif c == '-' or '0' <= c <= '9':
                k += 1
                while k < len(d) and (d[k] in "+-.eE" or '0' <= d[k] <= '9'):
                    k += 1
            else:
                return None
        return out

    @staticmethod
    def gql_mutations_ok(toks):
        """Walk the definitions; inside each mutation's top-level selection set every field must be in GOV_GQL."""
        def skip(i, o, c):  # toks[i] == o: index after the matching c, or None
            depth = 0
            while i < len(toks):
                depth += (toks[i] == o) - (toks[i] == c)
                i += 1
                if depth == 0:
                    return i
            return None

        def name(t):
            return t[:1] == '_' or t[:1].isascii() and t[:1].isalpha()
        # `mutation` only ever opens a definition: anywhere else it is a document glued by a brace expansion
        # ({{a},mutation{...}} becomes two query fields) and is refused
        starts = [k for k, t in enumerate(toks) if t == "mutation"]
        i = 0
        while i < len(toks):
            t = toks[i]
            if t == "mutation" and starts and starts[0] == i:
                starts.pop(0)
            if t == '{':
                i = skip(i, '{', '}')
            elif t in ("query", "subscription", "fragment", "mutation"):
                mut = t == "mutation"
                while i is not None and i < len(toks) and toks[i] != '{':
                    i = skip(i, '(', ')') if toks[i] == '(' else i + 1
                if i is None or i >= len(toks):
                    return False
                if not mut:
                    i = skip(i, '{', '}')
                    if i is None:
                        return False
                    continue
                i += 1
                while i < len(toks) and toks[i] != '}':
                    if not name(toks[i]):
                        return False
                    field = toks[i]; i += 1
                    if i < len(toks) and toks[i] == ':':
                        if i + 1 >= len(toks) or not name(toks[i + 1]):
                            return False
                        field = toks[i + 1]; i += 2
                    if field not in GOV_GQL:
                        return False
                    if i < len(toks) and toks[i] == '(':
                        i = skip(i, '(', ')')
                    while i is not None and i < len(toks) and toks[i] == '@':
                        i += 2
                        if i < len(toks) and toks[i] == '(':
                            i = skip(i, '(', ')')
                    if i is not None and i < len(toks) and toks[i] == '{':
                        i = skip(i, '{', '}')
                    if i is None:
                        return False
                if i >= len(toks):
                    return False
                i += 1
            else:
                return False
            if i is None:
                return False
        return not starts

    @staticmethod
    def is_ro(w, rest):
        if w in RO:
            return True
        if w == "sed":
            return not any(re.match(r'^(-[a-zA-Z0-9]*i|--in-place)', a) for a in rest)
        if w in ("awk", "gawk", "mawk"):
            return not any(a in ('-i', '--inplace') or a.startswith('-i') for a in rest)
        if w == "xxd":
            return not any(x.startswith('-r') for x in rest)
        if w == "find":
            return not ({"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls"} & set(rest))
        if w == "git":
            k = 0
            while k < len(rest) and rest[k].startswith('-'):
                k += 2 if rest[k] in ('-C', '-c') else 1
            return k < len(rest) and rest[k] in RO_GIT
        return False


def mem_kb():
    """MemAvailable in kB from /proc/meminfo (F8_MEMINFO overrides); None when it cannot be read."""
    try:
        with open(os.environ.get("F8_MEMINFO", "/proc/meminfo")) as f:
            return int(re.search(r'^MemAvailable:\s+(\d+)', f.read(), re.M).group(1))
    except Exception:
        return None


def bash_rules(j, judged):
    """Every rule for a shell command text."""
    shell = Judge.shell_text(judged)  # a python/perl/node/ruby here-doc body is not a shell command
    if pgrep_wait(shell):
        j.deny("pgrep-loop", R_PGREP)
    if regex_bomb(shell):
        j.deny("regex-bomb", R_REGEX)
    if "${F8_SHIP_SCAN=" in shell or "${F8_SHIP_SCAN:=" in shell:  # rule 18: an expansion that assigns it
        j.deny("scan-off", R_SCAN_OFF)
    j.root = judged
    j.evaluate(judged)
    j.heavy_direct()
    j.extra_checks()


def decide(d, client="", passes=None):
    """Judge one Claude-shaped hook input -> None (allow) or (rule id, reason, cmd_sha, word, zh sentence, hint)."""
    brace_left[:] = [BRACE_STEPS, BRACE_MADE]
    tool = d.get("tool_name") or ""
    ti = d.get("tool_input") or {}
    if not isinstance(ti, dict):
        return None
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        judged = str(ti.get("file_path") or ti.get("notebook_path") or "")
    elif tool in ("Bash", "Monitor", "mcp__terminal__run_in_terminal"):
        judged = str(ti.get("command") or "")
    elif tool == "F8Code":
        judged = str(ti.get("code") or "")
    else:
        judged = ""
    cwd = str(d.get("cwd") or "")
    tcwd = ti.get("cwd")  # the terminal tool opens its new tab here
    if tool == "mcp__terminal__run_in_terminal" and isinstance(tcwd, str) and tcwd.startswith('/'):
        cwd = tcwd
    j = Judge(passes, cmd_sha(client, tool if isinstance(tool, str) else "", cwd, judged))
    j.cwd0 = cwd
    j.client = client
    try:
        if tool in ("Agent", "Task", "Workflow"):
            kb = mem_kb()
            if kb is not None and kb < 1536000:
                j.deny("mem-floor", f"MemAvailable {kb // 1024} MB < 1500 MB; lmkd may kill all of Termux. Do not start "
                       "a subagent now: finish or stop other work and wait for memory to recover.")
        elif tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            if fz(judged):
                j.deny("frozen", R_FROZEN)
            if lv(judged):
                j.deny("live-direct", R_LIVE)
            if pass_target(resolve(judged, "")):
                j.deny("guard-pass", R_PASS)
            if scan_tool(resolve(judged, "")):
                j.deny("scan-off", R_SCAN_OFF)
            if guard_file(resolve(judged, cwd)) or settings_off(resolve(judged, cwd), tool, ti):
                j.deny("guard-delete", R_GUARD_EDIT, zh=ZH_GUARD_EDIT)
        elif tool in ("Bash", "Monitor", "mcp__terminal__run_in_terminal"):
            bash_rules(j, judged)
        elif tool == "F8Code":
            if CODE_SPAWN.search(judged):
                j.deny("code-tool", R_CODE)
            if CODE_WRITE.search(judged):
                for lit in CODE_STR.findall(judged):
                    p = _at(j.cwd0, lit[1:-1])
                    if fz(p):
                        j.deny("frozen", R_FROZEN)
                    if lv(p):
                        j.deny("live-direct", R_LIVE)
                    if pass_target(resolve(p, "")):
                        j.deny("guard-pass", R_PASS)
                    if scan_tool(resolve(p, "")):
                        j.deny("scan-off", R_SCAN_OFF)
        return None
    except Deny as e:
        return e.rid, e.r, j.sha, j.word, e.zh, e.hint
    except Exception as e:  # a bug in the guard must not silently allow
        den = ("internal-error", R_INTERNAL.format(type(e).__name__), j.sha, "", "", "")
        return None if j.passes.lift("internal-error", j.sha, "", den) else den


# ---------- other agents (--client): map their PreToolUse input onto Claude-shaped items ----------
# AGY tool names are not documented: hook every tool (matcher "*"), treat known readers as read-only and
# anything else carrying a path-like argument as a write.
AGY_READ = {"view_file", "view_file_outline", "view_code_item", "view_content_chunk", "list_dir", "list_directory",
            "list_resources", "grep_search", "find", "find_by_name", "codebase_search", "code_search",
            "internal_search", "read_url_content", "read_resource", "read_terminal", "read_notebook",
            "read_browser_page", "search_web", "command_status", "trajectory_search", "retrieve_memory",
            "retrieve_content", "tool_search", "lint_diff", "find_all_references", "directory_rules",
            "conversation_history", "knowledge_artifacts", "list_browser_pages", "capture_browser_screenshot",
            "browser_get_dom"}
AGY_SHELL = {"run_command", "shell_exec"}
AGY_AGENT = {"invoke_subagent", "browser_subagent"}
PATH_KEY = re.compile(r'(file|filename|path|dir|directory|destination|dest)$|^(source|target)$', re.I)  # TargetFile, relative_path, move Source
MCP_WRITE = re.compile(r'replace|insert|rename|delete|write|create|edit|move', re.I)


def _cmd(v):
    return " ".join(str(x) for x in v) if isinstance(v, list) else str(v or "")


def _at(cwd, p):
    p = str(p)
    return p if p.startswith(('/', '~')) or not cwd else posixpath.normpath(cwd.rstrip('/') + '/' + p)


def _bash(c, cwd):
    return {"tool_name": "Bash", "tool_input": {"command": c}, "cwd": cwd}


def _write(p, cwd):
    return {"tool_name": "Write", "tool_input": {"file_path": _at(cwd, p)}, "cwd": cwd}


def _path_writes(args, cwd, depth=0):
    """Path-like string arguments as writes; nested objects (MCP `Arguments`, also as a JSON string) too."""
    out = []
    for k, v in args.items():
        if isinstance(v, str) and v:
            if PATH_KEY.search(k):
                out.append(_write(v, cwd))
            elif v[:1] == '{' and depth < 8:
                try:
                    sub = json.loads(v)
                except Exception:
                    sub = None
                if isinstance(sub, dict):
                    out += _path_writes(sub, cwd, depth + 1)
        elif isinstance(v, dict) and depth < 8:
            out += _path_writes(v, cwd, depth + 1)
    return out


AGENT = {"tool_name": "Agent", "tool_input": {}}
# Code-running tools (Codex node_repl/cua_repl `js`, Hermes execute_code, AGY run_extension_code): the guard
# cannot follow code, so it refuses process spawning and checks string literals passed to file-writing APIs.
CODE_TOOL = re.compile(r'(^|[^a-z])repl([^a-z]|$)|__js$|javascript|execute_code|run_extension_code|execute_notebook', re.I)
CODE_SPAWN = re.compile(r'child_process|execSync|spawnSync|execFileSync|\bspawn\(|\bexecFile\(|\bfork\(|'
                        r'subprocess|os\.system|os\.popen|\bPopen\(|pty\.spawn|os\.exec[lv]')
CODE_WRITE = re.compile(r'writeFile|appendFile|createWriteStream|unlink|\brm(?:Sync)?\(|rmdir|rename|copyFile|'
                        r'\bcp(?:Sync)?\(|mkdir|truncate|symlink|chmod|chown|write_text|write_bytes|shutil\.|'
                        r'os\.remove|os\.replace|os\.makedirs|\bopen\([^)]*[\'"][rbt]*[wax+]')
CODE_STR = re.compile(r"'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"|`(?:[^`\\]|\\.)*`")


def _code(v, cwd):
    return {"tool_name": "F8Code", "tool_input": {"code": v}, "cwd": cwd}


def _code_of(ti):
    return "\n".join(str(v) for v in ti.values() if isinstance(v, str))


def to_claude(client, d):
    if client == "agy":
        tc = d.get("toolCall") or {}
        name, args = str(tc.get("name") or ""), tc.get("args") or {}
        ws = d.get("workspacePaths") or []
        cwd = str(d.get("cwd") or (ws[0] if isinstance(ws, list) and ws else ""))
        if not isinstance(args, dict):
            return []
        if name in AGY_SHELL:
            if "CommandLine" not in args:  # argument names are undocumented: judge every string as a command
                return [_bash(v, cwd) for v in args.values() if isinstance(v, str) and v]
            return [_bash(_cmd(args.get("CommandLine")), _at(cwd, args.get("Cwd") or ""))]
        if name == "send_command_input":
            return [_bash(v, cwd) for v in args.values() if isinstance(v, str) and v]
        if name in AGY_AGENT:
            return [AGENT]
        if CODE_TOOL.search(name):
            return [_code(_code_of(args), cwd)]
        if name in AGY_READ:
            return []
        return _path_writes(args, cwd)
    tn, ti, cwd = str(d.get("tool_name") or ""), d.get("tool_input") or {}, str(d.get("cwd") or "")
    if not isinstance(ti, dict):
        return []
    if client == "codex":
        if tn in ("Bash", "exec_command", "shell", "local_shell"):
            return [_bash(_cmd(ti.get("command")), _at(cwd, ti.get("workdir") or ""))]
        if tn == "apply_patch":
            patch = _cmd(ti.get("command") or ti.get("patch") or ti.get("input"))
            return [_write(m, cwd) for m in patch_paths(patch)]
        if tn in ("spawn_agent", "Agent"):
            return [AGENT]
        if tn.startswith("mcp__") and CODE_TOOL.search(tn):
            return [_code(_code_of(ti), cwd)]
        if tn.startswith("mcp__") and MCP_WRITE.search(tn):
            return _path_writes(ti, cwd)
    elif client == "hermes":
        if tn == "terminal":
            return [_bash(_cmd(ti.get("command")), _at(cwd, ti.get("workdir") or ""))]
        if tn in ("write_file", "patch"):
            paths = ([ti.get("path")] if ti.get("path") else []) + patch_paths(_cmd(ti.get("patch")))
            return [_write(p, cwd) for p in paths]
        if tn in ("process", "process_manage") and str(ti.get("action") or "") in ("write", "submit"):
            return [_bash(_cmd(ti.get("data")), cwd)]
        if tn == "delegate_task":
            return [AGENT]
        if tn == "execute_code" or (tn.startswith("mcp_") and CODE_TOOL.search(tn)):
            return [_code(_code_of(ti), cwd)]
        if tn.startswith("mcp_") and MCP_WRITE.search(tn):
            return _path_writes(ti, cwd)
    return []


def log_path():
    path = os.environ.get("F8_REDLINE_LOG")
    return home() + STATE_REL + "/decisions.jsonl" if path is None else path


def log(client, tool, rid, sha, word, decision, pname=None):
    """One decision-log line (never the command text); a failure to write changes nothing."""
    path = log_path()
    if not path:
        return
    rec = {"ts": int(time.time()), "client": client, "tool": tool, "id": rid,
           "class": "catastrophic" if rid in CATASTROPHIC else "reroute", "cmd_sha": sha, "word": word,
           "decision": decision}
    if pname is not None:
        rec["pass"] = pname
    # how the guard was run: "hook" from the configured hook commands, "direct" otherwise (ad-hoc test scripts);
    # a value that is not valid UTF-8 counts as unset, as in the Rust port
    via = os.environ.get("F8_REDLINE_VIA") or "direct"
    try:
        via.encode()
    except UnicodeEncodeError:
        via = "direct"
    rec["via"] = via
    try:
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, "a") as f:
            f.write(json.dumps(rec) + "\n")
    except Exception:
        pass


def tool_of(client, d):
    if not isinstance(d, dict):
        return ""
    if client == "agy":
        tc = d.get("toolCall")
        t = tc.get("name") if isinstance(tc, dict) else None
    else:
        t = d.get("tool_name")
    return t if isinstance(t, str) else ""


def tag(rid, sha):
    return (NO_RERUN if rid == "guard-pass" else NO_RETRY if rid in CATASTROPHIC else "") + f" [{rid} sha={sha}]"


def main():
    client = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--client" else ""
    if client and client not in ("codex", "hermes", "agy"):  # a typo in a hook config must not silently allow
        sha = cmd_sha("unknown", "", "", "")
        log("unknown", "", "unknown-client", sha, "", "deny")
        reason = render("unknown-client", R_CLIENT, sha)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
        print(reason, file=sys.stderr)
        sys.exit(2)
    try:
        d = json.load(sys.stdin)
        items = to_claude(client, d) if client else [d]
        if not client:
            d.get("tool_name")  # non-dict input fails here, as before
    except Exception:
        return  # nothing to judge
    passes, final = Passes(), None
    for it in items:
        final = decide(it, client, passes)
        if final:
            break
    cl, tool = client or "claude", tool_of(client, d)
    if not final:
        # One-time passes are used up first; one that cannot be removed (another call took it) lifts nothing.
        for name, den in passes.consume:
            try:
                os.unlink(os.path.join(allow_dir(), name))
            except Exception:
                final = den
                break
    if not final:  # allowed; the passes that let a deny through are logged
        for rid, name, sha, word in passes.used:
            log(cl, tool, rid, sha, word, "allow-by-pass", name)
        return
    rid, msg, sha, word, zh, hint = final
    log(cl, tool, rid, sha, word, "deny")
    reason = render(rid, msg, sha, zh, hint)
    if client == "agy":
        print(json.dumps({"decision": "deny", "reason": reason}))
    elif client == "hermes":  # Hermes blocks on exit 2
        print(json.dumps({"decision": "block", "reason": reason}))
        sys.exit(2)
    else:  # Claude; Codex takes the same shape
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
