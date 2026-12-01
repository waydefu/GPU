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
import json, os, re, shlex, sys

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
R_DISP = "Stable display :1 is never touched (this session's default DISPLAY is :1). Pass DISPLAY=:3 explicitly for experiments."
R_KILL = "no broad kill (pkill/killall/xargs kill/kill $(pgrep)/kill -1/fuser -k). Kill one exact pid and record pid+cmdline as construction."
R_ADB = "adb/scrcpy must name the 5038 server (adb -P 5038 ...); bare adb auto-starts 5037, and 5037 is never touched."
R_INSTALL = "adb install needs the experimental target and lane verified first (HANDOFF.md, f8-workstation)."
R_FROZEN = "evidence under gate-a-a1 is frozen: never rewritten, re-judged or re-run. Read-only commands only."
R_BIG = "a variable expands past 64 KiB; too large to judge, confirm manually."
R_LIVE = "this may modify live proot-fast8/auto-shard/f8desk artifacts; needs explicit authorization."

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
X11_TOOLS = {"xdotool", "xkill", "wmctrl", "xrandr", "xset", "xsetroot", "xinput", "xfconf-query",
             "xfce4-session-logout", "xmodmap", "xprop"}
SHELLS = {"bash", "sh", "zsh", "dash", "ash"}
MSG_FLAGS = {"-m", "--message", "-b", "--body", "-t", "--title", "--notes", "--subject"}
PUNCT = ';&|()<>\n`'


class Deny(Exception):
    pass


class Judge:
    def __init__(self):
        self.ask = None
        self.vars = {}
        self.procvars = set()
        self.cwd0 = ""  # the session's cwd from the hook input; commands without a `cd` run there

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
        while i < len(lines):
            line = lines[i]
            pos = Judge._heredoc_pos(line)
            if pos is None:
                main.append(line); i += 1; continue
            m = re.match(r'<<(-?)\s*([\'"]?)([^\s\'";|&)<>]+)\2', line[pos:])
            end = None
            if m:
                for j in range(i + 1, len(lines)):
                    cand = lines[j].lstrip('\t') if m.group(1) else lines[j]
                    if cand.strip() == m.group(3) if m.group(1) else cand == m.group(3):
                        end = j; break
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
        for k, t in enumerate(toks):
            if os.path.basename(t) == 'kill':
                for u in toks[k + 1:]:
                    if u in ('$', '`', '(') or u.startswith('$('):
                        continue
                    if os.path.basename(u) in ('pgrep', 'pidof', 'ps') or re.search(r'\b(pgrep|pidof|ps)\b', u):
                        self.deny(R_KILL)
                    if u and all(c in PUNCT for c in u) and u not in ('(', '`'):  # '' is an argument, not a separator
                        break
        here = not on_device and self.cwd0
        ctx = {"cwd_frozen": bool(here and fz(self.cwd0)),
               "cwd_live": bool(here and LIVE_DIR.search(GLOB.sub('', self.cwd0))), "pipe_frozen": False, "pipe_live": False,
               "blk_frozen": 0, "blk_live": 0}
        seg, piped = [], False
        for t in toks + [';']:
            if t and all(c in PUNCT for c in t) and not ('<' in t or '>' in t) or t in ('<(', '>('):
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
        i = 0
        while i < len(toks):
            t = toks[i]
            if t and all(c in '<>&|' for c in t) and ('<' in t or '>' in t):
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
            elif b in ("export", "local", "declare", "readonly", "typeset"):
                for x in args[1:]:
                    if re.match(r'^[A-Za-z_]\w*=', x):
                        k, v = x.split('=', 1); self.vars[k] = v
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
                    args = args[2:] if args[0] in ('-u', '-n', '-g', '-c', '-C', '-p') else args[1:]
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
        if w in X11_TOOLS and not on_device:
            disp = allv.get("DISPLAY")
            for k, a in enumerate(rest):
                if a in ("--display", "-display", "-d") and k + 1 < len(rest):
                    disp = rest[k + 1]
                elif a.startswith("--display="):
                    disp = a.split('=', 1)[1]
            if disp is None or re.fullmatch(r'[\w.-]*:1(\.\d+)?', disp):
                self.deny(R_DISP)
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
                elif sub not in (None, "logcat", "devices", "get-state", "get-serialno", "version") and \
                        any(STABLE.search(t) for t in rest):
                    self.deny(R_STABLE)

        # rule 5: frozen evidence
        if w == "cd":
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


def main():
    try:
        d = json.load(sys.stdin)
        tool = d.get("tool_name") or ""
        ti = d.get("tool_input") or {}
        if not isinstance(ti, dict):
            return
    except Exception:
        return  # nothing to judge
    j = Judge()
    j.cwd0 = str(d.get("cwd") or "")
    try:
        if tool in ("Agent", "Task"):
            try:
                with open(os.environ.get("F8_MEMINFO", "/proc/meminfo")) as f:
                    kb = int(re.search(r'^MemAvailable:\s+(\d+)', f.read(), re.M).group(1))
            except Exception:
                return
            if kb < 1536000:
                j.deny(f"MemAvailable {kb // 1024} MB < 1500 MB; lmkd may kill all of Termux. Do not start a subagent now.")
        elif tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            p = str(ti.get("file_path") or ti.get("notebook_path") or "")
            if fz(p):
                j.deny(R_FROZEN)
            if lv(p):
                j.want_ask(R_LIVE)
        elif tool == "Bash":
            j.evaluate(str(ti.get("command") or ""))
        decision, reason = ("ask", j.ask) if j.ask else (None, None)
    except Deny as e:
        decision, reason = "deny", str(e)
    except Exception as e:  # a bug in the guard must not silently allow
        decision, reason = "ask", f"redline hook internal error ({type(e).__name__}); confirm manually."
    if decision:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                                 "permissionDecisionReason": "F8 redline: " + reason}}))


if __name__ == "__main__":
    main()
