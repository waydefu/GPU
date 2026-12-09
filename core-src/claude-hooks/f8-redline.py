#!/usr/bin/env python3
"""F8 redline guard (Claude Code PreToolUse hook).

Seatbelt against agent mistakes, not an adversary sandbox: it judges the literal command
text, not what a called script does. Sources: GPU加速 AGENTS.md,
.claude/rules/gpu-structure.md, mem:global/f8-workstation.

Design: shlex-tokenise (quotes, here-docs, comments handled), split into simple commands,
strip shell keywords / env assignments / wrappers, recurse into `bash -c`, `eval`,
`adb shell` and here-doc bodies, then judge each command by its real first word.
Protected targets may only be touched by read-only commands; everything else is deny/ask.
A deny anywhere beats an ask. Bad input -> allow (nothing to judge); internal error -> ask.
Tests: f8-redline.test.sh with f8-redline.cases.tsv.
"""
import bisect, json, os, posixpath, re, shlex, sys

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

R_STABLE = "Stable com.termux.x11 is never touched; only read-only queries (dumpsys/pidof/logcat/pm list|path) are allowed. Experiments use com.waydefu.x11gpu."
R_DISP = "Stable display :1 is not started, stopped or restarted from here (this session's default DISPLAY is :1). Experiments use DISPLAY=:3."
R_GPU = "Stable display :1 takes no GPU test clients (this session's default DISPLAY is :1). Pass DISPLAY=:3 for experiments, or DISPLAY= for a headless query."
R_SESSION = "This closes programs or ends the session on the daily desktop :1."
R_KILL = "no broad kill (pkill/killall/xargs kill/kill $(pgrep)/kill -1/fuser -k). Kill one exact pid and record pid+cmdline as construction."
R_ADB = "adb/scrcpy must name the 5038 server (adb -P 5038 ...); bare adb auto-starts 5037, and 5037 is never touched."
R_INSTALL = "adb install needs the experimental target and lane verified first (HANDOFF.md, f8-workstation)."
R_FROZEN = "evidence under gate-a-a1 is frozen: never rewritten, re-judged or re-run. Read-only commands only."
R_BIG = "a variable expands past 64 KiB; too large to judge, confirm manually."
R_TTY = "an interactive shell (no command given) lets later stdin writes bypass this check; pass the command with -c or as arguments."
R_CD = "this agent keeps the shell cwd across commands and its hook cannot see it: do not leave the shell inside frozen/live directories (end with `cd` back out, or use absolute paths)."
R_ENV = "this agent keeps shell variables across commands and its hook cannot see them later: do not put frozen/live paths in variables; write the path out in each command."
R_CLIENT = "unknown --client; expected codex, hermes or agy. The guard is not running: fix the hook config."
R_CODE = "code tools (JS/Python REPLs) must not start processes: the guard cannot read those commands. Run shell commands through the shell tool instead."
R_LIVE = "this may modify live proot-fast8/auto-shard/f8desk artifacts; needs explicit authorization."
R_SHIP = "publish through f8-ship (f8-ship push | pr | merge): it scans for leaks, refuses force pushes and the default branch, and records merges that need review. Direct git push, gh pr merge, gh repo create --push gh alias set and gh api writes outside the governance allow-list (repo settings, branch protection, rulesets, labels, issues, PR reviews and comments, Actions config) are blocked."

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


def pgrep_wait(cmd):
    return bool(PGREP_LOOP.search(cmd) and PGREP_F.search(cmd) and LOOP_DONE.search(cmd))


def regex_bomb(cmd):
    return bool(REGEX_TOOL.search(cmd)) and any(int(n) >= REGEX_LIMIT for m in REPEAT.finditer(cmd)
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
X11_SESSION = {"xkill", "xfce4-session-logout"}
SHELLS = {"bash", "sh", "zsh", "dash", "ash"}
GIT_VALUED = {"-C", "-c", "--attr-source", "--git-dir", "--work-tree", "--namespace", "--config-env", "-o", "--push-option", "--repo", "--receive-pack", "--exec"}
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
    pass


class Judge:
    def __init__(self):
        self.ask = None
        self.vars = {}
        self.procvars = set()
        self.seg_end = ""
        self.cwd0 = ""  # the session's cwd from the hook input; commands without a `cd` run there
        self.client = ""  # set for Codex/Hermes/AGY input (see to_claude)

    def deny(self, r):
        raise Deny(r)

    def want_ask(self, r):
        self.ask = self.ask or r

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
    def heredocs(text):
        """Split here-doc bodies out. Returns (main_text, [(heredoc_line, body)])."""
        lines, main, bodies, i = text.split('\n'), [], [], 0
        exact, loose = {}, {}  # line -> indices, built once: an unterminated `<<X` per line is linear, not quadratic
        for k, ln in enumerate(lines):
            exact.setdefault(ln, []).append(k)
            loose.setdefault(ln.strip(), []).append(k)  # `<<-`: lstrip('\t') then strip() == strip()
        while i < len(lines):
            line = lines[i]
            pos = Judge._heredoc_pos(line)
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
    def _heredoc_pos(line):
        sq = dq = False
        arith = 0
        i = 0
        while i < len(line):
            c = line[i]
            if c == '\\' and not sq:
                i += 2; continue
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
                    return i
            i += 1
        return None

    # ---------- evaluation ----------
    def evaluate(self, text, on_device=False, depth=0):
        if depth > 4 or not text.strip():
            return
        text = text.replace('\\\n', ' ')
        main, bodies = self.heredocs(text)
        main = self.strip_comments(main)
        # variables filled from a process listing, for `pids=$(pgrep x); kill $pids`
        for m in re.finditer(r'([A-Za-z_]\w*)=["\']?(\$\(|`)\s*(pgrep|pidof|ps)\b', main):
            self.procvars.add(m.group(1))
        toks = self.lex(main)
        # kill $(pgrep ...) / kill `ps ... | awk ...`
        active = False  # one pass: every open `kill` scan sees the same tokens up to the same separator
        for u in toks:
            if active and not (u in ('$', '`', '(') or u.startswith('$(')):
                if os.path.basename(u) in ('pgrep', 'pidof', 'ps') or re.search(r'\b(pgrep|pidof|ps)\b', u):
                    self.deny(R_KILL)
                if u and all(c in PUNCT for c in u) and u not in ('(', '`'):  # '' is an argument, not a separator
                    active = False
            if os.path.basename(u) == 'kill':
                active = True
        here = not on_device and self.cwd0
        ctx = {"cwd_frozen": bool(here and fz(self.cwd0)),
               "cwd_live": bool(here and LIVE_DIR.search(GLOB.sub('', self.cwd0))), "pipe_frozen": False, "pipe_live": False,
               "blk_frozen": 0, "blk_live": 0, "cd_seen": False, "piped_in": False}
        seg, piped = [], False
        for t in toks + [';']:
            if t and all(c in PUNCT for c in t) and not ('<' in t or '>' in t) or t in ('<(', '>('):
                ctx["piped_in"] = piped  # this segment's stdin comes from a pipe
                self.seg_end = t  # a word cut by a backtick continues with output not known before the shell runs
                self.command(seg, ctx, on_device, depth)
                seg = []
                core = t.replace('\n', '')
                if core in ('|', '|&'):
                    piped = True
                elif core == '' and piped:  # newline right after a pipe continues the pipeline
                    pass
                else:
                    piped = False
                    ctx["pipe_frozen"] = ctx["pipe_live"] = False
            else:
                seg.append(t)
        for hline, body in bodies:
            ptoks = self.lex(hline)
            words = [os.path.basename(w) for w in ptoks]
            if any(w in SHELLS | {"su", "eval"} for w in words):
                self.evaluate(body, on_device, depth + 1)
            elif "adb" in words and "shell" in ptoks:
                self.evaluate(body, True, depth + 1)
            if any(w in PATCHERS for w in words):
                self.patch_check(patch_paths(body), ctx)
        if depth == 0 and self.client == "hermes" and ctx["cd_seen"]:  # a one-off workdir does not move the session
            if ctx["cwd_frozen"]:
                self.deny(R_CD)
            if ctx["cwd_live"]:
                self.want_ask(R_CD)

    def var_check(self, values):
        """Hermes keeps shell variables between commands: a protected path stored now is used unseen later."""
        if self.client != "hermes":
            return
        for v in values:
            if fz(v):
                self.deny(R_ENV)
            if lv(v) or LIVE_DIR.search(GLOB.sub('', v)):
                self.want_ask(R_ENV)

    def patch_check(self, paths, ctx):
        for p in paths:
            rel = not p.startswith(('/', '~'))
            if fz(p) or (ctx["cwd_frozen"] and rel):
                self.deny(R_FROZEN)
            if lv(p) or (ctx["cwd_live"] and rel):
                self.want_ask(R_LIVE)

    def expand(self, toks):
        def val(m):
            name, dflt = m.group(1), m.group(2)
            return self.vars.get(name, dflt if dflt is not None else m.group(0))
        ref = r'\$\{(\w+)(?::?-([^}]*))?\}|\$(\w+)'
        sub = lambda t: re.sub(ref, lambda m: val(m) if m.group(1) else self.vars.get(m.group(3), m.group(0)), t)
        out = []
        for t in toks:
            if len(sub(t)) > 65536:  # `A=$A$A` repeated doubles each time; stop before memory runs out
                self.want_ask(R_BIG)
                out.append(t)
                continue
            if re.fullmatch(ref, t):
                v = sub(t)
                out.extend(v.split() if v != t else [t])
                continue
            out.append(sub(t))
        return out

    def command(self, toks, ctx, on_device, depth):
        if not toks:
            return
        cut = '`' in self.seg_end  # read before the substitutions below evaluate (and reset it)
        for t in toks:  # $(...) / `...` inside quoted tokens still run
            for inner in self.substs(t):
                self.evaluate(inner, on_device, depth + 1)
        raw0 = toks[0]
        frozen_ctx = ctx["pipe_frozen"] or ctx["blk_frozen"] > 0
        live_ctx = ctx["pipe_live"] or ctx["blk_live"] > 0
        if raw0 in BLOCK_OPEN or raw0 in SKIP_SEG:
            if frozen_ctx or (raw0 in SKIP_SEG and any(fz(t) for t in toks)): ctx["blk_frozen"] += 1
            if live_ctx or (raw0 in SKIP_SEG and any(lv(t) for t in toks)): ctx["blk_live"] += 1
        if raw0 in BLOCK_CLOSE:
            ctx["blk_frozen"] = max(0, ctx["blk_frozen"] - 1)
            ctx["blk_live"] = max(0, ctx["blk_live"] - 1)
        toks = self.expand(toks)
        # redirections
        args, writes = [], []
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
                if '>' in t and not tgt.isdigit() and tgt != '-':  # `>&2`/`>&-` are dups, `>& f` writes f
                    writes.append(tgt)
                i += 2
                continue
            args.append(t)
            i += 1
        # a redirect writes even with no command word or an early-return one (`> f`, `X=1 > f`, `export X=1 > f`)
        if any(not t.startswith(('/dev/', '/tmp/')) for t in writes):
            if any(fz(t) for t in writes) or frozen_ctx or ctx["cwd_frozen"]:
                self.deny(R_FROZEN)
            if any(lv(t) for t in writes) or live_ctx or ctx["cwd_live"]:
                self.want_ask(R_LIVE)
        # keywords, assignments, wrappers
        env, in_xargs = {}, False
        while args:
            a, b = args[0], os.path.basename(args[0])
            if a in KEYWORDS:
                args = args[1:]
            elif a in SKIP_SEG:
                return
            elif re.match(r'^[A-Za-z_]\w*=', a):
                k, v = a.split('=', 1); env[k] = v; args = args[1:]
                if not args:  # a bare assignment sets a shell variable; a prefix one is per-command only
                    self.vars.update({k: v for k, v in env.items() if v not in ('$', '`')})  # `x=$(...)` is split by the lexer
                    self.var_check(env.values())
            elif b in ("export", "local", "declare", "readonly", "typeset"):
                for x in args[1:]:
                    if re.match(r'^[A-Za-z_]\w*=', x):
                        k, v = x.split('=', 1); self.vars[k] = v
                        self.var_check([v])
                return
            elif b == "unset":
                return
            elif b in ("command", "exec", "nohup", "time", "f8-heavy", "f8-shot", "builtin"):
                args = args[1:]
            elif b == "rtk":
                args = args[2:] if len(args) > 1 and args[1] == "bypass" else args[1:]
            elif b in ("env", "sudo", "nice", "stdbuf", "setsid", "ionice", "chrt", "taskset"):
                args = args[1:]
                while args and args[0].startswith('-'):
                    o = args[0]
                    if b == "env" and (o in ("-S", "--split-string") or o.startswith(("--split-string=", "-S"))):
                        head = o.split('=', 1)[1] if o.startswith("--split-string=") else o[2:] if o.startswith("-S") else ""
                        return self.evaluate(' '.join(([head] if head else []) + args[1:]), on_device, depth + 1)
                    args = args[2:] if o in ('-u', '-n', '-g', '-c', '-C', '-p') else args[1:]
            elif b == "timeout":
                args = args[1:]
                while args and args[0].startswith('-'):
                    args = args[2:] if args[0] in ('-k', '-s') else args[1:]
                args = args[1:]  # duration
            elif b == "xargs":
                in_xargs, args = True, args[1:]
                while args and args[0].startswith('-'):
                    args = args[2:] if args[0] in ('-n', '-I', '-P', '-L', '-d', '-s', '-a', '-E') else args[1:]
            elif b == "eval":
                return self.evaluate(' '.join(args[1:]), on_device, depth + 1)
            elif b in SHELLS | {"su"}:
                for k, o in enumerate(args[1:], 1):
                    if re.fullmatch(r'-[a-z]*c[a-z]*', o) and k + 1 < len(args):
                        return self.evaluate(args[k + 1], on_device, depth + 1)
                break
            else:
                break
        if not args:
            return
        w, rest = os.path.basename(args[0]), args[1:]
        allv = {**self.vars, **env}
        if w in PATCHERS:
            self.patch_check(patch_paths('\n'.join(rest)), ctx)
        if self.client and w in SHELLS | {"su"} and not stdin_in and not [a for a in rest if not a.startswith('-')] \
                and not any(a in ('--version', '--help') for a in rest):
            self.want_ask(R_TTY)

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
                kept.append(a)
            rest = kept
        alltok = [args[0]] + rest
        # rule 7: publishing goes through f8-ship (Claude only; other clients are out of scope)
        # git/gh config from the environment can define aliases (GIT_CONFIG_*, GH_CONFIG_DIR) the Judge cannot see
        cfg_env = any(k in ("GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GH_CONFIG_DIR") or k.startswith("GIT_CONFIG_KEY_")
                      or k in ("GIT_CONFIG", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM") and v != "/dev/null"
                      for k, v in env.items())
        if not self.client and w in ("git", "gh") and (cfg_env or self.publishes(w, raw_rest, cut, in_xargs)):
            self.deny(R_SHIP)
        ro = self.is_ro(w, rest)
        if w == "tee":  # tee is read-only except for the files it writes
            writes += [a for a in rest if not a.startswith('-')]; ro = True
        if w == "sort":
            for k, a in enumerate(rest):
                if a in ('-o', '--output') and k + 1 < len(rest): writes.append(rest[k + 1])
                elif a.startswith(('-o', '--output=')) and len(a) > 2: writes.append(a.split('=', 1)[-1] if '=' in a else a[2:])

        # rule 2: broad kill
        if not ro:
            bases = [os.path.basename(t) for t in alltok]
            if {"pkill", "killall", "killall5"} & set(bases):
                self.deny(R_KILL)
            if "kill" in bases:
                k = bases.index("kill")
                ka = alltok[k + 1:]
                if in_xargs or any(re.search(r'pgrep|pidof', a) for a in ka):
                    self.deny(R_KILL)
                if '-1' in ka and not any(a.isdigit() for a in ka[ka.index('-1') + 1:]):
                    self.deny(R_KILL)
                if '0' in ka or any(re.fullmatch(r'\$\{?(\w+)\}?', a) and re.fullmatch(r'\$\{?(\w+)\}?', a).group(1) in self.procvars for a in ka):
                    self.deny(R_KILL)
            if w == "fuser" and any(re.fullmatch(r'-[a-zA-Z]*k[a-zA-Z]*', a) for a in rest):
                self.deny(R_KILL)

        # rule 1: Stable package / display :1
        if w == "am" and rest[:1] == ["kill-all"]:
            self.deny(R_STABLE)
        is_adb = w in ("adb", "scrcpy")
        runs_cmd = w in ("watch", "strace", "ltrace", "flock", "proot-distro", "parallel", "script", "unbuffer") or \
            (w == "find" and {"-exec", "-execdir", "-ok", "-okdir"} & set(rest))
        if not is_adb and runs_cmd:  # wrappers that run their argument as a command
            for k, t in enumerate(rest):
                if os.path.basename(t) in ("adb", "scrcpy"):
                    self.command(rest[k:], dict(ctx), on_device, depth + 1)
                    break
        if on_device and (w == "pm" and rest[:1] == ["install"] or w == "cmd" and rest[:2] == ["package", "install"]):
            self.want_ask(R_INSTALL)
        if w.startswith("f8desk") and {"stop", "restart", "kill"} & set(rest):
            self.want_ask(R_DISP)
        if not is_adb and not ro and any(STABLE.search(t) for t in alltok):
            ok = w in RO_ANDROID or (w == "pm" and rest[:1] and rest[0] in ("list", "path", "dump")) or \
                (w == "cmd" and rest[:1] == ["package"] and len(rest) > 1 and rest[1] in ("list", "path", "dump", "resolve-activity"))
            if not ok:
                self.deny(R_STABLE)
        if (w in X11_GPU or w in X11_SESSION) and not on_device:
            disp = allv.get("DISPLAY")
            for k, a in enumerate(rest):
                if a in ("--display", "-display", "-d") and k + 1 < len(rest):
                    disp = rest[k + 1]
                elif a.startswith("--display="):
                    disp = a.split('=', 1)[1]
            if disp is None or re.fullmatch(r'[\w.-]*:1(\.\d+)?', disp):
                if w in X11_GPU:
                    self.deny(R_GPU)
                else:
                    self.want_ask(R_SESSION)
        if w == "termux-x11" and any(re.fullmatch(r':1(\.\d+)?', a) for a in rest):
            self.deny(R_DISP)

        # rule 3: adb lane
        if is_adb and not on_device:
            if any(P5037.search(t) for t in rest) or P5037.search(allv.get("ANDROID_ADB_SERVER_PORT", "")):
                self.deny(R_ADB)
            port_ok = allv.get("ANDROID_ADB_SERVER_PORT") == "5038"
            for k, a in enumerate(rest):
                nxt = rest[k + 1] if k + 1 < len(rest) else ''
                if (a == '-P' and nxt == '5038') or a == '-P5038' or \
                   (a == '-L' and re.fullmatch(r'tcp:((localhost|127\.0\.0\.1):)?5038', nxt)):
                    port_ok = True
            if not port_ok:
                self.deny(R_ADB)
            if w == "adb":
                k, sub = 0, None
                while k < len(rest):  # skip global options
                    if rest[k] in ('-P', '-s', '-L', '-H', '-t'):
                        k += 2
                    elif rest[k].startswith('-'):
                        k += 1
                    else:
                        sub = rest[k]; break
                if sub in ("install", "install-multiple", "install-multi-package"):
                    self.want_ask(R_INSTALL)
                if sub in ("shell", "exec-out"):
                    inner = rest[k + 1:]
                    while inner and inner[0].startswith('-'):
                        inner = inner[1:]
                    if inner:
                        self.evaluate(' '.join(inner), True, depth + 1)  # adb joins args; the device shell re-parses
                    elif self.client and not stdin_in:
                        self.want_ask(R_TTY)
                elif sub not in (None, "logcat", "devices", "get-state", "get-serialno", "version") and \
                        any(STABLE.search(t) for t in rest):
                    self.deny(R_STABLE)

        # rule 5: frozen evidence
        if w in ("cd", "pushd"):
            ctx["cd_seen"] = True
            tgt = rest[0] if rest else "~"
            rel = not tgt.startswith(('/', '~')) and '..' not in tgt
            ctx["cwd_frozen"] = fz(tgt) or (ctx["cwd_frozen"] and rel)
            ctx["cwd_live"] = bool(LIVE_DIR.search(GLOB.sub('', tgt))) or (ctx["cwd_live"] and rel)
            return
        if w in ("mv", "rm", "rmdir") and any(EVID_PARENT.search(a) for a in rest):
            self.deny(R_FROZEN)
        mentions_frozen = any(fz(t) for t in alltok + writes)
        if mentions_frozen or frozen_ctx or ctx["cwd_frozen"]:
            if mentions_frozen:
                ctx["pipe_frozen"] = True
            if w in ("cp", "rsync"):
                d = self.dest(rest)
                if fz(d) or (ctx["cwd_frozen"] and not d.startswith(('/', '~'))):
                    self.deny(R_FROZEN)
            elif not ro:
                self.deny(R_FROZEN)
            if any(not t.startswith(('/dev/', '/tmp/')) for t in writes):
                self.deny(R_FROZEN)

        # rule 4: live artifacts
        if w in ("cp", "rsync", "install", "ln", "mv"):
            d = self.dest(rest)
            srcs = [os.path.basename(a.rstrip('/')) for a in rest if not a.startswith('-') and a != d]
            if lv(d) or (ctx["cwd_live"] and not d.startswith(('/', '~'))) or \
                    (LIVE_DIR.search(d) and any(LIVE_NAME.match(s) for s in srcs)):
                self.want_ask(R_LIVE)
        mentions_live = any(lv(t) for t in rest + writes)
        if mentions_live or live_ctx or ctx["cwd_live"]:
            if mentions_live:
                ctx["pipe_live"] = True
            if w in ("cp", "rsync", "install", "ln"):
                pass  # judged by destination above
            elif w == "mv" and mentions_live:
                self.want_ask(R_LIVE)
            elif not ro and not LIVE_PATH.search(args[0]):  # executing a live binary is not modifying it
                self.want_ask(R_LIVE)
            if any(not t.startswith(('/dev/', '/tmp/')) for t in writes):
                self.want_ask(R_LIVE)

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
    def publishes(w, rest, opaque=False, xargs=False):
        """git push (not --dry-run/-n/--help), gh pr merge, or a gh api call that writes."""
        pos, k = [], 0  # positional words, skipping the values of options that take one
        valued = GIT_VALUED if w == "git" else GH_VALUED
        while k < len(rest):
            a = rest[k]
            if a.startswith('-'):
                k += 2 if a in valued else 1
                continue
            pos.append(a)
            k += 1
        if any(a in ("--help", "-h") for a in rest):
            return False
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
            return not any(a == "--dry-run" or re.fullmatch(r'-[A-Za-mp-z]*n[A-Za-z]*', a) for a in rest)
        if (opaque or xargs) and (not pos or pos[0] == "alias" or pos[0] == "api" and xargs  # words added unseen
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
        if method is not None and method.upper() in ("GET", "HEAD"):
            return False
        if method is None and not fields and not raw_input:
            return False  # without -X, gh POSTs only when it has fields or --input
        if len(pos) > 2:  # gh api takes one endpoint: another positional is a word the shell split off
            return True
        if any("method-override" in ''.join(c.lower() if 'A' <= c <= 'Z' else c for c in a) for a in rest):
            return True  # X-HTTP-Method-Override would change the method judged below
        if opaque or xargs or raw_input and gql or any(BRACE.search(a) for a in rest):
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
            return not any(re.match(r'^(-[a-zA-Z]*i|--in-place)', a) for a in rest)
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


def decide(d, client=""):
    """Judge one Claude-shaped hook input -> (decision, reason); (None, None) = allow."""
    tool = d.get("tool_name") or ""
    ti = d.get("tool_input") or {}
    if not isinstance(ti, dict):
        return None, None
    j = Judge()
    j.cwd0 = str(d.get("cwd") or "")
    j.client = client
    try:
        if tool in ("Agent", "Task", "Workflow"):
            try:
                with open(os.environ.get("F8_MEMINFO", "/proc/meminfo")) as f:
                    kb = int(re.search(r'^MemAvailable:\s+(\d+)', f.read(), re.M).group(1))
            except Exception:
                return None, None
            if kb < 1536000:
                j.deny(f"MemAvailable {kb // 1024} MB < 1500 MB; lmkd may kill all of Termux. Do not start a subagent now.")
        elif tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            p = str(ti.get("file_path") or ti.get("notebook_path") or "")
            if fz(p):
                j.deny(R_FROZEN)
            if lv(p):
                j.want_ask(R_LIVE)
        elif tool in ("Bash", "Monitor", "mcp__terminal__run_in_terminal"):
            tcwd = ti.get("cwd")  # the terminal tool opens its new tab here
            if tool == "mcp__terminal__run_in_terminal" and isinstance(tcwd, str) and tcwd.startswith('/'):
                j.cwd0 = tcwd
            cmd = str(ti.get("command") or "")
            if pgrep_wait(cmd):
                j.deny(R_PGREP)
            if regex_bomb(cmd):
                j.deny(R_REGEX)
            j.evaluate(cmd)
        elif tool == "F8Code":
            code = str(ti.get("code") or "")
            if CODE_SPAWN.search(code):
                j.want_ask(R_CODE)
            if CODE_WRITE.search(code):
                for lit in CODE_STR.findall(code):
                    p = _at(j.cwd0, lit[1:-1])
                    if fz(p):
                        j.deny(R_FROZEN)
                    if lv(p):
                        j.want_ask(R_LIVE)
        return ("ask", j.ask) if j.ask else (None, None)
    except Deny as e:
        return "deny", str(e)
    except Exception as e:  # a bug in the guard must not silently allow
        return "ask", f"redline hook internal error ({type(e).__name__}); confirm manually."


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


ASK_AS_DENY = "needs explicit user authorization; stop and ask the user. "


def main():
    client = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--client" else ""
    if client and client not in ("codex", "hermes", "agy"):  # a typo in a hook config must not silently allow
        reason = "F8 redline: " + R_CLIENT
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
    decision = reason = None
    for it in items:
        dec, why = decide(it, client)
        if dec == "deny":
            decision, reason = dec, why
            break
        if dec == "ask" and decision is None:
            decision, reason = dec, why
    if not decision:
        return
    reason = "F8 redline: " + reason
    if client == "agy":
        # unattended AGY runs (-p) may not prompt on force_ask: deny like Codex/Hermes
        print(json.dumps({"decision": "deny", "reason": reason if decision == "deny" else ASK_AS_DENY + reason}))
    elif client == "hermes":  # approvals.mode is off here, so an "approve" directive would just allow
        print(json.dumps({"decision": "block", "reason": reason if decision == "deny" else ASK_AS_DENY + reason}))
        sys.exit(2)
    else:  # Claude; Codex takes the same shape but has no "ask"
        if client == "codex" and decision == "ask":
            decision, reason = "deny", ASK_AS_DENY + reason
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
