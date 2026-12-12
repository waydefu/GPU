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
        print("bad\\tfacts\\nline two", file=sys.stderr)
        sys.exit(2)
    if m == "garbage":
        print("not json")
        sys.exit(0)
    inp = json.loads(sys.argv[1])
    out = {"mode": "single", "workflow": "inline", "skills": ["ponytail"], "phases": [], "checks": ["x"], "blockers": [],
           "independentReview": "conditional", "advisoryOnly": True, "assignments": [], "estimatedUnits": 1, "plannedMode": "single"}
    if "execution" in inp:
        ex = inp["execution"]
        # As the real router: the top-level maxConcurrent is the planned number of workers (none for a single piece), the
        # capacity is resources.maxConcurrent.
        res = {"status": "fresh"} if m == "nocap" else {"status": "fresh", "maxConcurrent": 1 if m == "lowcap" else ex["maxConcurrent"]}
        out["execution"] = {"maxConcurrent": 0 if inp.get("size") == "single" else 1, "resources": res}
    print(json.dumps(out))
''')
WORKER_STUB = textwrap.dedent('''
    import json, os, sys, time
    open(os.environ["STUB_COUNT"], "a").write("x\\n")
    open(os.environ["STUB_COUNT"] + ".req", "a").write(sys.argv[1] + "\\n")
    m = os.environ.get("STUB_MODE", "ok")
    task = "task" in json.loads(sys.argv[1])
    if m == "sleep":
        time.sleep(10)
    if m == "exit2":
        sys.exit(2)
    if m == "reroute-always" or m in ("reroute", "refuse") and task:   # the real worker's refusals of a task plan, and other errors
        print("Invalid task" if m == "refuse" else "Worker exceeds read-only task; re-route the parent before writing", file=sys.stderr)
        sys.exit(2)
    print(json.dumps({"contract": 3 if m == "contract3" else 2, "skills": json.loads(os.environ.get("STUB_SKILLS", '["a","b","c","d"]')),
                      "mode": os.environ.get("STUB_PONYTAIL"), "checks": [], "source": "task" if task else "phase-default",
                      "advisoryOnly": True}))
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
        self.base["policy"]["arms"] = {}
        # The brief check is off for the tests that are about something else: their briefs are one line. Class Brief turns it on.
        self.base["brief"] = {"kinds": [], "hold": True, "max_holds": 2}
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

    def with_arms(self, kinds=("implement",), **over):
        p = copy.deepcopy(self.base)
        for k in kinds:
            p["policy"]["arms"][k] = {"open": True, "incumbent": 2, "challenger": 4, "rate": 0.25, "stop_outcomes_per_level": 94,
                                      "stop_days": 120}
            p["policy"]["arms"][k].update(over)
        self.rev = R.policy_rev(p)
        self.arm_key = R.arm_key(kinds[0], p["policy"]["arms"][kinds[0]], p)
        return self.write_params(p, "arms.json")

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

    def arm_row(self, did, level, assign, ts=NOW - 1000, **kw):
        """A decide row and its start row, as `decide` and `note start` write them for a run that got the model of its level."""
        fam = self.base["ladder"][level - 1][0]
        mid = self.base["policy"]["model_epoch"][fam]
        d = {"v": 2, "ev": "decide", "ts": ts, "session": "old", "id": did, "kind": "implement", "class": "writer", "decision": "proceed",
             "assign": assign, "level": level, "feat_v": 1, "feat": {"task_key": "k", "scope": "single"}, "failed": 0, "failed_auto": 0,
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
        d = self.decide("implement: x", running=[{}, {"type": None}, {"type": 3}, 7, "_provenance"])[1]
        self.assertEqual(d["running"], {"readonly": 0, "writer": 4})                  # an unreadable type takes the lower cap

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

    def test_23_workflow_agents_are_drawn_one_by_one(self):
        """All agents of a run carry the run's tool_use_id: without the index they would all get the same level."""
        c = R.Ctx(R.load_params(self.with_arms()), 5000 * MB, 50.0, NOW)
        brief = "work in .claude/worktrees/wt1"

        def u(text):
            return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16) / 2 ** 32

        def drawn(workflow):
            d, rows = R.decide(self.req("implement: x", "workflow-subagent", brief, tool_use_id="run1", workflow=workflow), c)
            return d["assign"], rows[0]["assign_u"]
        with mock.patch.dict(os.environ, self.env, clear=True):
            got = [drawn({"run": "wf_1", "index": i}) for i in range(400)]
            self.assertEqual([x[1] for x in got], [u(f"s1run1:{i}") for i in range(400)])
            self.assertAlmostEqual(sum(x[0] == "challenger" for x in got) / 400, 0.25, delta=0.07)
            for wf in (None, {"run": "wf_1"}, {"run": "wf_1", "index": None}, {"run": "wf_1", "index": True}, {"run": "wf_1", "index": "3"}):
                self.assertEqual(drawn(wf)[1], u("s1run1"), wf)          # the draw of an agent without an index is unchanged

    def test_24_arm_stop(self):
        pf = self.with_arms()
        brief = "work in .claude/worktrees/wt1"
        rows = []
        for lvl, assign in ((2, "incumbent"), (4, "challenger")):
            for i in range(94):
                did = f"d-{lvl}{i:011x}"
                rows += self.arm_row(did, lvl, assign)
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
        self.put_rows(self.arm_row("d-" + "1" * 12, 2, "incumbent", NOW - 121 * 86400))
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
        rc, d, _ = self.decide("implement: x", prompt=BRIEF, params=self.with_arms())
        self.assertEqual((rc, d["assign"]), (0, "prior"))                     # no arm when nothing can be attributed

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
        pf = self.with_arms()
        brief = "work in .claude/worktrees/wt1"
        did = "d-" + "2" * 12
        self.put_rows([self.arm_row(did, 2, "prior")[0],
                       {"v": 2, "ev": "start", "ts": NOW - 10, "id": did, "agent_id": "a", "model_resolved": "claude-sonnet-9-9"},
                       self.block(did, "k", outcome="review_approve")])
        _, d, _ = self.decide("implement: x", prompt=brief, params=pf, tool_use_id="x")
        self.assertEqual(d["assign"], "prior")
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
        for k in ("skills_line", "assign", "floor", "skills", "failed_level"):
            self.assertNotIn(k, d)
        r["schema"] = 3
        rc, _, err = self.run_cli(["decide", "--params", self.pf], json.dumps(r))
        self.assertEqual(rc, 2)
        self.assertIn("bad request", err)


class Learn(Base):
    def setup_fixture(self):
        os.makedirs(os.path.dirname(self.ledger))
        p = copy.deepcopy(self.base)
        for k in ("implement", "test", "read"):
            p["policy"]["arms"][k] = {"open": True, "incumbent": 2, "challenger": 4, "rate": 0.25, "stop_outcomes_per_level": 94, "stop_days": 120}
        with open(FIXTURE) as f, open(self.ledger, "w") as g:          # the fixture says CURRENT where a row must match today's parameters
            g.write(f.read().replace('"policy_rev":"CURRENT"', f'"policy_rev":"{R.policy_rev(p)}"'))
        return self.write_params(p, "learn.json")

    def test_27_learn_on_fixture(self):
        pf = self.setup_fixture()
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
        self.assertEqual({k: v["verdict"] for k, v in rep["arms"].items()}, {"implement": "up", "test": "keep", "read": "undecided"})
        self.assertEqual((rep["arms"]["implement"]["delta_star"], rep["arms"]["implement"]["challenger_dispatches"]), (0.122, 21))      # 20 counted, and one that ran on the wrong model
        self.assertEqual(rep["attribution"], {"first_attempt_writers_with_key": 105, "with_outcome": 105, "rate": 1.0})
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
        self.base["policy"]["arms"]["test"] = {"open": False, "incumbent": 2, "challenger": 4, "rate": 0.1, "stop_outcomes_per_level": 94,
                                               "stop_days": 120}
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
        pf = self.with_arms()
        key = self.decide("implement: x", prompt=BRIEF)[1] and self.rows()[0]["feat"]["task_key"]
        for name, text in self.BAD_ROWS.items():
            shutil.rmtree(self.env["F8_LEDGER_DIR"])
            os.makedirs(self.env["F8_LEDGER_DIR"])
            with open(self.ledger, "wb") as f:
                f.write((text.replace("KEY", key) + "\n").encode("utf-8", "surrogateescape"))
            rc, d, err = self.decide("implement: x", prompt=BRIEF, params=pf)
            self.assertEqual((rc, d and d["level"] in (2, 4), d and d["failed_auto"]), (0, True, 0), name)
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

    def test_m2_red_broken_slice_cache_is_asked_again(self):
        self.stub_worker()
        self.decide("implement: x", prompt=BRIEF)
        cache = os.path.join(self.env["F8_STATE_DIR"], "slices", "s1.json")
        for bad in ({}, {"skills": "ponytail"}, {"skills": ["Has Space"]}, []):
            with open(cache) as f:
                old = json.load(f)
            with open(cache, "w") as f:
                json.dump({k: bad for k in old}, f)
            n = self.count()
            rc, d, _ = self.decide("implement: x", prompt=BRIEF)
            self.assertEqual((rc, d and d["skills"]["routed"], self.count()), (0, ["a", "b", "c"], n + 1), bad)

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

    def test_n3_closed_arm_stays_closed(self):
        pf = self.with_arms()
        self.put_rows([{"v": 2, "ev": "policy", "ts": NOW - 40 * 86400, "what": "arm_closed", "kind": "implement", "arm_key": self.arm_key}])
        for i, n in (("x", 2), ("y", 2)):                                             # said again once, because the first row is old
            self.assertEqual(self.decide("implement: x", prompt=BRIEF, params=pf, tool_use_id=i)[1]["assign"], "prior")
            self.assertEqual(sum(1 for r in self.rows() if r.get("what") == "arm_closed"), n)
        for mut in (lambda q: q["model_epoch"].update(sonnet="claude-sonnet-9"), lambda q: q["arms"]["implement"].update(stop_days=200),
                    lambda q: q.update(feat_v=q["feat_v"] + 1)):                      # each starts a new run of the arm
            p = json.load(open(pf))
            mut(p["policy"])
            self.assertIn(self.decide("implement: x", prompt=BRIEF, params=self.write_params(p, "new.json"), session="n")[1]["assign"],
                          ("incumbent", "challenger"))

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
        self.assertIn("fable", d["note"])
        d = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF, session="b")[1]
        self.assertEqual((d["level"], d["note"], d["failed_level"]), (5, None, None))  # no review failed
        notes = [self.decide(f"implement+{n}: x", prompt=RISK_BRIEF, session="c")[1]["note"] for n in (1, 2)]
        self.assertEqual((notes[0], "fable" in (notes[1] or "")), (None, True))         # from the raised start, not from the table
        self.assertTrue(all("failed_level" in r for r in self.rows() if r["ev"] == "decide"))

    def test_m6_red_a_failed_explicit_model_counts_as_what_ran(self):
        self.decide("implement: x", prompt=BRIEF, model="opus")
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"], "BLOCK")
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual(d["level"], 5)                                               # opus/medium failed: never back to sonnet
        self.assertEqual(d["failed_level"], 4)

    def learn_of(self, rows):
        return R.learn(rows, R.load_params(self.with_arms()))

    def test_m7_red_learn_takes_only_the_exact_model_and_policy(self):
        self.with_arms()

        def pair(did, **kw):
            return self.arm_row(did, 2, "incumbent", **kw)
        opus, haiku, nores, oldrev, good = (pair(f"d-{i}") for i in range(5))
        opus[1]["model_resolved"], haiku[1]["model_resolved"] = "claude-opus-5-5", "claude-haiku-5-5"
        nores.pop()
        oldrev[0]["policy_rev"] = "000000000000"
        chal = self.arm_row("d-5", 4, "challenger")
        chal[1]["model_resolved"] = "claude-sonnet-5-5"                                # the override did not take effect
        rows = sum((opus, haiku, nores, oldrev, good, chal), [])
        rows += [{"v": 2, "ev": "outcome", "ts": NOW, "ref": f"d-{i}", "outcome": "review_approve"} for i in range(6)]
        rep = self.learn_of(rows)
        self.assertEqual([(e["level"], e["n"]) for e in rep["estimates"]], [(2, 1)])
        self.assertEqual({k: v for k, v in rep["excluded"].items() if v}, {"model_epoch": 3, "no_start": 1, "policy_rev": 1})

    def test_learn_first_attempts_failure_wins_and_thresholds(self):
        self.with_arms()
        rows = self.arm_row("d-a", 2, "incumbent") + self.arm_row("d-b", 2, "incumbent", failed=1) + self.arm_row("d-c", 2, "incumbent", failed_auto=1)
        rows += [{"v": 2, "ev": "outcome", "ts": NOW, "ref": r, "outcome": o} for r, o in
                 (("d-a", "review_approve"), ("d-a", "review_block"), ("d-a", "review_approve"), ("d-b", "review_approve"), ("d-c", "review_approve"))]
        e = self.learn_of(rows)["estimates"]
        self.assertEqual([(x["pass"], x["fail"]) for x in e], [(0, 1)])                # later attempts do not count; a failure wins over an approval

        def verdict(lo, hi):
            rows = []
            for lv, assign, (good, bad) in ((2, "incumbent", lo), (4, "challenger", hi)):
                for i in range(good + bad):
                    rows += self.arm_row(f"d-{lv}-{i}", lv, assign)
                    rows.append({"v": 2, "ev": "outcome", "ts": NOW, "ref": f"d-{lv}-{i}", "outcome": "review_approve" if i < good else "review_block"})
            return self.learn_of(rows)["arms"]["implement"]["verdict"]
        self.assertEqual((verdict((0, 7), (7, 0)), verdict((0, 8), (8, 0))), ("undecided", "up"))          # at least 8 per level
        self.assertEqual((verdict((29, 0), (10, 19)), verdict((30, 0), (10, 20))), ("undecided", "keep"))  # at least 30 per level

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

    def test_n3_red_arm_reads_a_bounded_window(self):
        pf = self.with_arms()
        done = []
        for lv, assign in ((2, "incumbent"), (4, "challenger")):
            for i in range(94):
                done += self.arm_row(f"d-{lv}-{i}", lv, assign)
                done.append({"v": 2, "ev": "outcome", "ts": NOW, "ref": f"d-{lv}-{i}", "outcome": "review_approve"})
        self.put_rows(done + [{"v": 2, "ev": "finish", "ts": NOW, "type": "x" * 50}] * 600)
        with mock.patch.object(R, "ARM_BYTES", 40_000, create=True):                   # the arm's rows lie before the window
            self.assertIn(self.decide("implement: x", prompt=BRIEF, params=pf)[1]["assign"], ("incumbent", "challenger"))
        self.assertEqual(self.decide("implement: x", prompt=BRIEF, params=pf)[1]["assign"], "prior")
        self.assertLessEqual(R.ARM_BYTES, 16_000_000)

    def test_n4_red_counters_restart_with_the_model(self):
        pf = self.with_arms()
        rows = []
        for lv, assign in ((2, "incumbent"), (4, "challenger")):
            for i in range(94):
                rows += self.arm_row(f"d-{lv}-{i}", lv, assign, NOW - 130 * 86400)
                rows[-1]["model_resolved"] = f"claude-{rows[-2]['model_applied']}-old"
                rows[-2]["model_expected"] = rows[-1]["model_resolved"]
                rows.append({"v": 2, "ev": "outcome", "ts": NOW, "ref": f"d-{lv}-{i}", "outcome": "review_approve"})
        self.put_rows(rows)                                                           # parameters already name the new ids
        self.assertIn(self.decide("implement: x", prompt=BRIEF, params=pf)[1]["assign"], ("incumbent", "challenger"))
        self.assertEqual([r for r in self.rows() if r["ev"] == "policy"], [])         # no reversed epoch row, no early stop

    def test_n4_red_a_model_the_user_chose_is_no_epoch(self):
        pf = self.with_arms()
        d, st = self.arm_row("d-u", 4, "prior", model_call="claude-opus-4-1", model_applied=None, model_expected=None)
        self.put_rows([d, dict(st, model_resolved="claude-opus-4-1")])
        self.assertIn(self.decide("implement: x", prompt=BRIEF, params=pf)[1]["assign"], ("incumbent", "challenger"))
        self.assertEqual([r for r in self.rows() if r["ev"] == "policy"], [])

    def test_n5_red_no_tool_use_id_no_arm(self):
        pf = self.with_arms()
        for tid in (None, ""):
            for wf in (None, {"run": "wf_1", "index": 1}):
                self.assertEqual(self.decide("implement: x", prompt=BRIEF, params=pf, tool_use_id=tid, workflow=wf)[1]["assign"], "prior")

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
        self.stub_worker(skills=["ponytail", "b"])
        for i, (mode, tail) in enumerate((("lite", " Ponytail mode: lite."), ("loud", " does not apply."), ("", " does not apply."))):
            self.env.update(STUB_PONYTAIL=mode, F8_STATE_DIR=os.path.join(self.t, f"m{i}"))
            for _ in range(2):                                                        # the second answer comes from the cache
                d = self.decide("implement: x", prompt=BRIEF)[1]
                self.assertRegex(d["skills_line"], Skills.LINE)
                self.assertTrue(d["skills_line"].endswith(tail), d["skills_line"])
            self.assertEqual(self.count(), i + 1)
        self.env["STUB_PONYTAIL"], self.env["F8_STATE_DIR"] = "full", os.path.join(self.t, "m9")
        d = self.decide("implement: x", prompt=BRIEF + " with ponytail")[1]
        self.assertNotIn("mode", d["skills_line"])                                    # not named in the line: no mode either

    def test_live_worker_slice(self):
        cli = os.environ.get("F8_WORKER_CLI")
        if not cli:
            with mock.patch.dict(os.environ, {"HOME": REAL_HOME}):
                cli = R.router_paths()[1]
        node = shutil.which("node")
        if not (cli and os.path.isfile(cli) and node):
            self.skipTest("no worker-cli.mjs installed, or no node")
        self.env.update(F8_WORKER_CLI=cli, F8_NODE=node)
        for kind, typ, prompt in (("implement", "f8-implementer", BRIEF), ("implement", "f8-implementer", RISK_BRIEF), ("root-cause", "general-purpose", BRIEF)):
            t0 = time.perf_counter()
            rc, d, err = self.decide(f"{kind}: x", typ=typ, prompt=prompt)
            ms = round((time.perf_counter() - t0) * 1000)
            self.assertEqual((rc, d["skills"]["source"]), (0, "phase-default"), err)
            self.assertRegex(d["skills_line"], Skills.LINE)
            if "ponytail" in d["skills"]["routed"]:
                self.assertIn(" Ponytail mode: ", d["skills_line"])
            print(f"live worker slice, {kind}: {d['skills']['routed']} in {ms} ms", file=sys.stderr)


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
        self.assertIn("NEEDS_SPEC", line)
        self.assertIn(f"This brief names no {missing}.", line)

    def test_a_full_brief_proceeds(self):
        rc, d, _ = self.decide("implement: x", prompt=self.GOOD)
        self.assertEqual((rc, d["decision"], d["brief_gaps"], d["skills_line"]), (0, "proceed", [], None))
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
            self.assertEqual((rc, d["brief_gaps"], d["skills_line"]), (0, None, None), desc + " " + typ)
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
        self.assertEqual(json.load(open(REAL_PARAMS))["brief"], dict(self.ON, _provenance=mock.ANY))
        for bad in ({"kinds": ["implement", "fix"]}, {"max_holds": 9}, {"max_holds": True}, {"hold": "yes"}, {"kinds": "implement"}):
            rc, _, err = self.run_cli(["--list", "--params", self.params(**bad)])
            self.assertEqual(rc, 2, bad)
            self.assertIn("bad parameters", err, bad)

    def test_k_no_second_note(self):
        rc, d, _ = self.decide("implement: x", prompt=self.BARE + "\n[f8-route] Skills for this piece: x",
                               workflow={"run": "r1", "index": 0})
        self.assertEqual((rc, d["brief_gaps"], d["skills_line"]), (0, self.ALL, None))

    def test_l_note_and_skills_line_fit(self):
        self.stub_worker()
        d = self.decide("implement: x", prompt="work in .claude/worktrees/wt1", params=self.params(hold=False))[1]
        line = d["skills_line"]
        self.assert_note(line, "Interface, Check")
        self.assertTrue(line.startswith("[f8-route] Skills for this piece: agent-skills:a, "), line)
        self.assertEqual(line.count("[f8-route]"), 1)
        self.assertTrue(d["skills"]["applied"])

    def test_l_note_alone_when_both_do_not_fit(self):
        self.stub_worker(skills=["a" * 60, "b" * 60, "c" * 60])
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
        for want in ("Worktree:", "Interface:", "Check:", "held"):
            self.assertIn(want, out)

    def test_o_unreadable_ledger_never_holds_for_the_brief(self):
        """The count of standing holds lives in the ledger: without it nothing would ever end the holds."""
        os.makedirs(self.ledger)
        rc, d, _ = self.decide("implement: x", prompt=self.BARE)
        self.assertEqual((rc, d["brief_gaps"]), (0, self.ALL))
        self.assert_note(d["skills_line"], "Worktree, Interface, Check")


class Fixes1213(Base):
    """The seven defects two reviews confirmed on 2026-12-13 (design section 14.9)."""

    def shared_outcomes(self):
        return [(r["ref"], r["outcome"], r.get("shared")) for r in self.rows() if r["ev"] == "outcome"]

    def test_1_verdict_goes_to_every_unjudged_work_row(self):
        impl = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        test = self.decide("test: x", prompt=BRIEF)[1]["id"]
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"], "APPROVE")
        self.assertEqual(self.shared_outcomes(), [(impl, "review_approve", 2), (test, "review_approve", 2)])

    def test_1_one_work_row_is_shared_by_one(self):
        impl = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"], "APPROVE")
        self.assertEqual(self.shared_outcomes(), [(impl, "review_approve", 1)])

    def test_1_second_verdict_goes_to_the_fix_only(self):
        impl = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"], "BLOCK")
        fix = self.decide("implement+1: x", prompt=BRIEF)[1]["id"]
        rev = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"]
        self.finish(rev, "APPROVE")
        self.assertEqual(self.shared_outcomes(), [(impl, "review_block", 1), (fix, "review_approve", 1)])
        self.finish(rev, "APPROVE")                                                   # the same report twice writes nothing
        self.assertEqual(len(self.shared_outcomes()), 2)

    def test_1_one_block_on_two_pieces_is_one_failure(self):
        """Review of 70e4b40 (BLOCK): the two rows of one BLOCK counted as two failures, so `+2` named no failure the ledger
        lacked: the failed `+1` left no row, and the retry ran at the level that had just failed."""
        impl = self.decide("implement: x", prompt=BRIEF)[1]
        test = self.decide("test: x", prompt=BRIEF)[1]["id"]
        self.finish(self.decide("review: x", typ="f8-reviewer", prompt=BRIEF)[1]["id"], "BLOCK")
        self.assertEqual([(r["ref"], r.get("anchor")) for r in self.rows() if r["ev"] == "outcome"], [(impl["id"], test), (test, test)])
        one = self.decide("implement+1: x", prompt=BRIEF, model="opus", effort="high", tool_use_id="t2")[1]
        self.assertEqual(self.rows()[-1]["failed_auto"], 1)
        two = self.decide("implement+2: x", prompt=BRIEF, tool_use_id="t3")[1]
        self.assertEqual(self.outcomes()[-1], (one["id"], "redispatched"))
        self.assertGreater(two["level"], self.rows()[-2]["failed_level"])
        self.assertEqual(self.rows()[-2]["failed_level"], R.failed_at(next(r for r in self.rows() if r.get("id") == one["id"]), R.load_params(self.pf)))

    def test_1_parallel_reviews_of_the_same_work_are_one_failure(self):
        impl = self.decide("implement: x", prompt=BRIEF)[1]["id"]
        test = self.decide("test: x", prompt=BRIEF)[1]["id"]
        a = self.decide("review: x", typ="f8-reviewer", prompt=BRIEF, tool_use_id="ta")[1]["id"]
        b = self.decide("security: x", typ="f8-reviewer", prompt=BRIEF, tool_use_id="tb")[1]["id"]
        self.finish(a, "BLOCK")
        self.finish(b, "BLOCK")
        self.assertEqual(self.shared_outcomes(), [(impl, "review_block", 2), (test, "review_block", 2), (test, "review_block", 2)])
        self.decide("implement+1: x", prompt=BRIEF, tool_use_id="t2")
        self.assertEqual(self.rows()[-1]["failed_auto"], 1)

    def test_1_shared_outcomes_say_nothing_about_a_level(self):
        pf = self.with_arms()
        p = R.load_params(pf)

        def out(ref, o="review_approve", **kw):
            return dict({"v": 2, "ev": "outcome", "ts": NOW, "ref": ref, "outcome": o, "task_key": "k"}, **kw)
        rows = self.arm_row("d-a", 2, "incumbent") + [out("d-a", shared=2)] + self.arm_row("d-b", 2, "incumbent") \
            + [out("d-b", "review_block", shared=1)] + self.arm_row("d-c", 4, "challenger") + [out("d-c")]
        self.assertEqual(R.arm_state(rows, "implement", p["policy"]["arms"]["implement"], p, NOW)["n"], {2: 1, 4: 1})
        counts = R.learn(rows, p)["arms"]["implement"]["counts"]
        self.assertEqual(counts, {"2": {"pass": 0, "fail": 1}, "4": {"pass": 1, "fail": 0}})
        self.assertEqual(R.outcome_by_ref(rows), {"d-a": "pass", "d-b": "fail", "d-c": "pass"})    # the worktree's result stays

    STALE = " The task plan no longer fits this piece: say so in your report."

    def plan_file(self, facts=None):
        pd = os.path.join(self.env["F8_STATE_DIR"], "plans")
        os.makedirs(pd, exist_ok=True)
        path = os.path.join(pd, "s1.json")
        with open(path, "w") as f:
            json.dump({"id": "p-000000000001", "ts": NOW, "facts": facts or {"kind": "lookup", "writes": False}}, f)
        return path

    def worker_reqs(self):
        try:
            return [json.loads(x) for x in open(self.env["STUB_COUNT"] + ".req").read().split("\n") if x]
        except FileNotFoundError:
            return []

    def errors(self):
        return [(r["where"], r["kind"]) for r in self.rows() if r["ev"] == "error"]

    def test_2_reroute_drops_the_plan_and_keeps_the_skills(self):
        self.stub_worker("reroute", ["a", "b"])
        path = self.plan_file()
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual((d["skills"]["routed"], d["skills"]["source"], d["skills"]["applied"]), (["a", "b"], "reroute", True))
        self.assertTrue(d["skills_line"].endswith(self.STALE), d["skills_line"])
        self.assertFalse(os.path.exists(path))
        self.assertEqual(self.rows()[0]["skills_source"], "reroute")
        self.assertEqual(self.errors(), [])        # ordinary use (a read-only plan, then a writer): the decide row says it
        self.assertEqual(["task" in r for r in self.worker_reqs()], [True, False])
        d = self.decide("implement: x", prompt=BRIEF, tool_use_id="t2")[1]
        self.assertEqual((d["skills"]["source"], d["skills"]["routed"]), ("phase-default", ["a", "b"]))
        self.assertNotIn("plan", d["skills_line"])
        self.assertEqual(["task" in r for r in self.worker_reqs()], [True, False, False])

    def test_2_long_line_keeps_the_skills_without_the_sentence(self):
        self.stub_worker("reroute", ["a" * 64, "b" * 64, "c" * 64])
        self.plan_file()
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual((d["skills"]["source"], len(d["skills"]["routed"])), ("reroute", 3))
        self.assertRegex(d["skills_line"], Skills.LINE)
        self.assertLessEqual(len(d["skills_line"]), 400)

    def test_2_reroute_without_a_plan_is_unavailable(self):
        self.stub_worker("reroute-always", ["a", "b"])          # no plan was sent, so there is none to drop or to blame
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual((d["skills"]["source"], d["skills"]["routed"]), ("unavailable", []))
        self.assertEqual(len(self.worker_reqs()), 1)

    def test_2_other_refusal_stays_unavailable(self):
        self.stub_worker("refuse")
        path = self.plan_file()
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual((d["skills"]["source"], d["skills_line"]), ("unavailable", None))
        self.assertTrue(os.path.exists(path))
        self.assertEqual(self.errors(), [])

    def plan(self, *extra, facts=None):
        """No --now: `plan` deletes plan files older than a week by their mtime, which is the real clock."""
        return self.run_cli(["plan", facts or Plan.FACTS, "--params", self.pf, "--mem-kb", str(5000 * MB), "--cpu-c", "50",
                             "--json"] + list(extra), env={"CLAUDE_CODE_SESSION_ID": "s1"})

    def test_3_rejected_plan_leaves_no_plan_in_force(self):
        self.stub_worker()
        path = os.path.join(self.env["F8_STATE_DIR"], "plans", "s1.json")
        self.assertEqual(json.loads(self.plan()[1])["router"]["status"], "ok")
        self.assertTrue(os.path.exists(path))
        self.assertEqual(self.decide("implement: x", prompt=BRIEF)[1]["skills"]["source"], "task")         # the plan is in force
        self.env["STUB_MODE"] = "exit2"
        rc, out, _ = self.plan()
        d = json.loads(out)
        self.assertEqual((rc, d["router"]["status"], d["router"].get("reason")), (0, "rejected", "bad facts line two"))
        self.assertFalse(os.path.exists(path))
        self.env["STUB_MODE"] = "ok"
        self.assertEqual(self.decide("implement: x", prompt=BRIEF, tool_use_id="t2")[1]["skills"]["source"], "phase-default")

    def test_4_stored_plan_is_the_checked_plan(self):
        self.stub_worker()
        facts = '{"kind":"edit","risk":"low","size":"single","budget":"normal","execution":{"maxWorkers":3}}'
        self.assertEqual(json.loads(self.plan("--native", "off", facts=facts)[1])["router"]["status"], "ok")
        checked = json.load(open(self.env["STUB_ARG"]))                               # what the planner was given and accepted
        self.decide("implement: x", prompt=BRIEF)
        task = self.worker_reqs()[-1]["task"]
        self.assertEqual(task, checked)
        self.assertEqual((task["execution"]["host"]["nativeState"], task["agentsAvailable"]), ("off", True))

    def test_5_capacity_not_planned_concurrency(self):
        facts = '{"kind":"edit","risk":"low","size":"single","budget":"normal"}'
        for mode in ("ok", "nocap"):
            self.stub_router(mode)
            rc, out, err = self.plan("--native", "off", facts=facts)
            d = json.loads(out)
            self.assertEqual((rc, d["caps"]["writer"], "router_caps" in d["limited_by"]), (0, 5, False), mode)
            self.assertNotIn("caps mismatch", err, mode)
        self.stub_router("lowcap")
        d = json.loads(self.plan("--native", "off", facts=facts)[1])
        self.assertEqual((d["caps"]["writer"], "router_caps" in d["limited_by"]), (1, True))

    def test_6_the_cut_keeps_the_safety_skills(self):
        self.stub_worker(skills=["a", "b", "safe-git-ci-discipline", "c", "verification-integrity"])
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual(d["skills"]["routed"], ["verification-integrity", "safe-git-ci-discipline", "a"])
        self.env["F8_STATE_DIR"] = os.path.join(self.t, "st6")
        self.stub_worker(skills=["a", "b", "c", "verification-integrity"])
        d = self.decide("implement: x", prompt=BRIEF)[1]
        self.assertEqual(d["skills"]["routed"], ["verification-integrity", "a", "b"])

    def test_7_unreadable_temperature_is_visible(self):
        rc, d, err = self.decide("implement: x", cpu=None)                         # the test's thermal directory is empty
        known = self.decide("implement: x", tool_use_id="t2")[1]
        self.assertEqual((rc, d["caps"], d["limited_by"]), (0, known["caps"], ["thermal_unknown"]))
        self.assertEqual((self.rows()[0]["limited_by"], known["limited_by"]), (["thermal_unknown"], []))
        self.assertEqual(self.errors(), [("decide", "thermal_unreadable")])
        self.assertIn("temperature unreadable", err)


if __name__ == "__main__":
    unittest.main()
