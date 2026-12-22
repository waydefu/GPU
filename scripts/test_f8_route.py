#!/usr/bin/env python3
"""Frozen tests 1-34 of slice A (docs/F8-ROUTE-DESIGN-20261210.md section 11), the regressions of its first review (test_m1 to
test_m8: major findings, test_n1 to test_n13: minor ones), and a few for the installer and the analyser.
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
import shutil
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
        # As the router answers: execution.maxConcurrent is how many workers it plans to run (0 when it works inline); the
        # capacity it computed from the resources the caller sent is execution.resources.maxConcurrent.
        ex, res = inp["execution"], {"status": "fresh"}
        if m != "noresources":
            res["maxConcurrent"] = 1 if m == "lowcap" else ex["maxConcurrent"]
        out["execution"] = {"maxConcurrent": 0, "resources": res}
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
                      "mode": os.environ.get("STUB_PONYTAIL"), "checks": [], "source": "phase-default", "advisoryOnly": True}))
''')
BRIEF = "work in .claude/worktrees/wt1"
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
        self.rev = R.policy_rev(self.base)
        # The brief check is off for the tests that are about something else: their briefs are one line. Class Brief turns it on.
        self.base["brief"] = {"kinds": [], "hold": True, "max_holds": 2}
        # The shipped file suggests skills to nobody since 2026-12-15 (test_29b). The tests of the suggestion line turn it
        # on for the population it had, so the mechanism stays covered.
        self.base["skills"]["apply_types"] = ["f8-implementer", "general-purpose", "workflow-subagent"]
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
            + ([] if cpu is None else ["--cpu-c", str(cpu)]) + (extra or [])
        rc, out, err = self.run_cli(argv, json.dumps(self.req(desc, typ, prompt, **kw)), env)
        return rc, (json.loads(out) if out.strip() else None), err

    def rows(self):
        try:
            return [json.loads(ln) for ln in open(self.ledger) if ln.strip()]
        except FileNotFoundError:
            return []

    def put_rows(self, rows):
        os.makedirs(os.path.dirname(self.ledger), exist_ok=True)
        with open(self.ledger, "a") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def stub_router(self, mode="ok"):
        self.env.update({"F8_ROUTER_CLI": os.path.join(self.t, "router.py"), "F8_NODE": sys.executable, "STUB_MODE": mode})

    def stub_worker(self, mode="ok", skills=None):
        self.env.update({"F8_ROUTER_CLI": os.path.join(self.t, "router.py"), "F8_WORKER_CLI": os.path.join(self.t, "worker.py"),
                         "F8_NODE": sys.executable, "STUB_MODE": mode})
        if skills is not None:
            self.env["STUB_SKILLS"] = json.dumps(skills)

    def finish(self, did, verdict, session="s1", sha="abc1234"):
        rc, _, err = self.run_cli(["note", "finish", "--params", self.pf],
                                  json.dumps({"session": session, "id": did, "verdict": verdict, "verdict_sha": sha}))
        self.assertEqual(rc, 0, err)

    def outcomes(self):
        return [(r["ref"], r["outcome"]) for r in self.rows() if r["ev"] == "outcome"]

    def run_row(self, did, level, ts=NOW - 1000, **kw):
        """A decide row and its start row, as `decide` and `note start` write them for a run that got the model of its level."""
        fam = self.base["ladder"][level - 1][0]
        mid = self.base["policy"]["model_epoch"][fam]
        d = {"v": 2, "ev": "decide", "ts": ts, "session": "old", "id": did, "kind": "implement", "class": "writer", "decision": "proceed",
             "level": level, "feat_v": 1, "feat": {"task_key": "k", "scope": "single"}, "failed": 0, "failed_auto": 0,
             "model_applied": fam, "model_expected": mid, "policy_rev": self.rev}
        d.update(kw)
        return [d, {"v": 2, "ev": "start", "ts": ts, "id": did, "agent_id": "a", "model_resolved": mid}]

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
        self.assertIn("take the work back", got[9]["note"])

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

    def test_04b_an_alias_dispatches_as_its_kind(self):
        """research: was written 15 times by 2026-12-21 and got no model; it now routes as research-lead."""
        self.assertEqual(self.base["kind_aliases"]["research"], "research-lead")
        _, want, _ = self.decide("research-lead: x", typ="f8-reviewer")
        for desc, failed in (("research: x", 0), ("Research+1: x", 1)):
            _, d, _ = self.decide(desc, typ="f8-reviewer")
            self.assertEqual((d["kind"], d["failed"], d["kind_hint"]), ("research-lead", failed, None), desc)
            self.assertIsNotNone(d["model"], desc)
            r = self.rows()[-1]
            self.assertEqual((r["kind"], r["kind_alias"], r["kind_raw"]), ("research-lead", "research", None), desc)
        self.assertEqual(self.decide("research: x", typ="f8-reviewer")[1]["model"], want["model"])
        self.decide("research-lead: x", typ="f8-reviewer")
        self.assertIsNone(self.rows()[-1]["kind_alias"])
        rc, out, _ = self.run_cli(["research", "--params", self.pf, "--mem-kb", str(5000 * MB), "--cpu-c", "50", "--now", str(NOW)])
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("research-lead+0: "), out)

    def test_04c_red_an_unknown_prefix_gets_a_hint_for_the_report(self):
        cases = {"fix: it": None, "researc: x": "research-lead", "implemnt: x": "implement", "re: x": None}
        for desc, near in cases.items():
            _, d, _ = self.decide(desc)
            h = d["kind_hint"]
            self.assertEqual((d["kind"], d["model"]), (None, None), desc)
            self.assertTrue(h.startswith("[f8-route] ") and "\n" not in h and len(h) <= 400, h)
            self.assertIn(f'"{desc.split(":")[0]}:"', h)
            if near:
                self.assertIn(f"Closest kind: {near}.", h)
            else:
                self.assertNotIn("Closest", h)
        # The word of a long prefix may be a project name: it reaches the answer, never the ledger.
        _, d, _ = self.decide("acme-secret-client: look")
        self.assertIn("acme-secret-client", d["kind_hint"])
        self.assertNotIn("acme", json.dumps(self.rows()))
        for desc in ("just do it", "implement: x"):
            self.assertIsNone(self.decide(desc)[1]["kind_hint"], desc)
        # A first brief line such as `Purpose:` (9 rows by 2026-12-21) was no attempt at a kind: no hint that blames the description.
        _, d, _ = self.decide("Review PR 1", typ="f8-reviewer", prompt="Purpose: check\nmore")
        self.assertEqual((d["kind_source"], d["kind_hint"]), ("prompt", None))
        # With no kind the risk floor still sets a model for a writer: the hint must not say there is none.
        _, d, _ = self.decide("fixx: x", prompt="change core-src/git-hooks/a.py")
        self.assertEqual((d["kind"], d["model_source"]), (None, "policy"))
        self.assertIn("only the risk floor set its model", d["kind_hint"])
        self.assertNotIn("set no model", d["kind_hint"])
        self.assertIn("set no model", self.decide("fixx: x")[1]["kind_hint"])

    def test_04e_a_pending_alias_is_classed_as_its_kind(self):
        for word, want in (("research", {"readonly": 1, "writer": 0}), ("research-lead", {"readonly": 1, "writer": 0}),
                           ("researc", {"readonly": 0, "writer": 1}), ("_provenance", {"readonly": 0, "writer": 1})):
            _, d, _ = self.decide("find: x", typ="f8-scout", pending=[{"type": "general-purpose", "kind": word}])
            self.assertEqual(d["running"], want, word)

    def test_04d_red_bad_aliases_are_bad_parameters(self):
        for bad in ({"research": "nothing"}, {"implement": "test"}, {"Research": "research-lead"}, {"research": 3}, ["research"]):
            p = copy.deepcopy(self.base)
            p["kind_aliases"] = bad
            rc, _, err = self.run_cli(["--list", "--params", self.write_params(p, "bad.json")])
            self.assertEqual(rc, 2, bad)
            self.assertIn("bad parameters", err, bad)
        p = copy.deepcopy(self.base)
        del p["kind_aliases"]
        _, d, _ = self.decide("research: x", params=self.write_params(p, "none.json"))
        self.assertEqual((d["kind"], d["kind_hint"] is not None), (None, True))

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
        d = self.decide("implement: x", running=[{}, {"type": None}, {"type": 3}, 7, "_provenance"])[1]
        self.assertEqual(d["running"], {"readonly": 0, "writer": 4})                  # an unreadable type takes the lower cap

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

    def test_09b_red_running_unknown(self):
        """Same machine, same question: an empty list starts a writer, a full one holds, an unreadable one allows one writer at a time."""
        unknown = {"running_unknown": True}
        rc, d, _ = self.decide("implement: x")
        self.assertEqual((rc, d["caps"]["writer"], d["limited_by"]), (0, 5, []))
        self.assertEqual(self.decide("implement: x", running=["f8-implementer"] * 5)[0], 1)
        self.assertEqual(self.decide("implement: x", running=["f8-implementer"])[0], 0)
        rc, d, _ = self.decide("implement: x", **unknown)
        self.assertEqual((rc, d["caps"], d["limited_by"]), (0, {"readonly": 4, "writer": 1, "external": 0}, ["running_unknown"]))
        for where in ("running", "pending"):
            rc, d, _ = self.decide("implement: x", **unknown, **{where: ["f8-implementer"]})
            self.assertEqual((rc, d["hold"]["reason"]), (1, "cap"), where)
            self.assertIn("cap 1 at MemAvailable 5000 MB, the host's agent list cannot be read. Not now.", d["hold"]["text"])
        self.assertEqual(self.rows()[-1]["limited_by"], ["running_unknown"])
        self.assertEqual(self.decide("explore: x", typ="f8-scout", running=["f8-implementer"], **unknown)[0], 0)
        self.assertEqual(self.decide("implement: x", mem=1400, **unknown)[1]["hold"]["reason"], "mem_floor")   # never raises a cap
        self.assertEqual(self.decide("implement: x", running=["f8-implementer"], running_unknown=False)[0], 0)  # readable again

    def test_10_heavy_info(self):
        for content, want, browser in ((f"{NOW - 10} 3000", (4, 1), True), (f"{NOW - 500} 3000", (8, 3), True), ("garbage", (4, 1), True)):
            with open(self.env["F8_HEAVY_LOCK"] + ".info", "w") as f:
                f.write(content)
            _, d, _ = self.decide("implement: x", mem=5000)
            self.assertEqual((d["caps"]["readonly"], d["caps"]["writer"], d["facts"]["browser"]), want + (browser,), content)
        os.unlink(self.env["F8_HEAVY_LOCK"] + ".info")
        _, d, _ = self.decide("implement: x", mem=5000)
        self.assertEqual((d["caps"]["readonly"], d["facts"]["browser"]), (12, False))

    def test_10b_red_hold_names_what_lowered_the_cap(self):
        info = self.env["F8_HEAVY_LOCK"] + ".info"
        with open(info, "w") as f:
            f.write(f"{NOW - 10} 1500")
        rc, d, _ = self.decide("implement: x", mem=3312, running=["f8-implementer"])
        self.assertEqual((rc, d["caps"]["writer"], d["limited_by"]), (1, 1, ["heavy_ramp"]))
        self.assertIn("cap 1 at MemAvailable 3312 MB (1500 MB of it reserved for a heavy job that just started). Not now.", d["hold"]["text"])
        self.assertEqual(self.rows()[-1]["limited_by"], ["heavy_ramp"])
        _, d, _ = self.decide("implement: x", mem=2900)
        self.assertEqual((d["hold"]["reason"], d["limited_by"]), ("mem_floor", ["heavy_ramp"]))
        self.assertIn("MemAvailable 2900 MB (1500 MB of it reserved for a heavy job that just started) leaves no room", d["hold"]["text"])
        _, d, _ = self.decide("implement: x", mem=8000)             # the same tier with and without the reserve: it limits nothing
        self.assertNotIn("heavy_ramp", d["limited_by"])
        os.unlink(info)
        _, d, _ = self.decide("implement: x", mem=3312, running=["f8-implementer"] * 3)
        self.assertIn("cap 3 at MemAvailable 3312 MB. Not now.", d["hold"]["text"])
        _, d, _ = self.decide("implement: x", mem=3312, cpu=88, running=["f8-implementer"] * 3)
        self.assertIn("thermal_soft", d["limited_by"])
        self.assertIn("at MemAvailable 3312 MB, CPU 88", d["hold"]["text"])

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
        """The router's capacity is execution.resources.maxConcurrent; execution.maxConcurrent is the workers it plans (0 or 1)."""
        self.stub_router("lowcap")
        rc, out, err = self.plan("--native", "off", "--json")
        d = json.loads(out)
        self.assertEqual((d["caps"]["writer"], "router_caps" in d["limited_by"]), (1, True))
        self.assertIn("caps mismatch: router 1, local 5", err)
        for mode in ("ok", "noresources"):                       # the same capacity, or none stated: nothing to say
            self.stub_router(mode)
            rc, out, err = self.plan("--native", "on", "--json")
            d = json.loads(out)
            self.assertEqual((rc, d["caps"]["writer"], "router_caps" in d["limited_by"]), (0, 5, False), mode)
            self.assertNotIn("caps mismatch", err, mode)

    def test_14_plan_stores_nothing(self):
        """Design 14.10: plan is advisory; it writes no plans/ file and leaves an old one alone."""
        self.stub_router()
        self.env["CLAUDE_CODE_SESSION_ID"] = "s1"
        old = os.path.join(self.env["F8_STATE_DIR"], "plans", "s1.json")
        os.makedirs(os.path.dirname(old))
        with open(old, "w") as f:
            f.write('{"id": "p-000000000000", "ts": 1, "facts": {"kind": "edit"}}')
        os.utime(old, (NOW - 30 * 86400,) * 2)
        before = os.stat(old)
        self.env["CLAUDE_CODE_SESSION_ID"] = "s2"
        rc, out, _ = self.plan("--native", "off", "--json")
        self.assertEqual((rc, json.loads(out)["router"]["status"]), (0, "ok"))
        self.assertEqual(os.listdir(os.path.dirname(old)), ["s1.json"])
        self.assertEqual((os.stat(old).st_mtime, os.stat(old).st_size), (before.st_mtime, before.st_size))
        self.assertEqual([r["ev"] for r in self.rows()], ["plan"])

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
        cases = {"risk_floor below 5": lambda p: p["policy"].update(risk_floor=4),
                 "switch.auto true": lambda p: p["policy"]["switch"].update(auto=True)}
        for name, mut in cases.items():
            rc, err = bad(mut)
            self.assertEqual(rc, 2, name)
            self.assertIn("bad parameters", err, name)
        self.assertEqual(self.run_cli(["--list", "--params", self.pf])[0], 0)

    def test_21_old_arms_key_is_ignored(self):
        """Design 14.10: a parameter file that still has policy.arms, even one the old check refused, loads and decides as without."""
        p = copy.deepcopy(self.base)
        p["policy"]["arms"] = {"implement": {"open": True, "incumbent": 2, "challenger": 1, "rate": 7, "stop_outcomes_per_level": 0, "stop_days": 0},
                               "review": "x"}
        pf = self.write_params(p, "old-arms.json")
        self.assertEqual(self.run_cli(["--list", "--params", pf])[0], 0)
        self.assertEqual(R.policy_rev(p), self.rev)
        for i in range(40):
            self.assertEqual(self.decide("implement: x", prompt=BRIEF, params=pf, tool_use_id=f"t{i}")[1]["level"], 2)

    def test_21_level_is_the_table_without_the_experiment(self):
        """Design 14.10: with the default parameters an implement or test dispatch that the experiment could have drawn (first
        attempt, task key, tool_use_id, normal risk, no model named) gets the level of its kind, as a dispatch outside it did."""
        good = ("Goal: x is shorter\nWorktree: .claude/worktrees/wt1\nScope: scripts/x.py\nInterface: f(x)\n"
                "Check: python3 -m unittest scripts/test_x.py")
        for kind in ("implement", "test"):
            for i in range(60):
                rc, d, _ = self.decide(f"{kind}: x", prompt=good, params=REAL_PARAMS, tool_use_id=f"{kind}{i}")
                self.assertEqual((rc, d["level"], d["model"], d["effort_target"]), (0, 2, "sonnet", "medium"), (kind, i))
        self.assertFalse(any("assign" in r or "assign_u" in r or r["ev"] == "policy" for r in self.rows()))

    def test_22_guard(self):
        _, d, _ = self.decide("implement: x", prompt=RISK_BRIEF)
        self.assertEqual((d["level"], d["model"], d["type"], d["floor"]), (5, "opus", "f8-route:f8-implementer-high", 5))
        _, d, _ = self.decide("read: x", typ="f8-scout", prompt=RISK_BRIEF)
        self.assertEqual(d["level"], 2)

    def test_22_red_property_floors_hold(self):
        rnd = random.Random(20261210)
        p = self.base
        pf = self.pf
        keys = [self.key_of(f".claude/worktrees/wt{i}") for i in range(3)]
        rows = []
        for i in range(60):          # any ledger content: random outcomes, starts and policy rows for the keys used below
            rows.append({"v": 2, "ev": rnd.choice(["outcome", "start", "policy", "decide"]), "ts": NOW - rnd.randint(0, 99999),
                         "session": "s1", "task_key": rnd.choice(keys), "id": f"d-{rnd.randint(0, 59):012x}", "ref": f"d-{i:012x}", "outcome": rnd.choice(["review_approve", "review_block", "redispatched"]),
                         "model_resolved": rnd.choice(["claude-sonnet-1", "claude-opus-9", None]), "what": "arm_closed",
                         "kind": rnd.choice(["implement", "test"]), "level": rnd.choice([2, 4, 5])})
        self.put_rows(rows)
        c = R.Ctx(R.load_params(pf), 5000 * MB, 50.0, NOW)
        floor_kinds, kinds = set(p["policy"]["floor_kinds"]), p["kinds"]
        types = ["f8-implementer", "f8-scout", "f8-reviewer", "general-purpose", "workflow-subagent", "f8-visual-qa"]
        paths = ["core-src/claude-hooks/x.py", ".github/workflows/ci.yml", "docs/readme.md", "scripts/f8_route.py", "src/a.py"]
        checked = raised = 0
        with mock.patch.dict(os.environ, self.env, clear=True):
            for i in range(500):
                kind = rnd.choice(list(kinds))
                prompt = " ".join(rnd.sample(paths, rnd.randint(0, 3))) + rnd.choice(["", " .claude/worktrees/wt%d" % rnd.randint(0, 2)])
                req = self.req(f"{kind}+{rnd.randint(0, 3)}: x", rnd.choice(types), prompt, tool_use_id=f"t{i}",
                               model=rnd.choice([None, None, "opus"]))
                d, _ = R.decide(req, c)
                risky = any(r in prompt for r in p["policy"]["risk_paths"] + p["policy"]["risk_names"])
                raised += (d["failed_level"] or 0) > 0
                if kind in floor_kinds:
                    self.assertGreaterEqual(d["level"], kinds[kind][0], req["description"])
                    checked += 1
                if risky and d["class"] == "writer":
                    self.assertGreaterEqual(d["level"], 5, (kind, prompt))
                    checked += 1
        self.assertGreater(checked, 150)
        self.assertGreater(raised, 20)                # the ledger content did take part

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
        _, impl, _ = self.decide("implement: x", prompt=BRIEF)
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"], "BLOCK")
        self.assertEqual(self.decide("implement: x", prompt=BRIEF)[1]["level"], 3)
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"], "APPROVE")      # dispatched after the BLOCK
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual((d["level"], d["failed_auto"]), (2, 0))
        self.assertIsNone(d["failed_level"])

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
        # +1 names the failure the BLOCK already recorded; +2 names one more, so the previous dispatch is marked redispatched
        _, impl, _ = self.decide("implement+1: x", prompt=brief, tool_use_id="d")
        self.assertEqual(len([r for r in self.rows() if r["ev"] == "outcome"]), 1)
        _, again, _ = self.decide("implement+2: x", prompt=brief, tool_use_id="e")
        last = self.rows()[-1]
        self.assertEqual((last["ev"], last["outcome"], last["ref"], last["by"]), ("outcome", "redispatched", impl["id"], again["id"]))

    def test_28_epoch(self):
        pf = self.pf
        brief = "work in .claude/worktrees/wt1"
        did = "d-" + "2" * 12
        self.put_rows([self.run_row(did, 2)[0],
                       {"v": 2, "ev": "start", "ts": NOW - 10, "id": did, "agent_id": "a", "model_resolved": "claude-sonnet-9-9"},
                       self.block(did, "k", outcome="review_approve")])
        _, d, _ = self.decide("implement: x", prompt=brief, params=pf, tool_use_id="x")
        self.assertEqual(d["level"], 2)
        _, d, _ = self.decide("implement: x", prompt=brief, params=pf, tool_use_id="y")
        self.assertEqual(sum(1 for r in self.rows() if r.get("what") == "epoch"), 1)
        e = next(r for r in self.rows() if r.get("what") == "epoch")
        self.assertEqual((e["family"], e["to"]), ("sonnet", "claude-sonnet-9-9"))
        # counters restart: the row resolved to another id stops counting in learn
        rep = R.learn([json.loads(ln) for ln in open(self.ledger)], R.load_params(pf))
        self.assertEqual((rep["excluded"]["model_epoch"], rep["estimates"]), (1, []))


class Skills(Base):
    LINE = re.compile(r"^\[f8-route\] Skills for this piece: agent-skills:[a-z0-9-]+(, agent-skills:[a-z0-9-]+){0,2}\. "
                      r"Load each with the Skill tool when you reach the step it covers; skip one that does not apply\.( Ponytail mode: (lite|full|ultra)\.)?$")

    def sk(self, **kw):
        rc, d, err = self.decide("implement: x", prompt=kw.pop("prompt", "work in .claude/worktrees/wt1"), **kw)
        return d

    def table(self, entries):
        p = copy.deepcopy(self.base)
        p["skills"]["table"] = entries
        return self.write_params(p, "table.json")

    def test_29b_the_shipped_parameters_suggest_no_skills(self):
        # 2026-12-15: no dispatch gets the line; f8-implementer preloads its skills through its definition instead.
        p = json.load(open(REAL_PARAMS))
        self.assertEqual(p["skills"]["apply_types"], [])
        p["brief"] = {"kinds": [], "hold": True, "max_holds": 2}
        d = self.sk(params=self.write_params(p, "shipped.json"))
        self.assertEqual((d["skills_line"], d["skills"]["applied"]), (None, False))
        self.assertEqual(d["skills"]["routed"], ["safe-git-ci-discipline", "verification-integrity", "ponytail"])  # still logged
        with open(os.path.join(HERE, "..", "core-src", "claude-agents", "f8-implementer.md"), encoding="utf-8") as f:
            front = f.read().split("---")[1]
        self.assertRegex(front, r"(?m)^skills:\n  - agent-skills:ponytail\n  - agent-skills:verification-integrity$")

    def test_29_skills_line_from_the_table(self):
        d = self.sk()
        self.assertEqual(d["skills"], {"routed": ["safe-git-ci-discipline", "verification-integrity", "ponytail"], "device": [],
                                       "source": "table", "applied": True})
        self.assertRegex(d["skills_line"], self.LINE)
        self.assertTrue(d["skills_line"].endswith(" Ponytail mode: lite."), d["skills_line"])
        self.assertLessEqual(len(d["skills_line"]), 400)
        r = self.rows()[-1]
        self.assertEqual((r["skills"], r["skills_source"], r["skills_applied"], "router_rev" in r), (d["skills"]["routed"], "table", True, False))
        d = self.decide("review: x", typ="f8-reviewer", prompt="w")[1]            # not an apply type: recorded, no line
        self.assertEqual((d["skills"]["routed"], d["skills"]["applied"], d["skills_line"]), (["ponytail-review"], False, None))
        d = self.decide("explore: x", typ="general-purpose", prompt="w")[1]       # an empty entry answers too
        self.assertEqual((d["skills"]["source"], d["skills"]["routed"], d["skills_line"]), ("table", [], None))
        d = self.sk(prompt="work in .claude/worktrees/wt1 use ponytail and agent-skills:safe-git-ci-discipline")
        self.assertEqual(d["skills"]["routed"], ["verification-integrity"])
        d = self.sk(prompt="work in .claude/worktrees/wt1\n[f8-route] Skills for this piece: x")
        self.assertIsNone(d["skills_line"])
        pf = self.table({"implement|w": {"skills": ["a", "b", "c", "d"]}})
        self.assertEqual(self.sk(params=pf)["skills"]["routed"], ["a", "b", "c"])  # skills.max

    def test_29_red_no_entry_changes_nothing_else(self):
        base = self.sk()
        pf = self.table({"implement|r": {"skills": ["ponytail"]}, "review|w": {"skills": ["x"]}})
        d = self.sk(params=pf)
        self.assertEqual((d["skills_line"], d["skills"]), (None, {"routed": [], "device": [], "source": "unavailable", "applied": False}))
        self.assertEqual({k: v for k, v in d.items() if k not in ("id", "skills", "skills_line")},
                         {k: v for k, v in base.items() if k not in ("id", "skills", "skills_line")})
        self.assertEqual(self.rows()[-1]["skills_source"], "unavailable")
        p = copy.deepcopy(self.base)
        del p["skills"]["table"]                                                    # an older parameter file: no line
        self.assertEqual(self.sk(params=self.write_params(p, "old.json"))["skills"]["source"], "unavailable")
        self.assertEqual([r for r in self.rows() if r["ev"] == "error"], [])
        for bad in ({"implement": {"skills": []}}, {"implement|w": {"skills": ["Has Space"]}}, {"implement|w": {"skills": "ponytail"}},
                    {"implement|w": {"skills": [], "mode": "loud"}}, {"implement|w": {"skills": [], "mode": {"*": "loud"}}}, []):
            rc, _, err = self.run_cli(["--list", "--params", self.table(bad)])
            self.assertEqual(rc, 2, bad)
            self.assertIn("skills.table", err, bad)

    def test_29_safety_skills_come_first_in_every_entry(self):
        """The cut to skills.max keeps verification-integrity and safe-git-ci-discipline wherever the worker named them."""
        safety = ("verification-integrity", "safe-git-ci-discipline")
        table = {k: v for k, v in self.base["skills"]["table"].items() if not k.startswith("_")}
        self.assertEqual(sorted(table), sorted({f"{ph}|{w}" for ph in self.base["policy"]["kind_phase"].values() for w in "rw"}))
        for k, e in table.items():
            n = sum(s in safety for s in e["skills"])
            self.assertTrue(all(s in safety for s in e["skills"][:n]), k)
            self.assertLessEqual(n, self.base["skills"]["max"], k)

    def test_29_red_decide_starts_no_process_and_writes_no_state(self):
        """Design 14.10: the skills come from the table; decide neither runs the worker nor reads or writes plans/ and slices/."""
        self.stub_worker()
        self.env["CLAUDE_CODE_SESSION_ID"] = "s1"
        plans = os.path.join(self.env["F8_STATE_DIR"], "plans")
        os.makedirs(plans)
        with open(os.path.join(plans, "s1.json"), "w") as f:                    # an old plan of this session is ignored
            json.dump({"id": "p-000000000000", "ts": NOW, "facts": {"kind": "bug", "risk": "high"}}, f)
        got = [self.decide(desc, typ=typ, prompt=BRIEF) for desc, typ in (("implement: x", "f8-implementer"), ("root-cause: x", "general-purpose"),
                                                                           ("review: x", "f8-reviewer"), ("test+1: x", "workflow-subagent"))]
        self.assertEqual(self.count(), 0)
        self.assertEqual(sorted(os.listdir(self.env["F8_STATE_DIR"])), ["plans", "salt"])
        self.assertEqual(os.listdir(plans), ["s1.json"])
        self.assertEqual([(rc, d["skills"]["source"]) for rc, d, _ in got], [(0, "table")] * 4)

    def test_30_device_seam_stays_empty(self):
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
        for k in ("skills_line", "assign", "floor", "skills", "failed_level", "kind_hint"):
            self.assertNotIn(k, d)
        r = self.req("fix: x")
        r["schema"] = 1
        r["prompt_head"] = r.pop("prompt")
        self.assertNotIn("kind_hint", json.loads(self.run_cli(["decide", "--params", self.pf, "--mem-kb", str(5000 * MB)], json.dumps(r))[1]))
        r["schema"] = 3
        rc, _, err = self.run_cli(["decide", "--params", self.pf], json.dumps(r))
        self.assertEqual(rc, 2)
        self.assertIn("bad request", err)


class Learn(Base):
    def setup_fixture(self):
        os.makedirs(os.path.dirname(self.ledger))
        with open(FIXTURE) as f, open(self.ledger, "w") as g:          # the fixture says CURRENT where a row must match today's parameters
            text = f.read().replace('"policy_rev":"CURRENT"', f'"policy_rev":"{self.rev}"')
            epoch = self.base["policy"]["model_epoch"]                 # and it was written in the 5.5 epoch: those ids stand for today's
            for fam in ("sonnet", "opus"):
                text = text.replace(f'"model_resolved":"claude-{fam}-5-5"', f'"model_resolved":"{epoch[fam]}"')
            g.write(text)
        return self.pf

    def test_27_learn_on_fixture(self):
        pf = self.setup_fixture()
        # The fixture's decide rows carry the experiment's `assign`; a row that closed an arm is read and counts for nothing.
        self.put_rows([{"v": 2, "ev": "policy", "ts": NOW, "what": "arm_closed", "kind": "implement", "arm_key": "0123456789ab",
                        "counts": {"2": 94, "4": 94}}])
        before = (open(self.ledger, "rb").read(), open(pf, "rb").read())
        rc, out1, _ = self.run_cli(["learn", "--json", "--params", pf])
        _, out2, _ = self.run_cli(["learn", "--json", "--params", pf])
        self.assertEqual((rc, out1), (0, out2))
        self.assertEqual(before, (open(self.ledger, "rb").read(), open(pf, "rb").read()))
        rep = json.loads(out1)
        self.assertEqual(rep["excluded"], {"unknown_v": 1, "malformed": 2, "feat_v": 1, "policy_rev": 1, "model_epoch": 3, "no_start": 1,
                                           "before_since": 0})
        est = {(e["kind"], e["level"]): (e["pass"], e["fail"], e["p"]) for e in rep["estimates"]}
        self.assertEqual(est[("implement", 2)], (10, 10, 0.52))                    # (3 + 10) / (5 + 20)
        self.assertEqual(est[("implement", 4)], (18, 2, 0.84))
        self.assertEqual(est[("test", 2)], (24, 6, round(27 / 35, 3)))
        self.assertEqual(rep["attribution"], {"first_attempt_writers_with_key": 105, "with_outcome": 105, "rate": 1.0})
        self.assertEqual(sorted(rep), ["attribution", "estimates", "excluded", "rows"])          # the arms part is gone (14.10)
        rc, text, _ = self.run_cli(["learn", "--params", pf])
        self.assertEqual(rc, 0)
        self.assertNotIn("arm ", text)

    def test_27_red_epoch_feat_and_version_rows_excluded(self):
        pf = self.setup_fixture()
        rep = json.loads(self.run_cli(["learn", "--json", "--params", pf])[1])
        self.assertEqual(sum(e["n"] for e in rep["estimates"] if e["kind"] == "implement"), 40)     # only the rows of the current model, policy and features
        rep = json.loads(self.run_cli(["learn", "--json", "--since", "2030-01-01", "--params", pf])[1])
        self.assertEqual(rep["estimates"], [])


class Tools(Base):
    def test_34_no_big_bounded_repetition_and_fast_on_64k(self):
        src = open(RPATH).read()
        for m in re.finditer(r"\{(\d+)(?:,(\d*))?\}", src):
            for g in m.groups():
                self.assertFalse(g and int(g) > 100, m.group())
        for piece in ("a", "/", "./", "branch ", "branch `a", "worktrees/main ", "a/b ", "\\"):
            brief = (piece * 65536)[:65536]
            best = 9.0
            for _ in range(3):
                t0 = time.perf_counter()
                rc, d, _ = self.decide("implement: x", prompt=brief)
                best = min(best, time.perf_counter() - t0)
            self.assertEqual(rc, 0)
            self.assertLess(best, 0.4, piece)

    def test_params_diff_safe(self):
        self.base["policy"]["risk_floor"] = 6
        self.base["policy"]["arms"] = {"test": {"open": False, "incumbent": 2, "challenger": 4, "rate": 0.1, "stop_outcomes_per_level": 94,
                                                "stop_days": 120}}          # params-diff still compares the arms of older files
        self.pf = self.write_params(self.base)

        def diff(mut):
            p = copy.deepcopy(self.base)
            mut(p)
            return self.run_cli(["params-diff", "--safe", self.pf, self.write_params(p, "new.json")])[0]
        self.assertEqual(diff(lambda p: p["expected"].update(x={"n": 1})), 0)
        self.assertEqual(diff(lambda p: p["policy"]["cost"].update(review_units=6.0)), 0)
        self.assertEqual(diff(lambda p: p["mem_tiers"][1].update(writer=2)), 0)            # stricter is fine
        red = {"risk_floor lowered": lambda p: p["policy"].update(risk_floor=5),
               "kind start lowered": lambda p: p["kinds"].update(review=[4, "f8-reviewer", False]),
               "arm opened": lambda p: p["policy"]["arms"]["test"].update(open=True),
               "arm rate": lambda p: p["policy"]["arms"]["test"].update(rate=0.2),
               "arm stop": lambda p: p["policy"]["arms"]["test"].update(stop_days=121),
               "external floor": lambda p: p.update(external_min_mb=4000),
               "heavy floor": lambda p: p["heavy"].update(floor_mb=1400),
               "workflow wait (the mod mirrors it)": lambda p: p["hold"].update(workflow_wait_s=60),
               "outside the reviewed-safe set": lambda p: p["router"].update(timeout_s=6),
               "unlisted type to readonly": lambda p: p["agent_classes"].update({"*": "readonly"}),
               "risk name removed": lambda p: p["policy"]["risk_names"].pop(),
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
               "epoch": lambda p: p["policy"]["model_epoch"].update(opus="claude-opus-9-9")}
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

    def install(self, *args):
        """Run the installer into a temporary home; the sources are a copy outside git unless the test made it a repository."""
        self.ihome, self.src = os.path.join(self.t, "ihome"), os.path.join(self.t, "src")
        os.makedirs(self.ihome, exist_ok=True)
        if not os.path.isdir(self.src):
            os.mkdir(self.src)
            shutil.copy(RPATH, os.path.join(self.src, "f8_route.py"))
            for f in ("f8_dispatch.py", "f8_dispatch_params.json"):
                shutil.copy(os.path.join(HERE, f), self.src)
        sh = os.environ.get("F8_ROUTE_INSTALLER") or os.path.join(ROOT, "core-src/f8-tools/install-f8-route.sh")
        return subprocess.run(["bash", sh, "--src", self.src, *args], env=dict(os.environ, HOME=self.ihome), capture_output=True, text=True)

    def test_installer_into_a_temporary_home(self):
        for commit in ("aaa111", "bbb222"):
            r = self.install("--commit", commit)
            self.assertEqual(r.returncode, 0, r.stderr)
        home, root = self.ihome, os.path.join(self.ihome, ".local/share/f8-route")
        self.assertEqual(os.readlink(os.path.join(root, "current")), "releases/bbb222")
        self.assertEqual(sorted(os.listdir(os.path.join(root, "releases"))), ["aaa111", "bbb222"])
        self.assertIn("f8_route.py", open(os.path.join(root, "releases/bbb222/SHA256SUMS")).read())
        r = subprocess.run([os.path.join(home, ".local/bin/f8-route"), "--list"], env=dict(os.environ, HOME=home), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("implement\tsonnet/medium\timplement\tf8-implementer", r.stdout)

    def test_n9_installer_reinstall_keeps_the_live_directory(self):
        self.install("--commit", "aaa111")
        rel = os.path.join(self.ihome, ".local/share/f8-route/releases")
        ino = os.stat(os.path.join(rel, "aaa111")).st_ino
        self.assertEqual(self.install("--commit", "aaa111").returncode, 0)
        self.assertEqual(os.stat(os.path.join(rel, "aaa111")).st_ino, ino)            # never moved: `current` cannot dangle
        with open(os.path.join(rel, "aaa111", "f8_route.py"), "a") as f:              # a damaged live copy is replaced beside it
            f.write("broken(")
        self.assertEqual(self.install("--commit", "aaa111").returncode, 0)
        self.assertEqual(os.stat(os.path.join(rel, "aaa111")).st_ino, ino)
        self.assertEqual(os.readlink(os.path.join(rel, "..", "current")), "releases/aaa111-r2")
        self.assertEqual(sorted(os.listdir(rel)), ["aaa111", "aaa111-r2"])            # and no stage directory stays

    def test_n9_installer_refuses_a_dirty_tree_and_a_foreign_link(self):
        self.install("--commit", "aaa111")
        git = ["git", "-C", self.src, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
        for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "x"]):
            subprocess.run(git + args, check=True, capture_output=True)
        link = os.path.join(self.ihome, ".local/share/f8-route/current")
        self.assertEqual(self.install("--commit", "bbb222").returncode, 0)
        with open(os.path.join(self.src, "f8_route.py"), "a") as f:
            f.write("# edited\n")
        r = self.install("--commit", "ccc333")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("uncommitted", r.stderr)
        self.assertEqual(os.readlink(link), "releases/bbb222")
        self.assertEqual(self.install("--commit", "ccc333", "--allow-dirty").returncode, 0)
        self.assertEqual(os.readlink(link), "releases/ccc333-dirty")
        bin_ = os.path.join(self.ihome, ".local/bin/f8-route")
        os.unlink(bin_)
        os.symlink("/somewhere/else", bin_)
        self.assertNotEqual(self.install("--commit", "ddd444", "--allow-dirty").returncode, 0)
        self.assertEqual((os.readlink(bin_), os.readlink(link)), ("/somewhere/else", "releases/ccc333-dirty"))

    def test_analyser_reads_skill_calls_per_agent(self):
        spec2 = importlib.util.spec_from_file_location("an", os.environ.get("F8_ANALYZE_PY") or os.path.join(HERE, "f8_dispatch_analyze.py"))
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
            f.write(json.dumps({"v": 2, "ev": "decide", "ts": 5, "id": "d-1", "skills_applied": True, "skills": ["ponytail", "x"]}) + "\n")
            f.write(json.dumps({"v": 2, "ev": "start", "ts": 5, "id": "d-1", "agent_id": "ag1"}) + "\n")
        out = A.analyze(os.path.join(self.t), 0, None, self.base, led)
        self.assertEqual(out["skills"]["by_skill"], {"ponytail": 1})
        self.assertEqual((out["skills"]["dispatches_with_line"], out["skills"]["line_and_loaded"]), (1, 1))
        # n10: rows before `since` have no agent here and must not count as "not loaded"; a malformed row must not end the report
        since = A.epoch("2026-12-09T00:00:00Z")
        with open(led, "w") as f:
            for i in range(9):
                f.write(json.dumps({"v": 2, "ev": "decide", "ts": since - 60, "id": f"d-old{i}", "skills_applied": True, "skills": ["x"]}) + "\n")
            f.write(json.dumps({"v": 2, "ev": "start", "ts": since + 1, "id": ["d-1"], "agent_id": "ag1"}) + "\n")
            f.write(json.dumps({"v": 2, "ev": "decide", "ts": since + 1, "id": "d-1", "skills_applied": True, "skills": ["ponytail"]}) + "\n")
            f.write(json.dumps({"v": 2, "ev": "start", "ts": since + 2, "id": "d-1", "agent_id": "ag1"}) + "\n")
        sk = A.analyze(os.path.join(self.t), since, None, self.base, led)["skills"]
        self.assertEqual((sk["dispatches_with_line"], sk["line_and_loaded"], sk["line_loaded_frac"]), (1, 1, 1.0))


class ReviewMajor(Base):
    def test_m1_red_path_forms(self):
        for text in ("in core-src/claude-hooks, edit install-wiring.py", "cd .github/workflows && edit ci", "core-src/{claude-hooks,git-hooks}/x.py",
                     "scripts/{f8_route,f8_dispatch}.py", "f8_route.py", "f8_dispatch_params.json", "tighten the f8-redline heavy-direct rule",
                     "config/.env", "set it in .env.local", "auth/login.ts", "src/auth and tests", "config/SECRETS.md", "Credentials.json",
                     "src/Auth/Login.ts", "core-src\\claude-hooks\\a.py", "core-src//claude-hooks/a.py", "core-src/./claude-hooks/a.py",
                     ".github/.//workflows/a.yml", "a" * 250 + "/secret/x.py", "edit core-src/f8-tools", ".claude/settings.json"):
            d = self.decide("implement: x", prompt=text)[1]
            self.assertEqual((d["level"], d["floor"]), (5, 5), text[:60])
        d = self.decide("implement: tighten core-src/git-hooks/a.py")[1]              # the description alone is enough
        self.assertEqual(d["level"], 5)
        for text in ("keep the secret, share no credential, check auth and settings, queue with f8-heavy", "src/author.py docs/environment.md"):
            self.assertEqual(self.decide("implement: x", prompt=text)[1]["level"], 2, text)

    def test_m1_red_guard_needs_no_prefix(self):
        for desc, kind in (("harden it", None), ("implement+10: x", None), ("fix: x", None), ("Implement: x", "implement"), ("implement\uff1ax", "implement")):
            d = self.decide(desc, prompt=RISK_BRIEF)[1]
            self.assertEqual((d["kind"], d["level"], d["model"], d["model_source"], d["type"]),
                             (kind, 5, "opus", "policy", "f8-route:f8-implementer-high"), desc)
        for typ in ("general-purpose", "workflow-subagent", "f8-scout"):               # "*" is no listed writer
            d = self.decide("harden it", typ=typ, prompt=RISK_BRIEF)[1]
            self.assertEqual((d["model"], d["model_source"], d["level"]), (None, "definition", None), typ)
        self.assertEqual(self.decide("harden it", prompt=RISK_BRIEF, model="haiku")[1]["model_source"], "call")
        self.assertEqual(self.decide("harden it", prompt="src/a.py")[1]["model_source"], "definition")

    def test_m1_bare_env_is_boilerplate(self):
        for brief, level in (("edit src/a.py; do not read `.env`.", 2), ("edit config/.env", 5), ("edit .env.local", 5)):
            self.assertEqual(self.decide("implement: x", prompt=brief)[1]["level"], level, brief)

    def test_m6_kindless_guard_escalates(self):
        brief = RISK_BRIEF + " in .claude/worktrees/wt1"
        _, first, _ = self.decide("harden it", prompt=brief, tool_use_id="a")
        _, rev, _ = self.decide("review: x", typ="f8-reviewer", prompt=brief, tool_use_id="b")
        self.run_cli(["note", "finish", "--params", self.pf], json.dumps({"session": "s1", "id": rev["id"], "verdict": "BLOCK", "verdict_sha": "abc1234"}))
        self.assertEqual((first["level"], self.decide("harden it", prompt=brief, tool_use_id="c")[1]["level"]), (5, 6))

    BAD_ROWS = {"list as family": '{"v":2,"ev":"policy","ts":1,"what":"epoch","family":["sonnet"],"to":"x"}',
                "deep nesting": "[" * 100000,
                "list as ref": '{"v":2,"ev":"outcome","ts":1,"session":"s1","task_key":"KEY","ref":["d"],"outcome":"review_block"}',
                "string feat": '{"v":2,"ev":"decide","ts":1,"session":"s1","id":"d-1","kind":"implement","decision":"proceed","feat":"x"}',
                "no id": '{"v":2,"ev":"decide","ts":1,"session":"s1","kind":"implement","decision":"proceed","feat":{"task_key":"KEY"}}',
                "null ts": '{"v":2,"ev":"decide","ts":null,"id":"d-1","kind":"implement","decision":"proceed","assign":"incumbent","level":2,"feat_v":1}',
                "string ts": '{"v":2,"ev":"decide","ts":"x","id":"d-2","kind":"implement","decision":"proceed","assign":"incumbent","level":2,"feat_v":1}',
                "no ts": '{"v":2,"ev":"decide","id":"d-3","kind":"implement","decision":"proceed","assign":"incumbent","level":2,"feat_v":1}',
                "list id": '{"v":2,"ev":"decide","ts":1,"id":["d"],"kind":"implement","decision":"proceed","assign":"incumbent","level":2,"feat_v":1}',
                "string level": '{"v":2,"ev":"decide","ts":1,"id":"d-4","level":"2"}', "nan ts": '{"v":2,"ev":"error","ts":NaN}',
                "not utf-8": "\udcff\udcfe", "a number": "7", "no ev": '{"v":2,"ts":1}'}

    def test_m2_red_one_bad_row_breaks_nothing(self):
        pf = self.pf
        key = self.decide("implement: x", prompt=BRIEF)[1] and self.rows()[0]["feat"]["task_key"]
        for name, text in self.BAD_ROWS.items():
            shutil.rmtree(self.env["F8_LEDGER_DIR"])
            os.makedirs(self.env["F8_LEDGER_DIR"])
            with open(self.ledger, "wb") as f:
                f.write((text.replace("KEY", key) + "\n").encode("utf-8", "surrogateescape"))
            rc, d, err = self.decide("implement: x", prompt=BRIEF, params=pf)
            self.assertEqual((rc, d and d["level"], d and d["failed_auto"]), (0, 2, 0), name)
            self.assertIn("1 malformed", err, name)
            self.assertEqual(self.decide("implement+1: x", prompt=BRIEF, params=pf)[0], 0, name)
            rc, out, _ = self.run_cli(["learn", "--json", "--params", pf])
            self.assertEqual((rc, json.loads(out)["excluded"]["malformed"]), (0, 1), name)
            self.assertEqual(self.run_cli(["--params", pf])[0], 0, name)
            self.finish(d["id"], "APPROVE")

    def test_m2_red_other_untrusted_files(self):
        info = self.env["F8_HEAVY_LOCK"] + ".info"
        for content in (b"\xff\xfe\x00", "²".encode(), b"1 2 3", b"9" * 5000 + b" 1"):
            with open(info, "wb") as f:
                f.write(content)
            rc, d, _ = self.decide("implement: x")
            self.assertEqual((rc, d["facts"]["browser"], d["facts"]["ramp_reserved_mb"]), (0, True, 3000), content[:8])
        os.unlink(info)
        with open(self.env["F8_MEMINFO"], "w") as f:
            f.write("MemAvailable:\n")
        rc, d, _ = self.decide("implement: x", mem=None)
        self.assertEqual((rc, "mem_unreadable" in d["limited_by"]), (0, True))
        pl = os.path.join(self.env["HOME"], ".claude/plugins")
        os.makedirs(pl)
        with open(os.path.join(pl, "installed_plugins.json"), "w") as f:
            f.write('{"plugins": ["x"]}')
        self.env["F8_ROUTER_CLI"] = ""
        self.assertEqual(self.decide("implement: x")[0], 0)

    def test_m2_red_stdin(self):
        for text in (b"\xff\xfe{}", b"[" * 100000, b'{"schema":2,"x":' + b"[" * 100000):
            for argv in (["decide"], ["note", "error"]):
                e = dict(os.environ, **self.env)
                r = subprocess.run([sys.executable, "-B", RPATH, *argv, "--params", self.pf], input=text, env=e, capture_output=True)
                self.assertEqual((r.returncode, r.stdout), (2, b""), (argv, text[:8], r.stderr[-200:]))
                self.assertIn(b"bad request", r.stderr)

    def test_m2_red_last_resort(self):
        for target in ("decide", "Ctx"):
            with mock.patch.object(R, target, side_effect=RuntimeError("/root/projects/secret-name")):
                rc, out, err = self.run_cli(["decide", "--params", self.pf], json.dumps(self.req("implement: x")))
            self.assertEqual((rc, out, len(err.strip().splitlines())), (2, "", 1))
            last = self.rows()[-1]
            self.assertEqual((last["ev"], last["where"], last["kind"]), ("error", "decide", "RuntimeError"))
            self.assertNotIn("secret-name", json.dumps(last) + err)

    def test_m3_red_parallel_reviews_in_either_order(self):
        for i, order in enumerate((("BLOCK", "APPROVE"), ("APPROVE", "BLOCK"))):
            s = f"p{i}"
            impl = self.decide("implement: x", prompt=BRIEF, session=s)[1]["id"]
            ids = [self.decide(f"{k}: x", typ="f8-reviewer", prompt=BRIEF, session=s)[1]["id"] for k in ("review", "security")]
            for did, v in zip(ids, order):
                self.finish(did, v, s)
            self.assertEqual({r for r, _ in self.outcomes()[-2:]}, {impl})
            d = self.decide("implement: x", prompt=BRIEF, session=s)[1]
            self.assertEqual(d["level"], 3, order)
            self.assertEqual((d["failed_level"], d["failed_auto"]), (2, 1), order)

    def test_m4_red_outcome_goes_to_the_writer(self):
        impl = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        for desc, typ in (("explore: x", "f8-scout"), ("Review the change", "f8-reviewer"), ("counter-check: x", "f8-scout"),
                          ("review: x", "f8-implementer")):                        # a review is no work under review, whoever does it
            self.decide(desc, typ=typ, prompt=BRIEF)
        a = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"]
        self.decide("counter-check: x", typ="f8-scout", prompt=BRIEF)
        b = self.decide("security: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"]
        self.finish(a, "BLOCK")
        self.finish(b, "BLOCK")
        self.assertEqual(self.outcomes(), [(impl, "review_block")] * 2)
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual((d["level"], d["failed_auto"]), (3, 1))
        self.decide("implement+1: x", prompt=BRIEF)                                   # one real failure and its repeat: still no climb to 4+1
        self.assertEqual(self.decide("design: x", prompt=BRIEF)[1]["level"], 5)

    def test_m6_red_declared_failure_rises_above_what_ran(self):
        risky = BRIEF + " in core-src/git-hooks/a.py"
        for s, first, kw, want in (("a", risky, {}, 6), ("b", BRIEF, {"model": "opus"}, 5), ("c", BRIEF, {"model": "opus", "effort": "high"}, 6),
                                   ("d", BRIEF, {"model": "fable"}, 6), ("e", BRIEF, {}, 3)):
            self.decide("implement: x", prompt=first, session=s, **kw)
            self.assertEqual(self.decide("implement+1: fix", prompt=BRIEF, session=s)[1]["level"], want, s)
        self.assertEqual([self.decide("implement+1: again", prompt=BRIEF, session="e")[1]["level"] for _ in range(3)], [3, 3, 3])   # still one failure
        self.assertEqual(self.decide("implement+2: again", prompt=BRIEF, session="e")[1]["level"], 4)
        self.decide("implement: x", prompt=risky, session="g")
        self.assertEqual(self.decide("test+1: x", prompt=BRIEF, session="g")[1]["level"], 6)                # whatever kind the failed writer had
        self.decide("implement: x", prompt=BRIEF, session="h", model="opus")
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF, session="h")[1]["id"], "APPROVE", "h")
        n = len(self.outcomes())
        self.assertEqual((self.decide("implement+1: x", prompt=BRIEF, session="h")[1]["level"], len(self.outcomes())), (4, n))      # approved is not failed, but a retry never runs lower
        self.decide("implement: x", prompt=BRIEF, session="i")
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF, session="i")[1]["id"], "BLOCK", "i")
        self.decide("implement: x", prompt=risky, session="i")
        self.assertEqual(self.decide("implement+1: x", prompt=BRIEF, session="i")[1]["level"], 5)            # an older failure explains +1
        self.assertEqual(self.decide("implement+2: x", prompt=BRIEF, session="i")[1]["level"], 6)

    def test_m6_arm_challenger_then_declared_failure(self):
        self.decide("implement: x", prompt=BRIEF)
        self.put_rows([{"v": 2, "ev": "decide", "ts": NOW, "id": "d-" + "7" * 12, "session": "f", "class": "writer", "kind": "implement", "level": 4,
                        "decision": "proceed", "type": "f8-implementer", "feat": {"task_key": self.rows()[0]["feat"]["task_key"]}}])          # an arm's challenger
        self.assertEqual(self.decide("implement+1: fix", prompt=BRIEF, session="f")[1]["level"], 5)

    def test_m4_resumed_reviewer(self):
        self.decide("implement: x", prompt=BRIEF)
        rev = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"]
        self.finish(rev, "BLOCK")
        fix = self.decide("implement: fix", prompt=BRIEF)[1]
        self.assertEqual(fix["level"], 3)
        self.finish(rev, "BLOCK")                                                    # the same report twice
        self.assertEqual(len(self.outcomes()), 1)
        self.finish(rev, "BLOCK", sha="abc1235")                                     # the same reviewer, resumed, judges the fix
        self.assertEqual(self.outcomes()[-1], (fix["id"], "review_block"))
        self.assertEqual(self.decide("implement: fix", prompt=BRIEF)[1]["level"], 4)
        self.finish(rev, "APPROVE")
        self.assertEqual(self.decide("implement: next", prompt=BRIEF)[1]["level"], 2)

    def test_m3_duplicate_approval_clears_nothing(self):
        self.decide("implement: x", prompt=BRIEF)
        a, b = (self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"] for _ in range(2))
        for did, v in ((b, "APPROVE"), (a, "BLOCK"), (b, "APPROVE"), (b, "APPROVE")):
            self.finish(did, v)
        self.assertEqual(self.decide("implement: x", prompt=BRIEF)[1]["level"], 3)

    def test_m4_unlabelled_general_agent_is_no_work(self):
        impl = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        for typ in ("general-purpose", "Explore"):
            self.decide("look around", typ=typ, prompt=BRIEF)
        rev = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"]
        self.finish(rev, "BLOCK")
        self.assertEqual(self.outcomes(), [(impl, "review_block")])
        self.assertEqual(self.decide("look", typ="Explore", prompt=BRIEF)[1]["class"], "readonly")

    def test_n4_params_that_break_later_are_refused(self):
        for mut in (lambda p: p["skills"].pop("apply_types"), lambda p: p["policy"]["cost"].update(review_units=None),
                    lambda p: p["policy"]["prior"].update(a0=None)):
            p = copy.deepcopy(self.base)
            mut(p)
            self.assertEqual(self.decide("implement: x", params=self.write_params(p, "bad.json"))[0], 2)
        self.assertEqual(dict(R.flat({"a": {}, "b": {"c": 1}})), {"a": {}, "b.c": 1})

    def test_n6_switch_row_is_valid(self):
        self.assertIsNone(R.row_problem({"v": 2, "ev": "policy", "ts": 1, "what": "switch", "kind": "implement", "from": 2, "to": 4}))
        self.assertEqual(R.row_problem({"v": 2, "ev": "policy", "ts": 1, "what": "epoch", "to": ["x"]}), "malformed")

    def test_n1_salt_of_another_process_is_kept(self):
        real = os.urandom

        def late(n):                                                                  # another process finishes between the read and the creation
            with open(os.path.join(self.t, "state", "salt"), "w") as f:
                f.write("theirs")
            return real(n)
        with mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(R.os, "urandom", late):
            self.assertEqual(R.task_salt(), b"theirs")

    def test_m4_red_a_failed_reader_never_escalates_a_writer(self):
        self.decide("explore: x", typ="f8-scout", prompt=BRIEF)
        self.decide("explore+1: x", typ="f8-scout", prompt=BRIEF)
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual(d["level"], 2)
        self.assertIsNone(d["failed_level"])

    def test_m5_red_task_key(self):
        def key(text):
            self.decide("implement: x", prompt=text)
            return self.rows()[-1]["feat"]["task_key"]
        wt, fx = key("work in .claude/worktrees/wt1 now"), key("on branch feat/x now")
        for text in ("Review .claude/worktrees/wt1.", "in .claude/worktrees/wt1_", ".claude/worktrees/wt1-"):
            self.assertEqual(key(text), wt, text)
        for text in ("branch feat/x.", "a branch named feat/x", "the branch is feat/x", "branch `feat/x`", "Branch: feat/x", "branch origin/feat/x"):
            self.assertEqual(key(text), fx, text)
        self.assertIsNotNone(key("branch `fixup`"))
        for text in ("a branch named after it", "branch from main", "do not switch branch or commit", "the branch is ready", "branch main",
                     "branch `main`", "branch origin/main", "branch `master`", "switch branch and/or commit", "branch fixup"):
            self.assertIsNone(key(text), text)
        self.assertNotEqual(key("branch named feat/a"), key("branch named feat/zzz"))

    def test_m6_red_escalation_stays_above_what_failed(self):
        def after_block(first, prompt, s):
            self.decide(first, prompt=prompt, session=s)
            self.finish(self.decide("review: x", typ="f8-reviewer", prompt=prompt, session=s)[1]["id"], "BLOCK", s)
        after_block("implement: x", BRIEF, "a")
        for desc, typ, prompt in (("design: x", "f8-implementer", BRIEF), ("review: x", "f8-reviewer", BRIEF), ("blind-test: x", "f8-visual-qa", BRIEF),
                                  ("root-cause: x", "f8-reviewer", BRIEF), ("implement: x", "f8-implementer", RISK_BRIEF)):
            d = self.decide(desc, typ=typ, prompt=prompt, session="a")[1]
            self.assertEqual((d["level"], d["note"]), (5, None), desc)
        after_block("implement: x", RISK_BRIEF, "b")                                  # a failure at level 5
        d = self.decide("implement: x", prompt=RISK_BRIEF, session="b")[1]
        self.assertEqual((d["level"], d["failed_level"], d["note"]), (6, 5, None))
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF, session="b")[1]["id"], "BLOCK", "b")       # and one at the top
        d = self.decide("implement: x", prompt=RISK_BRIEF, session="b")[1]
        self.assertEqual((d["level"], d["failed_level"]), (6, 6))
        self.assertIn("take the work back", d["note"])
        d = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF, session="b")[1]
        self.assertEqual((d["level"], d["note"], d["failed_level"]), (5, None, None))  # no review failed
        notes = [self.decide(f"implement+{n}: x", prompt=RISK_BRIEF, session="c")[1]["note"] for n in (1, 2)]
        self.assertEqual((notes[0], "take the work back" in (notes[1] or "")), (None, True))         # from the raised start, not from the table
        self.assertTrue(all("failed_level" in r for r in self.rows() if r["ev"] == "decide"))

    def test_m6_red_a_failed_explicit_model_counts_as_what_ran(self):
        self.decide("implement: x", prompt=BRIEF, model="opus")
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"], "BLOCK")
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual(d["level"], 5)                                               # opus/medium failed: never back to sonnet
        self.assertEqual(d["failed_level"], 4)

    def learn_of(self, rows):
        return R.learn(rows, R.load_params(self.pf))

    def test_m7_red_learn_takes_only_the_exact_model_and_policy(self):
        def pair(did, **kw):
            return self.run_row(did, 2, assign="incumbent", **kw)                    # rows of the retired experiment still read
        opus, haiku, nores, oldrev, good = (pair(f"d-{i}") for i in range(5))
        epoch = self.base["policy"]["model_epoch"]                                    # a model change edits the parameters only
        opus[1]["model_resolved"], haiku[1]["model_resolved"] = epoch["opus"], epoch["haiku"]
        nores.pop()
        oldrev[0]["policy_rev"] = "000000000000"
        chal = self.run_row("d-5", 4)
        chal[1]["model_resolved"] = epoch["sonnet"]                                # the override did not take effect
        rows = sum((opus, haiku, nores, oldrev, good, chal), [])
        rows += [{"v": 2, "ev": "outcome", "ts": NOW, "ref": f"d-{i}", "outcome": "review_approve"} for i in range(6)]
        rep = self.learn_of(rows)
        self.assertEqual([(e["level"], e["n"]) for e in rep["estimates"]], [(2, 1)])
        self.assertEqual({k: v for k, v in rep["excluded"].items() if v}, {"model_epoch": 3, "no_start": 1, "policy_rev": 1})

    def test_learn_first_attempts_failure_wins(self):
        rows = self.run_row("d-a", 2) + self.run_row("d-b", 2, failed=1) + self.run_row("d-c", 2, failed_auto=1)
        rows += [{"v": 2, "ev": "outcome", "ts": NOW, "ref": r, "outcome": o} for r, o in
                 (("d-a", "review_approve"), ("d-a", "review_block"), ("d-a", "review_approve"), ("d-b", "review_approve"), ("d-c", "review_approve"))]
        e = self.learn_of(rows)["estimates"]
        self.assertEqual([(x["pass"], x["fail"]) for x in e], [(0, 1)])                # later attempts do not count; a failure wins over an approval

    def test_m8_red_unsafe_parameter_changes(self):
        def diff(mut):
            p = copy.deepcopy(self.base)
            mut(p)
            rc, out, _ = self.run_cli(["params-diff", "--safe", self.pf, self.write_params(p, "new.json")])
            return rc, out
        cases = {f"tier {i} floor {v}": (lambda p, i=i, v=v: p["mem_tiers"][i].update(floor_mb=v)) for i, v in ((3, 1401), (2, 2901), (0, 4401))}
        cases.update({
            "tier above the grid": lambda p: p["mem_tiers"].insert(0, {"floor_mb": 9100, "readonly": 12, "writer": 40, "external": 2}),
            "implement reads only": lambda p: p["kinds"].update(implement=[2, "f8-implementer", False]),
            "design reads only": lambda p: p["kinds"].update(design=[5, "f8-implementer", False]),
            "review type": lambda p: p["kinds"].update(review=[5, "general-purpose", False]),
            "skills.max -1": lambda p: p["skills"].update(max=-1),
            "short cost table": lambda p: p["policy"]["cost"].update(level_units=[1.0]),
            "cost null": lambda p: p["policy"].update(cost=None),
            "risk_floor 99": lambda p: p["policy"].update(risk_floor=99),
            "unknown floor kind": lambda p: p["policy"]["floor_kinds"].append("nope"),
            "negative soft_factor": lambda p: p["thermal"].update(soft_factor=-1)})
        for name, mut in cases.items():
            rc, out = diff(mut)
            self.assertEqual(rc, 1, name)
            self.assertIn("UNSAFE", out, name)
        self.assertEqual(diff(lambda p: p["mem_tiers"][3].update(floor_mb=1600))[0], 0)       # stricter stays safe
        p = copy.deepcopy(self.base)
        for mx in (-1, 4, "3"):
            p["skills"]["max"] = mx
            self.assertEqual(self.run_cli(["--list", "--params", self.write_params(p, "bad.json")])[0], 2, mx)
        p = copy.deepcopy(self.base)
        rev = R.policy_rev(p)
        for wait, rc in ((0, 0), (600, 0), (601, 2), (-1, 2), (None, 2), (True, 2), (1.5, 2), ("90", 2)):
            p["hold"]["workflow_wait_s"] = wait
            self.assertEqual(self.run_cli(["--list", "--params", self.write_params(p, "bad.json")])[0], rc, wait)
            self.assertEqual(R.policy_rev(p), rev)               # no stratum depends on it: the history stays


class ReviewMinor(Base):
    def test_n1_holds_never_touch_outcomes(self):
        first = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        rc, held, _ = self.decide("implement+1: x", prompt=BRIEF, mem=1400)
        self.assertEqual((rc, self.outcomes()), (1, []))                              # a held +N ran nothing
        self.decide("implement+1: x", prompt=BRIEF)
        self.assertEqual(self.outcomes(), [(first, "redispatched")])                  # and a held dispatch is not the previous one

    def test_n1_explicit_effort_wins_over_the_variant(self):
        d = self.decide("implement+1: x", effort="low")[1]
        self.assertEqual((d["type"], d["effort_target"], self.rows()[0]["effort_gap"]), (None, "high", None))

    def test_n2_red_corrupt_default_parameters(self):
        d = os.path.join(self.t, "rel")
        os.mkdir(d)
        shutil.copy(RPATH, os.path.join(d, "f8_route.py"))
        shutil.copy(os.path.join(HERE, "f8_dispatch.py"), d)
        for text in ("{broken", "[]", '{"mem_tiers": 3}'):
            with open(os.path.join(d, "f8_dispatch_params.json"), "w") as f:
                f.write(text)
            r = subprocess.run([sys.executable, "-B", os.path.join(d, "f8_route.py"), "decide"], input="{}", env=dict(os.environ, **self.env),
                               capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr[-200:])
            self.assertIn("bad parameters", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_n4_red_a_model_the_user_chose_is_no_epoch(self):
        d, st = self.run_row("d-u", 4, model_call="claude-opus-4-1", model_applied=None, model_expected=None)
        self.put_rows([d, dict(st, model_resolved="claude-opus-4-1")])
        self.assertEqual(self.decide("implement: x", prompt=BRIEF)[0], 0)
        self.assertEqual([r for r in self.rows() if r["ev"] == "policy"], [])

    def test_n6_red_paths_and_project_names_stay_out(self):
        for detail in ("ENOENT: spawn /root/projects/acme-secret/worktrees/launch-x", "ENOENT: open C:\\work\\acme-secret\\launch-x",
                       "ENOENT: cwd /root/my acme-secret/launch-x"):
            self.run_cli(["note", "error", "--params", self.pf], json.dumps({"where": "spawn", "kind": detail, "detail": detail}))
            r = self.rows()[-1]
            self.assertNotRegex(json.dumps(r), "acme|launch|root|work", detail)
            self.assertTrue(r["detail"].startswith("ENOENT"), r)
        for desc, raw in (("acme-secret-client: look", None), ("averyveryverylong: look", None), ("fix: look", "fix"), ("Fix: look", "fix")):
            self.decide(desc)
            self.assertEqual((self.rows()[-1]["kind"], self.rows()[-1]["kind_raw"]), (None, raw), desc)

    def test_n7_red_degraded_path_uses_the_same_caps(self):
        with open(self.env["F8_HEAVY_LOCK"] + ".info", "w") as f:
            f.write(f"{NOW - 10} 3000")
        argv = ["--params", self.pf, "--mem-kb", str(5000 * MB), "--cpu-c", "50", "--now", str(NOW), "--json"]
        rc, out, _ = self.run_cli(["implement", "-n", "5"] + argv)
        d = json.loads(out)
        self.assertEqual((rc, d["caps"]["writer"], d["grant"]), (0, 1, 1))
        self.assertEqual(d["caps"], json.loads(self.run_cli(argv)[1])["caps"])
        for n in ("-3", "0"):
            rc, out, err = self.run_cli(["implement", "-n", n] + argv)
            self.assertEqual((rc, out), (2, ""), err)

    def test_n8_red_old_info_file_is_ignored(self):
        info = self.env["F8_HEAVY_LOCK"] + ".info"
        for age, browser in ((3 * 86400, False), (21601, False), (21599, True)):
            with open(info, "w") as f:
                f.write(f"{NOW - age} 3000")
            self.assertEqual(self.decide("implement: x")[1]["facts"]["browser"], browser, age)
        with open(info, "w") as f:
            f.write("garbage")
        os.utime(info, (time.time() - 30000,) * 2)
        self.assertFalse(self.decide("implement: x")[1]["facts"]["browser"])

    def test_n11_red_empty_salt_is_replaced(self):
        os.makedirs(self.env["F8_STATE_DIR"])
        salt = os.path.join(self.env["F8_STATE_DIR"], "salt")
        open(salt, "w").close()
        _, _, err = self.decide("implement: x", prompt=BRIEF)
        self.assertIn("salt", err)
        self.assertRegex(self.rows()[0]["feat"]["task_key"] or "", r"^[0-9a-f]{12}$")
        self.assertEqual((os.path.getsize(salt), os.listdir(self.env["F8_STATE_DIR"])), (32, ["salt"]))
        self.decide("implement: x", prompt=BRIEF)
        self.assertEqual(self.rows()[0]["feat"]["task_key"], self.rows()[1]["feat"]["task_key"])
        os.unlink(salt)
        os.mkdir(salt)
        self.assertIn("no task key", self.decide("implement: x", prompt=BRIEF)[2])

    def test_n12_red_torn_row_does_not_swallow_the_next(self):
        self.put_rows([{"v": 2, "ev": "x", "ts": 1}])
        with open(self.ledger, "a") as f:
            f.write('{"v":2,"ev":"deci')
        rc, d, _ = self.decide("implement: x")
        good = []
        for ln in open(self.ledger):
            with contextlib.suppress(ValueError):
                good.append(json.loads(ln))
        self.assertEqual([r.get("id") for r in good], [None, d["id"]])

    def test_n13_red_effort_gap_of_a_type_without_a_known_effort(self):
        self.decide("implement+1: x", typ="general-purpose")
        self.assertEqual(self.rows()[0]["effort_gap"], "high")
        self.decide("implement: x")
        self.decide("no prefix")
        self.assertEqual([r["effort_gap"] for r in self.rows()[1:]], [None, None])

    def test_ms_is_recorded(self):
        self.decide("implement: x")
        ms = self.rows()[0].get("ms")
        self.assertTrue(isinstance(ms, int) and 0 <= ms < 10000, ms)

    def test_stale_bases_from_the_variants_file(self):
        os.makedirs(self.env["F8_AGENTS_DIR"])
        sha = {}
        for t in ("f8-implementer", "f8-scout", "f8-visual-qa", "f8-reviewer"):
            with open(os.path.join(self.env["F8_AGENTS_DIR"], t + ".md"), "w") as f:
                f.write(t)
            sha[t] = hashlib.sha256(t.encode()).hexdigest()
        vf = os.path.join(self.t, "variants.json")

        def stale(content):
            with open(vf, "w") as f:
                f.write(content)
            rc, out, _ = self.run_cli(["status-line", "--json", "--variants", vf, "--params", self.pf])
            self.assertEqual(rc, 0)
            return json.loads(out)["stale_bases"]
        with_variants = ["f8-implementer", "f8-scout", "f8-visual-qa"]
        self.assertEqual(stale(json.dumps({"bases": sha})), [])
        self.assertEqual(stale(json.dumps({"bases": dict(sha, **{"f8-scout": "0" * 64, "f8-reviewer": "0" * 64})})), ["f8-scout"])
        self.assertEqual(stale(json.dumps({"bases": {"f8-scout": sha["f8-scout"]}})), ["f8-implementer", "f8-visual-qa"])
        for broken in ("{", "[]", '{"bases": []}', "{}"):
            self.assertEqual(stale(broken), with_variants, broken)
        with open(os.path.join(self.env["F8_AGENTS_DIR"], "f8-implementer.md"), "a") as f:
            f.write("edited")
        self.assertEqual(stale(json.dumps({"bases": sha})), ["f8-implementer"])
        os.unlink(vf)
        out = self.run_cli(["status-line", "--json", "--variants", vf, "--params", self.pf])[1]
        self.assertEqual(json.loads(out)["stale_bases"], with_variants)
        self.assertIsNone(json.loads(self.run_cli(["status-line", "--json", "--params", self.pf])[1])["stale_bases"])

    def test_ponytail_mode_ends_the_line(self):
        multi = BRIEF + " a/1.py a/2.py a/3.py a/4.py"
        for prompt, tail in ((BRIEF, " Ponytail mode: lite."), (RISK_BRIEF, " Ponytail mode: full."), (multi, " Ponytail mode: full.")):
            d = self.decide("implement: x", prompt=prompt)[1]
            self.assertRegex(d["skills_line"], Skills.LINE)
            self.assertTrue(d["skills_line"].endswith(tail), (prompt, d["skills_line"]))
        p = copy.deepcopy(self.base)
        p["skills"]["table"]["implement|w"].pop("mode")
        d = self.decide("implement: x", prompt=BRIEF, params=self.write_params(p, "nomode.json"))[1]
        self.assertTrue(d["skills_line"].endswith(" does not apply."), d["skills_line"])
        d = self.decide("implement: x", prompt=BRIEF + " with ponytail")[1]
        self.assertNotIn("mode", d["skills_line"])                                    # not named in the line: no mode either

class Brief(Base):
    """An implement or test brief must state where (Worktree), what (Interface) and how it is checked (Check): E1 measured 2/9
    without them and 9/9 with them. Held when one is missing; a workflow agent, or the third hold in a row, gets a note instead."""
    ON = {"kinds": ["implement", "test"], "hold": True, "max_holds": 2}
    GOOD = "Worktree: .claude/worktrees/wt1\nInterface: brief_gaps(prompt, desc, task_key)\nCheck: python3 -m pytest scripts/test_x.py"
    BARE = "make the status line shorter"
    ALL = ["worktree", "interface", "check"]

    def setUp(self):
        super().setUp()
        self.base["brief"] = dict(self.ON)
        self.pf = self.write_params(self.base)

    def drow(self, d):
        return next(r for r in self.rows() if r["ev"] == "decide" and r["id"] == d["id"])

    def params(self, **brief):
        p = copy.deepcopy(self.base)
        p["brief"] = dict(self.ON, **brief)
        return self.write_params(p, "brief.json")

    def assert_note(self, line, missing):
        self.assertTrue(line.startswith("[f8-route] "), line)
        self.assertLessEqual(len(line), 400)
        self.assertNotIn("\n", line)
        self.assertIn("answer with F8-BRIEF: UNCLEAR", line)
        self.assertNotIn("NEEDS_SPEC", line)                                  # one name for one thing
        self.assertIn(f"This brief names no {missing}.", line)

    def test_a_full_brief_proceeds(self):
        rc, d, _ = self.decide("implement: x", prompt=self.GOOD)
        self.assertEqual((rc, d["decision"], d["brief_gaps"]), (0, "proceed", []))
        self.assertNotIn("This brief names", d["skills_line"])                # the skills line alone, no note
        self.assertEqual(self.drow(d)["brief_gaps"], [])

    def test_b_bare_brief_is_held(self):
        rc, d, _ = self.decide("implement: x", prompt=self.BARE)
        self.assertEqual((rc, d["decision"], d["hold"]["reason"], d["brief_gaps"]), (1, "hold", "brief", self.ALL))
        t = d["hold"]["text"]
        for want in ("Worktree:", "Interface:", "Check:", f"[{d['id']}]", "this implement brief has no Worktree, Interface, Check line.",
                     "Nothing was started."):
            self.assertIn(want, t)
        self.assertTrue(t.startswith("f8-route HOLD brief: "), t)
        self.assertEqual((d["hold"]["retry_after_s"], d["hold"]["max_retries"]), (0, 2))
        r = self.drow(d)
        self.assertEqual((r["hold_reason"], r["brief_gaps"], r["decision"]), ("brief", self.ALL, "hold"))
        self.assertNotIn(self.BARE, json.dumps(self.rows()))                 # no brief text in the ledger

    def test_c_one_label_missing(self):
        rc, d, _ = self.decide("test: x", prompt="work in .claude/worktrees/wt1 and run pytest on it")
        self.assertEqual((rc, d["hold"]["reason"], d["brief_gaps"]), (1, "brief", ["interface"]))
        self.assertIn("this test brief has no Interface line.", d["hold"]["text"])

    def test_d_chinese_and_markdown_labels(self):
        for prompt in ("工作樹：主代理給的那個\n介面：brief_gaps(prompt, desc, task_key)\n驗收：全部測試綠燈",
                       "> **Worktree:** the linked one\n- **Interface**: x\n# acceptance： green",
                       "  * WORKTREE : a\n**INTERFACE**：b\n- **Check:** c"):
            rc, d, _ = self.decide("implement: x", prompt=prompt)
            self.assertEqual((rc, d["brief_gaps"]), (0, []), prompt)

    def test_e_empty_label_does_not_count(self):
        g = R.brief_gaps
        self.assertEqual(g("Worktree: a\nInterface:\n\nCheck: b", "", None), ["interface"])
        self.assertEqual(g("Worktree: a\nInterface:   \n   \nCheck: b", "", None), ["interface"])
        self.assertEqual(g("Worktree: a\nCheck: b\nInterface:", "", None), ["interface"])       # the last line
        self.assertEqual(g("Worktree: a\nInterface:\n  status_line() -> str\nCheck: b", "", None), [])   # on the next line
        self.assertEqual(g("Worktree a\nthe Interface: x\nChecks: y", "", None), self.ALL)              # not labels
        self.assertEqual(g("Interface: x", "", "k"), ["check"])                       # a task key states the worktree
        self.assertEqual(g("Interface: x\nrun scripts/test_f8_route.py", "", None), ["worktree"])     # ACCEPT_RE states the check
        self.assertEqual(g("", "Worktree: a\nInterface: b\nCheck: c", None), self.ALL)  # labels count in the prompt only
        rc, d, _ = self.decide("implement: x", prompt="Worktree: .claude/worktrees/wt1\nInterface:\n\nCheck: pytest")
        self.assertEqual((rc, d["brief_gaps"]), (1, ["interface"]))

    def test_e2_label_spellings_from_the_review(self):
        """Review of a8de126: a numbered item and a task box are labels; an empty label above the next label, and the hold
        text's own template pasted back, state nothing."""
        g = R.brief_gaps
        self.assertEqual(g("1. Worktree: a\n2. Interface: b\n3) Check: c", "", None), [])
        self.assertEqual(g("- [ ] Worktree: a\n- [x] Interface: b\n* [ ] **Check:** c", "", None), [])
        self.assertEqual(g("**Worktree:**\n\n.claude/x\nInterface: b\nCheck: c", "", None), [])      # the value after a blank line
        self.assertEqual(g("Worktree: a\nInterface:\nCheck: b", "", None), ["interface"])              # red: the next label was its value
        self.assertEqual(g("Worktree: a\nInterface: <files, exported names>\nCheck: b", "", None), ["interface"])   # red: the template
        self.assertEqual(g("Worktree: a\nInterface: Map<string, T> get(key)\nCheck: b", "", None), [])  # not a bare placeholder

    def test_e3_second_review_of_the_labels(self):
        """Review of 0d31eed: the hold text pasted back unfilled states nothing (its Check line had a bracket inside a
        bracket), and text far below an empty label is not its value."""
        rc, d, _ = self.decide("implement: x", prompt=self.BARE)
        template = "\n".join(l for l in d["hold"]["text"].split("\n") if l.startswith("  "))
        self.assertEqual(template.count("\n"), 2)
        self.assertEqual(R.brief_gaps(template, "", None), self.ALL)                                    # red on 0d31eed: check passed
        g = R.brief_gaps
        self.assertEqual(g("Worktree: a\nCheck: c\nInterface:\n\n\n\nThe rest of this brief explains the bug.", "", None), ["interface"])
        self.assertEqual(g("Worktree: a\nCheck: c\nInterface:\n\nstatus_line() -> str", "", None), [])   # one blank line is fine

    def test_f_workflow_agent_gets_the_note(self):
        rc, d, _ = self.decide("implement: x", prompt=self.BARE, workflow={"run": "r1", "index": 0})
        self.assertEqual((rc, d["decision"], d["hold"], d["brief_gaps"]), (0, "proceed", None, self.ALL))
        self.assert_note(d["skills_line"], "Worktree, Interface, Check")
        self.assertIsNone(self.drow(d)["hold_reason"])

    def test_g_other_kinds_are_not_checked(self):
        for desc, typ in (("review: x", "f8-reviewer"), ("explore: x", "f8-scout"), ("design: x", "f8-implementer"),
                          ("just do it", "f8-implementer"), ("implement: x", "f8-scout")):
            rc, d, _ = self.decide(desc, typ=typ, prompt=self.BARE)
            self.assertEqual((rc, d["brief_gaps"]), (0, None), desc + " " + typ)
            self.assertNotIn("This brief names", d["skills_line"] or "", desc + " " + typ)
            self.assertIsNone(self.drow(d)["brief_gaps"])

    def test_h_holds_stop_after_max_holds(self):
        def go(session, prompt=self.BARE, desc="implement: x", typ="f8-implementer"):
            return self.decide(desc, typ=typ, prompt=prompt, session=session)
        rc, d, _ = go("s1")
        self.assertEqual([rc, go("s1")[0]], [1, 1])
        rc, d, _ = go("s1")
        self.assertEqual(rc, 0)
        self.assert_note(d["skills_line"], "Worktree, Interface, Check")
        self.assertEqual(go("s1")[0], 1)                  # the dispatch that went through ends the run of holds: the count restarts
        self.assertEqual(go("s2")[0], 1)                                              # another session is held
        # a writer that proceeded resets the count; a reader in between does not
        seq = [go("s3")[0], go("s3")[0], go("s3", self.GOOD)[0], go("s3")[0], go("s3", desc="review: x", typ="f8-reviewer")[0],
               go("s3")[0], go("s3")[0]]
        self.assertEqual(seq, [1, 1, 0, 1, 0, 1, 0])

    def test_h2_a_resource_hold_does_not_restart_the_count(self):
        """Review of a8de126 (red on it): brief, brief, cap, brief, brief, cap, ... never reached max_holds."""
        def go(**kw):
            return self.decide("implement: x", prompt=self.BARE, session="s9", **kw)[0:2]
        self.assertEqual([go()[0], go()[0]], [1, 1])
        rc, d = go(mem=1400)
        self.assertEqual((rc, d["hold"]["reason"]), (1, "mem_floor"))
        rc, d = go()
        self.assertEqual((rc, d["decision"]), (0, "proceed"))               # the third brief hold: the note instead
        self.assert_note(d["skills_line"], "Worktree, Interface, Check")

    def test_i_resource_hold_wins(self):
        rc, d, _ = self.decide("implement: x", prompt=self.BARE, mem=1400)
        self.assertEqual((rc, d["hold"]["reason"], d["brief_gaps"]), (1, "mem_floor", self.ALL))
        self.assertIn("leaves no room for a writer agent", d["hold"]["text"])
        self.assertNotIn("Interface:", d["hold"]["text"])
        self.assertEqual(self.drow(d)["hold_reason"], "mem_floor")

    def test_j_params(self):
        rc, d, _ = self.decide("implement: x", prompt=self.BARE, params=self.params(hold=False))
        self.assertEqual((rc, d["brief_gaps"]), (0, self.ALL))
        self.assert_note(d["skills_line"], "Worktree, Interface, Check")
        rc, d, _ = self.decide("implement: x", prompt=self.BARE, params=self.params(max_holds=0))
        self.assertEqual(rc, 0)
        p = copy.deepcopy(self.base)
        del p["brief"]                                                    # an older parameter file: the default applies
        rc, d, _ = self.decide("implement: x", prompt=self.BARE, params=self.write_params(p, "old.json"))
        self.assertEqual((rc, d["hold"]["reason"], d["hold"]["max_retries"]), (1, "brief", 2))
        for bad in ({"kinds": ["implement", "fix"]}, {"max_holds": 9}, {"max_holds": True}, {"hold": "yes"}, {"kinds": "implement"}):
            rc, _, err = self.run_cli(["--list", "--params", self.params(**bad)])
            self.assertEqual(rc, 2, bad)
            self.assertIn("bad parameters", err, bad)

    def test_k_no_second_note(self):
        rc, d, _ = self.decide("implement: x", prompt=self.BARE + "\n[f8-route] Skills for this piece: x",
                               workflow={"run": "r1", "index": 0})
        self.assertEqual((rc, d["brief_gaps"], d["skills_line"]), (0, self.ALL, None))

    def test_l_note_and_skills_line_fit(self):
        self.base["skills"]["table"] = {"implement|w": {"skills": ["a", "b", "c", "d"]}}
        d = self.decide("implement: x", prompt="work in .claude/worktrees/wt1", params=self.params(hold=False))[1]
        line = d["skills_line"]
        self.assert_note(line, "Interface, Check")
        self.assertTrue(line.startswith("[f8-route] Skills for this piece: agent-skills:a, "), line)
        self.assertEqual(line.count("[f8-route]"), 1)
        self.assertTrue(d["skills"]["applied"])

    def test_l_note_alone_when_both_do_not_fit(self):
        rc, d, err = self.decide("implement: x", prompt="work in .claude/worktrees/wt1", params=self.params(hold=False))
        self.assertEqual(d["skills"]["routed"], ["safe-git-ci-discipline", "verification-integrity", "ponytail"])   # the real table
        self.assertFalse(d["skills"]["applied"])
        self.base["skills"]["table"] = {"implement|w": {"skills": ["a" * 60, "b" * 60, "c" * 60]}}
        rc, d, err = self.decide("implement: x", prompt="work in .claude/worktrees/wt1", params=self.params(hold=False))
        self.assertTrue(d["skills_line"].startswith("[f8-route] This brief names no Interface, Check."), d["skills_line"])
        self.assert_note(d["skills_line"], "Interface, Check")
        self.assertEqual(d["skills"]["routed"], ["a" * 60, "b" * 60, "c" * 60])
        self.assertFalse(d["skills"]["applied"])
        self.assertFalse(self.drow(d)["skills_applied"])
        self.assertIn("skills line dropped for the brief note", err)

    def test_m_schema_1_is_unchanged(self):
        r = self.req("implement: x", prompt=self.BARE)
        r["schema"] = 1
        r["prompt_head"] = r.pop("prompt")
        rc, out, _ = self.run_cli(["decide", "--params", self.pf, "--mem-kb", str(5000 * MB), "--cpu-c", "50"], json.dumps(r))
        d = json.loads(out)
        self.assertEqual((rc, d["decision"]), (0, "proceed"))
        self.assertNotIn("brief_gaps", d)

    def test_n_status_line_names_the_labels(self):
        out = self.run_cli(["status-line", "--params", self.pf])[1]
        for want in ("Goal:", "Output:", "Scope:", "Worktree:", "Interface:", "Check:", "held"):
            self.assertIn(want, out)

    def test_o_unreadable_ledger_never_holds_for_the_brief(self):
        """The count of standing holds lives in the ledger: without it nothing would ever end the holds."""
        os.makedirs(self.ledger)
        rc, d, _ = self.decide("implement: x", prompt=self.BARE)
        self.assertEqual((rc, d["brief_gaps"]), (0, self.ALL))
        self.assert_note(d["skills_line"], "Worktree, Interface, Check")


class BriefByKind(Base):
    """The shape of `brief` with parts per group of kinds, and the agent type of the kind (2026-12-22). Real parameters."""
    BARE = "make the status line shorter"
    SHA = "50d29d8334a4" + "0" * 28
    JUDGE = "Goal: is x safe\nScope: scripts/, not docs/\nOutput: findings with file:line"
    WRITER = ("Goal: the line is shorter\nWorktree: .claude/worktrees/wt1\nScope: scripts/x.py\nInterface: unchanged\n"
              "Check: `python3 -B scripts/test_x.py`")
    GROUPS = {"implement test": ["goal", "worktree", "scope", "interface", "check"],
              "counter-check doc-compare root-cause security audit ci research-lead design blind-test": ["goal", "scope", "output"],
              "find inventory log checklist read git-trace explore": ["goal", "output"], "review": ["sha40"]}

    def setUp(self):
        super().setUp()
        self.base["brief"] = json.load(open(REAL_PARAMS))["brief"]
        self.pf = self.write_params(self.base)

    def go(self, kind, typ=None, prompt=BARE, **kw):
        return self.decide(f"{kind}: x", typ=typ or self.base["kinds"][kind][1], prompt=prompt, **kw)[:2]

    def drow(self, d):
        return next(r for r in self.rows() if r["ev"] == "decide" and r["id"] == d["id"])

    def test_the_shipped_groups(self):
        """The table of the plan, spelled out: which lines each kind must have."""
        seen = set()
        for kinds, parts in self.GROUPS.items():
            for kind in kinds.split():
                seen.add(kind)
                rc, d = self.go(kind, session=kind)
                self.assertEqual((rc, d["hold"]["reason"], d["brief_gaps"]), (1, "brief", parts), kind)
        self.assertEqual(seen, set(self.base["kinds"]))
        for kind in seen:                                                            # green: a full brief to the right agent
            prompt = {"implement": self.WRITER, "test": self.WRITER, "review": f"git diff {self.SHA}"}.get(kind, self.JUDGE)
            rc, d = self.go(kind, prompt=prompt, session="full")
            self.assertEqual((rc, d["brief_gaps"], self.drow(d)["type_mismatch"]), (0, [], False), kind)

    def test_1_a_worktree_path_is_not_a_goal(self):
        rc, d = self.go("implement", prompt="work in .claude/worktrees/wt1\nInterface: f(x)\nCheck: pytest")
        self.assertEqual((rc, d["hold"]["reason"], d["brief_gaps"]), (1, "brief", ["goal", "scope"]))
        t = d["hold"]["text"]
        self.assertIn("this implement brief has no Goal, Scope line.", t)
        self.assertEqual([ln.split(":")[0].strip() for ln in t.split("\n") if ln.startswith("  ")], ["Goal", "Scope"])
        self.assertIn("Nothing was started.", t)
        self.assertNotIn("subagent_type", t)

    def test_2_a_lookup_is_held_twice_a_session(self):
        prompt = "Output: a list"
        rc, d = self.go("read", prompt=prompt)
        self.assertEqual((rc, d["class"], d["brief_gaps"]), (1, "readonly", ["goal"]))
        self.assertEqual(self.go("find", prompt=prompt)[0], 1)                       # another kind has a count of its own
        self.assertEqual(self.go("read", prompt=prompt)[0], 1)
        self.assertEqual(self.go("read", prompt=prompt, session="s2")[0], 1)         # and so has another session
        rc, d = self.go("read", prompt=prompt)
        self.assertEqual((rc, d["decision"], d["brief_gaps"], d["skills_line"]), (0, "proceed", ["goal"], None))
        self.assertEqual(self.go("find", prompt=prompt)[0], 1)
        self.assertEqual(self.go("find", prompt=prompt)[0], 0)

    def test_3_the_wrong_agent_is_named_with_the_right_one(self):
        rc, d = self.go("audit", "f8-reviewer", self.JUDGE)
        self.assertEqual((rc, d["hold"]["reason"], d["brief_gaps"]), (1, "brief", ["role"]))
        self.assertIn('kind audit goes to f8-analyst: send it again with subagent_type "f8-analyst"', d["hold"]["text"])
        self.assertNotIn("Add what is missing", d["hold"]["text"])
        rc, d = self.go("audit", "f8-reviewer", "Goal: x")                           # one message for both
        self.assertEqual((rc, d["brief_gaps"]), (1, ["scope", "output", "role"]))
        self.assertIn("this audit brief has no Scope, Output line; kind audit goes to f8-analyst: send it again", d["hold"]["text"])
        self.assertTrue(self.drow(d)["type_mismatch"])

    def test_4_a_wrong_agent_is_let_through_as_itself(self):
        got = [self.go("test", "f8-visual-qa", self.WRITER) for _ in range(3)]
        self.assertEqual([rc for rc, _ in got], [1, 1, 0])
        self.assertIn('subagent_type "f8-implementer"', got[0][1]["hold"]["text"])
        d = got[2][1]
        self.assertEqual((d["class"], d["type"], d["brief_gaps"], d["skills_line"]), ("readonly", None, ["role"], None))
        r = self.drow(d)
        self.assertEqual((r["type"], r["class"], r["type_mismatch"], r["type_applied"]), ("f8-visual-qa", "readonly", True, None))
        for x in ("test+1", "test+3"):                                               # an escalated one is no implementer either
            for i in range(3):
                d = self.decide(f"{x}: x", typ="f8-visual-qa", prompt=self.WRITER, session=x)[1]
                self.assertNotIn("implementer", d["type"] or "")
                self.assertEqual(d["class"], "readonly")

    def test_5_who_is_not_held_for_the_type(self):
        full = self.JUDGE + "\nNeeds: full-tools the calendar connector"
        for typ, prompt in (("web-fetch", self.JUDGE), ("claude-code-guide", self.JUDGE), ("statusline-setup", self.JUDGE),
                            ("general-purpose", full), ("general-purpose", self.JUDGE + "\n- **Needs:** `full-tools` the MCP"),
                            ("general-purpose", self.JUDGE + "\nNeeds: full-tools，需要 MCP"),
                            ("general-purpose", self.JUDGE + "\nNeeds：full-tools（需要 MCP）"),
                            ("wu-implementer", self.JUDGE), ("f8-route:f8-scout-high", self.JUDGE)):
            rc, d = self.go("explore", typ, prompt)
            self.assertEqual((rc, d["brief_gaps"]), (0, []), typ)
            self.assertEqual(self.drow(d)["type_mismatch"], True, typ)               # the ledger still says so
        for typ, prompt in (("general-purpose", self.JUDGE), ("claude", self.JUDGE), ("claude", full), ("Explore", self.JUDGE),
                            ("general-purpose", self.JUDGE + "\nNeeds: full-tools"),         # no reason
                            ("general-purpose", self.JUDGE + "\nNeeds: full-tools <reason>"),
                            ("general-purpose", self.JUDGE + "\nNeeds: full-tools - <reason>"),
                            ("general-purpose", self.JUDGE + "\nNeeds: full-tools `<reason>`."),
                            ("general-purpose", self.JUDGE + "\nNeeds: full-tools —\nmore"),
                            ("f8-route:f8-implementer-high", self.JUDGE)):
            rc, d = self.go("explore", typ, prompt, session=typ + str(len(prompt)))
            self.assertEqual((rc, d["brief_gaps"]), (1, ["role"]), typ + prompt[-20:])

    def test_5_a_workflow_agent_is_neither_held_nor_told(self):
        wf = {"run": "r1", "index": 0}
        rc, d = self.go("explore", "workflow-subagent", workflow=wf)
        self.assertEqual((rc, d["brief_gaps"], d["skills_line"], d["class"]), (0, ["goal", "output"], None, "readonly"))
        self.assertTrue(self.drow(d)["type_mismatch"])
        rc, d = self.go("audit", "f8-reviewer", workflow=wf)
        self.assertEqual((rc, d["brief_gaps"], d["skills_line"]), (0, ["goal", "scope", "output"], None))
        rc, d = self.go("implement", "workflow-subagent", workflow=wf)               # a writer is told, as before
        self.assertEqual(rc, 0)
        self.assertIn("This brief names no Goal, Worktree, Scope, Interface, Check.", d["skills_line"])
        self.assertLessEqual(len(d["skills_line"]), 400)

    def test_6_a_review_names_its_commit(self):
        for prompt in ("review the branch", f"git diff {self.SHA[:12]}", f"x{self.SHA}0"):
            rc, d = self.go("review", prompt=prompt, session=prompt)
            self.assertEqual((rc, d["brief_gaps"]), (1, ["sha40"]), prompt)
            self.assertIn("this review brief has no 40-character commit. Nothing was started.", d["hold"]["text"])
        self.assertEqual(self.go("review", prompt=f"git diff {self.SHA}..{self.SHA}")[0], 0)

    def test_7_a_fault_in_the_check_keeps_the_protection(self):
        for name in ("brief_parts", "role_gap", "brief_holds"):
            with self.subTest(name), mock.patch.object(R, name, side_effect=RuntimeError("SECRET")):
                rc, d, err = self.decide("audit: x", typ="f8-reviewer", prompt=self.BARE)
                self.assertEqual((rc, d["decision"], d["model"], d["brief_gaps"]), (0, "proceed", "opus", None))
                self.assertIn("policy failed: RuntimeError", err)
                rc, d, _ = self.decide("audit: x", typ="f8-reviewer", prompt=self.BARE, mem=1000)
                self.assertEqual((rc, d["hold"]["reason"]), (1, "mem_floor"))

    def test_8_the_older_shape_asks_writers_only(self):
        self.base["brief"] = {"kinds": ["implement", "test"], "hold": True, "max_holds": 2}
        self.pf = self.write_params(self.base)
        for kind, typ in (("audit", "f8-reviewer"), ("read", "f8-scout"), ("review", "f8-reviewer"), ("test", "f8-visual-qa")):
            rc, d = self.go(kind, typ)
            self.assertEqual((rc, d["brief_gaps"]), (0, None), kind)
        rc, d = self.go("implement")
        self.assertEqual(d["hold"]["text"], (
            "f8-route HOLD brief: this implement brief has no Worktree, Interface, Check line. Nothing was started. "
            "Add what is missing and dispatch again:\n"
            "  Worktree: <the linked worktree the agent works in>\n"
            "  Interface: <files, exported names, signatures, error-message keywords the work must produce; or \"unchanged\">\n"
            "  Check: <the test file or command that must pass; or \"none: why nothing mechanical can check it\">\n"
            f"[{d['id']}]"))                                                          # byte for byte the text of 50d29d8

    def test_9_an_unclear_answer_is_no_failure(self):
        prompt = self.WRITER
        did = self.go("implement", prompt=prompt)[1]["id"]
        key = self.drow({"id": did})["feat"]["task_key"]
        for sent, kept in ((True, True), (False, False), (None, None), ("yes", None), (1, None)):
            self.run_cli(["note", "finish", "--params", self.pf], json.dumps({"session": "s1", "id": did, "unclear": sent}))
            self.assertIs(self.rows()[-1]["unclear"], kept)
        self.assertEqual(self.outcomes(), [])
        self.assertEqual(R.standing_failures(self.rows(), key, self.base), (None, 0))
        d = self.go("implement", prompt=prompt)[1]
        self.assertEqual((d["level"], d["failed_auto"]), (2, 0))
        row = dict(self.rows()[-2], unclear="yes")
        self.assertEqual((R.row_problem(row), R.row_problem(dict(row, unclear=True))), ("malformed", None))

    def test_labels(self):
        g = R.brief_gaps
        parts = ("goal", "scope", "output")
        self.assertEqual(g("目的：a\n範圍：b\n輸出：c", "", None, parts), [])
        self.assertEqual(g("- **Goal:** a\n2. scope: b\nOUTPUT: c", "", None, parts), [])
        self.assertEqual(g("Goal:\nScope: b\nGoals: x\nOutput: <the form>", "", None, parts), ["goal", "output"])
        t = self.go("implement")[1]["hold"]["text"]                                  # the template pasted back states nothing
        self.assertEqual(g(t, "", None, ("goal", "worktree", "scope", "interface", "check")), ["goal", "worktree", "scope", "interface", "check"])

    def test_bad_parameters(self):
        good = self.base["brief"]
        def shape(**kw):
            return dict(copy.deepcopy(good), **kw)
        less = copy.deepcopy(good["groups"])
        less["lookup"].remove("find")
        twice = copy.deepcopy(good["groups"])
        twice["lookup"].append("audit")
        for bad in (shape(parts={"writer": ["goal"]}), shape(parts=dict(good["parts"], review=["sha"])), shape(parts=dict(good["parts"], review=[])),
                    shape(groups=less), shape(groups=twice), shape(groups=None), shape(max_holds=9)):
            self.base["brief"] = bad
            rc, _, err = self.run_cli(["--list", "--params", self.write_params(self.base, "bad.json")])
            self.assertEqual(rc, 2, bad)
            self.assertIn("bad parameters: ValueError: brief", err, bad)
        self.base["brief"] = good
        for ex in ("web-fetch", [1], [""]):
            self.base["role_exempt"] = ex
            self.assertEqual(self.run_cli(["--list", "--params", self.write_params(self.base, "bad.json")])[0], 2, ex)


class Core1213(Base):
    """Design 14.11: the protection does not depend on the rest of the policy, and three counting defects."""

    def broken(self, name="features"):
        return mock.patch.object(R, name, side_effect=RuntimeError("SECRET brief text"))

    def errors(self):
        return [(r["where"], r["kind"]) for r in self.rows() if r["ev"] == "error"]

    def test_1a_a_policy_fault_keeps_the_memory_floor(self):
        with self.broken():
            rc, d, _ = self.decide("implement: x", prompt=BRIEF, mem=1000)
        self.assertEqual((rc, d["decision"], d["hold"]["reason"]), (1, "hold", "mem_floor"))
        self.assertEqual(self.rows()[0]["hold_reason"], "mem_floor")

    def test_1b_a_policy_fault_keeps_the_cap(self):
        with self.broken("standing_failures"):
            rc, d, _ = self.decide("implement: x", prompt=BRIEF, mem=3500, running=["f8-implementer"] * 3)
        self.assertEqual((rc, d["decision"], d["hold"]["reason"]), (1, "hold", "cap"))

    def test_1c_a_policy_fault_proceeds_at_the_table_level(self):
        normal = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertIsNotNone(normal["skills_line"])                    # what the fault drops
        for name in ("features", "standing_failures"):
            with self.subTest(name), self.broken(name):
                rc, d, _ = self.decide("implement+1: x", prompt=BRIEF, workflow={"run": "r", "index": 0}, tool_use_id="t-" + name)
            self.assertEqual((rc, d["decision"], d["model"], d["effort_target"], d["level"]), (0, "proceed", "sonnet", "medium", 2))
            self.assertEqual((d["skills_line"], d["type"], d["hold"], d["brief_gaps"]), (None, None, None, None))
            self.assertEqual(set(d), set(normal))
            self.assertEqual(self.rows()[-2]["decision"], "proceed")
            self.assertEqual(set(self.rows()[-2]) - {"ms"}, set(self.rows()[0]) - {"ms"})
            self.assertEqual(self.errors()[-1], ("decide", "policy_failed"))
        with self.broken():
            rc, d, _ = self.decide("just do it", tool_use_id="t9")             # no kind: no model, as for an unknown kind
        self.assertEqual((rc, d["model"], d["level"]), (0, None, None))

    def test_1d_stderr_names_the_class_not_the_message(self):
        with self.broken():
            rc, d, err = self.decide("implement: x", prompt=BRIEF)
        self.assertEqual(rc, 0)
        self.assertIn("policy failed: RuntimeError", err)
        self.assertNotIn("SECRET", err)
        self.assertNotIn("SECRET", open(self.ledger).read())

    WF = {"run": "r1", "index": 0}

    def test_3a_a_waiting_spawn_is_classed_by_its_kind(self):
        pend = [{"type": "workflow-subagent", "kind": "explore"}] * 4
        rc, d, _ = self.decide("explore: x", typ="workflow-subagent", mem=2000, pending=pend, workflow=self.WF)
        self.assertEqual((rc, d["class"], d["caps"]["readonly"], d["hold"]["reason"]), (1, "readonly", 4, "cap"))
        self.assertEqual(d["running"], {"readonly": 4, "writer": 0})

    def test_3b_red_control_without_kind_as_before(self):
        pend = [{"type": "workflow-subagent"}] * 4
        rc, d, _ = self.decide("explore: x", typ="workflow-subagent", mem=2000, pending=pend, workflow=self.WF)
        self.assertEqual((rc, d["decision"], d["running"]), (0, "proceed", {"readonly": 0, "writer": 4}))

    def test_3c_a_reader_does_not_take_the_writer_slot(self):
        rc, d, _ = self.decide("implement: x", mem=2000, pending=[{"type": "general-purpose", "kind": "explore"}])
        self.assertEqual((rc, d["decision"], d["running"]), (0, "proceed", {"readonly": 1, "writer": 0}))

    def test_3d_class_wins_and_a_strange_kind_is_ignored(self):
        d = self.decide("explore: x", pending=[{"type": "general-purpose", "class": "writer", "kind": "explore"},
                                               {"type": "f8-implementer", "kind": "explore"},
                                               {"type": "general-purpose", "kind": "fix"}, {"type": "general-purpose", "kind": ["x"]},
                                               {"type": "f8-scout", "kind": "implement"}])[1]
        self.assertEqual(d["running"], {"readonly": 1, "writer": 4})

    def wf(self, desc, tid, prompt=BRIEF, **kw):
        return self.decide(desc, typ="workflow-subagent", prompt=prompt, workflow=self.WF, tool_use_id=tid, **kw)[1]

    def test_4e_a_type_that_is_a_variant_is_left_alone(self):
        """Pre-review of bc2583e: a caller may name a variant type itself. It carries its effort, so nothing is stepped over
        (red before the fix: level 4, opus, although the variant already runs at high)."""
        self.assertEqual(self.decide("implement: x", prompt=BRIEF)[1]["level"], 2)
        d = self.decide("implement+1: x", typ="f8-route:f8-implementer-high", prompt=BRIEF, tool_use_id="t2")[1]
        self.assertEqual((d["level"], d["model"]), (3, "sonnet"))

    def test_4a_a_workflow_retry_changes_the_model(self):
        self.assertEqual(self.wf("implement: x", "t1")["level"], 2)
        d = self.wf("implement+1: x", "t2")
        self.assertEqual((d["level"], d["model"], d["effort_target"], d["type"]), (4, "opus", "medium", None))   # red: 3, sonnet
        self.assertEqual((self.rows()[-2]["level"], self.rows()[-2]["effort_gap"]), (4, "medium"))
        d = self.wf("implement+2: x", "t3")                          # level 4 failed: 5 and 6 are opus too
        self.assertEqual((d["level"], d["model"], d["note"]), (5, "opus", None))

    def test_4b_a_retry_whose_variant_applies_is_unchanged(self):
        self.decide("implement: x", prompt=BRIEF)
        d = self.decide("implement+1: x", prompt=BRIEF, tool_use_id="t2")[1]
        self.assertEqual((d["level"], d["model"], d["type"]), (3, "sonnet", "f8-route:f8-implementer-high"))

    def test_4c_level_4_failed_keeps_5(self):
        self.wf("implement: x", "t1", model="opus")                  # the call named opus: that run stood for level 4
        d = self.wf("implement+2: x", "t2")
        self.assertEqual((d["level"], d["model"], self.rows()[-2]["failed_level"]), (5, "opus", 4))

    def test_4d_first_attempt_and_named_model_are_unchanged(self):
        self.assertEqual(self.wf("review: x", "t1")["level"], 5)     # opus/high without its effort: no retry, no change
        self.wf("implement: y", "t2", prompt="work in .claude/worktrees/wt2")
        d = self.decide("implement+1: y", typ="workflow-subagent", prompt="work in .claude/worktrees/wt2", workflow=self.WF,
                        tool_use_id="t3", model="sonnet")[1]
        self.assertEqual((d["level"], d["model"], d["effort_target"]), (3, None, "high"))

    def test_5_unreadable_temperature_is_visible(self):
        """Ported from 1ab51c4 (its test_7)."""
        rc, d, err = self.decide("implement: x", cpu=None)                         # the test's thermal directory is empty
        known = self.decide("implement: x", tool_use_id="t2")[1]
        self.assertEqual((rc, d["caps"], d["limited_by"]), (0, known["caps"], ["thermal_unknown"]))
        self.assertEqual((self.rows()[0]["limited_by"], known["limited_by"]), (["thermal_unknown"], []))
        self.assertEqual(self.errors(), [("decide", "thermal_unreadable")])
        self.assertIn("temperature unreadable", err)


class Gaps1215(Base):
    """Behaviour the mutation run of 2026-12-15 found unchecked: each test names what a user or the mod would see."""

    def cli(self, *argv, mem=5000, env=None):
        return self.run_cli(list(argv) + ["--params", self.pf, "--mem-kb", str(mem * MB), "--cpu-c", "50", "--now", str(NOW)], env=env)

    def custom(self, mut):
        p = copy.deepcopy(self.base)
        mut(p)
        return self.write_params(p, "custom.json")

    def decides(self):
        return [r for r in self.rows() if r["ev"] == "decide"]

    def test_node_that_is_a_directory_counts_as_missing(self):
        self.stub_router()
        self.env["F8_NODE"] = self.t                                   # a directory is "executable" for os.access
        rc, out, err = self.cli("plan", "{}", "--json")
        self.assertEqual((rc, json.loads(out)["router"]["status"]), (0, "node_missing"))
        self.assertIn("node missing", err)

    def test_default_ledger_and_agents_directories_are_under_home(self):
        home = self.env["HOME"]
        rc, _, _ = self.run_cli(["note", "error", "--params", self.pf], '{"session": "s1", "where": "w", "kind": "k"}', {"F8_LEDGER_DIR": ""})
        self.assertEqual(rc, 0)
        with open(os.path.join(home, ".local", "share", "f8-ledger", "dispatch.jsonl")) as f:
            self.assertEqual(json.loads(f.readline())["ev"], "error")
        os.makedirs(os.path.join(home, ".claude", "agents"))
        with open(os.path.join(home, ".claude", "agents", "f8-implementer.md"), "wb") as f:
            f.write(b"agent file")
        rc, out, _ = self.run_cli(["status-line", "--json", "--params", self.pf], env={"F8_AGENTS_DIR": ""})
        bases = json.loads(out)["bases"]
        self.assertEqual((rc, bases["f8-implementer"], bases["f8-scout"]), (0, hashlib.sha256(b"agent file").hexdigest(), None))

    def test_bad_risk_lists_and_numbers_are_refused_with_their_reason(self):
        cases = {"policy.risk_names needs lower-case": lambda p: p["policy"]["risk_names"].append("Upper"),
                 "policy.risk_paths needs lower-case": lambda p: p["policy"]["risk_paths"].append("Core-Src/"),
                 "policy.cost.level_units must be positive numbers": lambda p: p["policy"]["cost"]["level_units"].__setitem__(0, "1"),
                 "level_units must be positive": lambda p: p["policy"]["cost"]["level_units"].__setitem__(0, 0),
                 "policy.prior.a0 must be a positive number": lambda p: p["policy"]["prior"].update(a0=0),
                 "policy.cost.review_units must be a positive number": lambda p: p["policy"]["cost"].update(review_units=0)}
        for want, mut in cases.items():
            rc, _, err = self.run_cli(["--list", "--params", self.custom(mut)])
            self.assertEqual(rc, 2, want)
            self.assertIn(want, err)

    def test_every_ledger_write_closes_its_file(self):
        fds = lambda: len(os.listdir("/proc/self/fd"))
        before = fds()
        for _ in range(3):
            self.assertEqual(self.run_cli(["note", "error", "--params", self.pf], '{"session": "s1"}')[0], 0)
        after = fds()
        self.assertEqual((len(self.rows()), after), (3, before))

    def test_salt_is_only_reported_when_it_is_empty(self):
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"F8_STATE_DIR": os.path.join(self.t, "st1")}), contextlib.redirect_stderr(err):
            self.assertTrue(R.task_salt())
        self.assertEqual(err.getvalue(), "")
        with mock.patch.dict(os.environ, {"F8_STATE_DIR": os.path.join(self.t, "st2")}), contextlib.redirect_stderr(err), \
                mock.patch.object(R.os, "urandom", return_value=b""):
            self.assertIsNone(R.task_salt())
        self.assertIn("no task key: salt empty", err.getvalue())

    def test_negative_memory_reading_holds_at_the_floor(self):
        with open(self.env["F8_MEMINFO"], "w") as f:
            f.write("MemAvailable: -2048 kB\n")
        rc, d, _ = self.decide("implement: x", mem=None)
        self.assertEqual((rc, d["hold"]["reason"], d["limited_by"]), (1, "mem_floor", []))

    def test_scope_follows_the_number_of_paths(self):
        for n, want in ((3, "single"), (4, "multi"), (8, "multi"), (9, "large")):
            self.decide("explore: x", prompt=" ".join(f"src/f{i}.py" for i in range(n)), tool_use_id=f"t{n}")
            self.assertEqual(self.decides()[-1]["feat"]["scope"], want, n)

    def outcome(self, ref, outcome="review_approve", key="k"):
        return {"v": 2, "ev": "outcome", "ts": NOW - 5, "session": "old", "ref": ref, "outcome": outcome, "task_key": key}

    def learn_rows(self):
        a, b, c, d, e = ("d-" + x * 12 for x in "abcde")
        rows = self.run_row(a, 2) + [self.outcome(a)]
        rows += self.run_row(b, 2, feat={"scope": "single"}) + [self.outcome(b)]            # no task key: no join to measure
        rows += self.run_row(c, 2, decision="hold") + [self.outcome(c)]                      # a hold ran nothing
        policy_row = self.run_row(d, 2)
        policy_row[0]["ev"] = "policy"                                                       # not a dispatch
        rows += policy_row + [self.outcome(d)]
        rows += self.run_row(e, 2) + [self.outcome(e, "noted")]                              # neither a failure nor an approval
        self.put_rows(rows)

    def test_learn_counts_only_proceeding_dispatches_with_a_verdict(self):
        self.learn_rows()
        rc, out, _ = self.run_cli(["learn", "--json", "--params", self.pf])
        rep = json.loads(out)
        self.assertEqual(rc, 0)
        self.assertEqual([(e["kind"], e["scope"], e["level"], e["pass"], e["fail"]) for e in rep["estimates"]],
                         [("implement", "single", 2, 2, 0)])
        self.assertEqual(rep["attribution"], {"first_attempt_writers_with_key": 2, "with_outcome": 1, "rate": 0.5})
        rc, text, _ = self.run_cli(["learn", "--params", self.pf])
        self.assertIn("\nattribution: 1 of 2 first-attempt writer dispatches with a task key (0.5)\n", text)

    def test_learn_reports_a_bad_date_and_an_unreadable_ledger(self):
        rc, out, err = self.run_cli(["learn", "--since", "2030-13-40", "--params", self.pf])
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("bad request: --since needs YYYY-MM-DD", err)
        os.makedirs(self.ledger)
        rc, out, err = self.run_cli(["learn", "--json", "--params", self.pf])
        self.assertEqual((rc, json.loads(out)["rows"]), (0, 0))
        self.assertIn("outcomes unreadable", err)

    def test_review_outcome_ignores_rows_that_are_not_dispatches(self):
        work = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        key = self.rows()[0]["feat"]["task_key"]
        self.put_rows([{"v": 2, "ev": "start", "ts": NOW, "id": "d-" + "f" * 12, "session": "s1", "decision": "proceed",
                        "class": "writer", "kind": "implement", "feat": {"task_key": key}}])
        rev = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF, tool_use_id="t2")[1]["id"]
        self.finish(rev, "APPROVE")
        self.assertEqual(self.outcomes(), [(work, "review_approve")])

    def test_another_reviewers_outcome_does_not_make_this_one_resumed(self):
        work = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        rev = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF, tool_use_id="t2")[1]["id"]
        self.decide("implement: later", prompt=BRIEF, tool_use_id="t3")                  # after the review started: not judged
        self.put_rows([self.outcome("d-" + "e" * 12, "review_block", key="other") | {"by": "d-" + "9" * 12, "session": "s1"}])
        self.finish(rev, "APPROVE")
        self.assertEqual(self.outcomes()[-1], (work, "review_approve"))

    def test_error_note_keeps_its_session(self):
        self.run_cli(["note", "error", "--params", self.pf], '{"session": "s1", "where": "w", "kind": "k"}')
        self.assertEqual(self.rows()[0]["session"], "s1")

    def test_epoch_row_only_for_runs_this_policy_applied(self):
        old, other = "d-" + "3" * 12, "d-" + "4" * 12
        rows = self.run_row(old, 2, model_expected="claude-sonnet-0-1")                    # decided under another epoch
        rows[1]["model_resolved"] = "claude-sonnet-9-9"
        rows += [{"v": 2, "ev": "finish", "ts": NOW - 900, "id": other, "model_applied": "sonnet",
                  "model_expected": self.base["policy"]["model_epoch"]["sonnet"]},           # not a decide row
                 {"v": 2, "ev": "start", "ts": NOW - 800, "id": other, "agent_id": "a", "model_resolved": "claude-sonnet-9-9"}]
        self.put_rows(rows)
        self.decide("implement: x", prompt=BRIEF)
        self.assertEqual([r for r in self.rows() if r.get("what") == "epoch"], [])

    def test_plan_tells_the_router_what_is_available(self):
        self.stub_router()
        arg = lambda: json.load(open(self.env["STUB_ARG"]))
        self.cli("plan", "{}")
        self.assertEqual((arg()["agentsAvailable"], arg()["reviewAvailable"]), (True, True))
        self.cli("plan", "{}", mem=1000)                                               # below every floor: caps 0
        self.assertEqual((arg()["agentsAvailable"], arg()["reviewAvailable"]), (False, False))

    def test_plan_says_why_the_router_gave_nothing(self):
        pf = self.pf
        self.pf = self.custom(lambda p: p["router"].update(timeout_s=1))
        self.stub_router("garbage")
        self.assertIn("router bad output", self.cli("plan", "{}")[2])
        self.env["STUB_MODE"] = "sleep"
        self.assertIn("router timeout", self.cli("plan", "{}")[2])
        self.pf = pf
        rc, out, err = self.cli("plan", "{}", "--json", env={"F8_ROUTER_CLI": ""})        # no override, no plugin in HOME
        self.assertEqual((rc, json.loads(out)["router"]["status"]), (0, "missing"))
        self.assertIn("router missing", err)

    def test_plan_text_and_native_flag(self):
        self.stub_router()
        rc, out, _ = self.cli("plan", "{}")
        lines = out.splitlines()
        self.assertEqual(rc, 0)
        self.assertTrue(lines[0].startswith("MemAvailable 5000 MB, CPU 50.0 C: caps readonly 12 writer 5"), lines)
        self.assertTrue(lines[1].startswith("router: ok; skills ponytail; checks x; "), lines)
        self.assertNotIn("native", json.loads(self.cli("plan", "{}", "--json")[1]))
        self.assertEqual(json.loads(self.cli("plan", "{}", "--json", "--native", "on")[1])["native"], {"state": "on", "source": "caller"})
        self.assertEqual([r["native"] for r in self.rows() if r["ev"] == "plan"], ["unknown", "unknown", "on"])

    def test_status_counts_errors_of_the_last_24_hours_and_malformed_rows(self):
        rc, out, _ = self.cli()
        self.assertEqual((rc, out.splitlines()[2]), (0, "core: params ok, ledger ok, error rows in 24 h: 0, router absent"))
        err = lambda ts: {"v": 2, "ev": "error", "ts": ts, "session": "", "where": "decide", "kind": "x", "detail": "y"}
        self.put_rows([err(NOW - 86400), err(NOW - 86401), {"v": 2, "ev": "error", "ts": "x"}])
        rc, out, _ = self.cli()
        self.assertEqual((rc, out.splitlines()[2]), (0, "core: params ok, ledger ok (1 malformed rows), error rows in 24 h: 1, router absent"))
        rc, out, _ = self.cli("--json")
        self.assertEqual((rc, json.loads(out)["core"]["router"]), (0, "absent"))
        self.stub_router()
        self.assertEqual(json.loads(self.cli("--json")[1])["core"]["router"], "present")

    def test_status_line_without_owed_file_owes_nothing(self):
        rc, out, _ = self.run_cli(["status-line", "--json", "--params", self.pf])
        self.assertEqual((rc, json.loads(out)["owed"]), (0, 0))
        self.assertNotIn("Deploy owed", json.loads(out)["text"])

    def test_degraded_path_refuses_unknown_kind_and_holds_at_cap_0(self):
        rc, out, err = self.cli("nosuch")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("unknown kind nosuch", err)
        self.assertEqual(self.cli("implement")[0], 0)
        rc, out, _ = self.cli("implement", mem=1000)
        self.assertEqual(rc, 1)
        self.assertIn("cap 0, grant 0 of 1", out)

    def test_unsafe_changes_name_each_change(self):
        old = copy.deepcopy(self.base)
        old["skills"]["max"] = 2
        arm = {"open": True, "incumbent": 2, "challenger": 4, "rate": 0.1, "stop_outcomes_per_level": 94, "stop_days": 120}
        old["policy"]["arms"] = {"test": arm}

        def bad(mut):
            new = copy.deepcopy(old)
            mut(new)
            return R.unsafe_changes(old, new)
        self.assertIn("kind newkind added or removed", bad(lambda p: p["kinds"].update(newkind=[2, "f8-scout", False])))
        self.assertIn("switch changed", bad(lambda p: p["policy"]["switch"].update(auto=True)))
        self.assertIn("arm test widened", bad(lambda p: p["policy"]["arms"]["test"].update(incumbent=3)))
        self.assertIn("skills.max widened", bad(lambda p: p["skills"].update(max=3)))
        self.assertIn("thermal limit relaxed", bad(lambda p: p["thermal"].update(soft_factor=0.6)))
        self.assertIn("thermal limit relaxed", bad(lambda p: p["thermal"].update(soft_c=86)))
        # An arm that stays open and only stops sooner is stricter, and an arm nobody changed is not read at all.
        self.assertEqual(bad(lambda p: p["policy"]["arms"]["test"].update(stop_outcomes_per_level=90)), [])
        old["policy"]["arms"] = {"test": {"open": False}}
        self.assertEqual(bad(lambda p: None), [])

    def test_params_diff_with_a_missing_file_is_a_usage_error(self):
        rc, _, err = self.run_cli(["params-diff", os.path.join(self.t, "nope.json"), self.pf])
        self.assertEqual(rc, 2)
        self.assertIn("bad parameters: FileNotFoundError", err)

    def test_variant_needs_a_known_effort_that_differs(self):
        pf = self.custom(lambda p: p["effort_variants"]["f8-implementer"].update(medium="f8-route:f8-implementer-medium"))
        d = self.decide("implement: x", params=pf)[1]
        self.assertEqual((d["level"], d["type"]), (2, None))                            # already its own effort
        pf = self.custom(lambda p: p["type_effort"].pop("f8-implementer"))
        d = self.decide("implement+1: x", params=pf, tool_use_id="t2")[1]
        self.assertEqual((d["level"], d["type"], d["effort_target"]), (3, None, "high"))  # unknown effort: no variant
        pf = self.custom(lambda p: p["effort_variants"]["f8-implementer"].pop("high"))
        rc, d, err = self.decide("implement+1: x", params=pf, tool_use_id="t3", stale_bases=["f8-implementer"])
        self.assertEqual((rc, d["type"]), (0, None))
        self.assertNotIn("variant stale", err)                                         # no variant, so nothing is stale

    def test_retry_at_the_types_own_effort_does_not_climb(self):
        self.pf = self.custom(lambda p: p["type_effort"].update({"f8-implementer": "high"}))
        self.decide("implement: x", prompt=BRIEF)
        d = self.decide("implement+1: x", prompt=BRIEF, tool_use_id="t2")[1]
        self.assertEqual((d["level"], d["model"], d["type"]), (3, "sonnet", None))

    def test_workflow_retry_with_a_named_effort_does_not_climb(self):
        wf = {"run": "r1", "index": 0}
        self.decide("implement: x", typ="workflow-subagent", prompt=BRIEF, workflow=wf)
        d = self.decide("implement+1: x", typ="workflow-subagent", prompt=BRIEF, workflow=wf, tool_use_id="t2", effort="high")[1]
        self.assertEqual((d["level"], d["model"]), (3, "sonnet"))

    def test_schema_1_needs_no_policy_fallback(self):
        """Schema 1 has no features: the policy must not read them, with or without a kind."""
        for desc, model in (("just do it", None), ("implement: x", "sonnet")):
            r = self.req(desc, prompt=RISK_BRIEF)
            r["schema"] = 1
            r["prompt_head"] = r.pop("prompt")
            rc, out, err = self.run_cli(["decide", "--params", self.pf, "--mem-kb", str(5000 * MB), "--cpu-c", "50"], json.dumps(r))
            self.assertEqual((rc, json.loads(out)["model"]), (0, model), desc)
            self.assertNotIn("policy failed", err)
        self.assertEqual([r["ev"] for r in self.rows()], ["decide", "decide"])

    def test_bare_call_prints_the_status(self):
        rc, out, _ = self.run_cli([])                                     # the parameter file next to the tool
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("MemAvailable 5000 MB, CPU None C: caps readonly"), out)


class Audit1219(Base):
    """`audit`: a read-only audit that is not the pre-merge review of `f8-ship`, with the parameters of `security` (2026-12-19)."""
    KEYS = ("model", "effort_target", "type", "floor", "start", "level", "class", "model_source")

    def same_as_security(self, params):
        got = []
        for n in ("", "+1"):
            a, s = (self.decide(f"{k}{n}: x", typ="f8-reviewer", params=params)[1] for k in ("audit", "security"))
            got.append(({k: a[k] for k in self.KEYS}, a["skills"]["routed"]) == ({k: s[k] for k in self.KEYS}, s["skills"]["routed"]))
        return got

    def test_audit_is_security_under_another_name(self):
        p = self.base
        self.assertEqual(p["kinds"]["audit"], p["kinds"]["security"])
        self.assertEqual(p["kinds"]["audit"][1], "f8-analyst")
        self.assertEqual(p["policy"]["kind_phase"]["audit"], p["policy"]["kind_phase"]["security"])
        self.assertIn("audit", p["policy"]["floor_kinds"])
        ks = list(p["kinds"])
        self.assertEqual(ks.index("audit"), ks.index("security") + 1)
        self.assertEqual(self.same_as_security(self.pf), [True, True])
        self.assertEqual(self.decide("audit+1: x", typ="f8-reviewer")[1]["kind"], "audit")
        _, out, _ = self.run_cli(["status-line", "--params", self.pf])
        self.assertIn(" security audit ", out)

    def test_red_without_audit_in_the_table(self):
        def drop(p):
            del p["kinds"]["audit"], p["policy"]["kind_phase"]["audit"]
            p["policy"]["floor_kinds"].remove("audit")
        p = copy.deepcopy(self.base)
        drop(p)
        pf = self.write_params(p, "no-audit.json")
        self.assertEqual(self.decide("audit: x", typ="f8-reviewer", params=pf)[1]["kind"], None)
        self.assertEqual(self.same_as_security(pf), [False, False])


if __name__ == "__main__":
    unittest.main()
