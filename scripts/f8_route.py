#!/usr/bin/env python3
"""f8-route: the decision core for dispatch (docs/F8-ROUTE-DESIGN-20261210.md, slice A).

One program, several entry points: `decide` (the Claude Code mod asks it per spawn), `plan` (the model asks once per task),
`note` (ledger rows), `learn` (a report from the ledger, writes nothing), `params-diff`, `status-line`, bare `f8-route`
(caps now) and `f8-route KIND[+N]` (the degraded path). Every number is in f8_dispatch_params.json next to this file.
Standard library only. Exit 0 = proceed, 1 = hold, 2 = usage or bad parameters. Router and ledger trouble never change the
exit code. The ledger and the state directory never hold prompt text, description text or paths.
"""
import argparse
import collections
import datetime
import difflib
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
try:
    import f8_dispatch as D  # noqa: E402  (the unchanged advisor: caps, thermal, meminfo)
    D_ERROR = None
except Exception as e:  # noqa: BLE001  (it loads the parameter file at import: a broken file is "bad parameters", not a traceback)
    D, D_ERROR = None, e

SCHEMAS = (1, 2)
PARAMS_SCHEMA = 1
LEDGER_V = 2
MIN_RISK_FLOOR = 5            # the level the user's rule gives permissions, security and CI work
FAILED = ("review_block", "redispatched", "reverted")
FAMILIES = ("haiku", "sonnet", "opus", "fable")
SUBS = ("decide", "plan", "note", "learn", "params-diff", "status-line")
SKILL_TAIL = " Load each with the Skill tool when you reach the step it covers; skip one that does not apply."
MODES = ("lite", "full", "ultra")
TAIL_BYTES = 4_000_000        # what every `decide` reads of the ledger: the last 2000 rows
# What the experiment's arms put into policy_rev when they were removed (design 14.10): a constant, so that the rows written
# before stay in their stratum. Nothing reads policy.arms any more.
RETIRED_ARMS = {"implement": [2, 4], "test": [2, 4]}
KIND_RE = re.compile(r"^\s*([a-z][a-z-]{1,24})(\+([0-9]))?(?::\s|\uff1a)", re.I)      # \uff1a: the full-width colon
KIND_RAW_RE = re.compile(r"[a-z]{1,12}")
TOKEN_RE = re.compile(r"[A-Za-z0-9_.@+~/-]+")
EXT_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,4}$")
WT_RE = re.compile(r"worktrees/([A-Za-z0-9][A-Za-z0-9._-]*)")
BR_RE = re.compile(r"\b[Bb]ranch[ :=]+(?:(?:named|called|name|is)[ :=]+)?"
                   r"(?:([`\"'])([A-Za-z0-9][A-Za-z0-9._/-]*)\1|([A-Za-z0-9][A-Za-z0-9._/-]*))")
NO_KEY = ("", "main", "master", "and/or")
ACCEPT_RE = re.compile(r"\btest_[A-Za-z0-9_]+\.py|\.test\.(?:py|ts|tsx|js|mjs)\b|\b(?:pytest|vitest|unittest|playwright)\b"
                       r"|\b(?:npm|pnpm|yarn|cargo|go) (?:run )?test\b")
# A label line of a brief: optional spaces and markdown marks (> * # -), the word, optional `**`, then `:` or the full-width colon.
LABEL_RE = re.compile(r"^[ \t>*#-]*(?:\d{1,3}[.)][ \t]*|\[[ xX]\][ \t]*)?(?:\*\*)?(worktree|工作樹|interface|介面|check|acceptance|驗收"
                      r"|goal|目的|scope|範圍|output|輸出)(?:\*\*)?[ \t]*[:：](.*)$",
                      re.I | re.M)                          # also a numbered item (`1. Check:`) and a task box (`- [ ] Check:`)
PLACEHOLDER_RE = re.compile(r"<[^<>\n]*>")                  # the hold text's own template, pasted back unfilled
LABELS = {"worktree": "worktree", "工作樹": "worktree", "interface": "interface", "介面": "interface", "check": "check",
          "acceptance": "check", "驗收": "check", "goal": "goal", "目的": "goal", "scope": "scope", "範圍": "scope",
          "output": "output", "輸出": "output"}
BRIEF_PARTS = ("worktree", "interface", "check")            # what the older shape of `brief` (a list of kinds) asks for
BRIEF_DEFAULT = {"kinds": ["implement", "test"], "hold": True, "max_holds": 2}     # an older parameter file has no `brief`
# What each part looks like in the hold text. No bracket inside a bracket: the template pasted back unfilled must read as a placeholder.
BRIEF_TEMPLATE = {
    "goal": "Goal: <one sentence: what is different when it is done, or the question to answer>",
    "worktree": "Worktree: <the linked worktree the agent works in>",
    "scope": "Scope: <the paths to change or to read, and what to leave alone>",
    "interface": "Interface: <files, exported names, signatures, error-message keywords the work must produce; or \"unchanged\">",
    "check": "Check: <each command that must pass, in backticks, and nothing else in backticks; or \"none: why nothing mechanical can check it\">",
    "output": "Output: <the form of the report: fields, whether each claim needs file:line, the length limit>",
    "sha40": "<the full 40-character commit under review: paste the dispatch line that f8-ship review-request prints>",
}
BRIEF_TEMPLATE_OLD = dict(BRIEF_TEMPLATE, check="Check: <the test file or command that must pass; or \"none: why nothing mechanical can check it\">")
SHA40_RE = re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])")       # as f8-review-record.py reads the commits a brief names
# `Needs: full-tools <reason>`: a general-purpose agent on purpose. The template's own <reason> is no reason.
NEEDS_RE = re.compile(r"^[ \t>*#-]*(?:\*\*)?needs(?:\*\*)?[ \t]*[:：](?:\*\*)?[ \t]*`?full-tools`?[ \t:：,-]+(?!<[^<>\n]*>[ \t\r]*$)[^\s:：,-]", re.I | re.M)
SLUG_RE = re.compile(r"[^A-Za-z0-9_.:-]")
SKILL_ID_RE = re.compile(r"[a-z0-9-]{1,64}")
HEX_RE = re.compile(r"[0-9a-f]{7,40}")
ID_RE = re.compile(r"d-[0-9a-f]{12}")
RELEASE = os.path.basename(HERE) if os.path.basename(os.path.dirname(HERE)) == "releases" else None


def say(msg):
    print("f8-route: " + msg, file=sys.stderr)


def env(name, default=None):
    return os.environ.get(name) or default


def node_path():
    """The node binary: F8_NODE if it is an executable file, else the one on PATH; None when there is none."""
    n = env("F8_NODE")
    if n:
        return n if os.path.isfile(n) and os.access(n, os.X_OK) else None
    return shutil.which("node")


def ledger_dir():
    return env("F8_LEDGER_DIR") or os.path.expanduser("~/.local/share/f8-ledger")


def state_dir():
    return env("F8_STATE_DIR") or os.path.expanduser("~/.local/state/f8-route")


def ledger_path():
    return os.path.join(ledger_dir(), "dispatch.jsonl")


def loads(text):
    """json.loads that gives None for anything unusable: not JSON, not UTF-8, or nested too deep for the parser."""
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def stdin_json():
    buf = getattr(sys.stdin, "buffer", None)
    try:
        return loads(buf.read() if buf else sys.stdin.read())
    except UnicodeDecodeError:
        return None


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def no_paths(v):
    """The text up to the first word that holds a slash: paths are dropped, not rewritten, also those with spaces in them."""
    out = []
    for w in (v if isinstance(v, str) else "").split():
        if "/" in w or "\\" in w:
            break
        out.append(w)
    return " ".join(out)


def clean(v, n=80):
    """A short identifier from untrusted input: allowed characters only, never a path."""
    return SLUG_RE.sub("", v)[:n] if isinstance(v, str) else None


# ------------------------------------------------------------------ parameters

def validate(p):
    if p.get("params_schema") != PARAMS_SCHEMA:
        raise ValueError("params_schema must be %d" % PARAMS_SCHEMA)
    kinds, top, pol = p["kinds"], len(p["ladder"]), p["policy"]
    if len(pol["cost"]["level_units"]) != top:
        raise ValueError("policy.cost.level_units needs one value per ladder level")
    if set(pol["kind_phase"]) != set(kinds):
        raise ValueError("policy.kind_phase must name exactly the kinds")
    if not set(pol["floor_kinds"]) <= set(kinds):
        raise ValueError("policy.floor_kinds names an unknown kind")
    al = p.get("kind_aliases", {})
    if not (isinstance(al, dict) and all(k.startswith("_") or re.fullmatch(r"[a-z][a-z-]{1,24}", k) and k not in kinds
                                         and isinstance(v, str) and v in kinds for k, v in al.items())):
        raise ValueError("kind_aliases must map a word that is no kind to a known kind")
    if not (MIN_RISK_FLOOR <= pol["risk_floor"] <= top):
        raise ValueError("policy.risk_floor must be between %d and the top level" % MIN_RISK_FLOOR)
    if pol["switch"]["auto"] is not False:
        raise ValueError("policy.switch.auto must be false until the S5 change")
    ac = p["agent_classes"]
    if ac.get("*") not in ("readonly", "writer") or any(v not in ("readonly", "writer") for k, v in ac.items() if not k.startswith("_")):
        raise ValueError("agent_classes values must be readonly or writer, with a '*' entry")
    for k, v in kinds.items():
        if not (len(v) == 3 and is_int(v[0]) and isinstance(v[1], str) and isinstance(v[2], bool)):
            raise ValueError(f"kind {k}: needs [start level, agent type, writes]")
    for key in ("risk_paths", "risk_names"):
        if not pol[key] or not all(isinstance(x, str) and x.strip("/") and x == x.lower() for x in pol[key]):
            raise ValueError(f"policy.{key} needs lower-case, non-empty entries")
    if not all(isinstance(u, (int, float)) and u > 0 for u in pol["cost"]["level_units"]):
        raise ValueError("policy.cost.level_units must be positive numbers")
    for name, v in (("hold.retry_after_s", p["hold"]["retry_after_s"]), ("hold.max_retries", p["hold"]["max_retries"]),
                    ("heavy.info_max_age_s", p["heavy"]["info_max_age_s"]), ("skills.max", p["skills"]["max"])):
        if not is_int(v) or v < 0:
            raise ValueError(name + " must be an integer of at least 0")
    wait = p["hold"]["workflow_wait_s"]
    if not is_int(wait) or not 0 <= wait <= 600:
        raise ValueError("hold.workflow_wait_s must be an integer from 0 to 600")
    if p["skills"]["max"] > 3:
        raise ValueError("skills.max must be 0 to 3")
    at = p["skills"]["apply_types"]
    if not isinstance(at, list) or not all(isinstance(x, str) for x in at):
        raise ValueError("skills.apply_types must be a list of agent types")
    table = p["skills"].get("table", {})
    if not isinstance(table, dict):
        raise ValueError("skills.table must be an object")
    for k, e in table.items():
        mode = e.get("mode") if isinstance(e, dict) else None
        if not k.startswith("_") and not (
                re.fullmatch(r"[a-z]+\|[rw]", k) and isinstance(e, dict) and isinstance(e.get("skills"), list)
                and all(isinstance(s, str) and SKILL_ID_RE.fullmatch(s) for s in e["skills"])
                and (mode is None or mode in MODES or isinstance(mode, dict) and all(v in MODES for v in mode.values()))):
            raise ValueError(f"skills.table {k}: needs a key <phase>|r or <phase>|w, a list of skill ids and an optional mode")
    for name, v in (("policy.cost.review_units", pol["cost"]["review_units"]), ("policy.prior.a0", pol["prior"]["a0"]),
                    ("policy.prior.b0", pol["prior"]["b0"])):
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not (math.isfinite(v) and v > 0):
            raise ValueError(name + " must be a positive number")
    if "brief" in p:
        b = p["brief"]
        if isinstance(b, dict) and "parts" in b:
            parts, groups = b["parts"], b.get("groups")
            if not (isinstance(parts, dict) and all(isinstance(v, list) and v and all(isinstance(x, str) and x in BRIEF_TEMPLATE for x in v)
                                                    for v in parts.values())):
                raise ValueError("brief.parts needs a list of known parts per group")
            if not (isinstance(groups, dict) and set(groups) == set(parts) and all(isinstance(v, list) and all(isinstance(k, str) for k in v)
                                                                                   for v in groups.values())):
                raise ValueError("brief.groups needs a list of kinds for each group of brief.parts")
            named = [k for v in groups.values() for k in v]
            if len(named) != len(set(named)) or set(named) != set(kinds):
                raise ValueError("brief.groups must name every kind exactly once")
        elif not (isinstance(b, dict) and isinstance(b.get("kinds"), list) and all(isinstance(k, str) and k in kinds for k in b["kinds"])):
            raise ValueError("brief.kinds must be a list of known kinds")
        if not isinstance(b.get("hold"), bool):
            raise ValueError("brief.hold must be true or false")
        if not (is_int(b.get("max_holds")) and 0 <= b["max_holds"] <= 5):
            raise ValueError("brief.max_holds must be an integer from 0 to 5")
    ex = p.get("role_exempt", [])
    if not (isinstance(ex, list) and all(isinstance(t, str) and t for t in ex)):
        raise ValueError("role_exempt must be a list of agent types")
    return p


def load_params(path=None):
    return validate(D.load_params(path or D.PARAMS))


def base_of(p, typ):
    """The agent type a variant stands for; any other type is itself."""
    return next((b for b, v in p["effort_variants"].items() if isinstance(v, dict) and typ in v.values()), typ)


def policy_rev(p):
    """12 hex of the parts that define strata: changing a threshold, a cost or the prior keeps all history (design 14.6)."""
    pol = p["policy"]
    blob = json.dumps([p["ladder"], p["kinds"], pol["risk_paths"], pol["risk_names"], pol["scope"], RETIRED_ARMS], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


# ------------------------------------------------------------------ ledger and state

def append_rows(rows):
    """One O_APPEND write per row, so concurrent writers never interleave a row. Never raises; False on failure."""
    try:
        os.makedirs(ledger_dir(), exist_ok=True)
        fd = os.open(ledger_path(), os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
    except OSError as e:
        say(f"ledger not writable ({type(e).__name__})")
        return False
    try:
        for r in rows:
            data = (json.dumps(r, separators=(",", ":")) + "\n").encode()
            size = os.fstat(fd).st_size
            if size and os.pread(fd, 1, size - 1) != b"\n":
                data = b"\n" + data                  # a torn row (killed writer, full disk) must not swallow this one
            if os.write(fd, data) != len(data):
                say("ledger write failed (short write)")
                return False
        return True
    except OSError as e:
        say(f"ledger write failed ({type(e).__name__})")
        return False
    finally:
        os.close(fd)


ROW_TEXT = ("session", "id", "ref", "by", "task_key", "kind", "kind_alias", "outcome", "family", "what", "effort_call", "class", "decision",
            "model_resolved", "model_call", "model_applied", "model_expected", "policy_rev", "agent_id", "type")
ROW_INT = ("level", "failed", "failed_auto", "failed_level", "feat_v")
ROW_BOOL = ("unclear",)


def row_problem(r):
    """None for a usable ledger row, else "unknown_v" or "malformed". The one place where field types are checked: every reader
    skips and counts what does not pass, so one bad row never breaks the decisions after it."""
    if not isinstance(r, dict):
        return "malformed"
    if r.get("v") != LEDGER_V:
        return "unknown_v"
    ts, feat, ev = r.get("ts"), r.get("feat"), r.get("ev")
    ok = isinstance(ev, str) and isinstance(ts, (int, float)) and not isinstance(ts, bool) and math.isfinite(ts) \
        and all(r.get(k) is None or isinstance(r[k], str) for k in ROW_TEXT) \
        and all(r.get(k) is None or is_int(r[k]) for k in ROW_INT) \
        and all(r.get(k) is None or isinstance(r[k], bool) for k in ROW_BOOL) and isinstance(r.get("to"), (str, int, type(None))) \
        and (feat is None or isinstance(feat, dict)
             and all(feat.get(k) is None or isinstance(feat[k], str) for k in ("task_key", "scope"))) \
        and (ev != "decide" or bool(r.get("id"))) and (ev != "outcome" or bool(r.get("ref")))
    return None if ok else "malformed"


def scan(max_bytes, bad):
    """Usable rows of the last max_bytes of the ledger, one at a time; `bad` (a Counter) counts the others. Raises OSError."""
    with open(ledger_path(), "rb") as f:
        start = max(0, f.seek(0, 2) - max_bytes)
        f.seek(start)
        if start:
            f.readline()                              # the row the window cuts through
        for ln in f:
            if ln.strip():
                r = loads(ln)
                why = row_problem(r)
                if why:
                    bad[why] += 1
                else:
                    yield r


def read_rows():
    """(the last 2000 usable rows, ok, number of malformed ones). A missing ledger is empty and ok; an unreadable one is not ok."""
    bad = collections.Counter()
    try:
        rows = list(collections.deque(scan(TAIL_BYTES, bad), 2000))
    except FileNotFoundError:
        return [], True, 0
    except OSError:
        return [], False, 0
    return rows, True, bad["malformed"]


def task_salt():
    """Created once in the state directory, mode 0600 (link() makes the creation atomic between processes). An empty file, left by
    a crash, is replaced: without a salt no dispatch could be joined with its review."""
    sd, path = state_dir(), os.path.join(state_dir(), "salt")

    def stored():
        try:
            with open(path, "rb") as f:
                return f.read(200).strip() or None
        except FileNotFoundError:
            return None
    try:
        v = stored()
        if v:
            return v
        os.makedirs(sd, mode=0o700, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.write(fd, os.urandom(16).hex().encode())
        os.close(fd)
        try:
            os.link(tmp, path)
            os.unlink(tmp)
        except FileExistsError:                       # another process was first, or a crash left it empty
            if stored():
                os.unlink(tmp)
            else:
                say("empty salt file replaced")
                os.replace(tmp, path)
        v = stored()
    except OSError as e:
        say(f"no task key: salt unavailable ({type(e).__name__})")
        return None
    if not v:
        say("no task key: salt empty")
    return v


def read_json(path):
    try:
        with open(path, "rb") as f:
            v = loads(f.read())
        return v if isinstance(v, dict) else None
    except OSError:
        return None


# ------------------------------------------------------------------ context: what is true right now

class Ctx:
    def __init__(self, p, mem_kb=None, cpu_c=None, now=None):
        self.p = p
        self.now = int(now) if now is not None else int(time.time())
        self.mem_kb = None
        if mem_kb is not None:
            self.mem_kb = mem_kb
        else:
            try:
                self.mem_kb = D.mem_available_kb(env("F8_MEMINFO") or "/proc/meminfo")
            except (OSError, ValueError, IndexError):
                self.mem_kb = None
        self.cpu_c = cpu_c if cpu_c is not None else D.cpu_max_c(env("F8_THERMAL_DIR") or "/sys/class/thermal")
        self.jobs, self.ramp_mb, self.browser = heavy_state(p, self.now)

    @property
    def usable_kb(self):
        """MemAvailable less what ramping heavy jobs will take; the lowest non-zero tier when it cannot be read."""
        if self.mem_kb is None:
            return next(t["floor_mb"] for t in self.p["mem_tiers"][::-1] if t["floor_mb"] > 0) * 1024
        return max(0, self.mem_kb - self.ramp_mb * 1024)

    def caps(self):
        """(caps, limits) from usable memory, the browser flag and temperature."""
        c, more = D.caps_explained(self.usable_kb, self.browser, self.cpu_c, self.p)
        if self.mem_kb is None:
            return c, ["mem_unreadable"] + more
        is_ramp = self.ramp_mb and D.caps_explained(self.mem_kb, self.browser, self.cpu_c, self.p)[0] != c
        return c, (["heavy_ramp"] if is_ramp else []) + more

    @property
    def mem_text(self):
        """The reading as a person needs it: with the part that is already promised, or the caps look wrong."""
        kept = f" ({self.ramp_mb} MB of it reserved for a heavy job that just started)" if self.ramp_mb and self.mem_kb is not None else ""
        return f"MemAvailable {self.mem_mb} MB{kept}"

    @property
    def mem_mb(self):
        return None if self.mem_kb is None else self.mem_kb // 1024


def heavy_state(p, now):
    """(jobs, ramp_reserved_mb, browser) from the f8-heavy .info files (`epoch need`). Garbage counts as a ramping browser job.
    f8-heavy empties the file only on a normal exit, so one older than heavy.info_max_age_s was left by a killed job: ignored."""
    h = p["heavy"]
    base = env("F8_HEAVY_LOCK") or "/tmp/f8-heavy.lock"
    jobs = ramp = 0
    browser = False
    bneed = h["need_mb"]["H1"]
    for i in range(1, h["slots"] + 1):
        try:
            with open((base if i == 1 else f"{base}.{i}") + ".info", "rb") as f:
                txt = f.read(200).strip()
                age = time.time() - os.fstat(f.fileno()).st_mtime
        except OSError:
            continue
        if not txt:
            continue
        m = re.fullmatch(rb"([0-9]{1,12})\s+([0-9]{1,9})", txt)
        if m:
            age = now - int(m.group(1))
        if age > h["info_max_age_s"]:
            continue
        jobs += 1
        need = int(m.group(2)) if m else bneed
        browser = browser or need >= bneed
        if not m or age < h["ramp_s"]:
            ramp += need
    return jobs, ramp, browser


# ------------------------------------------------------------------ features

def parse_kind(desc, prompt, kinds, aliases=None):
    """(kind, failed, source, raw, word): the prefix of the description, else of the first prompt line. `word` is the prefix as
    written, lower-cased: a word of kind_aliases gives the kind it names, a word that is neither gives kind None."""
    aliases = aliases or {}
    raw = None
    for src, text in (("description", desc), ("prompt", prompt[:200].split("\n", 1)[0])):
        m = KIND_RE.match(text)
        if not m:
            continue
        word = m.group(1).lower()
        kind = word if word in kinds else aliases.get(word)          # KIND_RE starts with a letter: no `_provenance` here
        if kind:
            return kind, int(m.group(3) or 0), src, None, word
        raw = raw or (word, src)
    if not raw:
        return None, 0, "none", None, None
    # kind_raw: a plain short word only, it may be a project name; the word itself goes only into the answer, never the ledger
    return None, 0, raw[1], raw[0] if KIND_RAW_RE.fullmatch(raw[0]) else None, raw[0]


def kind_hint(kinds, word, source, guarded):
    """The line put above the report of an agent whose description prefix named no kind. None without such a prefix: a first
    brief line such as `Purpose:` (source prompt) was no attempt at a kind. `guarded`: the risk floor set the model anyway."""
    if not word or source != "description":
        return None
    near = [k for k in kinds if k.startswith(word)]
    near = near if len(near) == 1 else difflib.get_close_matches(word, list(kinds), n=1, cutoff=0.7)
    why = "only the risk floor set its model and effort." if guarded else "f8-route set no model, effort or skills."
    return (f'[f8-route] The description prefix "{word}:" is not a dispatch kind, so this agent was not routed by kind: {why}'
            + (f" Closest kind: {near[0]}." if near else "") + " Use a kind from the F8-ROUTE line of the system prompt.")


def normalised(text):
    """Lower case, backslashes as slashes, `//` and `/./` as one slash: one spelling for the risk lists to match."""
    return re.sub(r"/(?:\.?/)+", "/", text.replace("\\", "/").lower())


def path_tokens(text):
    out = set()
    for m in TOKEN_RE.finditer(text):
        t = m.group().rstrip(".")
        if len(t) >= 3 and re.search(r"[A-Za-z0-9]", t) and ("/" in t or EXT_RE.search(t)):
            out.add(t)
    return out


def is_risky(pol, norm, toks):
    """The text names one of policy.risk_names, or a path token matches policy.risk_paths: an entry that ends in a slash is a whole
    directory (written with or without that slash), any other entry a part of the path. A bare `.env` does not count: in real briefs
    it is the sentence "do not read .env"."""
    if any(n in norm for n in pol["risk_names"]):
        return True
    dirs = ["/" + r.strip("/") + "/" for r in pol["risk_paths"] if r.endswith("/")]
    parts = [r for r in pol["risk_paths"] if not r.endswith("/")]
    return any(any(d in f"/{t}/" for d in dirs) or any(r in "/" + t for r in parts) for t in toks if t != ".env")


def work_name(prompt, desc):
    """The name that identifies a piece of work: the first worktree, else the first branch that is quoted or contains a slash."""
    for text in (prompt, desc):
        for m in WT_RE.finditer(text):
            name = m.group(1).rstrip(".-_")
            if name not in NO_KEY:
                return name
    for text in (prompt, desc):
        for m in BR_RE.finditer(text):
            name = (m.group(2) or m.group(3)).rstrip("./-_").removeprefix("origin/")
            if name not in NO_KEY and (m.group(2) or "/" in name):
                return name
    return None


def features(p, desc, prompt):
    norm, pol = normalised(prompt + "\n" + desc), p["policy"]
    toks = path_tokens(norm)
    n = len(toks)
    scope = "single" if n <= pol["scope"]["single_max"] else "multi" if n <= pol["scope"]["multi_max"] else "large"
    name = work_name(prompt, desc)
    salt = task_salt() if name else None
    return {"risk": "high" if is_risky(pol, norm, toks) else "normal", "scope": scope, "accept": bool(ACCEPT_RE.search(prompt)),
            "task_key": hashlib.sha256(salt + b"\0" + name.encode()).hexdigest()[:12] if salt else None, "touches": []}


def brief_gaps(prompt, desc, task_key, parts=BRIEF_PARTS):
    """Which of `parts` the brief does not state (E1: 2/9 passed without worktree, interface and check, 9/9 with them). A part is
    stated by a label line with text after the colon, on that line or on the next line that has text; a worktree also by the task
    key, a check also by ACCEPT_RE; sha40 is a full commit anywhere. Labels count in the prompt only: the description is a one-line
    title. Only these spellings are labels (no plural, no heading without a colon, no table): the hold text shows the missing
    lines, so a miss costs one round."""
    lines, said = prompt.split("\n"), set()
    for m in LABEL_RE.finditer(prompt):
        value = m.group(2).strip(" \t\r*")                 # `**Check:**` closes the bold: that is not a value
        if not value:
            # The next line with text, unless that line is the next label: `Interface:` straight above `Check: x` states no
            # interface. Only the line below, or the one after a single blank line: text further down is the rest of the brief.
            below = lines[prompt.count("\n", 0, m.start()) + 1:][:2]
            nxt = next((ln for ln in below if ln.strip()), "")
            value = "" if LABEL_RE.match(nxt) else nxt.strip()
        if value and not PLACEHOLDER_RE.fullmatch(value):
            said.add(LABELS[m.group(1).lower()])
    if task_key is not None:
        said.add("worktree")
    if ACCEPT_RE.search(prompt):
        said.add("check")
    if SHA40_RE.search(prompt):
        said.add("sha40")
    return [k for k in parts if k not in said]


def brief_parts(p, kind):
    """The parts a brief of this kind must state, or None when its kind is not checked. Only for the shape with `parts`."""
    bp = p["brief"]
    return next((bp["parts"][g] for g, ks in bp["groups"].items() if kind in ks), None)


def role_gap(p, kind, typ, prompt):
    """The agent type this kind goes to when the caller named another one, else None. Not checked: the stand-ins for host tools
    (role_exempt), a general-purpose agent whose brief says why it needs every tool, and a project's own agent types."""
    want, base = p["kinds"][kind][1], base_of(p, typ)
    if base == want or typ in p.get("role_exempt", []) or typ == "general-purpose" and NEEDS_RE.search(prompt):
        return None
    return want if listed_class(p, typ) or typ in ("claude", "general-purpose") else None


def brief_holds(tail, session, kind=None):
    """How many brief holds of this session stand: those of this kind since its last dispatch that proceeded, or, without a kind
    (the older parameters), those of every writer. A resource hold in between does not end the run: with it the same bare brief
    was held six times in a row, never past max_holds."""
    n = 0
    for r in reversed(tail):
        if r["ev"] == "decide" and r.get("session") == session and (r.get("kind") == kind if kind else r.get("class") == "writer"):
            if r.get("decision") == "proceed":
                break
            n += r.get("hold_reason") == "brief"
    return n


def listed_class(p, typ):
    """The class of a type that agent_classes lists, a variant counting as its base; None for any other type."""
    ac, typ = p["agent_classes"], base_of(p, typ)
    return ac[typ] if typ in ac and typ != "*" and not typ.startswith("_") else None


def class_of(p, typ, kind=None):
    known = listed_class(p, typ)
    if known:
        return known
    if kind in p["kinds"]:
        return "writer" if p["kinds"][kind][2] else "readonly"
    return p["agent_classes"]["*"]


# ------------------------------------------------------------------ outcomes

def outcome_by_ref(rows):
    """ref -> 'pass' | 'fail'. One dispatch has one outcome: a failed row wins over an approval of the same ref."""
    out = {}
    for r in rows:
        if r["ev"] != "outcome":
            continue
        if r.get("outcome") in FAILED:
            out[r["ref"]] = "fail"
        elif r.get("outcome") == "review_approve" and out.get(r["ref"]) != "fail":
            out[r["ref"]] = "pass"
    return out


def family(model_id):
    return next((f for f in FAMILIES if isinstance(model_id, str) and f in model_id), None)


def failed_at(d, p):
    """The ladder level a failed writer dispatch stood for. Its row's level; the lowest writer start when the row is gone or had no
    kind; never below the level of the model and effort the call itself named, which is what really ran. A model above the ladder
    (fable) counts as its top."""
    lv = d.get("level") or min(v[0] for v in p["kinds"].values() if v[2])
    call = family(d.get("model_call"))
    if not call:
        return lv
    at = [i for i, (m, e) in enumerate(p["ladder"], 1) if m == call and e == d.get("effort_call")] \
        or [i for i, (m, _) in enumerate(p["ladder"], 1) if m == call] or [len(p["ladder"])]
    return max(lv, at[0])


def is_work(r, p, session, key):
    """A decide row that a review can judge: it ran, belongs to this piece of work, and wrote something. A dispatch without a kind
    counts only for a listed writer type: an unlabelled general-purpose agent may be a reader."""
    return r["ev"] == "decide" and r.get("decision") == "proceed" and r.get("session") == session and r.get("class") == "writer" \
        and (r.get("feat") or {}).get("task_key") == key and p["policy"]["kind_phase"].get(r.get("kind")) != "review" \
        and bool(r.get("kind") or listed_class(p, r.get("type") or "") == "writer")


def standing_failures(rows, key, p):
    """(highest failed level or None, number of failed dispatches) of the writer dispatches of one session and task key. A failure
    stands until a review that was itself dispatched after the failure was recorded approves the key: a parallel review looked
    at the same work, so its approval clears nothing, whichever of the two arrives first. A reviewer that reports again was
    resumed after its earlier report, so what it had reported counts as seen."""
    decided, fails, cleared, reported = {}, [], -1, {}
    for i, r in enumerate(rows):
        if r["ev"] == "decide":
            decided[r["id"]] = i, r
        elif r["ev"] == "outcome" and r.get("task_key") == key:
            if r.get("outcome") in FAILED:
                fails.append((i, r["ref"]))
            elif r.get("outcome") == "review_approve":
                cleared = max(cleared, reported.get(r.get("by"), decided.get(r.get("by"), (-1, None))[0]))
            if r.get("by"):
                reported[r["by"]] = i
    refs = {ref: decided.get(ref, (-1, {}))[1] for i, ref in fails if i > cleared}
    levels = [failed_at(d, p) for d in refs.values() if d.get("class", "writer") == "writer"]
    return max(levels, default=None), len(levels)


def epoch_mismatches(rows, p):
    """{family: resolved id} where the latest run of an alias that this policy applied resolved to another id than policy.model_epoch.
    Runs whose model the caller named, and runs decided under another model_epoch, say nothing about the alias today."""
    ep, want, last = p["policy"]["model_epoch"], {}, {}
    for r in rows:
        if r["ev"] == "decide" and r.get("model_expected") and r["model_expected"] == ep.get(r.get("model_applied")):
            want[r["id"]] = r["model_applied"]
        elif r["ev"] == "start" and r.get("id") in want and r.get("model_resolved"):
            last[want[r["id"]]] = r["model_resolved"]
    return {fam: mid for fam, mid in last.items() if mid != ep[fam]}


def not_counted(d, started, p, rev):
    """Why a decide row says nothing about its level, or None. `started`: {dispatch id: resolved model} of the start rows."""
    if d.get("feat_v") != p["policy"]["feat_v"]:
        return "feat_v"
    if d.get("policy_rev") != rev:
        return "policy_rev"
    if not started.get(d["id"]):
        return "no_start"
    return None if started[d["id"]] == p["policy"]["model_epoch"].get(ladder_model(p, d.get("level"))) else "model_epoch"


# ------------------------------------------------------------------ skills (a table of agent-skills' worker answers)

def router_cli():
    """router/cli.mjs of the installed agent-skills plugin, which `plan` asks; F8_ROUTER_CLI overrides."""
    cli = env("F8_ROUTER_CLI")
    if not cli:
        plugins = (read_json(os.path.expanduser("~/.claude/plugins/installed_plugins.json")) or {}).get("plugins")
        ent = plugins.get("agent-skills@waydefu-agent-skills") if isinstance(plugins, dict) else None
        if isinstance(ent, list) and ent and isinstance(ent[0], dict) and isinstance(ent[0].get("installPath"), str):
            cli = os.path.join(ent[0]["installPath"], "router", "cli.mjs")
    return cli


def skills_for(c, kind, typ, cls, feat, prompt):
    """The skills of skills.table for the phase of the kind and the class (design 14.10); no process, no file."""
    p = c.p
    res = {"routed": [], "device": [], "source": "unavailable", "applied": False}
    if kind is None or feat is None:
        return res, None
    entry = p["skills"].get("table", {}).get(p["policy"]["kind_phase"][kind] + ("|w" if cls == "writer" else "|r"))
    if entry is None:
        return res, None
    mode = entry.get("mode")
    if isinstance(mode, dict):                        # keyed by risk and size in the router's words
        mode = mode.get(("high" if feat["risk"] == "high" else "medium") + "|" + feat["scope"], mode.get("*"))
    mx = p["skills"]["max"]
    routed = [s for s in entry["skills"] if not re.search(r"(?<![a-z0-9-])" + re.escape(s) + r"(?![a-z0-9-])", prompt)][:mx]
    res.update(routed=routed, source="table")
    if typ in p["skills"]["apply_types"] and routed and "[f8-route]" not in prompt:
        res["applied"] = True
        line = "[f8-route] Skills for this piece: " + ", ".join("agent-skills:" + s for s in routed) + "." + SKILL_TAIL
        if "ponytail" in routed and mode:
            line += f" Ponytail mode: {mode}."              # that skill has no default mode of its own
        return res, line
    return res, None


# ------------------------------------------------------------------ decide

def hold_text(reason, did, hold, detail):
    return (f"f8-route HOLD {reason}: {detail} Not now.\n"
            "Fallback: do this piece inline, or dispatch it after a running agent reports.\n"
            f"Retry no sooner than {hold['retry_after_s']} s; after {hold['max_retries']} tries report it as not done. [{did}]")


def row(c, ev, **kw):
    r = {"v": LEDGER_V, "ev": ev, "ts": c.now}
    r.update(kw)
    return r


def no_skills():
    return {"routed": [], "device": [], "source": "unavailable", "applied": False}


def gate(req, c):
    """What a hold needs, and only that (design 14.11): the request's own fields, the kind of its description for the class, the
    caps and the count of running and pending agents. Computed before anything that reads the brief's paths or the ledger, so a
    fault there cannot switch the memory, thermal and count protection off."""
    p = c.p
    g = argparse.Namespace(s1=req["schema"] == 1)
    g.session, g.tuid = clean(req.get("session")) or "", clean(req.get("tool_use_id")) or ""
    g.typ = clean(req.get("type"), 60) or ""
    g.desc = str(req.get("description") or "")[:4096]
    prompt = req.get("prompt_head" if g.s1 else "prompt")
    g.prompt = prompt[:65536] if isinstance(prompt, str) else ""
    g.model_call, g.effort_call = clean(req.get("model"), 40), clean(req.get("effort"), 10)
    g.workflow = req.get("workflow") if isinstance(req.get("workflow"), dict) else None
    g.kind, g.failed, g.ksrc, g.kraw, g.kword = parse_kind(g.desc, g.prompt, p["kinds"], p.get("kind_aliases"))
    cls = g.cls = class_of(p, g.typ, g.kind)
    did = g.did = "d-" + os.urandom(6).hex()
    rows, limited = g.rows, g.limited = [], []

    caps, limits = c.caps()
    limited += limits
    if req.get("running_unknown") is True:
        # The host's list could not be read, so `running` is only what the mod remembers. No stop: a list that stays broken would
        # hold every piece of an unattended night. As with unreadable memory, the lowest tier that still lets one writer work.
        low = next(t for t in p["mem_tiers"][::-1] if t["floor_mb"] > 0)
        caps = {k: min(v, low[k]) for k, v in caps.items()}
        limited.append("running_unknown")
    g.caps = caps
    if c.mem_kb is None:
        rows.append(row(c, "error", session=g.session, where="decide", kind="mem_unreadable", detail="MemAvailable"))
        say("memory unreadable")
    if c.cpu_c is None:
        rows.append(row(c, "error", session=g.session, where="decide", kind="thermal_unreadable", detail="CPU temperature"))
        say("temperature unreadable")
    running = g.running = {"readonly": 0, "writer": 0}
    for t in list(req.get("running") or []) + list(req.get("pending") or []):
        if isinstance(t, (str, dict)):
            known = t.get("class") if isinstance(t, dict) else None       # the class `decide` gave that agent, when the mod kept it
            # A spawn still waiting for its own answer has no class yet; the kind word of its description classes it as `decide`
            # will (a workflow-subagent explore: is a reader, not the "*" writer).
            sk = t.get("kind") if isinstance(t, dict) and isinstance(t.get("kind"), str) else None
            sk = sk if sk in p["kinds"] else p.get("kind_aliases", {}).get(sk) if sk and not sk.startswith("_") else None
            running[known if known in ("readonly", "writer") else class_of(p, clean(t.get("type") if isinstance(t, dict) else t, 60), sk)] += 1

    g.hold = None
    cap = caps[cls]
    reason = "thermal_hard" if "thermal_hard" in limits else "mem_floor" if cap == 0 else "cap" if running[cls] >= cap else None
    if reason:
        detail = {"cap": f"{running[cls]} {cls} agents running, cap {cap} at {c.mem_text}"
                         + (f", CPU {c.cpu_c} C" if "thermal_soft" in limits else "")
                         + (", the host's agent list cannot be read" if "running_unknown" in limited else "") + ".",
                  "mem_floor": f"{c.mem_text} leaves no room for a {cls} agent.",
                  "thermal_hard": f"CPU at {c.cpu_c} C, at or above {p['thermal']['hard_c']} C."}[reason]
        g.hold = {"reason": reason, "text": hold_text(reason, did, p["hold"], detail), "retry_after_s": p["hold"]["retry_after_s"],
                  "max_retries": p["hold"]["max_retries"]}
    return g


def answer(req, c, g, feat, failed_level, fa, floor, start, level, effort_target, model, model_source, type_out, effort_gap,
           skills, line, note, hold, gaps, limited):
    """(response, decide row): the one shape of both, for the policy's answer and for the answer after a policy fault."""
    p, pol, kinds, kind, typ, workflow = c.p, c.p["policy"], c.p["kinds"], g.kind, g.typ, g.workflow
    resp = {"schema": req["schema"], "id": g.did, "decision": "hold" if hold else "proceed", "model": model, "type": type_out,
            "effort_target": effort_target, "kind": kind, "kind_source": g.ksrc, "failed": g.failed, "failed_level": failed_level,
            "failed_auto": fa, "floor": floor,
            "start": start, "level": level, "class": g.cls, "model_source": model_source,
            "skills": skills, "skills_line": line, "caps": g.caps, "running": g.running, "limited_by": limited,
            "facts": {"mem_available_mb": c.mem_mb, "cpu_c": c.cpu_c, "heavy_jobs": c.jobs, "ramp_reserved_mb": c.ramp_mb,
                      "browser": c.browser},
            "note": note, "hold": hold, "brief_gaps": gaps, "kind_hint": None if kind else kind_hint(kinds, g.kword, g.ksrc, level is not None)}
    if g.s1:
        for k in ("type", "failed_level", "failed_auto", "floor", "start", "skills", "skills_line", "brief_gaps", "kind_hint"):
            resp.pop(k)
    drow = row(c, "decide", session=g.session, id=g.did, tool_use_id=g.tuid, parent_agent=clean(req.get("parent_agent")), type=typ,
               **{"class": g.cls}, kind=kind, kind_raw=g.kraw, kind_alias=g.kword if kind and g.kword != kind else None,
               kind_source=g.ksrc, failed=g.failed, failed_level=failed_level,
               failed_auto=fa, feat=feat, floor=floor, start=start, level=level, model_call=g.model_call,
               effort_call=g.effort_call, model_applied=model, model_expected=pol["model_epoch"].get(model), model_source=model_source,
               effort_target=effort_target, type_applied=type_out,
               type_mismatch=bool(kind and typ != kinds[kind][1]), effort_gap=effort_gap, skills=skills["routed"],
               skills_device=[], skills_source=skills["source"], skills_applied=skills["applied"],
               background=req.get("background") if isinstance(req.get("background"), bool) else None,
               workflow_run=clean(workflow.get("run"), 60) if workflow else None,
               workflow_index=workflow.get("index") if workflow and isinstance(workflow.get("index"), int) else None,
               decision=resp["decision"], hold_reason=hold["reason"] if hold else None, brief_gaps=gaps, caps=g.caps,
               running=g.running, mem_available_mb=c.mem_mb, cpu_c=c.cpu_c, heavy_jobs=c.jobs, ramp_reserved_mb=c.ramp_mb,
               limited_by=limited, host_version=clean(req.get("host_version"), 20), release=RELEASE, policy_rev=policy_rev(p),
               feat_v=pol["feat_v"], schema=req["schema"])
    if g.s1:
        drow.pop("brief_gaps")                        # schema 1 rows stay as they were
    return resp, drow


def policy(req, c, g):
    """(response, rows) of the policy: features, the ledger, the level, the variant, the brief check and the skills line."""
    p, pol = c.p, c.p["policy"]
    s1, kinds, ladder, top = g.s1, p["kinds"], p["ladder"], len(p["ladder"])
    session, typ, desc, prompt, kind, failed, cls, did = g.session, g.typ, g.desc, g.prompt, g.kind, g.failed, g.cls, g.did
    model_call, effort_call, workflow = g.model_call, g.effort_call, g.workflow
    rows, limited, hold = list(g.rows), list(g.limited), g.hold
    feat = None if s1 else features(p, desc, prompt)

    tail, ok, bad_rows = read_rows()
    if not ok:
        limited.append("outcomes_unreadable")
        say("outcomes unreadable")
    if bad_rows:
        say(f"{bad_rows} malformed ledger rows skipped")
    failed_level, fa = None, 0
    if cls == "writer" and feat and feat["task_key"]:
        failed_level, fa = standing_failures([r for r in tail if r.get("session") == session], feat["task_key"], p)
    # +N is the number of failures of this work so far. A retry never runs below the previous dispatch. When N names more than the
    # ledger holds, that dispatch failed too, unless it was approved, and the level must rise above the one it really ran at.
    prev, at_least = None, 0
    if failed and kind and feat and feat["task_key"]:
        prev = next((r for r in reversed(tail) if r["ev"] == "decide" and r.get("decision") == "proceed" and r.get("session") == session
                     and (r.get("feat") or {}).get("task_key") == feat["task_key"]
                     and (is_work(r, p, session, feat["task_key"]) if cls == "writer" else r.get("kind") == kind)), None)
        if prev and cls == "writer":
            at_least = failed_at(prev, p)
        if failed <= fa or prev and outcome_by_ref(tail).get(prev["id"]) == "pass":
            prev = None
        if prev and cls == "writer":
            failed_level = max(failed_level or 0, at_least)

    bad_epoch = epoch_mismatches(tail, p)
    seen = {(r.get("family"), r.get("to")) for r in tail if r["ev"] == "policy" and r.get("what") == "epoch"}
    for fam, mid in sorted(set(bad_epoch.items()) - seen):
        rows.append(row(c, "policy", what="epoch", family=fam, to=mid, **{"from": pol["model_epoch"][fam]}))

    floor = start = level = effort_target = model = None
    model_source = "call" if model_call else "definition"
    if not kind and not model_call and feat and feat["risk"] == "high" and listed_class(p, typ) == "writer":
        floor = start = pol["risk_floor"]                             # the guard needs no prefix
        level = min(max(start, (failed_level or 0) + 1), top)
    if kind:
        base = kinds[kind][0]
        floor = base if kind in pol["floor_kinds"] else 1
        if cls == "writer" and feat and feat["risk"] == "high":
            floor = max(floor, pol["risk_floor"])
        start = max(base, floor)
        level = min(max(start + failed, (failed_level or 0) + 1, at_least), top)      # above what failed, never a blind sum
    if level:
        effort_target = ladder[level - 1][1]
        if not model_call:
            model, model_source = ladder[level - 1][0], "policy"

    base_effort = p["type_effort"].get(typ)

    def variant(effort_target):
        if level and typ != "f8-reviewer" and base_effort and effort_target != base_effort and not model_call and not effort_call \
                and not workflow:
            v = (p["effort_variants"].get(typ) or {}).get(effort_target)
            if v and typ in (req.get("stale_bases") or []):
                say("variant stale")
            elif v:
                return v
        return None

    type_out = variant(effort_target)
    # Effort reaches an agent only through a variant (never in a workflow). A retry whose level differs from the highest failed
    # one only in an effort that cannot be applied would run the failed configuration again: it goes up to the next model instead.
    # Only a failed level the ledger knows counts: a +N without a task key keeps its level. A type that is itself a variant
    # (a caller may name one) carries its effort already: nothing to step over.
    if level and failed_level and not model_call and not effort_call and type_out is None and effort_target != base_effort \
            and base_of(p, typ) == typ and ladder[level - 1][0] == ladder[min(failed_level, top) - 1][0]:
        up = next((i for i in range(level + 1, top + 1) if ladder[i - 1][0] != ladder[level - 1][0]), None)
        if up:
            level = up
            model, effort_target = ladder[level - 1]
            model_source = "policy"
            type_out = variant(effort_target)
    # A type without a known effort is a gap too: `learn` compares effort_target with the effort the finish row reports.
    effort_gap = effort_target if effort_target != base_effort and type_out is None and not effort_call else None

    # A brief that does not say what its kind needs, or names the wrong agent type, is sent back before anything starts. Only from
    # the main loop: a workflow agent that is refused throws and loses its piece. The run of holds is bounded by max_holds,
    # counted in the ledger, so an unreadable ledger holds nothing. Past the bound the dispatch runs as the caller wrote it: the
    # type is never rewritten here, so a reader's dispatch cannot become a writer's. The older shape of `brief` asks writers only.
    # All of it stays in policy(): decide() catches a fault here, and the memory, thermal and count protection of gate() stands.
    bp = p.get("brief", BRIEF_DEFAULT)
    by_kind, gaps, role = "parts" in bp, None, None
    if not s1 and by_kind and kind:
        gaps = brief_gaps(prompt, desc, feat["task_key"], brief_parts(p, kind))
        role = None if workflow else role_gap(p, kind, typ, prompt)
    elif not s1 and not by_kind and kind in bp["kinds"] and cls == "writer":
        gaps = brief_gaps(prompt, desc, feat["task_key"])
    lines = list(gaps or [])
    missing = ", ".join("40-character commit" if x == "sha40" else x.capitalize() for x in lines)
    if role:
        gaps = lines + ["role"]
    if gaps and not hold and bp["hold"] and not workflow and ok and brief_holds(tail, session, kind if by_kind else None) < bp["max_holds"]:
        said = [f"this {kind} brief has no {missing}" + ("" if lines == ["sha40"] else " line")] if lines else []
        if role:
            said.append(f'kind {kind} goes to {role}: send it again with subagent_type "{role}"')
        todo = "Add what is missing and dispatch again:\n" + "".join(f"  {t}\n" for t in (
            [BRIEF_TEMPLATE[x] for x in lines] if by_kind else [BRIEF_TEMPLATE_OLD[x] for x in BRIEF_PARTS])) if lines else ""
        hold = {"reason": "brief", "retry_after_s": 0, "max_retries": bp["max_holds"],
                "text": f"f8-route HOLD brief: {'; '.join(said)}. Nothing was started. {todo}".rstrip() + f"\n[{did}]"}

    skills, line = no_skills(), None
    if not hold and not s1:
        skills, line = skills_for(c, kind, typ, cls, feat, prompt)
    # Only a writer is told: a reader cannot take a goal or a report form from the tests, and a wrong type is in the ledger row.
    if lines and not hold and kinds[kind][2] and "[f8-route]" not in prompt:
        sentence = (f"This brief names no {missing}. Take them from the tests and the callers and state them in your report; "
                    "never guess a name. If they cannot be found, stop and answer with F8-BRIEF: UNCLEAR and your questions.")
        if line and len(line) + 1 + len(sentence) <= 400:      # the mod refuses a line over 400 characters
            line = line + " " + sentence
        else:
            if line:
                skills["applied"] = False
                say("skills line dropped for the brief note")
            line = "[f8-route] " + sentence

    note = None
    if level and (start + failed > top or (failed_level or 0) >= top):
        note = f"level {top} already failed: take the work back into the main session, or report to the user"
    resp, drow = answer(req, c, g, feat, failed_level, fa, floor, start, level, effort_target, model, model_source, type_out,
                        effort_gap, skills, line, note, hold, gaps, limited)
    rows.insert(0, drow)
    # Only a declared +N says the previous dispatch failed. The program's own count must not mark it: one BLOCK would then
    # turn every later dispatch of the worktree into a failure and climb to the top level.
    if not hold and prev:
        rows.append(row(c, "outcome", session=session, ref=prev["id"], outcome="redispatched", by=did, task_key=feat["task_key"]))
    return resp, rows


def decide(req, c):
    """(response, rows to append). Everything the policy needs is read here; nothing of the text leaves this function. The gate
    comes first; a fault in the policy after it still gives an answer: the gate's hold, or the kind's table level and nothing else."""
    g = gate(req, c)
    try:
        return policy(req, c, g)
    except Exception as e:  # noqa: BLE001  (a fault of the statistics must not switch the memory protection off)
        name = type(e).__name__                       # never the message: it could hold brief text
        say(f"policy failed: {name}")
        p = c.p
        level = p["kinds"][g.kind][0] if g.kind else None
        effort_target = p["ladder"][level - 1][1] if level else None
        model = p["ladder"][level - 1][0] if level and not g.model_call else None
        gap = effort_target if effort_target != p["type_effort"].get(g.typ) and not g.effort_call else None
        resp, drow = answer(req, c, g, None, None, 0, None, None, level, effort_target, model,
                            "call" if g.model_call else "policy" if model else "definition", None, gap, no_skills(), None, None,
                            g.hold, None, g.limited)
        return resp, [drow] + g.rows + [row(c, "error", session=g.session, where="decide", kind="policy_failed", detail=name)]


def read_request(req):
    if not isinstance(req, dict) or req.get("schema") not in SCHEMAS:
        return None
    for k in ("running", "pending", "stale_bases"):
        if req.get(k) is not None and not isinstance(req[k], list):
            return None
    return req


def cmd_decide(a, c):
    req = read_request(stdin_json())
    if req is None:
        say("bad request: not JSON, or a schema other than 1 or 2")
        return 2
    resp, rows = decide(req, c)
    rows[0]["ms"] = round((time.perf_counter() - a.t0) * 1000)      # from the start of main: the interpreter's own start is not in it
    append_rows(rows)
    print(json.dumps(resp, ensure_ascii=False))
    return 1 if resp["decision"] == "hold" else 0


# ------------------------------------------------------------------ note

def cmd_note(a, c):
    obj = stdin_json()
    if not isinstance(obj, dict):
        say("bad request: note needs a JSON object on stdin")
        return 2
    sid = clean(obj.get("session")) or ""
    did = obj.get("id") if isinstance(obj.get("id"), str) and ID_RE.fullmatch(obj["id"]) else None
    if a.what == "start":
        append_rows([row(c, "start", id=did, agent_id=clean(obj.get("agent_id")), model_resolved=clean(obj.get("model_resolved"), 60))])
    elif a.what == "error":
        detail = re.sub(r"[^A-Za-z0-9 _.:,=-]", "?", no_paths(obj.get("detail")))[:120]
        append_rows([row(c, "error", session=sid, where=clean(no_paths(obj.get("where")), 40), kind=clean(no_paths(obj.get("kind")), 40),
                         detail=detail)])
    else:
        verdict = obj.get("verdict") if obj.get("verdict") in ("APPROVE", "BLOCK") else None
        sha = obj.get("verdict_sha") if isinstance(obj.get("verdict_sha"), str) and HEX_RE.fullmatch(obj["verdict_sha"]) else None
        tok = obj.get("tokens")
        # unclear: the agent asked instead of working (`F8-BRIEF: UNCLEAR`). No failure: it writes no outcome row.
        unclear = obj.get("unclear") if isinstance(obj.get("unclear"), bool) else None
        out = [row(c, "finish", session=sid, agent_id=clean(obj.get("agent_id")), id=did, type=clean(obj.get("type"), 60),
                   status=clean(obj.get("status"), 20), model=clean(obj.get("model"), 60), effort=clean(obj.get("effort"), 10),
                   tokens=tok if is_int(tok) else None, verdict=verdict, verdict_sha=sha, unclear=unclear)]
        tail = read_rows()[0] if verdict and did else []
        # The same verdict on the same commit is one report that arrived twice, not a new look at later work.
        if verdict and did and not any(r["ev"] == "finish" and (r.get("id"), r.get("verdict"), r.get("verdict_sha")) == (did, verdict, sha)
                                       for r in tail):
            idx = next((i for i, r in enumerate(tail) if r["ev"] == "decide" and r["id"] == did), None)
            phase = c.p["policy"]["kind_phase"]
            if idx is not None:
                rv = tail[idx]
                key = (rv.get("feat") or {}).get("task_key")
                if phase.get(rv.get("kind")) == "review" and key:
                    # A reviewer that already reported was resumed: it judges the latest work, not the work before its first run.
                    again = any(r["ev"] == "outcome" and r.get("by") == did for r in tail)
                    prev = [r for r in (tail if again else tail[:idx]) if is_work(r, c.p, rv.get("session"), key)]
                    if prev:
                        out.append(row(c, "outcome", session=rv.get("session"), ref=prev[-1]["id"], by=did, task_key=key,
                                       outcome="review_approve" if verdict == "APPROVE" else "review_block"))
        append_rows(out)
    return 0


# ------------------------------------------------------------------ plan

def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cmd_plan(a, c):
    """Advisory: asks the router and prints its answer. Stores nothing for `decide` (design 14.10); the ledger gets one plan row."""
    facts = loads(a.facts) if len(a.facts) <= 65536 else None
    if not isinstance(facts, dict):
        say("bad request: plan needs a JSON object of task facts")
        return 2
    p = c.p
    caps, limits = c.caps()
    cls = "readonly" if facts.get("writes") is False else "writer"
    inp = dict(facts)
    inp.setdefault("agentsAvailable", caps[cls] > 0)
    inp.setdefault("reviewAvailable", caps["readonly"] > 0)
    if a.native:
        eff = (c.mem_kb // 1024 - c.ramp_mb) if c.mem_kb is not None else None
        tiers = []
        for t in p["mem_tiers"]:
            tc = D.caps_explained(t["floor_mb"] * 1024, False, None, p)[0]
            tiers.append({"minMemAvailableMB": t["floor_mb"], "maxWorkers": tc["readonly"], "maxConcurrent": tc[cls]})
        res = {"now": iso(c.now), "maxAgeSeconds": p["router"]["max_age_s"], "tiers": tiers}
        if eff is not None:
            res["memAvailableMB"] = {"value": max(0, eff), "source": "/proc/meminfo", "observedAt": iso(c.now)}
        ex = dict(inp["execution"]) if isinstance(inp.get("execution"), dict) else {}
        ex.update({"host": {"delegation": os.environ.get("CLAUDECODE") == "1", "perAgentModel": False, "effortControl": False,
                            "speedControl": False, "nativeState": a.native},
                   "currentModel": "main",
                   "models": [{"id": "main", "available": True, "authorized": True,
                               "roles": ["controller", "research", "implementation", "review"],
                               "profiles": [{"effort": "inherit", "speed": "inherit", "units": None}]}],
                   "maxConcurrent": caps[cls], "maxWorkers": caps["readonly"], "resources": res})
        inp["execution"] = ex
    router = {"status": None}
    cli = router_cli()
    node = node_path()
    out = None
    if not cli or not os.path.isfile(cli):
        router["status"] = "missing"
        say("router missing")
    elif not node:
        router["status"] = "node_missing"
        say("node missing")
    else:
        try:
            r = subprocess.run([node, cli, json.dumps(inp)], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                               timeout=p["router"]["timeout_s"])
            if r.returncode != 0:
                router["status"] = "rejected"
                say("router rejected")
            else:
                out = loads(r.stdout)
                if isinstance(out, dict):
                    router["status"] = "ok"
                else:
                    out, router["status"] = None, "bad_output"
                    say("router bad output")
        except subprocess.TimeoutExpired:
            router["status"] = "timeout"
            say("router timeout")
        except (OSError, ValueError):
            router["status"] = "bad_output"
            say("router bad output")
    sid = clean(os.environ.get("CLAUDE_CODE_SESSION_ID"), 80)
    if out is not None:
        ex = out.get("execution") if isinstance(out.get("execution"), dict) else {}
        for k in ("mode", "workflow", "skills", "phases", "checks", "blockers", "independentReview"):
            if k in out:
                router[k] = out[k]
        if "resources" in ex:
            router["resources"] = ex["resources"]
        # The capacity the router computed from the resources we sent. execution.maxConcurrent is how many workers it plans to
        # run (0 or 1), not a capacity.
        echo = ex["resources"].get("maxConcurrent") if isinstance(ex.get("resources"), dict) else None
        if a.native and c.mem_kb is not None and is_int(echo) and echo != caps[cls]:
            say(f"caps mismatch: router {echo}, local {caps[cls]}; the lower is used")
            if echo < caps[cls]:
                caps[cls] = echo
            limits = limits + ["router_caps"]
    if "execution" not in inp:
        router["execution"] = "omitted: native state unverified"
    append_rows([row(c, "plan", session=sid or "", task_kind=clean(facts.get("kind"), 30),
                     native=a.native or "unknown", router=router["status"], skills=len(router.get("skills") or []))])
    res = {"caps": caps, "class": cls, "limited_by": limits, "mem_available_mb": c.mem_mb, "router": router}
    if a.native:
        res["native"] = {"state": a.native, "source": "caller"}
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(caps_line(c, caps, limits))
        extra = f"; skills {' '.join(router.get('skills') or [])}; checks {' '.join(router.get('checks') or [])}" \
            if router["status"] == "ok" else ""
        print(f"router: {router['status']}{extra}; {router.get('execution', 'execution passed')}")
    return 0


# ------------------------------------------------------------------ status, status-line, list, degraded path

def caps_line(c, caps, limits):
    return (f"{c.mem_text}, CPU {c.cpu_c} C: caps readonly {caps['readonly']} writer {caps['writer']} "
            f"external {caps['external']}" + (f" (limited by {', '.join(limits)})" if limits else ""))


def errors_24h(c):
    rows, ok, bad = read_rows()
    return (sum(1 for r in rows if r["ev"] == "error" and r["ts"] >= c.now - 86400) if ok else None), bad


def cmd_status(a, c):
    caps, limits = c.caps()
    cli = router_cli()
    err, bad = errors_24h(c)
    health = {"params": "ok", "ledger": "unreadable" if err is None else "ok", "error_rows_24h": err, "malformed_rows": bad,
              "router": "present" if cli and os.path.isfile(cli) else "absent", "release": RELEASE}
    if a.json:
        print(json.dumps({"caps": caps, "limited_by": limits, "mem_available_mb": c.mem_mb, "cpu_c": c.cpu_c,
                          "heavy_jobs": c.jobs, "ramp_reserved_mb": c.ramp_mb, "browser": c.browser, "core": health}))
        return 0
    print(caps_line(c, caps, limits))
    print(f"heavy jobs: {c.jobs} running, {c.ramp_mb} MB reserved for ramping, browser job: {'yes' if c.browser else 'no'}")
    print(f"core: params {health['params']}, ledger {health['ledger']}{f' ({bad} malformed rows)' if bad else ''}, "
          f"error rows in 24 h: {err}, router {health['router']}")
    return 0


def owed_count():
    d = env("F8_DEPLOY_STATE_DIR") or os.path.expanduser("~/.local/state/f8-deploy")
    try:
        with open(os.path.join(d, "owed.jsonl")) as f:
            return sum(1 for ln in f if ln.strip().startswith("{"))
    except OSError:
        return 0


def cmd_status_line(a, c):
    p = c.p
    agents = env("F8_AGENTS_DIR") or os.path.expanduser("~/.claude/agents")
    bases = {}
    for t in p["type_effort"]:
        if t.startswith("_"):
            continue
        try:
            with open(os.path.join(agents, t + ".md"), "rb") as f:
                bases[t] = hashlib.sha256(f.read()).hexdigest()
        except OSError:
            bases[t] = None
    text = ("F8-ROUTE on. Dispatch with Agent or Workflow; start description with <kind>: (after a failed acceptance <kind>+N:).\n"
            "Kinds: " + " ".join(p["kinds"]) + ". Model, effort, skills and caps are applied at spawn: do not\n"
            "pass model or effort unless the user named one (effort xhigh: allowed for the hardest root-cause, security, design;\n"
            # Test 17 caps the text at 700 characters, owed clause included: the brief rule stays one short sentence, and the
            # brief hold spells out what each line holds.
            "required on f8-reviewer/f8-analyst after +1). A brief is held without Goal: (all), Output: (readers), Scope: (judges, writers), "
            "Worktree:, Interface:, Check: (writers).\n"
            "A HOLD states the fallback.")
    n = owed_count()
    if n:
        text += f" Deploy owed: {n} (f8-deploy status)."
    stale = None                                      # null: nothing was compared
    if a.variants:
        built = (read_json(a.variants) or {}).get("bases")
        built = built if isinstance(built, dict) else {}
        stale = sorted(t for t, v in p["effort_variants"].items()
                       if isinstance(v, dict) and v and (not bases.get(t) or built.get(t) != bases[t]))
    if a.json:
        print(json.dumps({"text": text, "bases": bases, "stale_bases": stale, "owed": n}))
    else:
        print(text)
    return 0


def cmd_list(a, c):
    p = c.p
    for k, (lv, agent, _) in p["kinds"].items():
        print("\t".join([k, "/".join(p["ladder"][lv - 1]), p["policy"]["kind_phase"][k], agent]))
    return 0


def cmd_kind(a, c):
    m = re.fullmatch(r"([a-z][a-z-]*)(?:\+([0-9]))?", a.kindspec)
    kind = m and (m.group(1) if m.group(1) in c.p["kinds"] else c.p.get("kind_aliases", {}).get(m.group(1)))
    if not kind:
        say(f"unknown kind {a.kindspec}")
        return 2
    if a.n < 1:
        say("bad request: -n needs at least 1")
        return 2
    failed = int(m.group(2) or 0)
    caps, limits = c.caps()                           # the caps `decide` uses: ramping heavy jobs count here too
    adv = D.advise(kind, failed, c.usable_kb, c.browser, c.cpu_c, c.p)
    typ = a.type or adv["agent_type"]
    cap = caps["writer" if adv["writes"] else "readonly"]
    adv.update(mem_available_mb=c.mem_mb, caps=caps, limited_by=limits, may_dispatch=cap > 0)
    grant = min(a.n, cap)
    if a.json:
        print(json.dumps(dict(adv, type=typ, grant=grant, requested=a.n)))
    else:
        print(f"{kind}+{failed}: {adv['model']}/{adv['effort']} level {adv['level']}, type {typ}, cap {cap}, grant {grant} of {a.n}"
              + (f" ({adv['note']})" if adv["note"] else ""))
    return 0 if cap > 0 else 1


# ------------------------------------------------------------------ learn

def ladder_model(p, lv):
    return p["ladder"][lv - 1][0] if isinstance(lv, int) and 1 <= lv <= len(p["ladder"]) else None


def learn(rows, p, since=None):
    pol, rev = p["policy"], policy_rev(p)
    ex = {"unknown_v": 0, "malformed": 0, "feat_v": 0, "policy_rev": 0, "model_epoch": 0, "no_start": 0, "before_since": 0}
    good = []
    for r in rows:
        why = row_problem(r)
        if why:
            ex[why] += 1
        elif since is not None and r["ts"] < since:
            ex["before_since"] += 1
        else:
            good.append(r)
    started = {r.get("id"): r.get("model_resolved") for r in good if r["ev"] == "start"}
    by_ref = outcome_by_ref(good)
    est, writer_first, writer_out = {}, 0, 0
    for d in good:
        if d["ev"] != "decide" or d.get("decision") != "proceed" or d.get("kind") not in p["kinds"]:
            continue
        why = not_counted(d, started, p, rev)
        if why == "feat_v":
            ex["feat_v"] += 1
            continue
        lv, first = d.get("level"), not (d.get("failed") or d.get("failed_auto"))
        feat = d.get("feat") or {}
        if first and p["kinds"][d["kind"]][2] and feat.get("task_key"):      # the join is measured on every run, also one that
            writer_first += 1                                               # says nothing about a level
            writer_out += d["id"] in by_ref
        if why:
            ex[why] += 1
            continue
        o = by_ref.get(d["id"])
        if not first or o is None:
            continue
        cell = est.setdefault((d["kind"], feat.get("scope") or "unknown", lv), [0, 0])
        cell[0 if o == "pass" else 1] += 1
    pr = pol["prior"]
    table = [{"kind": k, "scope": s, "level": lv, "n": a + b, "pass": a, "fail": b,
              "p": round((pr["a0"] + a) / (pr["a0"] + pr["b0"] + a + b), 3)} for (k, s, lv), (a, b) in sorted(est.items(), key=str)]
    return {"rows": len(rows), "excluded": ex,
            "attribution": {"first_attempt_writers_with_key": writer_first, "with_outcome": writer_out,
                            "rate": round(writer_out / writer_first, 3) if writer_first else None},
            "estimates": table}


def cmd_learn(a, c):
    since = None
    if a.since:
        try:
            since = datetime.datetime.strptime(a.since, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc).timestamp()
        except ValueError:
            say("bad request: --since needs YYYY-MM-DD")
            return 2
    rows = []
    try:
        with open(ledger_path(), "rb") as f:
            rows = [loads(ln) for ln in f if ln.strip()]
    except FileNotFoundError:
        pass
    except OSError:
        say("outcomes unreadable")
    rep = learn(rows, c.p, since)
    if a.json:
        print(json.dumps(rep, sort_keys=True))
        return 0
    ex = rep["excluded"]
    print(f"rows {rep['rows']}; excluded: malformed {ex['malformed']}, unknown v {ex['unknown_v']}, older feat_v {ex['feat_v']}, "
          f"other policy_rev {ex['policy_rev']}, other model id {ex['model_epoch']}, no start row {ex['no_start']}")
    at = rep["attribution"]
    print(f"attribution: {at['with_outcome']} of {at['first_attempt_writers_with_key']} first-attempt writer dispatches with a task key ({at['rate']})")
    for e in rep["estimates"]:
        print(f"{e['kind']} {e['scope']} level {e['level']}: {e['pass']} pass {e['fail']} fail, p {e['p']:.3f}")
    return 0


# ------------------------------------------------------------------ params-diff

def flat(o, pre=""):
    if isinstance(o, dict) and o:
        for k, v in o.items():
            yield from flat(v, f"{pre}{k}.")
    else:
        yield pre[:-1], o


def unsafe_changes(old, new):
    """The changes of design 14.4 that a parameter-only release must not make on its own."""
    bad = []
    pa, pb = old.get("policy", {}), new.get("policy", {})
    if pb.get("risk_floor", 0) < pa.get("risk_floor", 0):
        bad.append("risk_floor lowered")
    for key in ("floor_kinds", "risk_paths", "risk_names"):
        gone = set(pa.get(key, [])) - set(pb.get(key, []))
        if gone:
            bad.append(f"{key} entry removed: {sorted(gone)}")
    for k in sorted(set(old["kinds"]) | set(new["kinds"])):
        if k not in new["kinds"] or k not in old["kinds"]:
            bad.append(f"kind {k} added or removed")
        elif new["kinds"][k][0] < old["kinds"][k][0]:
            bad.append(f"kind {k} start lowered")
        elif new["kinds"][k][1:] != old["kinds"][k][1:]:
            bad.append(f"kind {k} type or writes flag changed")
    if pa.get("switch") != pb.get("switch"):
        bad.append("switch changed")
    if pa.get("model_epoch") != pb.get("model_epoch"):
        bad.append("model_epoch changed")
    aa, ab = pa.get("arms", {}), pb.get("arms", {})
    for k, arm in ab.items():
        if k.startswith("_") or aa.get(k) == arm:
            continue
        o = aa.get(k)
        if o is None:
            bad.append(f"arm {k} added")
        elif (arm["open"] and not o["open"]) or arm["rate"] > o["rate"] or arm["incumbent"] != o["incumbent"] \
                or arm["challenger"] != o["challenger"] or arm["stop_outcomes_per_level"] > o["stop_outcomes_per_level"] \
                or arm["stop_days"] > o["stop_days"]:
            bad.append(f"arm {k} widened")
    sa, sb = old.get("skills", {}), new.get("skills", {})
    if set(sb.get("apply_types", [])) - set(sa.get("apply_types", [])):
        bad.append("skills.apply_types widened")
    if sb.get("max", 0) > sa.get("max", 0):
        bad.append("skills.max widened")
    ta, tb = old["thermal"], new["thermal"]
    if tb["soft_c"] > ta["soft_c"] or tb["hard_c"] > ta["hard_c"] or tb["soft_factor"] > ta["soft_factor"]:
        bad.append("thermal limit relaxed")
    if new.get("external_min_mb", 0) < old.get("external_min_mb", 0) or \
            new.get("heavy", {}).get("floor_mb", 0) < old.get("heavy", {}).get("floor_mb", 0):
        bad.append("memory floor lowered")
    for mem in cap_steps(old, new):
        for br in (False, True):
            for cpu in [None] + [t + d for q in (ta, tb) for t in (q["soft_c"], q["hard_c"]) for d in (-0.1, 0)]:
                ca = D.caps_explained(mem * 1024, br, cpu, old)[0]
                cb = D.caps_explained(mem * 1024, br, cpu, new)[0]
                if any(cb[k] > ca[k] for k in D.CLASSES):
                    bad.append(f"a cap raised at {mem} MB")
                    return bad
    return bad


def cap_steps(*docs):
    """Every memory value around which a cap of either file can change (caps are constant in between), and one above them all."""
    at = {0}
    for p in docs:
        at |= {t["floor_mb"] for t in p["mem_tiers"]}
        for k in D.CLASSES:
            per = p["per_agent_mb"][k]
            if per > 0:
                at |= {p["reserve_mb"] + int(per * n) for n in range(1, max(t[k] for t in p["mem_tiers"]) + 1)}
    return sorted({max(0, v + d) for v in at for d in (-1, 0, 1)} | {max(at) + 1000})


SAFE_PREFIXES = ("_", "expected", "policy.cost", "policy.prior", "policy._provenance")
HANDLED = ("mem_tiers", "reserve_mb", "per_agent_mb", "thermal", "external_min_mb", "heavy.floor_mb", "policy.risk_floor",
           "policy.floor_kinds", "policy.risk_paths", "policy.risk_names", "policy.arms", "policy.switch", "policy.model_epoch",
           "skills", "kinds")


def cmd_params_diff(a, c):
    docs = []
    for path in (a.old, a.new):
        try:
            with open(path) as f:
                docs.append(json.load(f))
        except (OSError, ValueError) as e:
            say(f"bad parameters: {type(e).__name__}")
            return 2
    old, new = docs
    try:
        load_params(a.new)
        invalid = None
    except Exception as e:  # noqa: BLE001  (any file `decide` would refuse)
        invalid = f"{type(e).__name__}: {e}"
        say(f"{os.path.basename(a.new)} is not a valid parameter file: {invalid}")
    fo, fn = dict(flat(old)), dict(flat(new))
    changed = sorted(k for k in set(fo) | set(fn) if fo.get(k, "<absent>") != fn.get(k, "<absent>"))
    for k in changed:
        print(f"{k}: {fo.get(k, '<absent>')} -> {fn.get(k, '<absent>')}")
    if not changed:
        print("no change")
    if not a.safe:
        return 0
    if invalid:
        print("UNSAFE: the new file is not valid, every `decide` would refuse it: " + invalid)
        return 1
    try:
        bad = unsafe_changes(old, new)
    except (KeyError, TypeError, IndexError, AttributeError, ValueError) as e:
        bad = [f"parameters not comparable ({type(e).__name__})"]
    other = [k for k in changed if not k.startswith(SAFE_PREFIXES) and not any(k == h or k.startswith(h + ".") for h in HANDLED)]
    bad += [f"change outside the reviewed-safe set: {k}" for k in other]
    for b in bad:
        print("UNSAFE: " + b)
    return 1 if bad else 0


# ------------------------------------------------------------------ main

def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--mem-kb", type=int, help="override the MemAvailable reading (tests)")
    common.add_argument("--cpu-c", type=float, help="override the CPU temperature reading (tests)")
    common.add_argument("--now", type=int, help="override the clock, epoch seconds (tests)")
    common.add_argument("--params", help="another parameter file")
    ap = argparse.ArgumentParser(prog="f8-route", description=__doc__.splitlines()[0], parents=[common])
    sp = ap.add_subparsers(dest="cmd")
    sp.add_parser("decide", parents=[common])
    s = sp.add_parser("plan", parents=[common])
    s.add_argument("facts")
    s.add_argument("--native", choices=("on", "off"))
    s.add_argument("--json", action="store_true")
    s = sp.add_parser("note", parents=[common])
    s.add_argument("what", choices=("start", "finish", "error"))
    s = sp.add_parser("learn", parents=[common])
    s.add_argument("--json", action="store_true")
    s.add_argument("--since")
    s = sp.add_parser("params-diff", parents=[common])
    s.add_argument("old")
    s.add_argument("new")
    s.add_argument("--safe", action="store_true")
    s = sp.add_parser("status-line", parents=[common])
    s.add_argument("--json", action="store_true")
    s.add_argument("--variants", help="the plugin's agents/variants.json: compare its base hashes with the live agent files")
    return ap, common


def main(argv=None):
    t0 = time.perf_counter()
    argv = list(sys.argv[1:] if argv is None else argv)
    ap, common = build_parser()
    if argv and argv[0] in SUBS:
        a = ap.parse_args(argv)
    else:
        b = argparse.ArgumentParser(prog="f8-route", parents=[common])
        b.add_argument("kindspec", nargs="?")
        b.add_argument("type", nargs="?")
        b.add_argument("-n", type=int, default=1)
        b.add_argument("--json", action="store_true")
        b.add_argument("--list", action="store_true")
        a = b.parse_args(argv)
        a.cmd = "list" if a.list else "kind" if a.kindspec else "status"
    a.t0 = t0
    try:
        if D_ERROR:
            raise D_ERROR
        p = load_params(a.params)
    except Exception as e:  # noqa: BLE001  (whatever is wrong with the file, the answer is the same)
        say(f"bad parameters: {type(e).__name__}: {e}")
        return 2
    fn = {"decide": cmd_decide, "plan": cmd_plan, "note": cmd_note, "learn": cmd_learn, "params-diff": cmd_params_diff,
          "status-line": cmd_status_line, "list": cmd_list, "kind": cmd_kind, "status": cmd_status}[a.cmd]
    try:
        return fn(a, Ctx(p, a.mem_kb, a.cpu_c, a.now))
    except Exception as e:  # noqa: BLE001
        if a.cmd != "decide":
            raise
        # Last resort: exit 1 means hold, so an unforeseen error must not end in Python's exit 1. The spawn passes through on 2.
        say(f"decide failed: {type(e).__name__}")
        append_rows([{"v": LEDGER_V, "ev": "error", "ts": int(time.time()), "session": "", "where": "decide", "kind": type(e).__name__,
                      "detail": "unhandled"}])
        return 2


if __name__ == "__main__":
    sys.exit(main())
