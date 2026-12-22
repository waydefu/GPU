#!/usr/bin/env python3
"""Frozen tests 1-11 of slice G (docs/F8-ROUTE-DESIGN-20261210.md, section 11) and the kill loop of its acceptance.

Everything happens in a temporary root (F8_DEPLOY_ROOT) with a throwaway clone. Real: f8-deploy, install-f8-route.sh, the
f8-route CLI, install-wiring.py. Stubs that record their calls: claude, f8-heavy, f8-ship, f8-rules and the installers of the
two plugins and of redline. F8_DEPLOY_PY points the suite at another copy of f8-deploy (to prove the red cases go red).
Frozen test 7 (f8-ship writes the owed row) is in core-src/git-hooks/test_f8_ship.py (test_deploy_owed_*); frozen test 9
(`params-diff --safe`) is test_params_diff_safe in scripts/test_f8_route.py.
"""
import datetime
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
TOOL = os.environ.get("F8_DEPLOY_PY") or os.path.join(HERE, "f8-deploy")
HOOKS = "core-src/claude-hooks"
HANDOFF = "f8-handoff-check.py"
RECORD = "f8-review-record.py"
MOD = "core-src/claude-mods/f8-route"
SKILLS_A, SKILLS_B = "a" * 40, "b" * 40

PLUGIN_STUB = textwrap.dedent('''
    import json, os, shutil, sys
    name, sha, src, on = sys.argv[1:5]          # sha "-": uninstall; on: 1, 0 or keep
    home, market = os.environ["HOME"], name.split("@")[1]
    def load(p):
        return json.load(open(p))
    def save(p, v):
        with open(p, "w") as f:
            json.dump(v, f, indent=2); f.write("\\n")
    s, i = home + "/.claude/settings.json", home + "/.claude/plugins/installed_plugins.json"
    settings, installed = load(s), load(i)
    pins = settings.setdefault("extraKnownMarketplaces", {})
    if sha == "-":
        for d in (pins, ):
            d.pop(market, None)
        settings.setdefault("enabledPlugins", {}).pop(name, None); installed["plugins"].pop(name, None)
        save(s, settings); save(i, installed); sys.exit()
    if sha:
        pins[market] = {"source": {"source": "github", "repo": "x/y", "ref": sha}}
        save(s, settings)                        # the pin moves before the plugin: what a real installer does
        if os.environ.get("HALF") == name:
            sys.exit(int(os.environ.get("HALF_RC", "9")))
        cache = f"{home}/.claude/plugins/cache/{market}/{name.split('@')[0]}/{sha[:12]}"
        shutil.copytree(src, cache, dirs_exist_ok=True)
        installed["plugins"][name] = [{"version": sha[:12], "gitCommitSha": sha}]
        save(i, installed)
    if on != "keep":
        settings.setdefault("enabledPlugins", {})[name] = on == "1"
        save(s, settings)
''')
CALL = 'echo "%s $*" >>"$CALLS"\n'
SKILLS_INSTALLER = "#!/bin/bash\nset -e\n" + CALL % "agent-skills" + \
    'mkdir -p "$TMPDIR/skills"; echo "$2" >"$TMPDIR/skills/router.mjs"\n' \
    'python3 "$STUBS/plugin.py" agent-skills@waydefu-agent-skills "$2" "$TMPDIR/skills" keep\n' \
    '[ "$FAIL" != agent-skills ]\n'
MOD_INSTALLER = "#!/bin/bash\nset -e\n" + CALL % "mod" + \
    'top=$(cd "$(dirname "$0")/../.." && pwd)\np="python3 $STUBS/plugin.py f8-route@waydefu-gpu"\n' \
    'case $1 in --commit) mkdir -p "$TMPDIR/mod"; rm -rf "$TMPDIR/mod"; mkdir "$TMPDIR/mod"\n' \
    '  git -C "$top" archive "$2" core-src/claude-mods/f8-route | tar -x -C "$TMPDIR/mod"\n' \
    '  $p "$2" "$TMPDIR/mod/core-src/claude-mods/f8-route" 1 ;;\n' \
    ' --off) $p "" "" 0 ;; --uninstall) $p - "" keep ;; esac\n[ "$FAIL" != f8-route-mod ]\n'
REDLINE_INSTALLER = "#!/bin/bash\nset -e\n" + CALL % "redline" + \
    'd=$(cd "$(dirname "$0")" && pwd); h=$HOME/.claude/hooks\ncp "$d/../f8-redline.py" "$h/f8-redline.py"\n' \
    '[ -z "$DAEMON" ] || (sleep 20 </dev/null >/dev/null 2>&1 &)\n[ "$HALF" != redline ]\n(echo BIN; cat "$d/src/main.rs") >"$h/bin/f8-redline"\n' \
    'install -m 755 "$d/../f8-allow" "$HOME/.local/bin/f8-allow"\n[ "$FAIL" != redline ]\n'
BIN = {"claude": '#!/bin/bash\n' + CALL % "claude" + '[ "$1" != --version ] || echo "${ENGINE:-2.1.337} (Claude Code)"\n[ "$2" != validate ] || [ -z "$EDIT" ] || echo mine >"$EDIT"\n',
       "f8-heavy": '#!/bin/bash\n[ -z "$BUSY" ] || exit 75\nexec "$@"\n',
       "f8-ship": '#!/bin/bash\n[ -z "$REVIEW_OWED" ] || { echo "review of x is pending"; exit 7; }\n',
       # as slice D will have it: the check asks f8-deploy, while apply still runs
       "f8-rules": '#!/bin/bash\n' + CALL % "f8-rules" + 'HOME=/root "$PYTHON" "$TOOL" status --json >"$TMPDIR/seen.json"; echo $? >"$TMPDIR/seen.rc"\n[ -z "$RED_RULES" ]\n'}
KILLER = textwrap.dedent('''
    import importlib.machinery, importlib.util, os, signal, sys
    target, n = int(os.environ["KILL_AT"]), 0
    loader = importlib.machinery.SourceFileLoader("f8_deploy", os.environ["TOOL"])
    M = importlib.util.module_from_spec(importlib.util.spec_from_loader("f8_deploy", loader))
    loader.exec_module(M)
    def after(f):
        def g(*a, **k):
            global n
            r = f(*a, **k)
            n += 1
            if n == target:
                os.kill(os.getpid(), signal.SIGKILL)
            return r
        return g
    for name in ("write", "journal", "call", "copy_files"):
        setattr(M, name, after(getattr(M, name)))
    M.os.unlink = after(M.os.unlink)
    rc = M.main(sys.argv[1:])
    print("steps", n)
    sys.exit(rc)
''')


def put(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(data if isinstance(data, str) else json.dumps(data, indent=2) + "\n")
    os.chmod(path, mode)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class Deploy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # f8-deploy writes its state files private (0600). The fixture files must start that way too, on a CI runner as on the
        # device, or a tree compared after a rewrite differs in nothing but the mode the runner's umask gave them.
        cls.addClassCleanup(os.umask, os.umask(0o077))
        cls.tmp = tempfile.TemporaryDirectory(prefix="f8-deploy-test-")
        t = cls.t = os.path.realpath(cls.tmp.name)
        cls.root, cls.home, cls.clone = t + "/root-prefix", t + "/root-prefix/root", t + "/clone"
        cls.state = cls.home + "/.local/state/f8-deploy"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "F8_", "XDG_", "CLAUDE"))}
        cls.env = dict(env, HOME="/root", PATH=t + "/bin:" + env["PATH"], TMPDIR=t + "/tmp", STUBS=t + "/stubs", CALLS=t + "/calls",
                       F8_DEPLOY_ROOT=cls.root, F8_DEPLOY_CLONE=cls.clone, F8_DEPLOY_SKILLS_CLONE=t + "/none", TOOL=TOOL, PYTHON=sys.executable,
                       GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
        os.mkdir(t + "/tmp")
        put(t + "/stubs/plugin.py", PLUGIN_STUB)
        put(t + "/stubs/killer.py", KILLER)
        for name, text in BIN.items():
            put(f"{t}/bin/{name}", text, 0o755)
        cls.make_clone()
        cls.make_home()
        cls.save("fresh")
        # The machine as it usually is when a test starts: release A deployed, B merged and owed.
        cls.cls_run("apply", cls.A)
        row = {"ts": "t", "repo": "github.com/waydefu/GPU", "merge_sha": cls.B, "artefacts": ["f8-route"]}
        later = {"ts": "t", "repo": "github.com/waydefu/GPU", "merge_sha": "e" * 40, "artefacts": ["redline"]}
        with open(cls.state + "/owed.jsonl", "w") as fh:
            fh.write(json.dumps(row) + "\n" + json.dumps(later) + "\n")
        cls.save("A")
        cls.tree_a = cls.tree()
        cls.cls_run("apply", cls.B)
        cls.tree_b = cls.tree()
        cls.save("B")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def git(cls, *args):
        who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *who, *args], cwd=cls.clone, env=cls.env, check=True, capture_output=True, text=True).stdout.strip()

    @classmethod
    def commit(cls, files):
        for name, (data, mode) in files.items():
            put(f"{cls.clone}/{name}", data, mode)
        cls.git("add", "-A")
        cls.git("commit", "-q", "-m", "c")
        return cls.git("rev-parse", "HEAD")

    @classmethod
    def release(cls, **kw):
        rel = json.loads(read(HERE + "/release.json"))
        rel.update(kw)
        return rel

    @classmethod
    def make_clone(cls):
        os.mkdir(cls.clone)
        cls.git("init", "-q", "-b", "main")
        files = {n: (read(f"{REPO}/{n}"), 0o755) for n in (
            "scripts/f8_route.py", "scripts/f8_dispatch.py", "scripts/f8_dispatch_params.json", "core-src/f8-tools/install-f8-route.sh",
            HOOKS + "/install-wiring.py", HOOKS + "/claude-settings-hooks.json", HOOKS + "/rtk-pipeline.toml")}
        for n in ("f8-resource-sample.sh", "f8-notify.py", "f8-redline-client", "f8-redline.py", "f8-allow", "f8-redline-rs/src/main.rs", RECORD):
            files[f"{HOOKS}/{n}"] = (f"{n} A\n", 0o755)
        files[HOOKS + "/f8-redline-rs/install.sh"] = (REDLINE_INSTALLER, 0o755)
        files["core-src/claude-mods/install-claude.sh"] = (MOD_INSTALLER, 0o755)
        # Commit A is a release from before the hand-off check: its installer, manifest and release file do not name it, so
        # every apply of B in these tests installs a hook file the machine never had, and every rollback must remove it. It has
        # the review recorder in the repository but does not install it: that was done by hand until 2026-12-22.
        wiring = older = files[HOOKS + "/install-wiring.py"][0]
        for n in (HANDOFF, RECORD):
            line = f'         ("{n}", f"{{HOOKS}}/{n}", 0o700),\n'
            assert older.count(line) == 1
            older = older.replace(line, "")
        files[HOOKS + "/install-wiring.py"] = (older, 0o755)
        old = json.loads(files[HOOKS + "/claude-settings-hooks.json"][0])
        old["SubagentStop"] = [g for g in old["SubagentStop"] if HANDOFF not in json.dumps(g)]
        files[HOOKS + "/claude-settings-hooks.json"] = (old, 0o644)
        cls.manifest_a = old
        cls.agents = {f"f8-{n}": f"agent {n}\n" for n in ("analyst", "implementer", "reviewer", "scout", "visual-qa")}
        for n, text in cls.agents.items():
            files[f"docs/local-context/subagent/agent-{n}.md"] = (text, 0o644)
            files[f"core-src/claude-agents/{n}.md"] = (text, 0o644)  # repository-owned since 2026-12-10 (design 14.5)
        bases = {n: hashlib.sha256(text.encode()).hexdigest() for n, text in cls.agents.items() if n not in ("f8-reviewer", "f8-analyst")}
        files[MOD + "/agents/variants.json"] = ({"bases": bases}, 0o644)
        files[MOD + "/hooks/register.ts"] = ("mod A\n", 0o644)
        files[".claude-plugin/marketplace.json"] = ("{}\n", 0o644)
        for n in ("scripts/test_f8_route.py", "core-src/claude-mods/test_f8_route_mod_static.py"):
            files[n] = ("import os, sys\nsys.exit(os.environ.get('STAGING_RED') == os.path.basename(__file__))\n", 0o644)
        for n in ("core-src/f8-tools/local-bin/f8-rules", "core-src/f8-tools/local-bin/f8-heavy", "core-src/git-hooks/f8-ship",
                  "core-src/f8-tools/f8-deploy"):
            files[n] = (f"#!/bin/sh\n# {n} A\n", 0o755)
        before = cls.release(agent_skills_commit=SKILLS_A)
        art = next(a for a in before["artefacts"] if a["id"] == "wiring")
        for n in (HANDOFF, RECORD):
            art["src"].remove(f"{HOOKS}/{n}")
            del art["files"]["~/.claude/hooks/" + n]
        files["core-src/f8-tools/release.json"] = (before, 0o644)
        files["core-src/f8-tools/agent-skills.commit"] = (SKILLS_A + "\n", 0o644)
        cls.A = cls.commit(files)
        params = read(REPO + "/scripts/f8_dispatch_params.json")
        manifest = json.loads(read(f"{REPO}/{HOOKS}/claude-settings-hooks.json"))
        manifest["PreToolUse"][0]["hooks"][0]["timeout"] += 1
        cls.B = cls.commit({
            "scripts/f8_dispatch_params.json": (params.rstrip()[:-1].rstrip() + ',\n  "_note": "B"\n}\n', 0o755),
            HOOKS + "/claude-settings-hooks.json": (manifest, 0o644),
            HOOKS + "/install-wiring.py": (wiring, 0o755), f"{HOOKS}/{HANDOFF}": (HANDOFF + " B\n", 0o755),
            f"{HOOKS}/{RECORD}": (RECORD + " B\n", 0o755),
            HOOKS + "/f8-notify.py": ("f8-notify.py B\n", 0o755), HOOKS + "/f8-redline-rs/src/main.rs": ("main.rs B\n", 0o755),
            MOD + "/hooks/register.ts": ("mod B\n", 0o644), "core-src/f8-tools/f8-deploy": ("#!/bin/sh\n# B\n", 0o755),
            "core-src/f8-tools/release.json": (cls.release(agent_skills_commit=SKILLS_B), 0o644),
            "core-src/f8-tools/agent-skills.commit": (SKILLS_B + "\n", 0o644)})
        cls.git("update-ref", "refs/remotes/origin/main", cls.B)

    @classmethod
    def make_home(cls):
        """The machine before any deployment: live hooks, the agent-skills plugin, tools whose installed copy is the original."""
        h = cls.home
        manifest = json.loads(read(f"{REPO}/{HOOKS}/claude-settings-hooks.json"))
        put(h + "/.claude/settings.json", {"env": {"KEEP": "1"}, "hooks": {"Stop": []}, "enabledPlugins": {"agent-skills@waydefu-agent-skills": True},
                                           "extraKnownMarketplaces": {}, "language": "x"}, 0o600)
        put(h + "/.claude/plugins/installed_plugins.json", {"version": 2, "plugins": {}})
        for path in re.findall(r"/root/[\w./-]+", json.dumps(manifest)):
            put(cls.root + path, "old\n", 0o755)
        os.unlink(f"{h}/.claude/hooks/{HANDOFF}")  # no machine had it before B
        for n in ("f8-redline.py", "f8-redline-client"):  # bytes the clone knows: not a local edit
            put(f"{h}/.claude/hooks/{'bin/' if 'client' in n else ''}{n}", f"{n} A\n", 0o700)
        for n in ("f8-resource-sample.sh", "f8-notify.py", RECORD):
            put(f"{h}/.claude/hooks/{n}", f"{n} A\n", 0o700)
        for n, text in cls.agents.items():
            put(f"{h}/.claude/agents/{n}.md", text, 0o600)
        for n in ("f8-rules", "f8-heavy", "f8-ship"):
            put(f"{h}/.local/bin/{n}", "edited here\n", 0o755)
        put(h + "/.local/share/agent-skills/.pinned-commit", "c" * 40 + "\n")
        put(h + "/.local/state/agent-skills/install-claude.sh", SKILLS_INSTALLER, 0o700)
        first = dict(cls.env, HOME=h)
        subprocess.run(["bash", h + "/.local/state/agent-skills/install-claude.sh", "--ref", "d" * 40], env=first, check=True)

    @classmethod
    def save(cls, name):
        shutil.rmtree(f"{cls.t}/saved-{name}", ignore_errors=True)
        shutil.copytree(cls.root, f"{cls.t}/saved-{name}", symlinks=True)

    @classmethod
    def load(cls, name):
        shutil.rmtree(cls.root)
        shutil.copytree(f"{cls.t}/saved-{name}", cls.root, symlinks=True)

    @classmethod
    def cls_run(cls, *args, want=0, **extra):
        p = subprocess.run([sys.executable, TOOL, *args], env=dict(cls.env, **extra), capture_output=True, text=True)
        if want is not None and p.returncode != want:
            raise AssertionError(f"f8-deploy {' '.join(args)}: exit {p.returncode}, expected {want}\n{p.stdout}\n{p.stderr}")
        return p

    @classmethod
    def tree(cls, everything=False):
        """{path: content and mode} of the machine. Left out: what a rollback may leave behind because nothing points at it."""
        out, spare = {}, (cls.A[:12], cls.B[:12], SKILLS_A[:12], SKILLS_B[:12])
        for base, _, names in os.walk(cls.root):
            for n in names + [d for d in _ if os.path.islink(os.path.join(base, d))]:
                path = os.path.join(base, n)
                rel = os.path.relpath(path, cls.home)
                st = os.lstat(path)
                with open(path, "rb") if not stat.S_ISLNK(st.st_mode) else open(os.devnull, "rb") as fh:
                    data = fh.read() if not stat.S_ISLNK(st.st_mode) else os.readlink(path).encode()
                if not everything:
                    if rel.startswith((".local/state/f8-deploy/backup/", ".local/state/f8-deploy/journal")) or ".pre-wiring-" in rel:
                        continue
                    if rel.startswith((".local/share/f8-route/releases/", ".claude/plugins/cache/")) and any(f"/{v}/" in rel for v in spare):
                        continue
                    if n in ("DEPLOYED.json", "DEPLOYED.prev.json"):
                        data = re.sub(rb'"(run|ts)": [^,]*,', b"", data)
                    elif n.endswith(".json") and rel.startswith(".claude/"):  # key order is not content
                        data = json.dumps(json.loads(data), sort_keys=True).encode()
                out[rel] = (hashlib.sha256(data).hexdigest(), oct(st.st_mode))
        return out

    def same(self, got, want):
        self.assertEqual({k: (got.get(k), want.get(k)) for k in set(got) | set(want) if got.get(k) != want.get(k)}, {})

    def setUp(self):
        self.load("A")
        put(self.t + "/calls", "")

    def f8(self, *args, want=0, **extra):
        return self.cls_run(*args, want=want, **extra)

    def calls(self):
        return read(self.t + "/calls").splitlines()

    def installers(self):
        return [c.split()[0] for c in self.calls() if c.split()[0] in ("agent-skills", "mod", "redline")]

    def status(self, want=1):
        return json.loads(self.f8("status", "--json", want=want).stdout)

    def deployed(self):
        return json.loads(read(self.state + "/DEPLOYED.json"))

    def current(self):
        return os.readlink(self.home + "/.local/share/f8-route/current")

    def decide(self, schema):
        req = {"schema": schema, "session": "s", "tool_use_id": "t", "type": "f8-scout", "description": "find: x", "prompt": "Goal: p\nOutput: p", "model": None,
               "running": [], "pending": []}
        put(self.t + "/meminfo", "MemAvailable: 8000000 kB\n")  # the machine's memory and queue must not decide this
        os.makedirs(self.t + "/thermal", exist_ok=True)
        env = dict(self.env, HOME=self.home, F8_LEDGER_DIR=self.t + "/ledger", F8_STATE_DIR=self.t + "/route-state", F8_MEMINFO=self.t + "/meminfo",
                   F8_HEAVY_LOCK=self.t + "/heavy.lock", F8_THERMAL_DIR=self.t + "/thermal")
        return subprocess.run([self.home + "/.local/bin/f8-route", "decide"], env=env, input=json.dumps(req), capture_output=True, text=True).returncode

    def refused(self, *args, code=3, says="", **extra):
        """Exit code, message, and not one byte of the root changed."""
        before = self.tree(everything=True)
        p = self.f8(*args, want=code, **extra)
        self.assertIn(says, p.stderr)
        self.same(self.tree(everything=True), before)
        self.assertEqual(self.installers(), [])
        self.assertEqual([x for x in os.listdir(self.t + "/tmp") if x.startswith("f8-deploy-stage-")], [])
        return p

    # ---- frozen tests
    def test_01_clean_set_is_in_step(self):
        self.load("B")
        os.unlink(self.state + "/owed.jsonl")
        s = self.status(want=0)
        self.assertEqual((s["ok"], s["owed"], s["behind"], s["edits"], s["interrupted"], s["deployed"]), (True, [], [], [], None, self.B))
        self.assertIn("in step", self.f8("status").stdout)

    def test_01b_status_changes_nothing_and_names_what_is_behind(self):
        before = self.tree(everything=True)
        s = self.status()
        self.same(self.tree(everything=True), before)
        self.assertEqual(s["behind"], ["agent-skills", "f8-route", "f8-route-mod", "redline", "wiring", "f8-deploy"])
        self.assertEqual([r["merge_sha"] for r in s["owed"]], [self.B, "e" * 40])
        self.load("fresh")
        before = self.tree(everything=True)
        out = self.f8("status", want=1).stdout
        self.same(self.tree(everything=True), before)
        self.assertIn("deployed: nothing by f8-deploy yet", out)
        self.assertIn("local, never written: live-tools: differs: ~/.local/bin/f8-rules", out)

    def test_01c_red_a_commit_that_cannot_be_compared_is_not_in_step(self):
        """The deployed commit is gone from the clone: text and --json say so, with exit 2, and nothing reads as "behind nothing"."""
        self.load("B")
        os.unlink(self.state + "/owed.jsonl")  # nothing else is wrong: the comparison alone must decide
        self.status(want=0)
        put(self.state + "/DEPLOYED.json", dict(self.deployed(), commit="e" * 40))
        p = self.f8("status", "--json", want=2)
        s = json.loads(p.stdout)
        self.assertEqual((s["ok"], s["behind"]), (False, None))
        for said in (s["uncomparable"], p.stderr):
            self.assertIn("git cannot compare the deployed commit " + "e" * 12, said)
        out = self.f8("status", want=2).stdout
        self.assertIn("behind origin/main: UNKNOWN: git cannot compare", out)
        self.assertTrue(out.endswith("cannot compare\n"), out)
        self.assertNotIn("in step", out)

    def test_02_stale_variant_is_named(self):
        self.load("B")
        os.unlink(self.state + "/owed.jsonl")
        self.assertEqual(self.status(want=0)["stale_variants"], [])
        put(self.home + "/.claude/agents/f8-scout.md", "changed after the deployment\n")
        self.assertEqual(self.status()["stale_variants"], ["f8-scout"])
        self.assertIn("STALE VARIANT: the agent file f8-scout.md", self.f8("status", want=1).stdout)
        variants = f"{self.home}/.claude/plugins/cache/waydefu-gpu/f8-route/{self.B[:12]}/agents/variants.json"
        p = subprocess.run([self.home + "/.local/bin/f8-route", "status-line", "--json", "--variants", variants], env=dict(self.env, HOME=self.home),
                           capture_output=True, text=True)
        self.assertEqual(json.loads(p.stdout)["stale_bases"], ["f8-scout"])

    def test_03_mixed_versions(self):
        """New CLI with the old mod, and the other way round; slice A test 31 and slice B test 4 show both ends in full."""
        self.load("B")
        self.assertEqual([self.decide(1), self.decide(2), self.decide(3)], [0, 0, 2])
        seen = json.loads(read(self.t + "/tmp/seen.json"))  # f8-rules check inside apply: running, not drift
        self.assertEqual((seen["in_progress"], seen["running"]["step"], read(self.t + "/tmp/seen.rc")), (True, "f8-rules check", "4\n"))

    def test_04_interrupted_update(self):
        """RED: step 3 fails half way; the earlier steps stand and work; apply finishes, rollback restores."""
        p = self.f8("apply", self.B, want=1, HALF="f8-route@waydefu-gpu")
        self.assertIn("step f8-route-mod failed: its installer exited 9", p.stderr)
        s = self.status()
        self.assertEqual((s["interrupted"]["step"], s["interrupted"]["commit"], s["deployed"]), ("f8-route-mod", self.B, self.A))
        self.assertIn("INTERRUPTED: apply of " + self.B[:12] + " at step f8-route-mod", self.f8("status", want=1).stdout)
        self.assertEqual(self.current(), "releases/" + self.B[:12])
        self.assertEqual(self.decide(1), 0)
        self.assertIn("was interrupted", self.f8("apply", self.A, want=3).stderr)
        self.save("broken")
        put(self.t + "/calls", "")
        self.f8("apply", self.B)
        self.assertEqual(self.installers(), ["mod", "redline"])  # what was done is not done again
        self.same(self.tree(), self.tree_b)
        self.load("broken")
        self.f8("rollback")
        self.same(self.tree(), self.tree_a)
        self.assertEqual(self.current(), "releases/" + self.A[:12])
        self.assertIsNone(self.status()["interrupted"])

    def test_05_local_edits(self):
        """RED: nothing overwrites a file somebody changed here, unless it is named."""
        for step, path, data in (("wiring", "/.claude/hooks/f8-notify.py", "mine\n"), ("f8-route", f"/.local/share/f8-route/releases/{self.A[:12]}/f8_route.py", "mine\n"),
                                 ("redline", "/.claude/hooks/bin/f8-redline", "mine\n")):
            with self.subTest(step=step):
                self.load("A")
                put(self.t + "/calls", "")
                put(self.home + path, data, 0o755)
                self.assertEqual([i for i, _ in self.status()["edits"]], [step])
                p = self.refused("apply", self.B, says="--discard-local " + step)
                if step != "redline":
                    self.assertIn("| diff - " + self.home, p.stderr)
                self.refused("apply", self.B, "--discard-local", "f8-deploy", says="changed on this machine")
                self.f8("apply", self.B, "--discard-local", step)
                self.same(self.tree(), self.tree_b)
                self.assertIn(step + " ~/", [json.loads(x) for x in read(self.state + "/journal.jsonl").splitlines() if '"apply"' in x][-1]["discard"][0])
                put(self.home + path.replace(self.A[:12], self.B[:12]), "mine again\n", 0o755)  # rollback asks the same question
                put(self.t + "/calls", "")
                self.refused("rollback", says="--discard-local " + step)
        self.load("A")
        settings = json.loads(read(self.home + "/.claude/settings.json"))
        settings["hooks"]["Stop"] = []
        put(self.home + "/.claude/settings.json", settings, 0o600)
        put(self.t + "/calls", "")
        self.refused("apply", self.B, says="wiring: ~/.claude/settings.json#hooks")

    def test_05c_edit_while_the_staging_tests_run(self):
        path = self.home + "/.claude/hooks/f8-notify.py"
        self.assertIn("--discard-local wiring", self.f8("apply", self.B, want=3, EDIT=path).stderr)
        self.assertEqual((read(path), self.installers(), self.deployed()["commit"]), ("mine\n", [], self.A))

    def test_05b_first_deployment_spares_uncommitted_bytes(self):
        self.load("fresh")
        put(self.home + "/.claude/hooks/f8-redline.py", "never committed\n", 0o700)
        self.refused("apply", self.A, says="--discard-local redline")

    def test_06_rollback_after_a_complete_apply(self):
        was = self.deployed()
        self.f8("apply", self.B)
        self.same(self.tree(), self.tree_b)
        self.assertEqual(json.loads(read(self.state + "/DEPLOYED.prev.json")), was)
        self.assertEqual([json.loads(x)["merge_sha"] for x in read(self.state + "/owed.jsonl").splitlines()], ["e" * 40])  # not in B: still owed
        settings = json.loads(read(self.home + "/.claude/settings.json"))
        settings["permissions"] = {"allow": ["x"]}                  # set by the user after the deployment: not ours to undo
        put(self.home + "/.claude/settings.json", settings, 0o600)
        for left in ("/.claude/settings.json.new", "/.claude/hooks/f8-redline.py.new"):  # a killed write leaves these, also next to a file the rollback need not touch
            put(self.home + left, "half\n")
        self.f8("rollback")
        self.assertFalse(any(os.path.exists(self.home + left) for left in ("/.claude/settings.json.new", "/.claude/hooks/f8-redline.py.new")))
        settings = json.loads(read(self.home + "/.claude/settings.json"))
        self.assertEqual(settings["hooks"], self.manifest_a)  # A's hooks are back
        self.assertEqual(settings.pop("permissions"), {"allow": ["x"]})
        put(self.home + "/.claude/settings.json", settings, 0o600)
        self.same(self.tree(), self.tree_a)
        self.assertEqual((self.deployed(), self.current()), (was, "releases/" + self.A[:12]))
        self.assertEqual(len(read(self.state + "/owed.jsonl").splitlines()), 2)
        put(self.t + "/calls", "")
        self.refused("rollback", says="already rolled back")

    def test_06b_rollback_of_the_first_deployment(self):
        self.load("fresh")
        was = self.tree()
        self.f8("apply", self.A)
        self.f8("rollback")
        self.same(self.tree(), was)
        self.assertFalse(os.path.lexists(self.home + "/.local/bin/f8-route"))

    def test_08_refusals_change_nothing(self):
        self.git("checkout", "-q", "-B", "side", self.B)
        stray = self.commit({"x": ("not on main\n", 0o644)})
        future = self.commit({"core-src/f8-tools/release.json": (self.release(agent_skills_commit=SKILLS_B, min_engine="9.0.0"), 0o644)})
        bad = self.commit({"core-src/f8-tools/release.json": (self.release(release_schema=2), 0o644)})
        gone = self.release(agent_skills_commit=SKILLS_B)
        gone["artefacts"][1]["files"]["~/.local/bin/zz"] = "scripts/zz"
        hole = self.commit({"core-src/f8-tools/release.json": (gone, 0o644)})
        self.refused("apply", stray, says="is not on origin/main")
        self.refused("apply", "HEAD", code=2, says="by its hash")
        self.refused("apply", self.B, says="a review is owed", REVIEW_OWED="1")
        for name in ("test_f8_route.py", "test_f8_route_mod_static.py"):
            self.refused("apply", self.B, says=name, STAGING_RED=name)
        self.refused("apply", self.B, code=75, says="retry later", BUSY="1")
        self.refused("apply", self.B, says="needs Claude Code 2.1.335", ENGINE="2.1.334")
        self.git("update-ref", "refs/remotes/origin/main", hole)
        try:
            self.refused("apply", future, says="needs Claude Code 9.0.0")
            self.refused("apply", bad, code=2, says="release_schema")
            self.refused("apply", hole, says="does not hold scripts/zz")
        finally:
            self.git("update-ref", "refs/remotes/origin/main", self.B)

    def test_10_prune_only_when_asked(self):
        cache = self.home + "/.claude/plugins/cache/waydefu-agent-skills/agent-skills/"
        for v in ("1" * 12, "2" * 12):
            put(f"{cache}{v}/x", "old\n")
        with open(f"/proc/{os.getpid()}/stat") as fh:
            mine = fh.read().rpartition(")")[2].split()[19]
        put(f"{cache}{'1' * 12}/.in_use/{os.getpid()}", {"pid": os.getpid(), "procStart": mine})   # a running session
        put(f"{cache}{'2' * 12}/.in_use/1", {"pid": 4194304, "procStart": "1"})                    # one that ended
        self.f8("apply", self.B)
        self.assertEqual(len(os.listdir(cache)), 5)                  # the two above, d (before any deployment), A and B
        self.assertEqual(self.status()["cache"]["agent-skills@waydefu-agent-skills"]["versions"], 5)
        self.f8("apply", self.B, "--prune")
        self.assertEqual(sorted(os.listdir(cache)), ["1" * 12, SKILLS_A[:12], SKILLS_B[:12]])
        self.f8("rollback")
        self.same({k: v for k, v in self.tree().items() if "/111111111111/" not in k}, {k: v for k, v in self.tree_a.items() if "/dddddddddddd/" not in k})

    def test_11_local_artefacts_are_never_written(self):
        """RED: with every option, and also when a later release turns an artefact it used to write into a local one."""
        rel = self.release(agent_skills_commit=SKILLS_B)
        for a in rel["artefacts"]:
            if a["id"] in ("redline", "f8-deploy"):
                a["direction"] = "local"
        self.git("checkout", "-q", "-B", "local", self.B)
        new = self.commit({"core-src/f8-tools/release.json": (rel, 0o644), HOOKS + "/f8-redline.py": ("f8-redline.py C\n", 0o755),
                           "docs/local-context/subagent/agent-f8-scout.md": ("C\n", 0o644)})
        self.git("update-ref", "refs/remotes/origin/main", new)
        keep = [".claude/agents/", ".claude/hooks/f8-redline.py", ".claude/hooks/bin/f8-redline", ".local/bin/f8-allow", ".local/bin/f8-deploy",
                ".local/bin/f8-rules", ".local/bin/f8-heavy", ".local/bin/f8-ship", ".local/share/agent-skills/"]
        def local():
            return {k: v for k, v in self.tree(everything=True).items() if k.startswith(tuple(keep)) and "redline-client" not in k}
        try:
            before = local()
            self.assertGreater(len(before), 10)
            for i in ("redline", "live-tools", "shared-export", "rules"):
                self.refused("apply", new, "--discard-local", i, code=2, says="not an artefact f8-deploy writes")
            self.f8("apply", new, "--prune", "--discard-local", "wiring")
            self.assertEqual(self.installers(), ["agent-skills", "mod"])
            self.same(local(), before)
            self.f8("rollback")
            self.same(local(), before)
        finally:
            self.git("update-ref", "refs/remotes/origin/main", self.B)

    # ---- acceptance: interruptions
    def test_12_every_installer_can_fail(self):
        for step in ("agent-skills", "f8-route-mod", "redline"):
            for how in ({"FAIL": step}, {"HALF": {"agent-skills": "agent-skills@waydefu-agent-skills", "f8-route-mod": "f8-route@waydefu-gpu"}.get(step, step)}):
                with self.subTest(step=step, how=how):
                    self.load("A")
                    self.assertIn(f"step {step} failed", self.f8("apply", self.B, want=1, **how).stderr)
                    self.assertEqual(self.status()["interrupted"]["step"], step)
                    self.save("broken")
                    self.f8("apply", self.B)
                    self.same(self.tree(), self.tree_b)
                    self.load("broken")
                    self.f8("rollback")
                    self.same(self.tree(), self.tree_a)
        self.load("A")                                               # an installer that claims success is not believed
        self.assertIn("these are not what the commit holds: plugin:f8-route@waydefu-gpu",
                      self.f8("apply", self.B, want=1, HALF="f8-route@waydefu-gpu", HALF_RC="0").stderr)
        self.f8("rollback")
        self.same(self.tree(), self.tree_a)
        self.assertIn("f8-rules check", self.f8("apply", self.B, want=1, RED_RULES="1").stderr)
        self.f8("apply", self.B)
        self.same(self.tree(), self.tree_b)

    def killed(self, at, *args):
        p = subprocess.run([sys.executable, self.t + "/stubs/killer.py", *args], env=dict(self.env, KILL_AT=str(at)), capture_output=True, text=True)
        if at:
            self.assertEqual(p.returncode, -9, p.stdout + p.stderr)
            left = os.path.exists(self.state + "/installer.json") and json.loads(read(self.state + "/installer.json"))["pid"]
            for _ in range(600):  # killed while an installer ran: it runs on, and the next run waits for it; so does the test
                try:
                    with open(f"/proc/{left}/stat") as fh:
                        if fh.read().rpartition(")")[2].split()[0] == "Z":
                            break
                except (OSError, TypeError):
                    break
                time.sleep(0.05)
        else:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            return int(p.stdout.split("steps ")[1])

    def test_13_kill_apply_at_every_boundary(self):
        """After each write, journal row and installer: apply again ends in B; rollback instead ends in A."""
        total = self.killed(0, "apply", self.B)
        self.assertGreater(total, 30)
        stride = int(os.environ.get("F8_DEPLOY_KILL_STRIDE", "1"))
        started = 0
        for at in range(1, total, stride):
            with self.subTest(at=at):
                self.load("A")
                self.killed(at, "apply", self.B)
                self.assertEqual(self.decide(1), 0)                  # every intermediate state dispatches
                s = self.status()
                begun = bool(s["interrupted"]) or s["deployed"] == self.B
                started += begun
                self.save("killed")
                self.f8("apply", self.B)
                self.same(self.tree(), self.tree_b)
                self.load("killed")
                if begun:                                            # before the first journal row nothing has changed yet
                    self.f8("rollback")
                self.same(self.tree(), self.tree_a)
        if stride == 1:
            self.assertGreater(started, 25)
        self.assertEqual(self.git("worktree", "list").count("\n"), 0)

    def test_14_kill_rollback_at_every_boundary(self):
        self.load("B")
        total = self.killed(0, "rollback")
        self.same(self.tree(), self.tree_a)
        stride = int(os.environ.get("F8_DEPLOY_KILL_STRIDE", "1"))
        for at in range(1, total, stride):
            with self.subTest(at=at):
                self.load("B")
                self.killed(at, "rollback")
                self.assertEqual(self.status()["interrupted"]["op"], "rollback")
                self.save("killed")
                self.f8("rollback")
                self.same(self.tree(), self.tree_a)
                self.load("killed")
                self.f8("apply", self.B)                             # changing one's mind half way is allowed too
                self.same(self.tree(), self.tree_b)

    def test_15_one_at_a_time(self):
        import fcntl
        fd = os.open(self.home, os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            self.refused("apply", self.B, says="still running")
            self.refused("rollback", says="still running")
            self.assertTrue(self.status(want=4)["in_progress"])
        finally:
            os.close(fd)

    def test_15b_a_leftover_installer_child_blocks_nothing(self):
        """An installer that leaves a process behind: the next run is not refused, status shows no run in progress."""
        self.f8("apply", self.B, DAEMON="1")
        self.assertFalse(self.status(want=1)["in_progress"])
        self.f8("rollback")
        self.same(self.tree(), self.tree_a)

    def test_15c_an_installer_of_a_killed_run_still_running(self):
        """f8-deploy killed while its installer runs: the next apply waits for that installer, status names it."""
        p = subprocess.Popen(["sleep", "30"])
        try:
            with open(f"/proc/{p.pid}/stat") as fh:
                start = fh.read().rpartition(")")[2].split()[19]
            put(self.state + "/installer.json", {"pid": p.pid, "start": start, "cmd": ["bash", "x"]})
            self.refused("apply", self.B, says=f"still running (pid {p.pid})")
            self.refused("rollback", says=f"still running (pid {p.pid})")
            self.assertEqual(self.status()["installer_running"], p.pid)
        finally:
            p.kill()
            p.wait()
        self.f8("apply", self.B)
        self.assertFalse(os.path.exists(self.state + "/installer.json"))
        # RED: a record without a start time, of a process that is gone, blocks nothing
        put(self.state + "/installer.json", {"pid": p.pid, "start": None, "cmd": ["bash", "x"]})
        self.assertIsNone(self.status()["installer_running"])
        self.f8("apply", self.B)

    def test_15d_red_a_merge_without_its_commit_is_cleared_by_the_next_fetch(self):
        """f8-ship could not read the merge commit: the row is covered once an origin/main fetched after it is deployed, although
        that commit was made before the row was written."""
        with tempfile.TemporaryDirectory() as t:
            env = dict(self.env, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
                       GIT_COMMITTER_EMAIL="t@example.invalid", GIT_COMMITTER_DATE="2026-12-10T08:00:00Z")
            g = lambda *a, e=env: subprocess.run(["git", "-C", t, *a], env=e, check=True, capture_output=True, text=True).stdout.strip()
            g("init", "-q")
            g("commit", "-q", "--allow-empty", "-m", "merge")
            head = g("rev-parse", "HEAD")
            fetch = {k: v for k, v in env.items() if k != "GIT_COMMITTER_DATE"}  # the reflog takes its time from it: the fetch is now
            g("-c", "core.logAllRefUpdates=always", "update-ref", "refs/remotes/origin/main", head, e=fetch)
            saved = dict(os.environ)
            os.environ.update(F8_DEPLOY_ROOT=self.root, HOME="/root", F8_DEPLOY_CLONE=t)
            try:
                loader = importlib.machinery.SourceFileLoader("f8_deploy_covered", TOOL)
                M = importlib.util.module_from_spec(importlib.util.spec_from_loader("f8_deploy_covered", loader))
                loader.exec_module(M)
            finally:
                os.environ.clear()
                os.environ.update(saved)
            row = {"repo": "github.com/waydefu/GPU", "merge_sha": None}
            now = datetime.datetime.now(datetime.timezone.utc)
            before, after = ((now + datetime.timedelta(seconds=s)).isoformat() for s in (-60, 3600))
            self.assertTrue(M.covered(dict(row, ts=before), head, None))   # written after the commit was made, fetched later
            self.assertFalse(M.covered(dict(row, ts=after), head, None))   # nothing fetched since the row
            self.assertFalse(M.covered(dict(row, ts="t"), head, None))

    def test_17_one_owner_per_installed_path(self):
        """RED: a release that names a local file again under a repository artefact is refused before anything happens."""
        for victim, src in (("~/.local/bin/f8-rules", "core-src/f8-tools/local-bin/f8-rules"), ("~/.local/bin/", "scripts/f8_route.py"),
                            ("~/.claude/settings.json#hooks.Stop", "scripts/f8_dispatch_params.json")):
            with self.subTest(victim=victim):
                rel = self.release(agent_skills_commit=SKILLS_B)
                rel["artefacts"][-1]["files"][victim] = src
                self.git("checkout", "-q", "-B", "two", self.B)
                new = self.commit({"core-src/f8-tools/release.json": (rel, 0o644)})
                self.git("update-ref", "refs/remotes/origin/main", new)
                try:
                    put(self.t + "/calls", "")
                    self.refused("apply", new, "--discard-local", "f8-deploy", code=2, says="belongs to both")
                finally:
                    self.git("update-ref", "refs/remotes/origin/main", self.B)

    def test_18_an_artefact_turned_local_is_not_guarded(self):
        """A release that makes wiring local: an edit of its files no longer stops the deployment of the rest."""
        rel = self.release(agent_skills_commit=SKILLS_B)
        for a in rel["artefacts"]:
            if a["id"] == "wiring":
                a["direction"] = "local"
        self.git("checkout", "-q", "-B", "turned", self.B)
        new = self.commit({"core-src/f8-tools/release.json": (rel, 0o644)})
        self.git("update-ref", "refs/remotes/origin/main", new)
        try:
            put(self.home + "/.claude/hooks/f8-notify.py", "mine\n", 0o700)
            self.f8("apply", new)
            self.assertEqual(read(self.home + "/.claude/hooks/f8-notify.py"), "mine\n")
        finally:
            self.git("update-ref", "refs/remotes/origin/main", self.B)

    def test_19_unusual_machine_states(self):
        """Malformed JSON is named, a disabled plugin is named, a missing settings.json is written again by a rollback."""
        put(self.home + "/.claude/plugins/installed_plugins.json", "{oops")
        p = self.f8("status", want=2)
        self.assertIn("installed_plugins.json is not valid JSON", p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.load("A")
        settings = json.loads(read(self.home + "/.claude/settings.json"))
        settings["enabledPlugins"]["agent-skills@waydefu-agent-skills"] = False
        put(self.home + "/.claude/settings.json", settings, 0o600)
        self.refused("apply", self.B, "--discard-local", "agent-skills", says="the agent-skills plugin is disabled")
        self.load("A")
        os.unlink(self.home + "/.claude/settings.json")
        saved = dict(os.environ)
        os.environ.update(F8_DEPLOY_ROOT=self.root, HOME="/root", F8_DEPLOY_CLONE=self.clone)
        try:
            loader = importlib.machinery.SourceFileLoader("f8_deploy_restore", TOOL)
            M = importlib.util.module_from_spec(importlib.util.spec_from_loader("f8_deploy_restore", loader))
            loader.exec_module(M)
        finally:
            os.environ.clear()
            os.environ.update(saved)
        M.restore("r", "~/.claude/settings.json#hooks", {"state": "x", "json": {"Stop": []}})
        self.assertEqual(json.loads(read(self.home + "/.claude/settings.json")), {"hooks": {"Stop": []}})
        self.assertEqual(os.stat(self.home + "/.claude/settings.json").st_mode & 0o777, 0o600)

    def test_06c_a_hook_file_the_last_release_did_not_have(self):
        """The hand-off check is new in B: apply installs and wires it, status compares it, rollback removes both."""
        path = self.home + "/.claude/hooks/" + HANDOFF
        wired = lambda: HANDOFF in read(self.home + "/.claude/settings.json")  # noqa: E731
        self.assertEqual((os.path.exists(path), wired()), (False, False))
        self.f8("apply", self.B)
        self.assertEqual((read(path), os.stat(path).st_mode & 0o777, wired()), (HANDOFF + " B\n", 0o700, True))
        self.assertEqual(self.status()["edits"], [])
        put(path, "mine\n", 0o700)
        self.assertIn(HANDOFF, json.dumps(self.status()["edits"]))
        put(path, HANDOFF + " B\n", 0o700)
        self.f8("rollback")
        self.assertEqual((os.path.exists(path), wired()), (False, False))

    def test_06d_a_hook_file_installed_by_hand_until_now(self):
        """The review recorder joins the release in B. The copy on the machine is a committed version: replaced, and put back by
        a rollback. RED: bytes that were never committed are somebody's edit, and the apply stops."""
        path = self.home + "/.claude/hooks/" + RECORD
        put(path, "mine\n", 0o700)
        self.assertIn(RECORD, self.refused("apply", self.B, says="changed on this machine").stderr)
        put(path, RECORD + " A\n", 0o700)
        self.f8("apply", self.B)
        self.assertEqual((read(path), self.status()["edits"]), (RECORD + " B\n", []))
        self.f8("rollback")
        self.assertEqual(read(path), RECORD + " A\n")

    def test_16_the_real_release_file(self):
        """The file f8-deploy reads, against this repository: paths exist, versions equal the code."""
        loader = importlib.machinery.SourceFileLoader("f8_deploy_static", TOOL)
        M = importlib.util.module_from_spec(importlib.util.spec_from_loader("f8_deploy_static", loader))
        loader.exec_module(M)
        rel = M.check_release(read(HERE + "/release.json"))
        for a in rel["artefacts"]:
            for src in a["files"].values():
                if src and "{" not in src and not (src.startswith("core-src/claude-mods/") and not os.path.exists(REPO + "/core-src/claude-mods")):
                    self.assertTrue(os.path.exists(f"{REPO}/{src}"), src)  # the mod comes with slice B
        self.assertEqual({a["id"] for a in rel["artefacts"] if a["direction"] == "local"}, {"rules", "live-tools", "shared-export"})
        # The plugin is owed when its pin moves, not on any edit of this file (2026-12-21: a line added to live-tools in
        # #284 was recorded as an owed plugin deployment). The pin file is its `src` and must say what the release says.
        skills = next(a for a in rel["artefacts"] if a["id"] == "agent-skills")
        self.assertEqual(skills["src"], ["core-src/f8-tools/agent-skills.commit"])
        self.assertEqual(read(HERE + "/agent-skills.commit"), rel["agent_skills_commit"] + "\n")
        self.assertEqual(M.matching(rel, ["core-src/f8-tools/release.json"]), [])
        self.assertEqual(M.matching(rel, ["core-src/f8-tools/agent-skills.commit"]), ["agent-skills"])
        # The base agent files are repository-owned (design 14.5, the user's decision of 2026-12-10); the copies in
        # docs/local-context/subagent/ stay byte-identical, because the mod's variants and the drift test read those.
        agents = next(a for a in rel["artefacts"] if a["id"] == "agents")
        self.assertEqual((agents["direction"], agents["by"], agents["src"]), ("repo", "copy", ["core-src/claude-agents/*"]))
        self.assertEqual(sorted(os.listdir(REPO + "/core-src/claude-agents")), sorted(os.path.basename(s) for s in agents["files"].values()))
        for src in agents["files"].values():
            self.assertEqual(read(f"{REPO}/{src}"), read(f"{REPO}/docs/local-context/subagent/agent-{os.path.basename(src)}"), src)
        # The shared block dispatch-table in the snapshot is what f8-rules renders from the parameters (design 8.4).
        loader = importlib.machinery.SourceFileLoader("f8_rules_static", REPO + "/core-src/f8-tools/local-bin/f8-rules")
        rules = importlib.util.module_from_spec(importlib.util.spec_from_loader("f8_rules_static", loader))
        loader.exec_module(rules)
        params = json.loads(read(REPO + "/scripts/f8_dispatch_params.json"))
        self.assertEqual(read(REPO + "/docs/local-context/subagent/dispatch-table.md"), rules.render_table(params))
        claude = read(REPO + "/docs/local-context/subagent/global-CLAUDE.md")
        self.assertIn(rules.squash(rules.ROUTE_RULE), rules.squash(claude))
        self.assertNotIn("MemAvailable` |", claude)
        self.assertNotIn("f8-shared:dispatch-table", claude)
        self.assertEqual(rules.params_max(params), 17)
        # The rule f8-rules checks for is the one quoted in design 8.4, whitespace aside.
        design = read(REPO + "/docs/F8-ROUTE-DESIGN-20261210.md")
        quote = re.search(r"^### 8\.4 [^\n]*\n(?:[^>\n][^\n]*\n|\n)*((?:> [^\n]*\n)+)", design, re.M).group(1)
        self.assertEqual(rules.squash(rules.ROUTE_RULE), rules.squash(quote.replace("> ", "")))
        route = read(REPO + "/scripts/f8_route.py")
        schemas, params = re.search(r"^SCHEMAS = \((.*)\)", route, re.M), re.search(r"^PARAMS_SCHEMA = (\d+)", route, re.M)
        self.assertEqual((rel["contracts"]["decide"], rel["contracts"]["params"]), (json.loads(f"[{schemas.group(1)}]"), int(params.group(1))))


if __name__ == "__main__":
    unittest.main()
