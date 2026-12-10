#!/usr/bin/env python3
"""Frozen tests 1-34 of slice A (docs/F8-ROUTE-DESIGN-20261210.md section 11) plus a few for the installer and the analyser.
Every test uses temporary directories and never the real ledger or state. F8_ROUTE_PY points the suite at another copy of
f8_route.py (used to prove the red cases really go red)."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import multiprocessing
import os
import random
import re
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RPATH = os.environ.get("F8_ROUTE_PY") or os.path.join(HERE, "f8_route.py")
spec = importlib.util.spec_from_file_location("f8_route_under_test", RPATH)
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
REAL_PARAMS = os.path.join(HERE, "f8_dispatch_params.json")
FIXTURE = os.path.join(HERE, "fixtures", "f8-route-ledger.jsonl")
NOW = 1_800_000_000
MB = 1024
REAL_HOME = os.path.expanduser("~")

ROUTER_STUB = textwrap.dedent('''
    import json, os, sys, time
    open(os.environ["STUB_ARG"], "w").write(sys.argv[1])
    m = os.environ.get("STUB_MODE", "ok")
    if m == "sleep":
        time.sleep(10)
    if m == "exit2":
        print("bad", file=sys.stderr)
        sys.exit(2)
    if m == "garbage":
        print("not json")
        sys.exit(0)
    inp = json.loads(sys.argv[1])
    out = {"mode": "single", "workflow": "inline", "skills": ["ponytail"], "phases": [], "checks": ["x"], "blockers": [],
           "independentReview": "conditional", "advisoryOnly": True, "assignments": [], "estimatedUnits": 1, "plannedMode": "single"}
    if "execution" in inp:
        ex = inp["execution"]
        out["execution"] = {"maxConcurrent": 1 if m == "lowcap" else ex["maxConcurrent"], "resources": {"status": "fresh"}}
    print(json.dumps(out))
''')
WORKER_STUB = textwrap.dedent('''
    import json, os, sys, time
    open(os.environ["STUB_COUNT"], "a").write("x\\n")
    open(os.environ["STUB_COUNT"] + ".req", "a").write(sys.argv[1] + "\\n")
    m = os.environ.get("STUB_MODE", "ok")
    if m == "sleep":
        time.sleep(10)
    if m == "exit2":
        sys.exit(2)
    print(json.dumps({"contract": 3 if m == "contract3" else 2, "skills": json.loads(os.environ.get("STUB_SKILLS", '["a","b","c","d"]')),
                      "checks": [], "source": "phase-default", "advisoryOnly": True}))
''')
RISK_BRIEF = "work in .claude/worktrees/wt1 and edit core-src/claude-hooks/f8-redline.py"


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        t = self.t = self.td.name
        for d in ("home", "thermal"):
            os.mkdir(os.path.join(t, d))
        with open(os.path.join(t, "meminfo"), "w") as f:
            f.write("MemTotal: 8000000 kB\nMemAvailable: 5120000 kB\n")
        with open(os.path.join(t, "router.py"), "w") as f:
            f.write(ROUTER_STUB)
        with open(os.path.join(t, "worker.py"), "w") as f:
            f.write(WORKER_STUB)
        self.env = {"HOME": os.path.join(t, "home"), "PATH": os.environ.get("PATH", ""),
                    "F8_LEDGER_DIR": os.path.join(t, "ledger"), "F8_STATE_DIR": os.path.join(t, "state"),
                    "F8_HEAVY_LOCK": os.path.join(t, "hl"), "F8_MEMINFO": os.path.join(t, "meminfo"),
                    "F8_THERMAL_DIR": os.path.join(t, "thermal"), "F8_ROUTER_CLI": os.path.join(t, "none.mjs"),
                    "F8_AGENTS_DIR": os.path.join(t, "agents"), "F8_DEPLOY_STATE_DIR": os.path.join(t, "deploy"),
                    "STUB_ARG": os.path.join(t, "arg.json"), "STUB_COUNT": os.path.join(t, "count.txt")}
        self.base = json.load(open(REAL_PARAMS))
        self.base["policy"]["arms"] = {}
        self.pf = self.write_params(self.base)
        self.ledger = os.path.join(t, "ledger", "dispatch.jsonl")

    def write_params(self, p, name="params.json"):
        path = os.path.join(self.t, name)
        with open(path, "w") as f:
            json.dump(p, f)
        return path

    def run_cli(self, argv, stdin="", env=None):
        e = dict(self.env)
        e.update(env or {})
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, e, clear=True), mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = R.main(argv)
            except SystemExit as x:
                rc = x.code
        return rc, out.getvalue(), err.getvalue()

    def req(self, desc, typ="f8-implementer", prompt="", **kw):
        r = {"schema": 2, "session": "s1", "tool_use_id": "t1", "type": typ, "description": desc, "prompt": prompt, "model": None,
             "effort": None, "running": [], "pending": [], "stale_bases": [], "workflow": None}
        r.update(kw)
        return r

    def decide(self, desc, typ="f8-implementer", prompt="", mem=5000, cpu=50, params=None, env=None, extra=None, **kw):
        argv = ["decide", "--params", params or self.pf, "--now", str(NOW)] + ([] if mem is None else ["--mem-kb", str(mem * MB)]) \
            + ["--cpu-c", str(cpu)] + (extra or [])
        rc, out, err = self.run_cli(argv, json.dumps(self.req(desc, typ, prompt, **kw)), env)
        return rc, (json.loads(out) if out.strip() else None), err

    def rows(self):
        try:
            return [json.loads(ln) for ln in open(self.ledger)]
        except FileNotFoundError:
            return []

    def put_rows(self, rows):
        os.makedirs(os.path.dirname(self.ledger), exist_ok=True)
        with open(self.ledger, "a") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def with_arms(self, kinds=("implement",), **over):
        p = copy.deepcopy(self.base)
        for k in kinds:
            p["policy"]["arms"][k] = {"open": True, "incumbent": 2, "challenger": 4, "rate": 0.25, "stop_outcomes_per_level": 94,
                                      "stop_days": 120}
            p["policy"]["arms"][k].update(over)
        return self.write_params(p, "arms.json")

    def stub_router(self, mode="ok"):
        self.env.update({"F8_ROUTER_CLI": os.path.join(self.t, "router.py"), "F8_NODE": sys.executable, "STUB_MODE": mode})

    def stub_worker(self, mode="ok", skills=None):
        self.env.update({"F8_ROUTER_CLI": os.path.join(self.t, "router.py"), "F8_WORKER_CLI": os.path.join(self.t, "worker.py"),
                         "F8_NODE": sys.executable, "STUB_MODE": mode})
        if skills is not None:
            self.env["STUB_SKILLS"] = json.dumps(skills)

    def count(self):
        try:
            return len(open(self.env["STUB_COUNT"]).read().split())
        except FileNotFoundError:
            return 0


class Decide(Base):
    def test_01_implement_proceeds_at_level_2(self):
        rc, d, _ = self.decide("implement: x")
        self.assertEqual((rc, d["decision"], d["model"], d["level"], d["effort_target"], d["class"]),
                         (0, "proceed", "sonnet", 2, "medium", "writer"))

    def test_02_escalation_and_top(self):
        got = {n: self.decide(f"implement+{n}: x")[1] for n in (1, 4, 9)}
        self.assertEqual((got[1]["model"], got[1]["effort_target"], got[1]["level"]), ("sonnet", "high", 3))
        self.assertEqual((got[4]["model"], got[4]["effort_target"], got[4]["level"], got[4]["note"]), ("opus", "xhigh", 6, None))
        self.assertEqual(got[9]["level"], 6)
        self.assertIn("fable", got[9]["note"])

    def test_03_explicit_model_is_left_alone(self):
        rc, d, _ = self.decide("find: x", model="opus")
        self.assertEqual((d["model"], d["model_source"]), (None, "call"))
        self.assertEqual(self.rows()[0]["model_call"], "opus")

    def test_04_no_prefix_and_unknown_prefix(self):
        _, d, _ = self.decide("just do it")
        self.assertEqual((d["model"], d["kind_source"], d["kind"]), (None, "none", None))
        _, d, _ = self.decide("fix: it")
        self.assertEqual((d["kind"], d["model"]), (None, None))
        self.assertEqual(self.rows()[-1]["kind_raw"], "fix")

    def test_05_prefix_in_first_prompt_line(self):
        _, d, _ = self.decide("a label", prompt="explore: map callers\nmore text")
        self.assertEqual((d["kind"], d["kind_source"]), ("explore", "prompt"))

    def test_06_red_cap_hold(self):
        rc, d, _ = self.decide("implement: x", mem=3500, running=["f8-implementer"] * 3)
        self.assertEqual((rc, d["decision"], d["hold"]["reason"]), (1, "hold", "cap"))
        h = d["hold"]
        self.assertIn("Fallback", h["text"])
        self.assertEqual(h["retry_after_s"], self.base["hold"]["retry_after_s"])
        self.assertIsInstance(h["max_retries"], int)
        low = h["text"].lower()
        for bad in ("ask", "confirm", "permission", "?"):
            self.assertNotIn(bad, low)
        self.assertEqual(self.decide("implement: x", mem=3500, running=["f8-implementer"] * 2)[0], 0)   # one below the cap goes

    def test_07_red_pending_counts(self):
        rc, d, _ = self.decide("implement: x", mem=3500, running=["f8-implementer"] * 2, pending=["f8-implementer"])
        self.assertEqual((rc, d["hold"]["reason"]), (1, "cap"))

    def test_07_variant_and_stated_class(self):
        d = self.decide("implement: x", running=["f8-route:f8-scout-high", "f8-route:f8-implementer-high"],
                        pending=[{"type": "general-purpose", "class": "readonly"}, {"type": "f8-scout", "class": "bogus"}])[1]
        self.assertEqual(d["running"], {"readonly": 3, "writer": 1})

    def test_15_worker_timeout_fits_inside_decide(self):
        self.assertLessEqual(self.base["router"]["worker_timeout_s"] * 1000, self.base["decide"]["timeout_ms"] / 2)

    def test_08_red_floor_and_thermal(self):
        rc, d, _ = self.decide("implement: x", mem=1400)
        self.assertEqual((rc, d["hold"]["reason"]), (1, "mem_floor"))
        rc, d, _ = self.decide("implement: x", cpu=96)
        self.assertEqual((rc, d["hold"]["reason"]), (1, "thermal_hard"))

    def test_09_meminfo_missing(self):
        os.unlink(self.env["F8_MEMINFO"])
        rc, d, err = self.decide("implement: x", mem=None)
        self.assertEqual(rc, 0)
        self.assertEqual((d["caps"]["readonly"], d["caps"]["writer"]), (4, 1))
        self.assertIn("mem_unreadable", d["limited_by"])
        self.assertIn("memory unreadable", err)
        self.assertEqual(sum(1 for r in self.rows() if r["ev"] == "error"), 1)

    def test_10_heavy_info(self):
        for content, want, browser in ((f"{NOW - 10} 3000", (4, 1), True), (f"{NOW - 500} 3000", (8, 3), True), ("garbage", (4, 1), True)):
            with open(self.env["F8_HEAVY_LOCK"] + ".info", "w") as f:
                f.write(content)
            _, d, _ = self.decide("implement: x", mem=5000)
            self.assertEqual((d["caps"]["readonly"], d["caps"]["writer"], d["facts"]["browser"]), want + (browser,), content)
        os.unlink(self.env["F8_HEAVY_LOCK"] + ".info")
        _, d, _ = self.decide("implement: x", mem=5000)
        self.assertEqual((d["caps"]["readonly"], d["facts"]["browser"]), (12, False))

    def test_11_workflow_counts(self):
        rc, d, _ = self.decide("explore: x", typ="workflow-subagent", mem=4300, workflow={"run": "r1"}, running=["f8-scout"] * 8)
        self.assertEqual((rc, d["class"], d["hold"]["reason"]), (1, "readonly", "cap"))
        _, d, _ = self.decide("go", typ="workflow-subagent", workflow={"run": "r1"})
        self.assertEqual(d["class"], "writer")

    def test_17_status_outputs(self):
        argv = ["--params", self.pf, "--mem-kb", str(5000 * MB), "--cpu-c", "50"]
        rc, out, _ = self.run_cli(argv)
        self.assertEqual(rc, 0)
        self.assertLessEqual(len(out.strip().splitlines()), 3)
        rc, out, _ = self.run_cli(argv + ["--json"])
        self.assertEqual(len(out.strip().splitlines()), 1)
        json.loads(out)
        os.makedirs(self.env["F8_DEPLOY_STATE_DIR"])
        for owed in (0, 3):
            with open(os.path.join(self.env["F8_DEPLOY_STATE_DIR"], "owed.jsonl"), "w") as f:
                f.write("".join('{"merge_sha":"x"}\n' for _ in range(owed)))
            _, out, _ = self.run_cli(["status-line", "--params", self.pf])
            self.assertLessEqual(len(out.strip()), 700)
            for k in self.base["kinds"]:
                self.assertIn(k, out)
        self.assertIn("Deploy owed: 3", out)

    def test_18_note_rows(self):
        for what, body in (("finish", {"session": "s1", "id": "d-" + "0" * 12, "status": "completed", "tokens": 5}),
                           ("error", {"session": "s1", "where": "decide", "kind": "timeout", "detail": "slow /a/path"})):
            self.assertEqual(self.run_cli(["note", what, "--params", self.pf], json.dumps(body))[0], 0)
        rows = self.rows()
        self.assertEqual([r["ev"] for r in rows], ["finish", "error"])
        self.assertNotIn("/", rows[1]["detail"])
        with open(os.path.join(self.t, "file"), "w") as f:
            f.write("x")
        rc, _, err = self.run_cli(["note", "error", "--params", self.pf], "{}", {"F8_LEDGER_DIR": os.path.join(self.t, "file")})
        self.assertEqual(rc, 0)
        self.assertIn("f8-route:", err)


class Plan(Base):
    FACTS = '{"kind":"lookup","risk":"low","size":"single","budget":"normal"}'

    def plan(self, *extra, facts=None, params=None):
        return self.run_cli(["plan", facts or self.FACTS, "--params", params or self.pf, "--mem-kb", str(5000 * MB), "--cpu-c", "50",
                             "--now", str(NOW)] + list(extra))

    def arg(self):
        return json.load(open(self.env["STUB_ARG"]))

    def test_12_native_is_never_assumed(self):
        self.stub_router()
        self.assertEqual(self.plan()[0], 0)
        self.assertNotIn("execution", self.arg())
        self.assertNotIn("nativeState", open(self.env["STUB_ARG"]).read())     # RED: nothing says "native" without the flag
        self.assertIn("omitted", self.plan("--json")[1])
        self.assertEqual(self.plan("--native", "off")[0], 0)
        ex = self.arg()["execution"]
        self.assertEqual(ex["host"]["nativeState"], "off")
        self.assertEqual([ex["host"][k] for k in ("perAgentModel", "effortControl", "speedControl")], [False] * 3)
        self.assertEqual(sorted(ex["resources"]), ["maxAgeSeconds", "memAvailableMB", "now", "tiers"])
        self.assertTrue(ex["resources"]["memAvailableMB"]["observedAt"].endswith("Z"))
        self.assertEqual(sorted(ex["resources"]["tiers"][0]), ["maxConcurrent", "maxWorkers", "minMemAvailableMB"])
        self.plan("--native", "on")
        self.assertEqual(self.arg()["execution"]["host"]["nativeState"], "on")

    def test_13_router_trouble_keeps_exit_0(self):
        p = copy.deepcopy(self.base)
        p["router"]["timeout_s"] = 1
        pf = self.write_params(p, "fast.json")
        first = self.plan(params=pf)[1].splitlines()[0]
        got = {}
        self.stub_router()
        for mode in ("exit2", "sleep", "garbage"):
            self.env["STUB_MODE"] = mode
            rc, out, _ = self.plan("--json", params=pf)
            got[mode] = json.loads(out)["router"]["status"]
            self.assertEqual(rc, 0)
        self.env["F8_NODE"] = os.path.join(self.t, "no-node")
        rc, out, _ = self.plan("--json", params=pf)
        got["nonode"] = json.loads(out)["router"]["status"]
        self.env["F8_ROUTER_CLI"] = os.path.join(self.t, "none.mjs")
        rc, out, _ = self.plan("--json", params=pf)
        got["missing"] = json.loads(out)["router"]["status"]
        self.assertEqual(got, {"exit2": "rejected", "sleep": "timeout", "garbage": "bad_output", "nonode": "node_missing", "missing": "missing"})
        self.assertEqual(self.plan(params=pf)[1].splitlines()[0], first)

    def test_14_red_lower_router_cap_wins(self):
        self.stub_router("lowcap")
        rc, out, err = self.plan("--native", "off", "--json")
        d = json.loads(out)
        self.assertEqual((d["caps"]["writer"], "router_caps" in d["limited_by"]), (1, True))
        self.assertIn("caps mismatch", err)
        self.stub_router("ok")
        d = json.loads(self.plan("--native", "off", "--json")[1])
        self.assertEqual(d["caps"]["writer"], 5)

    def test_19_live_router(self):
        ent = ((json.load(open(os.path.join(REAL_HOME, ".claude/plugins/installed_plugins.json"))).get("plugins") or {})
               .get("agent-skills@waydefu-agent-skills")) if os.path.exists(os.path.join(REAL_HOME, ".claude/plugins/installed_plugins.json")) else None
        node = subprocess.run(["which", "node"], capture_output=True, text=True).stdout.strip()
        cli = os.path.join(ent[0]["installPath"], "router", "cli.mjs") if ent else None
        if not (cli and os.path.isfile(cli) and node):
            self.skipTest("no agent-skills plugin or no node")
        self.env.update({"F8_ROUTER_CLI": cli, "F8_NODE": node})
        for extra in ([], ["--native", "off"]):
            rc, out, err = self.plan("--json", *extra)
            self.assertEqual((rc, json.loads(out)["router"]["status"]), (0, "ok"), err)


class Drift(Base):
    def test_15_drift_against_live_constants(self):
        p = self.base
        redline = open(os.path.join(ROOT, "core-src/claude-hooks/f8-redline.py")).read()
        self.assertEqual(int(re.search(r"^EXT_MIN_MB = (\d+)", redline, re.M).group(1)), p["external_min_mb"])
        self.assertEqual(int(re.search(r"kb < (\d+)", redline).group(1)) // 1024, p["heavy"]["floor_mb"])
        heavy = open(os.path.join(ROOT, "core-src/f8-tools/local-bin/f8-heavy")).read()
        for name, key in (("F8_HEAVY_SLOTS", "slots"), ("F8_HEAVY_MIN_MB", "floor_mb"), ("F8_HEAVY_RAMP", "ramp_s"), ("F8_HEAVY_WAIT", "wait_s")):
            self.assertEqual(int(re.search(name + r":-(\d+)", heavy).group(1)), p["heavy"][key], name)
        self.assertIn("need=3000", heavy.replace(";;", "").replace(" ", ""))
        self.assertEqual(p["heavy"]["need_mb"]["H1"], 3000)
        self.assertEqual(p["hold"]["retry_after_s"] * p["hold"]["max_retries"] <= p["heavy"]["wait_s"], True)
        for t, eff in p["type_effort"].items():
            if t.startswith("_"):
                continue
            txt = open(os.path.join(ROOT, "docs/local-context/subagent", f"agent-{t}.md")).read()
            self.assertEqual(re.search(r"^effort: (\w+)", txt, re.M).group(1), eff, t)
        self.assertEqual(sorted(k for k in p["type_effort"] if not k.startswith("_")), sorted(k for k in p["effort_variants"] if not k.startswith("_")))
        # H1-H5: runs once f8-redline.py defines the table (a dict named HEAVY* keyed H1..H5)
        rspec = importlib.util.spec_from_file_location("f8_redline_ref", os.path.join(ROOT, "core-src/claude-hooks/f8-redline.py"))
        mod = importlib.util.module_from_spec(rspec)
        try:
            rspec.loader.exec_module(mod)
        except Exception:                                                   # noqa: BLE001
            mod = None
        table = next((v for k, v in vars(mod).items() if k.startswith("HEAVY") and isinstance(v, dict) and set(v) >= {"H1", "H2", "H3", "H4", "H5"}),
                     None) if mod else None
        if table is None:
            self.skipTest("f8-redline.py does not define the H1-H5 table yet")
        need = {k: (v["need"] if isinstance(v, dict) else v) for k, v in table.items() if k in ("H1", "H2", "H3", "H4", "H5")}
        self.assertEqual(need, p["heavy"]["need_mb"])


class Variants(Base):
    def test_20_effort_variants(self):
        _, d, _ = self.decide("implement+1: x")
        self.assertEqual((d["type"], d["effort_target"]), ("f8-route:f8-implementer-high", "high"))
        self.assertIsNone(self.decide("implement: x")[1]["type"])
        for kw in ({"model": "opus"}, {"workflow": {"run": "r"}}):
            _, d, _ = self.decide("implement+1: x", **kw)
            self.assertEqual((d["type"], d["effort_target"]), (None, "high"))
        # RED: no input ever yields a type for f8-reviewer, not even with a variant table that names one
        p = copy.deepcopy(self.base)
        p["effort_variants"]["f8-reviewer"] = {"xhigh": "f8-route:f8-reviewer-xhigh", "high": "f8-route:x"}
        pf = self.write_params(p, "rev.json")
        for kind in ("review", "security", "root-cause", "ci", "research-lead"):
            for n in range(0, 5):
                _, d, _ = self.decide(f"{kind}+{n}: x", typ="f8-reviewer", params=pf)
                self.assertIsNone(d["type"], (kind, n))

    def test_32_stale_variant(self):
        rc, d, err = self.decide("implement+1: x", stale_bases=["f8-implementer"])
        self.assertEqual((rc, d["type"], d["effort_target"]), (0, None, "high"))
        self.assertIn("variant stale", err)
        self.assertEqual(self.rows()[0]["effort_gap"], "high")


class Privacy(Base):
    SENT = ("SENTINELDESC7f3a", "SENTINELPROMPT91bc", "sentinel_path_4d2e", "SentinelWorktree58aa")

    def brief(self):
        return (f"{self.SENT[1]} edit src/{self.SENT[2]}/mod.py and use .claude/worktrees/{self.SENT[3]} branch feat/x")

    def tree_text(self):
        out = []
        for base in (self.env["F8_LEDGER_DIR"], self.env["F8_STATE_DIR"]):
            for dp, _, fs in os.walk(base):
                for f in fs:
                    out.append(open(os.path.join(dp, f), errors="replace").read())
        return "\n".join(out)

    def test_16_red_privacy_ledger(self):
        self.decide(f"implement: {self.SENT[0]}", prompt=self.brief())
        self.decide(f"{self.SENT[0]} nothing", prompt=self.brief())
        text = open(self.ledger).read()
        for s in self.SENT[:2]:
            self.assertNotIn(s, text)

    def test_33_red_privacy_everywhere_and_salt(self):
        self.stub_worker()
        self.decide(f"implement: {self.SENT[0]}", prompt=self.brief())
        text = self.tree_text()
        for s in self.SENT:
            self.assertNotIn(s, text)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.env["F8_STATE_DIR"], "salt")).st_mode), 0o600)
        k1 = self.rows()[0]["feat"]["task_key"]
        self.assertRegex(k1, r"^[0-9a-f]{12}$")
        self.env["F8_STATE_DIR"] = os.path.join(self.t, "state2")
        self.decide("implement: x", prompt=self.brief())
        self.assertNotEqual(self.rows()[-1]["feat"]["task_key"], k1)


class Policy(Base):
    def test_21_cold_start_equals_the_table(self):
        c = R.Ctx(R.load_params(self.pf), 5000 * MB, 50.0, NOW)
        with mock.patch.dict(os.environ, self.env, clear=True):
            for kind, (start, typ, _) in self.base["kinds"].items():
                for failed in range(7):
                    d, _ = R.decide(self.req(f"{kind}+{min(failed, 9)}: x", typ), c)
                    self.assertEqual(d["level"], min(start + failed, 6), (kind, failed))

    def test_21_red_bad_parameter_files(self):
        def bad(mut):
            p = copy.deepcopy(self.base)
            mut(p)
            rc, _, err = self.run_cli(["--list", "--params", self.write_params(p, "bad.json")])
            return rc, err
        arm = {"open": False, "incumbent": 2, "challenger": 4, "rate": 0.25, "stop_outcomes_per_level": 94, "stop_days": 120}
        cases = {"challenger below incumbent": lambda p: p["policy"]["arms"].update(implement=dict(arm, challenger=1)),
                 "arm on a floor kind": lambda p: p["policy"]["arms"].update(review=dict(arm, incumbent=5, challenger=6)),
                 "risk_floor below 5": lambda p: p["policy"].update(risk_floor=4),
                 "switch.auto true": lambda p: p["policy"]["switch"].update(auto=True)}
        for name, mut in cases.items():
            rc, err = bad(mut)
            self.assertEqual(rc, 2, name)
            self.assertIn("bad parameters", err, name)
        self.assertEqual(self.run_cli(["--list", "--params", self.pf])[0], 0)

    def test_22_guard(self):
        _, d, _ = self.decide("implement: x", prompt=RISK_BRIEF)
        self.assertEqual((d["level"], d["model"], d["type"], d["floor"], d["assign"]),
                         (5, "opus", "f8-route:f8-implementer-high", 5, "prior"))
        _, d, _ = self.decide("read: x", typ="f8-scout", prompt=RISK_BRIEF)
        self.assertEqual(d["level"], 2)

    def test_22_red_property_floors_hold(self):
        rnd = random.Random(20261210)
        p = copy.deepcopy(self.base)
        for k in ("implement", "test"):
            p["policy"]["arms"][k] = {"open": True, "incumbent": 2, "challenger": 4, "rate": 1.0, "stop_outcomes_per_level": 94, "stop_days": 120}
        pf = self.write_params(p, "prop.json")
        rows = []
        for i in range(60):          # any ledger content: random outcomes, starts and policy rows for the keys used below
            rows.append({"v": 2, "ev": rnd.choice(["outcome", "start", "policy", "decide"]), "ts": NOW - rnd.randint(0, 99999),
                         "session": "s1", "task_key": None, "ref": f"d-{i:012x}", "outcome": rnd.choice(["review_approve", "review_block", "redispatched"]),
                         "model_resolved": rnd.choice(["claude-sonnet-1", "claude-opus-9", None]), "what": "arm_closed",
                         "kind": rnd.choice(["implement", "test"]), "level": rnd.choice([2, 4, 5])})
        self.put_rows(rows)
        c = R.Ctx(R.load_params(pf), 5000 * MB, 50.0, NOW)
        floor_kinds, kinds = set(p["policy"]["floor_kinds"]), p["kinds"]
        types = ["f8-implementer", "f8-scout", "f8-reviewer", "general-purpose", "workflow-subagent", "f8-visual-qa"]
        paths = ["core-src/claude-hooks/x.py", ".github/workflows/ci.yml", "docs/readme.md", "scripts/f8_route.py", "src/a.py"]
        checked = 0
        with mock.patch.dict(os.environ, self.env, clear=True):
            for i in range(500):
                kind = rnd.choice(list(kinds))
                prompt = " ".join(rnd.sample(paths, rnd.randint(0, 3))) + rnd.choice(["", " .claude/worktrees/wt%d" % rnd.randint(0, 2)])
                req = self.req(f"{kind}+{rnd.randint(0, 3)}: x", rnd.choice(types), prompt, tool_use_id=f"t{i}",
                               model=rnd.choice([None, None, "opus"]))
                d, _ = R.decide(req, c)
                risky = any(r in prompt for r in p["policy"]["risk_paths"])
                if kind in floor_kinds:
                    self.assertGreaterEqual(d["level"], kinds[kind][0], req["description"])
                    checked += 1
                if risky and d["class"] == "writer":
                    self.assertGreaterEqual(d["level"], 5, (kind, prompt))
                    checked += 1
        self.assertGreater(checked, 150)

    def test_23_arm_assignment(self):
        pf = self.with_arms()
        brief = "work in .claude/worktrees/wt1"

        def u(tid):
            return int(hashlib.sha256(("s1" + tid).encode()).hexdigest()[:8], 16) / 2 ** 32
        lo = next(f"t{i}" for i in range(999) if u(f"t{i}") < 0.25)
        hi = next(f"t{i}" for i in range(999) if u(f"t{i}") >= 0.25)
        _, d, _ = self.decide("implement: x", prompt=brief, params=pf, tool_use_id=lo)
        self.assertEqual((d["level"], d["assign"]), (4, "challenger"))
        _, d, _ = self.decide("implement: x", prompt=brief, params=pf, tool_use_id=hi)
        self.assertEqual((d["level"], d["assign"]), (2, "incumbent"))
        self.assertEqual(self.decide("implement: x", prompt=brief, params=pf, tool_use_id=lo)[1]["assign"], "challenger")
        self.assertAlmostEqual(self.rows()[0]["assign_u"], u(lo), places=9)
        for why, kw in (("no key", {"prompt": "no worktree here"}), ("+1", {"prompt": brief, "desc": "implement+1: x"}),
                        ("risk", {"prompt": RISK_BRIEF}), ("model", {"prompt": brief, "model": "haiku"})):
            kw = dict(kw)
            desc = kw.pop("desc", "implement: x")
            _, d, _ = self.decide(desc, params=pf, tool_use_id=lo, **kw)
            self.assertNotIn(d["assign"], ("challenger", "incumbent"), why)
        c = R.Ctx(R.load_params(pf), 5000 * MB, 50.0, NOW)
        n = 0
        self.env["F8_LEDGER_DIR"] = os.path.join(self.t, "fresh")
        with mock.patch.dict(os.environ, self.env, clear=True):
            for i in range(4000):
                n += R.decide(self.req("implement: x", prompt=brief, tool_use_id=f"id{i}"), c)[0]["assign"] == "challenger"
        self.assertAlmostEqual(n / 4000, 0.25, delta=0.03)

    def test_24_arm_stop(self):
        pf = self.with_arms()
        brief = "work in .claude/worktrees/wt1"
        rows = []
        for lvl, assign in ((2, "incumbent"), (4, "challenger")):
            for i in range(94):
                did = f"d-{lvl}{i:011x}"
                rows.append({"v": 2, "ev": "decide", "ts": NOW - 1000, "session": "old", "id": did, "kind": "implement", "decision": "proceed",
                             "assign": assign, "level": lvl, "feat_v": 1, "feat": {"task_key": "k"}})
                rows.append({"v": 2, "ev": "outcome", "ts": NOW - 999, "session": "old", "ref": did, "outcome": "review_approve", "task_key": "k"})
        self.put_rows(rows)
        for i in range(2):
            _, d, _ = self.decide("implement: x", prompt=brief, params=pf, tool_use_id=f"x{i}")
            self.assertEqual(d["assign"], "prior")
        self.assertEqual(sum(1 for r in self.rows() if r["ev"] == "policy" and r["what"] == "arm_closed"), 1)
        # by age
        self.td2 = tempfile.TemporaryDirectory()
        self.addCleanup(self.td2.cleanup)
        self.env["F8_LEDGER_DIR"] = self.td2.name
        self.ledger = os.path.join(self.td2.name, "dispatch.jsonl")
        self.put_rows([{"v": 2, "ev": "decide", "ts": NOW - 121 * 86400, "session": "old", "id": "d-" + "1" * 12, "kind": "implement",
                        "decision": "proceed", "assign": "incumbent", "level": 2, "feat_v": 1}])
        _, d, _ = self.decide("implement: x", prompt=brief, params=pf)
        self.assertEqual(d["assign"], "prior")
        self.assertEqual(sum(1 for r in self.rows() if r.get("what") == "arm_closed"), 1)

    def block(self, ref, key="K", session="s1", outcome="review_block"):
        return {"v": 2, "ev": "outcome", "ts": NOW - 5, "session": session, "ref": ref, "outcome": outcome, "task_key": key}

    def key_of(self, brief):
        self.decide("implement: x", prompt=brief)
        return self.rows()[-1]["feat"]["task_key"]

    def test_25_failed_auto(self):
        brief = "work in .claude/worktrees/wt1"
        key = self.key_of(brief)
        self.put_rows([self.block("d-a", key)])
        self.assertEqual(self.decide("implement: x", prompt=brief)[1]["level"], 3)
        self.assertEqual(self.decide("implement+2: x", prompt=brief)[1]["level"], 4)            # maximum, not sum
        self.assertEqual(self.decide("implement: x", prompt=".claude/worktrees/other")[1]["level"], 2)
        self.assertEqual(self.decide("implement: x", prompt=brief, session="s2")[1]["level"], 2)

    def test_25_red_same_ref_counts_once(self):
        brief = "work in .claude/worktrees/wt1"
        key = self.key_of(brief)
        self.put_rows([self.block("d-a", key), self.block("d-a", key, outcome="redispatched")])
        d = self.decide("implement: x", prompt=brief)[1]
        self.assertEqual((d["level"], d["failed_auto"]), (3, 1))

    def test_25_red_one_block_does_not_climb(self):
        brief = "work in .claude/worktrees/wt1"
        self.put_rows([self.block("d-a", self.key_of(brief))])
        levels = [self.decide("implement: x", prompt=brief, tool_use_id=f"t{i}")[1]["level"] for i in range(4)]
        self.assertEqual(levels, [3, 3, 3, 3])
        self.assertEqual([r for r in self.rows() if r.get("outcome") == "redispatched"], [])

    def test_25_red_approval_resets(self):
        brief = "work in .claude/worktrees/wt1"
        key = self.key_of(brief)
        self.put_rows([self.block("d-a", key), self.block("d-b", key, outcome="review_approve")])
        self.assertEqual(self.decide("implement: x", prompt=brief)[1]["level"], 2)

    def test_25_red_unreadable_ledger(self):
        os.makedirs(self.ledger)                                              # a directory where the ledger should be
        rc, d, err = self.decide("implement: x", prompt="work in .claude/worktrees/wt1")
        self.assertEqual((rc, d["level"]), (0, 2))
        self.assertIn("outcomes_unreadable", d["limited_by"])
        self.assertIn("outcomes unreadable", err)

    def test_26_outcome_rows(self):
        brief = "work in .claude/worktrees/wt1"
        _, impl, _ = self.decide("implement: x", prompt=brief, tool_use_id="a")
        _, rev, _ = self.decide("review: x", typ="f8-reviewer", prompt=brief, tool_use_id="b")
        fin = lambda i, **kw: self.run_cli(["note", "finish", "--params", self.pf], json.dumps(dict({"session": "s1", "id": i}, **kw)))  # noqa: E731
        fin(rev["id"], status="completed")
        self.assertEqual([r for r in self.rows() if r["ev"] == "outcome"], [])                 # RED: no verdict, no outcome
        fin(rev["id"], verdict="BLOCK", verdict_sha="abc1234")
        out = [r for r in self.rows() if r["ev"] == "outcome"]
        self.assertEqual([(r["ref"], r["outcome"], r["by"]) for r in out], [(impl["id"], "review_block", rev["id"])])
        # a review with no earlier dispatch of that key writes none
        _, lone, _ = self.decide("review: x", typ="f8-reviewer", prompt=".claude/worktrees/lonely", tool_use_id="c")
        fin(lone["id"], verdict="APPROVE", verdict_sha="abc1234")
        self.assertEqual(len([r for r in self.rows() if r["ev"] == "outcome"]), 1)
        # a +1 decide marks the previous dispatch redispatched
        _, again, _ = self.decide("implement+1: x", prompt=brief, tool_use_id="d")
        last = self.rows()[-1]
        self.assertEqual((last["ev"], last["outcome"], last["ref"], last["by"]), ("outcome", "redispatched", impl["id"], again["id"]))

    def test_28_epoch(self):
        pf = self.with_arms()
        brief = "work in .claude/worktrees/wt1"
        did = "d-" + "2" * 12
        self.put_rows([{"v": 2, "ev": "start", "ts": NOW - 10, "id": did, "agent_id": "a", "model_resolved": "claude-sonnet-9-9"}])
        _, d, _ = self.decide("implement: x", prompt=brief, params=pf, tool_use_id="x")
        self.assertEqual(d["assign"], "prior")
        _, d, _ = self.decide("implement: x", prompt=brief, params=pf, tool_use_id="y")
        self.assertEqual(sum(1 for r in self.rows() if r.get("what") == "epoch"), 1)
        e = next(r for r in self.rows() if r.get("what") == "epoch")
        self.assertEqual((e["family"], e["to"]), ("sonnet", "claude-sonnet-9-9"))
        # counters restart: the row resolved to another id stops counting in learn
        self.put_rows([{"v": 2, "ev": "decide", "ts": NOW - 20, "session": "s", "id": did, "kind": "implement", "decision": "proceed", "level": 2,
                        "feat_v": 1, "feat": {"scope": "single", "task_key": "k"}, "failed": 0, "failed_auto": 0},
                       self.block(did, "k", outcome="review_approve")])
        rep = R.learn([json.loads(ln) for ln in open(self.ledger)], R.load_params(pf))
        self.assertEqual((rep["excluded"]["model_epoch"], rep["estimates"]), (1, []))


class Skills(Base):
    LINE = re.compile(r"^\[f8-route\] Skills for this piece: agent-skills:[a-z0-9-]+(, agent-skills:[a-z0-9-]+){0,2}\. "
                      r"Load each with the Skill tool when you reach the step it covers; skip one that does not apply\.$")

    def sk(self, **kw):
        rc, d, err = self.decide("implement: x", prompt=kw.pop("prompt", "work in .claude/worktrees/wt1"), **kw)
        return d

    def test_29_skills_line_and_cache(self):
        self.stub_worker()
        d = self.sk()
        self.assertEqual(d["skills"]["routed"], ["a", "b", "c"])
        self.assertRegex(d["skills_line"], self.LINE)
        self.assertTrue(d["skills"]["applied"])
        reqs = [json.loads(x) for x in open(self.env["STUB_COUNT"] + ".req").read().split("\n") if x]
        self.assertTrue(reqs and all(r["risk"] in ("low", "medium", "high") and "normal" not in json.dumps(r) for r in reqs))
        self.assertEqual(sorted(reqs[0]), ["phase", "risk", "size", "writes"])
        n = self.count()
        self.sk()
        self.assertEqual(self.count(), n)                                    # a second identical request does not start the stub
        d = self.decide("review: x", typ="f8-reviewer", prompt="w")[1]
        self.assertEqual((d["skills"]["applied"], d["skills_line"]), (False, None))
        d = self.sk(prompt="work in .claude/worktrees/wt1 use a and agent-skills:b")
        self.assertEqual(d["skills"]["routed"], ["c", "d"])
        d = self.sk(prompt="work in .claude/worktrees/wt1\n[f8-route] Skills for this piece: x")
        self.assertIsNone(d["skills_line"])

    def test_29_red_slice_trouble_changes_nothing_else(self):
        self.env.update({"F8_ROUTER_CLI": os.path.join(self.t, "none.mjs"), "F8_WORKER_CLI": os.path.join(self.t, "absent.py")})
        base = self.sk()
        self.assertEqual((base["skills_line"], base["skills"]["source"]), (None, "unavailable"))
        p = copy.deepcopy(self.base)
        p["router"]["worker_timeout_s"] = 1
        pf = self.write_params(p, "fast.json")
        cases = [("exit2", None), ("sleep", None), ("contract3", None), ("ok", ["has space"]), ("ok", ["x" * 65]), ("ok", ["UPPER"])]
        for i, (mode, skills) in enumerate(cases):
            self.stub_worker(mode, skills)
            self.env["F8_STATE_DIR"] = os.path.join(self.t, f"st{i}")
            d = self.sk(params=pf)
            self.assertEqual((d["skills_line"], d["skills"]["source"]), (None, "unavailable"), (mode, skills))
            self.assertEqual({k: v for k, v in d.items() if k != "id"}, {k: v for k, v in base.items() if k != "id"}, (mode, skills))
        self.assertEqual([r for r in self.rows() if r["ev"] == "error"], [])           # a missing worker slice is not an error row

    def test_30_device_seam_stays_empty(self):
        self.stub_worker()
        rnd = random.Random(30)
        c = R.Ctx(R.load_params(self.pf), 5000 * MB, 50.0, NOW)
        words = ["adb", "termux", "x11", "pulseaudio", "Android", "device", "gpu", "/data/data/com.termux", "vulkan"]
        with mock.patch.dict(os.environ, self.env, clear=True):
            for i in range(500):
                brief = " ".join(rnd.choices(words, k=6)) + " .claude/worktrees/wt1"
                d, _ = R.decide(self.req("implement: x", prompt=brief, tool_use_id=f"t{i}"), c)
                self.assertEqual(d["skills"]["device"], [])
                self.assertNotIn("device", d["skills_line"].lower())


class Schema(Base):
    def test_31_schemas(self):
        r = self.req("implement: x", prompt=RISK_BRIEF)
        r["schema"] = 1
        r["prompt_head"] = r.pop("prompt")
        rc, out, _ = self.run_cli(["decide", "--params", self.pf, "--mem-kb", str(5000 * MB), "--cpu-c", "50"], json.dumps(r))
        d = json.loads(out)
        self.assertEqual((rc, d["schema"], d["level"], d["model"]), (0, 1, 2, "sonnet"))        # no guard
        for k in ("skills_line", "assign", "floor", "skills"):
            self.assertNotIn(k, d)
        r["schema"] = 3
        rc, _, err = self.run_cli(["decide", "--params", self.pf], json.dumps(r))
        self.assertEqual(rc, 2)
        self.assertIn("bad request", err)


class Learn(Base):
    def setup_fixture(self):
        os.makedirs(os.path.dirname(self.ledger))
        with open(FIXTURE) as f, open(self.ledger, "w") as g:
            g.write(f.read())
        p = copy.deepcopy(self.base)
        for k in ("implement", "test", "read"):
            p["policy"]["arms"][k] = {"open": True, "incumbent": 2, "challenger": 4, "rate": 0.25, "stop_outcomes_per_level": 94, "stop_days": 120}
        return self.write_params(p, "learn.json")

    def test_27_learn_on_fixture(self):
        pf = self.setup_fixture()
        before = (open(self.ledger, "rb").read(), open(pf, "rb").read())
        rc, out1, _ = self.run_cli(["learn", "--json", "--params", pf])
        _, out2, _ = self.run_cli(["learn", "--json", "--params", pf])
        self.assertEqual((rc, out1), (0, out2))
        self.assertEqual(before, (open(self.ledger, "rb").read(), open(pf, "rb").read()))
        rep = json.loads(out1)
        self.assertEqual(rep["excluded"], {"unknown_v": 1, "feat_v": 1, "model_epoch": 1, "before_since": 0})
        est = {(e["kind"], e["level"]): (e["pass"], e["fail"], e["p"]) for e in rep["estimates"]}
        self.assertEqual(est[("implement", 2)], (10, 10, 0.52))                    # (3 + 10) / (5 + 20)
        self.assertEqual(est[("implement", 4)], (18, 2, 0.84))
        self.assertEqual(est[("test", 2)], (24, 6, round(27 / 35, 3)))
        self.assertEqual({k: v["verdict"] for k, v in rep["arms"].items()}, {"implement": "up", "test": "keep", "read": "undecided"})
        self.assertEqual((rep["arms"]["implement"]["delta_star"], rep["arms"]["implement"]["challenger_dispatches"]), (0.122, 20))
        self.assertEqual(rep["attribution"], {"first_attempt_writers_with_key": 100, "with_outcome": 100, "rate": 1.0})
        # the probabilities agree with an independent Monte Carlo estimate
        rnd = random.Random(7)
        for k, lo, hi in (("implement", (10, 10), (18, 2)), ("test", (24, 6), (21, 9)), ("read", (5, 3), (5, 3))):
            n = sum(rnd.betavariate(3 + hi[0], 2 + hi[1]) - rnd.betavariate(3 + lo[0], 2 + lo[1]) > rep["arms"][k]["delta_star"] for _ in range(40000))
            self.assertAlmostEqual(rep["arms"][k]["p_gain"], n / 40000, delta=0.02, msg=k)
        rc, text, _ = self.run_cli(["learn", "--params", pf])
        self.assertIn("arm implement: 2 against 4", text)

    def test_27_red_epoch_feat_and_version_rows_excluded(self):
        pf = self.setup_fixture()
        rep = json.loads(self.run_cli(["learn", "--json", "--params", pf])[1])
        self.assertEqual(sum(e["n"] for e in rep["estimates"] if e["kind"] == "implement"), 40)     # 42 minus the two excluded rows
        rep = json.loads(self.run_cli(["learn", "--json", "--since", "2030-01-01", "--params", pf])[1])
        self.assertEqual(rep["estimates"], [])


class Tools(Base):
    def test_34_no_big_bounded_repetition_and_fast_on_64k(self):
        src = open(RPATH).read()
        for m in re.finditer(r"\{(\d+)(?:,(\d*))?\}", src):
            for g in m.groups():
                self.assertFalse(g and int(g) > 100, m.group())
        brief = "a" * 65536
        best = 9.0
        for _ in range(3):
            t0 = time.perf_counter()
            rc, d, _ = self.decide("implement: x", prompt=brief)
            best = min(best, time.perf_counter() - t0)
        self.assertEqual(rc, 0)
        self.assertLess(best, 0.4)

    def test_params_diff_safe(self):
        def diff(mut):
            p = copy.deepcopy(self.base)
            mut(p)
            return self.run_cli(["params-diff", "--safe", self.pf, self.write_params(p, "new.json")])[0]
        self.assertEqual(diff(lambda p: p["expected"].update(x={"n": 1})), 0)
        self.assertEqual(diff(lambda p: p["policy"]["cost"].update(review_units=6.0)), 0)
        self.assertEqual(diff(lambda p: p["mem_tiers"][1].update(writer=2)), 0)            # stricter is fine
        red = {"risk_floor lowered": lambda p: p["policy"].update(risk_floor=5) or p["kinds"].update(find=[1, "f8-scout", False]) or
               p["kinds"].update(review=[4, "f8-reviewer", False]),
               "floor kind removed": lambda p: p["policy"]["floor_kinds"].remove("ci"),
               "risk path removed": lambda p: p["policy"]["risk_paths"].pop(),
               "cap raised": lambda p: p["mem_tiers"][1].update(writer=4),
               "floor relaxed": lambda p: p["mem_tiers"][3].update(floor_mb=1000),
               "thermal relaxed": lambda p: p["thermal"].update(hard_c=99),
               "arm added": lambda p: p["policy"]["arms"].update(implement={"open": False, "incumbent": 2, "challenger": 4, "rate": 0.1,
                                                                                "stop_outcomes_per_level": 94, "stop_days": 120}),
               "switch": lambda p: p["policy"]["switch"].update(auto=True),
               "apply_types": lambda p: p["skills"]["apply_types"].append("f8-scout"),
               "skills.max": lambda p: p["skills"].update(max=4),
               "epoch": lambda p: p["policy"]["model_epoch"].update(opus="claude-opus-5-5")}
        for name, mut in red.items():
            self.assertEqual(diff(mut), 1, name)

    def test_concurrent_appends_keep_every_row_whole(self):
        ctx = multiprocessing.get_context("fork")
        with mock.patch.dict(os.environ, self.env, clear=True):
            procs = [ctx.Process(target=lambda i=i: [R.append_rows([{"v": 2, "ev": "x", "n": i, "pad": "z" * 3000}]) for _ in range(40)])
                     for i in range(6)]
            [p.start() for p in procs]
            [p.join() for p in procs]
        rows = self.rows()
        self.assertEqual(len(rows), 240)

    def test_installer_into_a_temporary_home(self):
        home = os.path.join(self.t, "ihome")
        os.mkdir(home)
        sh = os.path.join(ROOT, "core-src/f8-tools/install-f8-route.sh")
        env = dict(os.environ, HOME=home)
        for commit in ("aaa111", "bbb222"):
            r = subprocess.run(["bash", sh, "--src", HERE, "--commit", commit], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        root = os.path.join(home, ".local/share/f8-route")
        self.assertEqual(os.readlink(os.path.join(root, "current")), "releases/bbb222")
        self.assertTrue(os.path.isdir(os.path.join(root, "releases", "aaa111")))
        self.assertIn("f8_route.py", open(os.path.join(root, "releases/bbb222/SHA256SUMS")).read())
        r = subprocess.run([os.path.join(home, ".local/bin/f8-route"), "--list"], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("implement\tsonnet/medium\timplement\tf8-implementer", r.stdout)

    def test_analyser_reads_skill_calls_per_agent(self):
        spec2 = importlib.util.spec_from_file_location("an", os.path.join(HERE, "f8_dispatch_analyze.py"))
        A = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(A)
        sub = os.path.join(self.t, "proj", "sess", "subagents")
        os.makedirs(sub)
        ts = "2026-12-09T10:00:0%dZ"
        recs = [{"type": "assistant", "timestamp": ts % 1, "agentId": "ag1", "message": {"id": "m1", "model": "claude-sonnet-5-5", "usage": {"output_tokens": 5},
                 "content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "agent-skills:ponytail"}}]}}]
        with open(os.path.join(sub, "agent-ag1.jsonl"), "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in recs))
        led = os.path.join(self.t, "l.jsonl")
        with open(led, "w") as f:
            f.write(json.dumps({"v": 2, "ev": "decide", "id": "d-1", "skills_applied": True, "skills": ["ponytail", "x"]}) + "\n")
            f.write(json.dumps({"v": 2, "ev": "start", "id": "d-1", "agent_id": "ag1"}) + "\n")
        out = A.analyze(os.path.join(self.t), 0, None, self.base, led)
        self.assertEqual(out["skills"]["by_skill"], {"ponytail": 1})
        self.assertEqual((out["skills"]["dispatches_with_line"], out["skills"]["line_and_loaded"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
