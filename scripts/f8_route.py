#!/usr/bin/env python3
"""f8-route: the decision core for dispatch (docs/F8-ROUTE-DESIGN-20261210.md, slice A).

One program, several entry points: `decide` (the Claude Code mod asks it per spawn), `plan` (the model asks once per task),
`note` (ledger rows), `learn` (a report from the ledger, writes nothing), `params-diff`, `status-line`, bare `f8-route`
(caps now) and `f8-route KIND[+N]` (the degraded path). Every number is in f8_dispatch_params.json next to this file.
Standard library only. Exit 0 = proceed, 1 = hold, 2 = usage or bad parameters. Router, worker slice and ledger trouble
never change the exit code. The ledger and the state directory never hold prompt text, description text or paths.
"""
import argparse
import datetime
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
import f8_dispatch as D  # noqa: E402  (the unchanged advisor: caps, thermal, meminfo)

SCHEMAS = (1, 2)
PARAMS_SCHEMA = 1
LEDGER_V = 2
MIN_RISK_FLOOR = 5            # the level the user's rule gives permissions, security and CI work
FAILED = ("review_block", "redispatched", "reverted")
FAMILIES = ("haiku", "sonnet", "opus", "fable")
SUBS = ("decide", "plan", "note", "learn", "params-diff", "status-line")
SKILL_TAIL = " Load each with the Skill tool when you reach the step it covers; skip one that does not apply."
KIND_RE = re.compile(r"^\s*([a-z][a-z-]{1,24})(\+([0-9]))?:\s")
TOKEN_RE = re.compile(r"[A-Za-z0-9_.@+~/-]+")
EXT_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,4}$")
WT_RE = re.compile(r"worktrees/([A-Za-z0-9][A-Za-z0-9._-]*)")
BR_RE = re.compile(r"\bbranch[ :=]+[`\"']?([A-Za-z0-9][A-Za-z0-9._/-]*)")
ACCEPT_RE = re.compile(r"\btest_[A-Za-z0-9_]+\.py|\.test\.(?:py|ts|tsx|js|mjs)\b|\b(?:pytest|vitest|unittest|playwright)\b"
                       r"|\b(?:npm|pnpm|yarn|cargo|go) (?:run )?test\b")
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
    if not (MIN_RISK_FLOOR <= pol["risk_floor"] <= top):
        raise ValueError("policy.risk_floor must be between %d and the top level" % MIN_RISK_FLOOR)
    if pol["switch"]["auto"] is not False:
        raise ValueError("policy.switch.auto must be false until the S5 change")
    for k, arm in pol["arms"].items():
        if k.startswith("_"):
            continue
        if k not in kinds or k in pol["floor_kinds"]:
            raise ValueError(f"arm {k}: unknown kind or a floor kind")
        if not (kinds[k][0] <= arm["incumbent"] <= arm["challenger"] <= top):
            raise ValueError(f"arm {k}: levels must satisfy start <= incumbent <= challenger <= top")
        if not (0 < arm["rate"] <= 1) or arm["stop_outcomes_per_level"] < 1 or arm["stop_days"] < 1:
            raise ValueError(f"arm {k}: bad rate or stop")
    ac = p["agent_classes"]
    if ac.get("*") not in ("readonly", "writer") or any(v not in ("readonly", "writer") for k, v in ac.items() if not k.startswith("_")):
        raise ValueError("agent_classes values must be readonly or writer, with a '*' entry")
    for k in ("retry_after_s", "max_retries"):
        if not isinstance(p["hold"][k], int) or p["hold"][k] < 0:
            raise ValueError("hold." + k)
    return p


def load_params(path=None):
    return validate(D.load_params(path or D.PARAMS))


def policy_rev(p):
    """12 hex of the parts that define strata: changing a threshold, a cost or the prior keeps all history (design 14.6)."""
    pol = p["policy"]
    arms = {k: [a["incumbent"], a["challenger"]] for k, a in pol["arms"].items() if not k.startswith("_")}
    blob = json.dumps([p["ladder"], p["kinds"], pol["risk_paths"], pol["scope"], arms], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


# ------------------------------------------------------------------ ledger and state

def append_rows(rows):
    """One O_APPEND write per row, so concurrent writers never interleave a row. Never raises; False on failure."""
    try:
        os.makedirs(ledger_dir(), exist_ok=True)
        fd = os.open(ledger_path(), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    except OSError as e:
        say(f"ledger not writable ({type(e).__name__})")
        return False
    try:
        for r in rows:
            os.write(fd, (json.dumps(r, separators=(",", ":")) + "\n").encode())
        return True
    except OSError as e:
        say(f"ledger write failed ({type(e).__name__})")
        return False
    finally:
        os.close(fd)


def read_rows(tail_rows=None):
    """(rows, ok). A missing ledger is empty and ok; an unreadable one is not ok. Rows of an unknown version are skipped."""
    path = ledger_path()
    start = 0
    try:
        with open(path, "rb") as f:
            size = f.seek(0, 2)
            start = max(0, size - 4_000_000) if tail_rows else 0
            f.seek(start)
            data = f.read()
    except FileNotFoundError:
        return [], True
    except OSError:
        return [], False
    lines = data.split(b"\n")
    if start:
        lines = lines[1:]
    rows = []
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("v") == LEDGER_V:
            rows.append(r)
    return (rows[-tail_rows:] if tail_rows else rows), True


def task_salt():
    """Created once in the state directory, mode 0600 (link() makes the creation atomic between processes)."""
    sd, path = state_dir(), os.path.join(state_dir(), "salt")
    try:
        with open(path) as f:
            v = f.read().strip()
        if v:
            return v
    except OSError:
        pass
    try:
        os.makedirs(sd, mode=0o700, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.write(fd, os.urandom(16).hex().encode())
        os.close(fd)
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
        finally:
            os.unlink(tmp)
        with open(path) as f:
            return f.read().strip() or None
    except OSError:
        return None


def write_json_atomic(path, obj):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def read_json(path):
    try:
        with open(path) as f:
            v = json.load(f)
        return v if isinstance(v, dict) else None
    except (OSError, ValueError):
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
            except (OSError, ValueError):
                self.mem_kb = None
        self.cpu_c = cpu_c if cpu_c is not None else D.cpu_max_c(env("F8_THERMAL_DIR") or "/sys/class/thermal")
        self.jobs, self.ramp_mb, self.browser = heavy_state(p, self.now)

    def caps(self):
        """(caps, limits) from memory less what ramping heavy jobs will take, the browser flag and temperature."""
        lim = []
        if self.mem_kb is None:
            lim.append("mem_unreadable")
            kb = next(t["floor_mb"] for t in self.p["mem_tiers"][::-1] if t["floor_mb"] > 0) * 1024
        else:
            kb = max(0, self.mem_kb - self.ramp_mb * 1024)
        c, more = D.caps_explained(kb, self.browser, self.cpu_c, self.p)
        return c, lim + more

    @property
    def mem_mb(self):
        return None if self.mem_kb is None else self.mem_kb // 1024


def heavy_state(p, now):
    """(jobs, ramp_reserved_mb, browser) from the f8-heavy .info files (`epoch need`); garbage counts as a ramping browser job."""
    h = p["heavy"]
    base = env("F8_HEAVY_LOCK") or "/tmp/f8-heavy.lock"
    jobs = ramp = 0
    browser = False
    bneed = h["need_mb"]["H1"]
    for i in range(1, h["slots"] + 1):
        try:
            with open((base if i == 1 else f"{base}.{i}") + ".info") as f:
                txt = f.read().strip()
        except OSError:
            continue
        if not txt:
            continue
        jobs += 1
        parts = txt.split()
        if len(parts) == 2 and all(x.isdigit() for x in parts):
            t, n = int(parts[0]), int(parts[1])
            browser = browser or n >= bneed
            if now - t < h["ramp_s"]:
                ramp += n
        else:
            browser, ramp = True, ramp + bneed
    return jobs, ramp, browser


# ------------------------------------------------------------------ features

def parse_kind(desc, prompt, kinds):
    """(kind, failed, source, raw): the prefix of the description, else of the first prompt line."""
    raw = None
    for src, text in (("description", desc), ("prompt", prompt[:200].split("\n", 1)[0])):
        m = KIND_RE.match(text)
        if not m:
            continue
        if m.group(1) in kinds:
            return m.group(1), int(m.group(3) or 0), src, None
        raw = raw or (m.group(1), src)
    return (None, 0, raw[1], raw[0]) if raw else (None, 0, "none", None)


def path_tokens(text):
    out = set()
    for m in TOKEN_RE.finditer(text):
        t = m.group().rstrip(".")
        if 3 <= len(t) <= 200 and re.search(r"[A-Za-z0-9]", t) and ("/" in t or EXT_RE.search(t)):
            out.add(t)
    return out


def features(p, desc, prompt):
    toks = path_tokens(prompt + "\n" + desc)
    pol = p["policy"]
    risk = "high" if any(r in t for t in toks for r in pol["risk_paths"]) else "normal"
    n = len(toks)
    scope = "single" if n <= pol["scope"]["single_max"] else "multi" if n <= pol["scope"]["multi_max"] else "large"
    m = WT_RE.search(prompt) or WT_RE.search(desc) or BR_RE.search(prompt) or BR_RE.search(desc)
    key = None
    if m:
        salt = task_salt()
        if salt:
            key = hashlib.sha256(salt.encode() + b"\0" + m.group(1).encode()).hexdigest()[:12]
    return {"risk": risk, "scope": scope, "accept": bool(ACCEPT_RE.search(prompt)), "task_key": key,
            "touches": []}


def class_of(p, typ, kind=None):
    ac = p["agent_classes"]
    typ = next((b for b, v in p["effort_variants"].items() if isinstance(v, dict) and typ in v.values()), typ)   # a variant is its base
    if typ in ac and not typ.startswith("_") and typ != "*":
        return ac[typ]
    if kind in p["kinds"]:
        return "writer" if p["kinds"][kind][2] else "readonly"
    return ac["*"]


# ------------------------------------------------------------------ outcomes and arms

def outcome_by_ref(rows):
    """ref -> 'pass' | 'fail'. One dispatch has one outcome: a failed row wins over an approval of the same ref."""
    out = {}
    for r in rows:
        if r.get("ev") != "outcome" or not r.get("ref"):
            continue
        if r.get("outcome") in FAILED:
            out[r["ref"]] = "fail"
        elif r.get("outcome") == "review_approve" and out.get(r["ref"]) != "fail":
            out[r["ref"]] = "pass"
    return out


def failed_auto(rows, session, key):
    """Distinct dispatches with a failed outcome for this session and key since the latest approval of that key."""
    mine = [r for r in rows if r.get("ev") == "outcome" and r.get("session") == session and r.get("task_key") == key]
    last = max((i for i, r in enumerate(mine) if r.get("outcome") == "review_approve"), default=-1)
    return len({r.get("ref") for r in mine[last + 1:] if r.get("outcome") in FAILED})


def family(model_id):
    return next((f for f in FAMILIES if isinstance(model_id, str) and f in model_id), None)


def epoch_mismatches(rows, p):
    """{(family, resolved_id)} where a start row resolved a family to an id other than policy.model_epoch."""
    ep, bad = p["policy"]["model_epoch"], set()
    for r in rows:
        if r.get("ev") == "start":
            mid = r.get("model_resolved")
            fam = family(mid)
            if fam and ep.get(fam) and mid != ep[fam]:
                bad.add((fam, mid))
    return bad


def arm_state(rows, kind, arm, p, now):
    """Whether the arm has reached its stop, from the whole ledger."""
    by_ref = outcome_by_ref(rows)
    fv = p["policy"]["feat_v"]
    mine = [r for r in rows if r.get("ev") == "decide" and r.get("kind") == kind and r.get("decision") == "proceed"
            and r.get("assign") in ("incumbent", "challenger") and r.get("feat_v") == fv]
    n = {arm["incumbent"]: 0, arm["challenger"]: 0}
    for r in mine:
        if r.get("id") in by_ref and r.get("level") in n:
            n[r["level"]] += 1
    first = min((r["ts"] for r in mine), default=None)
    by_count = min(n.values()) >= arm["stop_outcomes_per_level"]
    by_age = first is not None and now - first >= arm["stop_days"] * 86400
    return {"closed": by_count or by_age, "n": n, "first_ts": first}


# ------------------------------------------------------------------ skills (worker slice of agent-skills)

def router_paths():
    """(router cli, worker cli, revision) of the installed agent-skills plugin; F8_ROUTER_CLI and F8_WORKER_CLI override."""
    cli, worker, rev = env("F8_ROUTER_CLI"), env("F8_WORKER_CLI"), None
    if not cli and not worker:
        ent = ((read_json(os.path.expanduser("~/.claude/plugins/installed_plugins.json")) or {}).get("plugins") or {}) \
            .get("agent-skills@waydefu-agent-skills")
        if isinstance(ent, list) and ent and isinstance(ent[0], dict) and isinstance(ent[0].get("installPath"), str):
            cli = os.path.join(ent[0]["installPath"], "router", "cli.mjs")
            rev = str(ent[0].get("gitCommitSha") or ent[0].get("version") or "")[:12] or None
    if worker is None and cli:
        worker = os.path.join(os.path.dirname(cli), "worker-cli.mjs")
    if rev is None and (env("F8_ROUTER_CLI") or env("F8_WORKER_CLI")):
        try:
            st = os.stat(worker or cli)
            rev = hashlib.sha256(f"{worker or cli}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:12]
        except OSError:
            rev = None
    return cli, worker, rev


def slice_for(c, session, phase, writes, risk, size):
    """(slice or None, router_rev). Cached per session and key so node starts once per distinct slice."""
    cli, worker, rev = router_paths()
    if not worker or not os.path.isfile(worker):
        return None, rev                      # no worker-cli yet: the normal case today, silent
    sid = clean(session, 80) or "none"
    plan = read_json(os.path.join(state_dir(), "plans", sid + ".json")) or {}
    pid = plan.get("id") if isinstance(plan.get("id"), str) else None
    key = "|".join([rev or "-", phase, "w" if writes else "r", "high" if risk == "high" else "medium", size, pid or "-"])
    cache_path = os.path.join(state_dir(), "slices", sid + ".json")
    cache = read_json(cache_path) or {}
    if isinstance(cache.get(key), dict):
        return cache[key], rev
    node = node_path()
    if not node:
        say("worker slice unavailable: node missing")
        return None, rev
    facts = {"phase": phase, "writes": writes, "risk": "high" if risk == "high" else "medium", "size": size}   # router vocabulary
    if isinstance(plan.get("facts"), dict):
        facts["task"] = plan["facts"]
    try:
        r = subprocess.run([node, worker, json.dumps(facts)], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=c.p["router"]["worker_timeout_s"])
        out = json.loads(r.stdout) if r.returncode == 0 else None
    except subprocess.TimeoutExpired:
        say("worker slice unavailable: timeout")
        return None, rev
    except (OSError, ValueError):
        out = None
    ok = isinstance(out, dict) and out.get("contract") == 2 and isinstance(out.get("skills"), list) \
        and all(isinstance(s, str) and SKILL_ID_RE.fullmatch(s) for s in out["skills"])
    if not ok:
        say("worker slice unavailable: failed or unknown contract")
        return None, rev
    cache[key] = {"skills": out["skills"],
                  "source": out.get("source") if out.get("source") in ("task", "phase-default") else "phase-default"}
    try:
        write_json_atomic(cache_path, cache)
    except OSError:
        pass
    return cache[key], rev


def skills_for(c, req, kind, typ, cls, feat, prompt):
    p = c.p
    res = {"routed": [], "device": [], "source": "unavailable", "applied": False}
    if kind is None or feat is None:
        return res, None, None
    sl, rev = slice_for(c, req.get("session"), p["policy"]["kind_phase"][kind], cls == "writer", feat["risk"], feat["scope"])
    if sl is None:
        return res, None, rev
    mx = p["skills"]["max"]
    routed = [s for s in sl["skills"] if not re.search(r"(?<![a-z0-9-])" + re.escape(s) + r"(?![a-z0-9-])", prompt)][:mx]
    res.update(routed=routed, source=sl["source"])
    if typ in p["skills"]["apply_types"] and routed and "[f8-route]" not in prompt:
        res["applied"] = True
        line = "[f8-route] Skills for this piece: " + ", ".join("agent-skills:" + s for s in routed) + "." + SKILL_TAIL
        return res, line, rev
    return res, None, rev


# ------------------------------------------------------------------ decide

def hold_text(reason, did, hold, detail):
    return (f"f8-route HOLD {reason}: {detail} Not now.\n"
            "Fallback: do this piece inline, or dispatch it after a running agent reports.\n"
            f"Retry no sooner than {hold['retry_after_s']} s; after {hold['max_retries']} tries report it as not done. [{did}]")


def row(c, ev, **kw):
    r = {"v": LEDGER_V, "ev": ev, "ts": c.now}
    r.update(kw)
    return r


def decide(req, c):
    """(response, rows to append). Everything the policy needs is read here; nothing of the text leaves this function."""
    p, pol = c.p, c.p["policy"]
    s1 = req["schema"] == 1
    kinds, ladder, top = p["kinds"], p["ladder"], len(p["ladder"])
    session, tuid = clean(req.get("session")) or "", clean(req.get("tool_use_id")) or ""
    typ = clean(req.get("type"), 60) or ""
    desc = str(req.get("description") or "")[:4096]
    prompt = req.get("prompt_head" if s1 else "prompt")
    prompt = prompt[:65536] if isinstance(prompt, str) else ""
    model_call, effort_call = clean(req.get("model"), 40), clean(req.get("effort"), 10)
    workflow = req.get("workflow") if isinstance(req.get("workflow"), dict) else None
    kind, failed, ksrc, kraw = parse_kind(desc, prompt, kinds)
    feat = None if s1 else features(p, desc, prompt)
    cls = class_of(p, typ, kind)
    did = "d-" + os.urandom(6).hex()
    rows, limited = [], []

    caps, limits = c.caps()
    limited += limits
    if c.mem_kb is None:
        rows.append(row(c, "error", session=session, where="decide", kind="mem_unreadable", detail="MemAvailable"))
        say("memory unreadable")
    running = {"readonly": 0, "writer": 0}
    for t in list(req.get("running") or []) + list(req.get("pending") or []):
        if isinstance(t, (str, dict)):
            known = t.get("class") if isinstance(t, dict) else None       # the class `decide` gave that agent, when the mod kept it
            running[known if known in ("readonly", "writer") else class_of(p, clean(t.get("type") if isinstance(t, dict) else t, 60))] += 1

    tail, ok = read_rows(2000)
    if not ok:
        limited.append("outcomes_unreadable")
        say("outcomes unreadable")
    mine = [r for r in tail if r.get("session") == session]
    fa = failed_auto(mine, session, feat["task_key"]) if feat and feat["task_key"] and kind else 0
    failed_total = max(failed, fa)

    bad_epoch = epoch_mismatches(tail, p)
    seen = {(r.get("family"), r.get("to")) for r in tail if r.get("ev") == "policy" and r.get("what") == "epoch"}
    for fam, mid in sorted(bad_epoch - seen):
        rows.append(row(c, "policy", what="epoch", family=fam, to=mid, **{"from": pol["model_epoch"][fam]}))

    floor = start = level = assign = assign_u = effort_target = model = None
    model_source = "call" if model_call else "definition"
    if kind:
        base = kinds[kind][0]
        floor = base if kind in pol["floor_kinds"] else 1
        if cls == "writer" and feat and feat["risk"] == "high":
            floor = max(floor, pol["risk_floor"])
        start, assign = max(base, floor), "prior"
        arm = pol["arms"].get(kind)
        if arm and arm["open"] and start == arm["incumbent"] and feat and feat["risk"] != "high" and failed_total == 0 \
                and feat["task_key"] and not model_call:
            fams = {family(ladder[arm[k] - 1][0]) for k in ("incumbent", "challenger")}
            if not {f for f, _ in bad_epoch} & fams:
                full, _ = read_rows()
                st = arm_state(full, kind, arm, p, c.now)
                if st["closed"]:
                    if not any(r.get("ev") == "policy" and r.get("what") == "arm_closed" and r.get("kind") == kind for r in full):
                        rows.append(row(c, "policy", what="arm_closed", kind=kind, counts={str(k): v for k, v in st["n"].items()}))
                else:
                    assign_u = int(hashlib.sha256((session + tuid).encode()).hexdigest()[:8], 16) / 2 ** 32
                    chal = assign_u < arm["rate"]
                    start, assign = arm["challenger"] if chal else arm["incumbent"], "challenger" if chal else "incumbent"
        level = min(start + failed_total, top)
        effort_target = ladder[level - 1][1]
        if not model_call:
            model, model_source = ladder[level - 1][0], "policy"

    type_out = None
    base_effort = p["type_effort"].get(typ)
    if kind and typ != "f8-reviewer" and base_effort and effort_target != base_effort and not model_call and not effort_call \
            and not workflow:
        v = (p["effort_variants"].get(typ) or {}).get(effort_target)
        if v and typ in (req.get("stale_bases") or []):
            say("variant stale")
        elif v:
            type_out = v
    effort_gap = effort_target if kind and base_effort and effort_target != base_effort and type_out is None and not effort_call else None

    hold = None
    cap = caps[cls]
    reason = "thermal_hard" if "thermal_hard" in limits else "mem_floor" if cap == 0 else "cap" if running[cls] >= cap else None
    if reason:
        detail = {"cap": f"{running[cls]} {cls} agents running, cap {cap} at MemAvailable {c.mem_mb} MB.",
                  "mem_floor": f"MemAvailable {c.mem_mb} MB leaves no room for a {cls} agent.",
                  "thermal_hard": f"CPU at {c.cpu_c} C, at or above {p['thermal']['hard_c']} C."}[reason]
        hold = {"reason": reason, "text": hold_text(reason, did, p["hold"], detail), "retry_after_s": p["hold"]["retry_after_s"],
                "max_retries": p["hold"]["max_retries"]}

    skills, line, rev = ({"routed": [], "device": [], "source": "unavailable", "applied": False}, None, None)
    if not hold and not s1:
        skills, line, rev = skills_for(c, req, kind, typ, cls, feat, prompt)

    note = None
    if kind and kinds[kind][0] + failed_total > top:
        note = f"level {top} already failed: hand the whole batch to fable for one final review, or report to the user"
    resp = {"schema": req["schema"], "id": did, "decision": "hold" if hold else "proceed", "model": model, "type": type_out,
            "effort_target": effort_target, "kind": kind, "kind_source": ksrc, "failed": failed, "failed_auto": fa, "floor": floor,
            "start": start, "level": level, "assign": assign, "class": cls, "model_source": model_source,
            "skills": skills, "skills_line": line, "caps": caps, "running": running, "limited_by": limited,
            "facts": {"mem_available_mb": c.mem_mb, "cpu_c": c.cpu_c, "heavy_jobs": c.jobs, "ramp_reserved_mb": c.ramp_mb,
                      "browser": c.browser},
            "note": note, "hold": hold}
    if s1:
        for k in ("type", "failed_auto", "floor", "start", "assign", "skills", "skills_line"):
            resp.pop(k)
    drow = row(c, "decide", session=session, id=did, tool_use_id=tuid, parent_agent=clean(req.get("parent_agent")), type=typ,
               **{"class": cls}, kind=kind, kind_raw=kraw, kind_source=ksrc, failed=failed, failed_auto=fa,
               feat=feat, floor=floor, start=start, level=level, assign=assign, assign_u=assign_u, model_call=model_call,
               model_applied=model, model_source=model_source, effort_target=effort_target, type_applied=type_out,
               type_mismatch=bool(kind and typ != kinds[kind][1]), effort_gap=effort_gap, skills=skills["routed"],
               skills_device=[], skills_source=skills["source"], skills_applied=skills["applied"], router_rev=rev,
               background=req.get("background") if isinstance(req.get("background"), bool) else None,
               workflow_run=clean(workflow.get("run"), 60) if workflow else None,
               workflow_index=workflow.get("index") if workflow and isinstance(workflow.get("index"), int) else None,
               decision=resp["decision"], hold_reason=hold["reason"] if hold else None, caps=caps, running=running,
               mem_available_mb=c.mem_mb, cpu_c=c.cpu_c, heavy_jobs=c.jobs, ramp_reserved_mb=c.ramp_mb, limited_by=limited,
               host_version=clean(req.get("host_version"), 20), release=RELEASE, policy_rev=policy_rev(p),
               feat_v=pol["feat_v"], schema=req["schema"])
    rows.insert(0, drow)
    # Only a declared +N says the previous dispatch failed. The program's own count must not mark it: one BLOCK would then
    # turn every later dispatch of the worktree into a failure and climb to the top level.
    if not hold and failed >= 1 and kind and feat and feat["task_key"]:
        prev = [r for r in tail if r.get("ev") == "decide" and r.get("decision") == "proceed" and r.get("session") == session
                and r.get("kind") == kind and (r.get("feat") or {}).get("task_key") == feat["task_key"]]
        if prev:
            rows.append(row(c, "outcome", session=session, ref=prev[-1]["id"], outcome="redispatched", by=did,
                            task_key=feat["task_key"]))
    return resp, rows


def read_request(stdin_text):
    try:
        req = json.loads(stdin_text)
    except ValueError:
        req = None
    if not isinstance(req, dict) or req.get("schema") not in SCHEMAS:
        return None
    for k in ("running", "pending", "stale_bases"):
        if req.get(k) is not None and not isinstance(req[k], list):
            return None
    return req


def cmd_decide(a, c):
    req = read_request(sys.stdin.read())
    if req is None:
        say("bad request: not JSON, or a schema other than 1 or 2")
        return 2
    resp, rows = decide(req, c)
    append_rows(rows)
    print(json.dumps(resp, ensure_ascii=False))
    return 1 if resp["decision"] == "hold" else 0


# ------------------------------------------------------------------ note

def cmd_note(a, c):
    try:
        obj = json.loads(sys.stdin.read())
    except ValueError:
        obj = None
    if not isinstance(obj, dict):
        say("bad request: note needs a JSON object on stdin")
        return 2
    sid = clean(obj.get("session")) or ""
    did = obj.get("id") if isinstance(obj.get("id"), str) and ID_RE.fullmatch(obj["id"]) else None
    if a.what == "start":
        append_rows([row(c, "start", id=did, agent_id=clean(obj.get("agent_id")), model_resolved=clean(obj.get("model_resolved"), 60))])
    elif a.what == "error":
        detail = re.sub(r"[^A-Za-z0-9 _.:,=-]", "?", str(obj.get("detail") or ""))[:120]
        append_rows([row(c, "error", session=sid, where=clean(obj.get("where"), 40), kind=clean(obj.get("kind"), 40), detail=detail)])
    else:
        verdict = obj.get("verdict") if obj.get("verdict") in ("APPROVE", "BLOCK") else None
        sha = obj.get("verdict_sha") if isinstance(obj.get("verdict_sha"), str) and HEX_RE.fullmatch(obj["verdict_sha"]) else None
        tok = obj.get("tokens")
        out = [row(c, "finish", session=sid, agent_id=clean(obj.get("agent_id")), id=did, type=clean(obj.get("type"), 60),
                   status=clean(obj.get("status"), 20), model=clean(obj.get("model"), 60), effort=clean(obj.get("effort"), 10),
                   tokens=tok if isinstance(tok, int) and not isinstance(tok, bool) else None, verdict=verdict, verdict_sha=sha)]
        if verdict and did:
            tail, _ = read_rows(2000)
            idx = next((i for i, r in enumerate(tail) if r.get("ev") == "decide" and r.get("id") == did), None)
            phase = c.p["policy"]["kind_phase"]
            if idx is not None:
                rv = tail[idx]
                key = (rv.get("feat") or {}).get("task_key")
                if phase.get(rv.get("kind")) == "review" and key:
                    prev = [r for r in tail[:idx] if r.get("ev") == "decide" and r.get("decision") == "proceed"
                            and r.get("session") == rv.get("session") and (r.get("feat") or {}).get("task_key") == key
                            and phase.get(r.get("kind")) != "review"]
                    if prev:
                        out.append(row(c, "outcome", session=rv.get("session"), ref=prev[-1]["id"], by=did, task_key=key,
                                       outcome="review_approve" if verdict == "APPROVE" else "review_block"))
        append_rows(out)
    return 0


# ------------------------------------------------------------------ plan

def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cmd_plan(a, c):
    try:
        facts = json.loads(a.facts) if len(a.facts) <= 65536 else None
    except ValueError:
        facts = None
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
    cli, _, _ = router_paths()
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
                out = json.loads(r.stdout)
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
    plan_id = None
    sid = clean(os.environ.get("CLAUDE_CODE_SESSION_ID"), 80)
    if out is not None:
        ex = out.get("execution") if isinstance(out.get("execution"), dict) else {}
        for k in ("mode", "workflow", "skills", "phases", "checks", "blockers", "independentReview"):
            if k in out:
                router[k] = out[k]
        if "resources" in ex:
            router["resources"] = ex["resources"]
        echo = ex.get("maxConcurrent")
        if a.native and c.mem_kb is not None and isinstance(echo, int) and not isinstance(echo, bool) and echo != caps[cls]:
            say(f"caps mismatch: router {echo}, local {caps[cls]}; the lower is used")
            if echo < caps[cls]:
                caps[cls] = echo
            limits = limits + ["router_caps"]
        if sid:
            plan_id = "p-" + hashlib.sha256(f"{sid}|{c.now}|{json.dumps(facts, sort_keys=True)}".encode()).hexdigest()[:12]
            try:
                pd = os.path.join(state_dir(), "plans")
                write_json_atomic(os.path.join(pd, sid + ".json"), {"id": plan_id, "ts": c.now, "facts": facts})
                for f in os.listdir(pd):
                    fp = os.path.join(pd, f)
                    if os.path.getmtime(fp) < c.now - 7 * 86400:
                        os.unlink(fp)
            except OSError:
                pass
    if "execution" not in inp:
        router["execution"] = "omitted: native state unverified"
    append_rows([row(c, "plan", session=sid or "", plan=plan_id, task_kind=clean(facts.get("kind"), 30),
                     native=a.native or "unknown", router=router["status"], skills=len(router.get("skills") or []))])
    res = {"caps": caps, "class": cls, "limited_by": limits, "mem_available_mb": c.mem_mb, "router": router, "plan": plan_id}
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
    return (f"MemAvailable {c.mem_mb} MB, CPU {c.cpu_c} C: caps readonly {caps['readonly']} writer {caps['writer']} "
            f"external {caps['external']}" + (f" (limited by {', '.join(limits)})" if limits else ""))


def errors_24h(c):
    rows, ok = read_rows(2000)
    return sum(1 for r in rows if r.get("ev") == "error" and r.get("ts", 0) >= c.now - 86400) if ok else None


def cmd_status(a, c):
    caps, limits = c.caps()
    cli, worker, _ = router_paths()
    err = errors_24h(c)
    health = {"params": "ok", "ledger": "unreadable" if err is None else "ok", "error_rows_24h": err,
              "router": "present" if cli and os.path.isfile(cli) else "absent",
              "worker_slice": "present" if worker and os.path.isfile(worker) else "absent", "release": RELEASE}
    if a.json:
        print(json.dumps({"caps": caps, "limited_by": limits, "mem_available_mb": c.mem_mb, "cpu_c": c.cpu_c,
                          "heavy_jobs": c.jobs, "ramp_reserved_mb": c.ramp_mb, "browser": c.browser, "core": health}))
        return 0
    print(caps_line(c, caps, limits))
    print(f"heavy jobs: {c.jobs} running, {c.ramp_mb} MB reserved for ramping, browser job: {'yes' if c.browser else 'no'}")
    print(f"core: params {health['params']}, ledger {health['ledger']}, error rows in 24 h: {err}, router {health['router']}, "
          f"worker slice {health['worker_slice']}")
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
            "required on f8-reviewer after +1). In a brief, name the worktree, the interface and the check that must pass.\n"
            "Do not read MemAvailable; a HOLD states the fallback.")
    n = owed_count()
    if n:
        text += f" Deploy owed: {n} (f8-deploy status)."
    if a.json:
        print(json.dumps({"text": text, "bases": bases, "owed": n}))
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
    if not m or m.group(1) not in c.p["kinds"]:
        say(f"unknown kind {a.kindspec}")
        return 2
    kind, failed = m.group(1), int(m.group(2) or 0)
    adv = D.advise(kind, failed, c.mem_kb if c.mem_kb is not None else 0, c.browser, c.cpu_c, c.p)
    typ = a.type or adv["agent_type"]
    cap = adv["caps"]["writer" if adv["writes"] else "readonly"]
    grant = min(a.n, cap)
    if a.json:
        print(json.dumps(dict(adv, type=typ, grant=grant, requested=a.n)))
    else:
        print(f"{kind}+{failed}: {adv['model']}/{adv['effort']} level {adv['level']}, type {typ}, cap {cap}, grant {grant} of {a.n}"
              + (f" ({adv['note']})" if adv["note"] else ""))
    return 0 if cap > 0 else 1


# ------------------------------------------------------------------ learn

def beta_weights(a, b, n=2000):
    xs = [(i + 0.5) / n for i in range(n)]
    logs = [(a - 1) * math.log(x) + (b - 1) * math.log(1 - x) for x in xs]
    m = max(logs)
    w = [math.exp(v - m) for v in logs]
    s = sum(w)
    return [v / s for v in w]


def p_gain(lo, hi, prior, d, n=2000):
    """P(p_hi - p_lo > d) by integration over a fixed grid: the same ledger always gives the same number."""
    wl = beta_weights(prior["a0"] + lo[0], prior["b0"] + lo[1], n)
    wh = beta_weights(prior["a0"] + hi[0], prior["b0"] + hi[1], n)
    tail = [0.0] * (n + 1)
    for i in range(n - 1, -1, -1):
        tail[i] = tail[i + 1] + wh[i]
    total = 0.0
    for i, w in enumerate(wl):
        j = max(0, math.floor(i + d * n) + 1)
        total += w * (tail[j] if j <= n else 0.0)
    return total


def delta_star(cost, lo, hi):
    u, top = cost["level_units"], len(cost["level_units"])

    def nxt(x):
        return min(x + 1, top)
    r, m = cost["review_units"], cost["prior_mean"]
    w = u[nxt(lo) - 1] + r + (1 - m) * (u[nxt(nxt(lo)) - 1] + r)
    return (u[hi - 1] - u[lo - 1]) / w


def ladder_model(p, lv):
    return p["ladder"][lv - 1][0] if isinstance(lv, int) and 1 <= lv <= len(p["ladder"]) else None


def learn(rows, p, since=None):
    pol, ex = p["policy"], {"unknown_v": 0, "feat_v": 0, "model_epoch": 0, "before_since": 0}
    good = []
    for r in rows:
        if r.get("v") != LEDGER_V:
            ex["unknown_v"] += 1
        elif since is not None and r.get("ts", 0) < since:
            ex["before_since"] += 1
        else:
            good.append(r)
    resolved = {r.get("id"): r.get("model_resolved") for r in good if r.get("ev") == "start"}
    by_ref = outcome_by_ref(good)
    est, arms_n, spend, writer_first, writer_out = {}, {}, {}, 0, 0
    for d in good:
        if d.get("ev") != "decide" or d.get("decision") != "proceed" or d.get("kind") not in p["kinds"]:
            continue
        if d.get("feat_v") != pol["feat_v"]:
            ex["feat_v"] += 1
            continue
        mid, lv = resolved.get(d["id"]), d.get("level")
        fam = family(ladder_model(p, lv))
        if mid and fam and pol["model_epoch"].get(fam) and family(mid) == fam and mid != pol["model_epoch"][fam]:
            ex["model_epoch"] += 1
            continue
        arm = pol["arms"].get(d["kind"])
        if arm and d.get("assign") == "challenger":
            spend[d["kind"]] = spend.get(d["kind"], 0) + 1
        if d.get("failed") or d.get("failed_auto"):
            continue
        feat = d.get("feat") or {}
        if p["kinds"][d["kind"]][2] and feat.get("task_key"):
            writer_first += 1
            writer_out += d["id"] in by_ref
        o = by_ref.get(d["id"])
        if o is None:
            continue
        cell = est.setdefault((d["kind"], feat.get("scope") or "unknown", lv), [0, 0])
        cell[0 if o == "pass" else 1] += 1
        if arm and d.get("assign") in ("incumbent", "challenger"):
            ac = arms_n.setdefault(d["kind"], {}).setdefault(lv, [0, 0])
            ac[0 if o == "pass" else 1] += 1
    pr = pol["prior"]
    table = [{"kind": k, "scope": s, "level": lv, "n": a + b, "pass": a, "fail": b,
              "p": round((pr["a0"] + a) / (pr["a0"] + pr["b0"] + a + b), 3)} for (k, s, lv), (a, b) in sorted(est.items(), key=str)]
    arms = {}
    for k, arm in pol["arms"].items():
        if k.startswith("_"):
            continue
        inc, cha = arm["incumbent"], arm["challenger"]
        cn = arms_n.get(k, {})
        lo, hi = cn.get(inc, [0, 0]), cn.get(cha, [0, 0])
        ds = delta_star(pol["cost"], inc, cha)
        pg = p_gain(lo, hi, pr, ds)
        n_lo, n_hi = sum(lo), sum(hi)
        verdict = "undecided"
        if min(n_lo, n_hi) >= 8:
            verdict = "up" if pg >= 0.80 else "keep" if pg <= 0.10 and min(n_lo, n_hi) >= 30 else "undecided"
        u = pol["cost"]["level_units"]
        arms[k] = {"incumbent": inc, "challenger": cha, "open": arm["open"],
                   "counts": {str(inc): {"pass": lo[0], "fail": lo[1]}, str(cha): {"pass": hi[0], "fail": hi[1]}},
                   "delta_star": round(ds, 3), "p_gain": round(pg, 3), "verdict": verdict,
                   "challenger_dispatches": spend.get(k, 0),
                   "spend_units": round(spend.get(k, 0) * (u[cha - 1] - u[inc - 1]), 2)}
    return {"rows": len(rows), "excluded": ex,
            "attribution": {"first_attempt_writers_with_key": writer_first, "with_outcome": writer_out,
                            "rate": round(writer_out / writer_first, 3) if writer_first else None},
            "estimates": table, "arms": arms}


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
        with open(ledger_path()) as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(r, dict):
                    rows.append(r)
    except FileNotFoundError:
        pass
    except OSError:
        say("outcomes unreadable")
    rep = learn(rows, c.p, since)
    if a.json:
        print(json.dumps(rep, sort_keys=True))
        return 0
    ex = rep["excluded"]
    print(f"rows {rep['rows']}; excluded: unknown v {ex['unknown_v']}, older feat_v {ex['feat_v']}, other model id {ex['model_epoch']}")
    at = rep["attribution"]
    print(f"attribution: {at['with_outcome']} of {at['first_attempt_writers_with_key']} first-attempt writer dispatches with a task key ({at['rate']})")
    for e in rep["estimates"]:
        print(f"{e['kind']} {e['scope']} level {e['level']}: {e['pass']} pass {e['fail']} fail, p {e['p']:.3f}")
    for k, v in rep["arms"].items():
        print(f"arm {k}: {v['incumbent']} against {v['challenger']}, delta* {v['delta_star']:.3f}, P(gain) {v['p_gain']:.3f}, "
              f"{v['verdict']}, {v['challenger_dispatches']} challenger dispatches, {v['spend_units']} units")
    return 0


# ------------------------------------------------------------------ params-diff

def flat(o, pre=""):
    if isinstance(o, dict):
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
    for key in ("floor_kinds", "risk_paths"):
        gone = set(pa.get(key, [])) - set(pb.get(key, []))
        if gone:
            bad.append(f"{key} entry removed: {sorted(gone)}")
    for k, v in old["kinds"].items():
        if k in new["kinds"] and new["kinds"][k][0] < v[0]:
            bad.append(f"kind {k} start lowered")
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
    for mem in range(0, 9001, 100):
        for br in (False, True):
            for cpu in (None, 50.0, 85.0, 95.0):
                ca = D.caps_explained(mem * 1024, br, cpu, old)[0]
                cb = D.caps_explained(mem * 1024, br, cpu, new)[0]
                if any(cb[k] > ca[k] for k in D.CLASSES):
                    bad.append(f"a cap raised at {mem} MB")
                    return bad
    return bad


SAFE_PREFIXES = ("_", "expected", "policy.cost", "policy.prior", "policy._provenance")
HANDLED = ("mem_tiers", "reserve_mb", "per_agent_mb", "thermal", "external_min_mb", "heavy.floor_mb", "policy.risk_floor",
           "policy.floor_kinds", "policy.risk_paths", "policy.arms", "policy.switch", "policy.model_epoch", "skills", "kinds")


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
    fo, fn = dict(flat(old)), dict(flat(new))
    changed = sorted(k for k in set(fo) | set(fn) if fo.get(k, "<absent>") != fn.get(k, "<absent>"))
    for k in changed:
        print(f"{k}: {fo.get(k, '<absent>')} -> {fn.get(k, '<absent>')}")
    if not changed:
        print("no change")
    if not a.safe:
        return 0
    try:
        bad = unsafe_changes(old, new)
    except (KeyError, TypeError, IndexError) as e:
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
    return ap, common


def main(argv=None):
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
    try:
        p = load_params(a.params)
    except (OSError, ValueError, KeyError, TypeError) as e:
        say(f"bad parameters: {type(e).__name__}: {e}")
        return 2
    c = Ctx(p, a.mem_kb, a.cpu_c, a.now)
    fn = {"decide": cmd_decide, "plan": cmd_plan, "note": cmd_note, "learn": cmd_learn, "params-diff": cmd_params_diff,
          "status-line": cmd_status_line, "list": cmd_list, "kind": cmd_kind, "status": cmd_status}[a.cmd]
    return fn(a, c)


if __name__ == "__main__":
    sys.exit(main())
