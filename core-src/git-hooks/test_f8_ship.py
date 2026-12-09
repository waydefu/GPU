#!/usr/bin/env python3
"""Offline tests for f8-ship on throwaway repos with a bare remote and a fake gh."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SHIP = os.path.join(HERE, "f8-ship")
SCAN = os.path.join(HERE, "f8-prepush-scan")
_loader = importlib.machinery.SourceFileLoader("f8_ship", SHIP)
M = importlib.util.module_from_spec(importlib.util.spec_from_loader("f8_ship", _loader))
_loader.exec_module(M)
FAKE_GH = "gh" + "p_" + "FAKE0TEST0" * 4  # assembled at runtime: no full key pattern in this source
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1", HOME=tempfile.gettempdir())
GH_SCRIPT = """#!/usr/bin/env python3
import os, sys
with open(os.environ["GH_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1:3] == ["pr", "view"]:
    sys.stdout.write(open(os.environ["GH_VIEW"]).read())
elif sys.argv[1:3] == ["api", "graphql"]:
    import json
    view = json.load(open(os.environ["GH_VIEW"]))
    if "graphqlRaw" in view:
        sys.exit(sys.stdout.write(view["graphqlRaw"]) and 0)
    calls = int(open(os.environ["GH_LOG"]).read().count("api graphql"))
    nodes = [] if calls <= int(os.environ.get("GH_GQL_EMPTY", "0")) else view["statusCheckRollup"]
    rollup = {"contexts": {"pageInfo": {"hasNextPage": view.get("more", False)}, "nodes": nodes}} if nodes else None
    commit = {"oid": view.get("graphqlOid", view["headRefOid"]), "statusCheckRollup": rollup}
    json.dump({"data": {"repository": {"pullRequest": {"commits": {"nodes": [{"commit": commit}]}}}}}, sys.stdout)
elif sys.argv[1:3] == ["pr", "merge"]:
    sys.exit(int(os.environ.get("GH_MERGE_RC", "0")))
"""


class Classify(unittest.TestCase):
    def test_exempt(self):
        for paths in (["docs/a.md", "README.MD"], ["evidence/x/result.json", "evidence/a/b.png"], []):
            self.assertEqual(M.classify(paths), (False, []), paths)

    def test_review(self):
        for p in ("x.py", "evidence/a/run.sh", ".github/workflows/x.yml", "CLAUDE.md", "skills/x/SKILL.md",
                  "docs/hooks/a.md", "settings.json", "evidence/.claude/a.json"):
            self.assertEqual(M.classify(["docs/a.md", p]), (True, [p]), p)


OK_CHECKS = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}]


class Ship(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.remote, self.repo = os.path.join(t, "remote.git"), os.path.join(t, "work")
        self.ledger, self.log, self.view = (os.path.join(t, n) for n in ("ledger.jsonl", "gh.log", "view.json"))
        gh = os.path.join(t, "gh")
        with open(gh, "w") as fh:
            fh.write(GH_SCRIPT)
        os.chmod(gh, 0o755)
        self.env = dict(ENV, F8_SHIP_SCAN=SCAN, F8_SHIP_GH=gh, F8_SHIP_LEDGER=self.ledger, GH_LOG=self.log,
                        GH_VIEW=self.view, F8_SHIP_REGISTER_WAIT="0")
        subprocess.run(["git", "init", "-q", "--bare", self.remote], check=True, env=ENV)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True, env=ENV)
        self.git("remote", "add", "origin", self.remote)
        self.commit({"README.md": "hello\n", ".github/workflows/ci.yml": "on: push\n"})  # the base has CI
        self.git("push", "-q", "origin", "main")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=ENV, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, files):
        for name, data in files.items():
            path = os.path.join(self.repo, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data if isinstance(data, bytes) else data.encode())
            self.git("add", name)
        self.git("commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def ship(self, *args):
        p = subprocess.run([sys.executable, SHIP, *args], cwd=self.repo, env=self.env, capture_output=True, text=True)
        return p.returncode, p.stdout, p.stderr

    def remote_has(self, branch):
        return subprocess.run(["git", "--git-dir", self.remote, "rev-parse", "--verify", "-q", f"refs/heads/{branch}"],
                              env=ENV, capture_output=True).returncode == 0

    def feature(self, files=None, name="feat"):
        self.git("checkout", "-q", "-b", name)
        return self.commit(files or {"a.txt": "x\n"})

    @staticmethod
    def lines(path):
        if not os.path.exists(path):
            return []
        with open(path) as fh:
            return fh.read().splitlines()

    def gh_calls(self):
        return self.lines(self.log)

    # 1
    def test_push_feature(self):
        self.feature()
        code, _, err = self.ship("push")
        self.assertEqual(code, 0, err)
        self.assertTrue(self.remote_has("feat"))

    # 2
    def test_protected_refused(self):
        self.feature()
        for args in (["origin", "main"], ["origin", "HEAD:main"], ["origin", "HEAD:refs/heads/main"],
                     ["--delete", "origin", "main"]):
            code, _, err = self.ship("push", *args)
            self.assertEqual(code, 3, args)
            self.assertIn("f8-ship: refused: ", err)

    def test_new_repository_first_push(self):
        """An empty remote has no default branch yet: creating it is allowed once, scanned like any push."""
        empty = os.path.join(self.tmp.name, "empty.git")
        subprocess.run(["git", "init", "-q", "--bare", empty], check=True, env=ENV)
        self.git("remote", "add", "fresh", empty)
        self.commit({"t.txt": FAKE_GH})
        self.assertEqual(self.ship("push", "fresh", "main")[0], 5)  # the scan still runs
        self.assertEqual(self.git("ls-remote", "--heads", "fresh"), "")
        self.git("reset", "-q", "--hard", "HEAD~1")
        code, _, err = self.ship("push", "-u", "fresh", "main")
        self.assertEqual(code, 0, err)
        self.assertIn("refs/heads/main", self.git("ls-remote", "--heads", "fresh"))
        self.commit({"b.txt": "b\n"})
        self.assertEqual(self.ship("push", "fresh", "main")[0], 3)  # from then on main is protected

    def test_no_arg_on_main_refused(self):
        self.commit({"b.txt": "b\n"})
        self.assertEqual(self.ship("push")[0], 3)

    def test_remote_head_symref_protected(self):
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.feature()
        self.assertEqual(self.ship("push", "origin", "HEAD:trunk")[0], 3)

    # 3
    def test_refused_options(self):
        self.feature()
        for opt in ("--force", "-f", "--mirror", "--all", "--no-verify", "--bogus", "--force-with-lease=x"):
            code, _, err = self.ship("push", opt, "origin", "feat")
            self.assertEqual(code, 3, opt)
        self.assertEqual(self.ship("push", "origin", "+feat:feat")[0], 3)
        self.assertFalse(self.remote_has("feat"))

    # 4
    def test_leaks_blocked(self):
        cases = {"raw-logcat.txt": "log\n", "t.txt": "token=" + FAKE_GH + "\n", "big.bin": b"a" * (1048576 + 1)}
        for i, (name, data) in enumerate(cases.items()):
            self.git("checkout", "-q", "main")
            self.feature({name: data}, f"leak{i}")
            code, _, err = self.ship("push")
            self.assertEqual(code, 5, name)
            self.assertIn("f8-ship: leak scan blocked", err)
            self.assertFalse(self.remote_has(f"leak{i}"))

    # 5
    def test_repo_check(self):
        self.feature({".f8-ship.json": json.dumps({"check": "exit 7"})})
        code, _, err = self.ship("push")
        self.assertEqual(code, 4)
        self.assertIn("f8-ship: repo check failed", err)
        self.assertFalse(self.remote_has("feat"))
        self.commit({".f8-ship.json": json.dumps({"check": "test -f .f8-ship.json"})})
        self.assertEqual(self.ship("push")[0], 0)
        self.assertTrue(self.remote_has("feat"))

    def test_malformed_config(self):
        self.feature({".f8-ship.json": "[1"})
        self.assertEqual(self.ship("push")[0], 2)
        self.assertFalse(self.remote_has("feat"))

    # 7
    def pr_setup(self, files, checks=None, state="OPEN"):
        head = self.feature(files)
        self.git("push", "-q", "origin", "feat", "feat:refs/pull/7/head")
        self.write_view(head, checks, state)
        self.git("checkout", "-q", "main")
        return head

    def write_view(self, head, checks=None, state="OPEN", draft=False):
        with open(self.view, "w") as fh:
            json.dump({"number": 7, "url": "https://example.invalid/pr/7", "state": state, "isDraft": draft,
                       "headRefOid": head, "baseRefName": "main",
                       "statusCheckRollup": OK_CHECKS if checks is None else checks}, fh)

    def ledger_lines(self):
        return self.lines(self.ledger)

    def test_merge_check_gates(self):
        ok = {"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}
        head = self.pr_setup({"x.py": "1\n"})
        for bad in ({"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": ""},
                    dict(ok, conclusion="FAILURE"), {"__typename": "StatusContext", "context": "s", "state": "PENDING"}):
            self.write_view(head, [ok, bad])
            code, _, err = self.ship("merge", "7")
            self.assertEqual(code, 6)
            self.assertIn("f8-ship: not mergeable: ", err)
        self.assertEqual([c for c in self.gh_calls() if "pr merge" in c], [])

    def test_merge_head_moved(self):
        self.pr_setup({"x.py": "1\n"})
        self.write_view("1" * 40)
        code, _, err = self.ship("merge", "7")
        self.assertEqual(code, 6)
        self.assertIn("head moved", err)

    def test_merge_refuses_admin(self):
        self.pr_setup({"x.py": "1\n"})
        self.assertEqual(self.ship("merge", "7", "--admin")[0], 3)

    def merge_calls(self):
        return [c for c in self.gh_calls() if "pr merge" in c]

    RUNNING = {"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": "", "isRequired": True}

    def test_merge_auto_queues_for_required_checks(self):
        head = self.pr_setup({"x.py": "1\n"})
        pending = {"__typename": "StatusContext", "context": "s", "state": "PENDING", "isRequired": True}
        for checks in ([self.RUNNING], [dict(OK_CHECKS[0]), pending]):
            self.write_view(head, checks)
            code, out, err = self.ship("merge", "7", "--auto")
            self.assertEqual(code, 0, err)
            self.assertIn(f"--match-head-commit {head}", self.merge_calls()[-1])
            self.assertTrue(self.merge_calls()[-1].endswith("--auto"))
            self.assertIn("f8-ship: auto-merge enabled", out)
            self.assertTrue(json.loads(self.ledger_lines()[-1])["auto"])

    def test_merge_auto_refuses_unrequired_running_check(self):
        head = self.pr_setup({"x.py": "1\n"})
        self.write_view(head, [dict(self.RUNNING, isRequired=False)])
        code, _, err = self.ship("merge", "7", "--auto")
        self.assertEqual(code, 6)
        self.assertIn("GitHub would not wait", err)
        self.assertEqual(self.merge_calls(), [])

    def test_merge_auto_no_checks(self):
        head = self.pr_setup({"x.py": "1\n"})
        self.write_view(head, [])
        code, _, err = self.ship("merge", "7", "--auto")
        self.assertEqual((code, "no checks reported yet" in err), (6, True))
        self.assertEqual(self.merge_calls(), [])

    def test_merge_auto_refuses_failed_check(self):
        head = self.pr_setup({"x.py": "1\n"})
        for bad in (dict(OK_CHECKS[0], conclusion="FAILURE", isRequired=True),
                    {"__typename": "StatusContext", "context": "s", "state": "ERROR", "isRequired": True}):
            self.write_view(head, [self.RUNNING, bad])
            code, _, err = self.ship("merge", "7", "--auto")
            self.assertEqual(code, 6)
            self.assertIn("is not successful", err)
        self.assertEqual(self.merge_calls(), [])

    def test_merge_auto_head_moved(self):
        head = self.pr_setup({"x.py": "1\n"})
        with open(self.view) as fh:
            view = json.load(fh)
        view.update(statusCheckRollup=[self.RUNNING], graphqlOid="2" * 40)
        with open(self.view, "w") as fh:
            json.dump(view, fh)
        code, _, err = self.ship("merge", "7", "--auto")
        self.assertEqual((code, "head moved" in err), (6, True))
        self.assertEqual(self.merge_calls(), [])

    def test_merge_auto_waits_for_checks_to_register(self):
        head = self.pr_setup({"x.py": "1\n"})
        self.write_view(head, [self.RUNNING])
        self.env.update(GH_GQL_EMPTY="2", F8_SHIP_REGISTER_WAIT="5", F8_SHIP_REGISTER_POLL="0.05")
        code, out, err = self.ship("merge", "7", "--auto")
        self.assertEqual(code, 0, err)
        self.assertEqual(sum("api graphql" in c for c in self.gh_calls()), 3)
        self.assertTrue(self.merge_calls()[-1].endswith("--auto"))
        self.env.update(GH_GQL_EMPTY="1000", F8_SHIP_REGISTER_WAIT="0.2")  # never registers: times out and refuses
        code, _, err = self.ship("merge", "7", "--auto")
        self.assertEqual((code, "no checks reported yet" in err), (6, True))

    def test_merge_auto_allow_no_checks(self):
        self.commit({".f8-ship.json": '{"allow_no_checks": true}'})
        self.git("push", "-q", "origin", "main")
        head = self.pr_setup({"x.py": "1\n"})
        self.write_view(head, [])
        code, out, err = self.ship("merge", "7", "--auto")
        self.assertEqual(code, 0, err)
        self.assertNotIn("--auto", self.merge_calls()[-1])

    def test_merge_auto_bad_graphql_and_paging(self):
        head = self.pr_setup({"x.py": "1\n"})
        with open(self.view) as fh:
            view = json.load(fh)
        for extra, want in (({"graphqlRaw": '{"errors": [{"message": "x"}]}'}, 2),
                            ({"statusCheckRollup": [self.RUNNING], "more": True}, 6)):
            with open(self.view, "w") as fh:
                json.dump(dict(view, **extra), fh)
            code, _, err = self.ship("merge", "7", "--auto")
            self.assertEqual(code, want, err)
            self.assertNotIn("Traceback", err)
        self.assertEqual(self.merge_calls(), [])

    def test_merge_auto_all_green_merges_now(self):
        self.pr_setup({"x.py": "1\n"})
        code, out, err = self.ship("merge", "7", "--auto")
        self.assertEqual(code, 0, err)
        self.assertNotIn("--auto", self.merge_calls()[-1])
        self.assertNotIn("auto-merge enabled", out)

    def test_merge_auto_still_scans(self):
        head = self.pr_setup({"t.txt": FAKE_GH})
        self.write_view(head, [self.RUNNING])
        self.assertEqual(self.ship("merge", "7", "--auto")[0], 5)
        self.assertEqual(self.merge_calls(), [])

    def test_merge_leak(self):
        self.pr_setup({"t.txt": FAKE_GH})
        self.assertEqual(self.ship("merge", "7")[0], 5)
        self.assertEqual([c for c in self.gh_calls() if "pr merge" in c], [])

    def test_merge_code_change_ledger(self):
        head = self.pr_setup({"x.py": "1\n"}, [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED",
                                                 "conclusion": "NEUTRAL"}])
        code, out, err = self.ship("merge", "7", "--squash", "--delete-branch")
        self.assertEqual(code, 0, err)
        self.assertIn(f"--match-head-commit {head}", " ".join(self.gh_calls()))
        self.assertIn("f8-ship: review required: dispatch f8-reviewer in the background on", out)
        lines = self.ledger_lines()
        self.assertEqual(len(lines), 1)
        entry = json.loads(lines[0])
        self.assertEqual((entry["status"], entry["head_sha"], entry["method"], entry["reasons"]),
                         ("pending", head, "squash", ["x.py"]))

    def test_merge_docs_only(self):
        self.pr_setup({"docs/a.md": "d\n"})
        code, out, _ = self.ship("merge", "7")
        self.assertEqual(code, 0)
        self.assertIn("f8-ship: review exempt", out)
        self.assertEqual(self.ledger_lines(), [])

    def test_merge_gh_failure(self):
        self.pr_setup({"x.py": "1\n"})
        self.env["GH_MERGE_RC"] = "9"
        self.assertEqual(self.ship("merge", "7")[0], 9)
        self.assertEqual(self.ledger_lines(), [])

    def test_classify_cli(self):
        self.feature({"x.py": "1\n", "docs/a.md": "d\n"})
        code, out, _ = self.ship("classify")
        self.assertEqual((code, out.splitlines()), (0, ["review", "x.py"]))

    def test_push_sets_upstream(self):
        self.feature()
        self.assertEqual(self.ship("push")[0], 0)
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "feat@{upstream}"), "origin/feat")

    def test_refspec_spellings_protected(self):
        """git expands these to refs/heads/main; the literal-name check of the first version missed them."""
        self.commit({"m.txt": "ahead\n"})  # local main is ahead of the remote
        before = subprocess.run(["git", "--git-dir", self.remote, "rev-parse", "main"], env=ENV, capture_output=True,
                                text=True).stdout
        for args in (["origin", "@"], ["origin", "HEAD"], ["origin", "heads/main"], ["origin", ":"]):
            self.assertEqual(self.ship("push", *args)[0], 3, args)
        self.feature()
        for args in (["origin", "feat:heads/main"], ["origin", ":"], ["--delete", "origin", "heads/main"]):
            self.assertEqual(self.ship("push", *args)[0], 3, args)
        after = subprocess.run(["git", "--git-dir", self.remote, "rev-parse", "main"], env=ENV, capture_output=True,
                               text=True).stdout
        self.assertEqual(before, after)

    def test_remote_default_branch_from_ls_remote(self):
        """No local refs/remotes/origin/HEAD: the remote's own HEAD symref still marks its default branch."""
        self.git("push", "-q", "origin", "main:trunk")  # ls-remote reports the symref only when it resolves
        subprocess.run(["git", "--git-dir", self.remote, "symbolic-ref", "HEAD", "refs/heads/trunk"], env=ENV, check=True)
        self.git("update-ref", "-d", "refs/remotes/origin/HEAD")
        before = self.git("ls-remote", "origin", "refs/heads/trunk")
        self.feature()
        self.assertEqual(self.ship("push", "origin", "feat:trunk")[0], 3)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/trunk"), before)

    def test_push_is_the_scanned_sha(self):
        """A branch that moves between the scan and the push must not publish the unscanned commit."""
        scanned = self.feature()
        mover = os.path.join(self.tmp.name, "scan-then-move")
        with open(mover, "w") as fh:  # the real scan, then a new commit with a secret lands on the branch
            fh.write("#!/bin/sh\n\"$REAL_SCAN\" \"$@\"; rc=$?\n"
                     "echo 'token=%s' > late.txt && git add late.txt && git commit -qm late\nexit $rc\n" % FAKE_GH)
        os.chmod(mover, 0o755)
        self.env.update(F8_SHIP_SCAN=mover, REAL_SCAN=SCAN)
        self.assertEqual(self.ship("push")[0], 0)
        self.assertNotEqual(self.git("rev-parse", "HEAD"), scanned)  # the branch did move
        remote = subprocess.run(["git", "--git-dir", self.remote, "rev-parse", "refs/heads/feat"], env=ENV,
                                capture_output=True, text=True).stdout.strip()
        self.assertEqual(remote, scanned)

    def test_secret_in_earlier_commit(self):
        self.feature({"t.txt": "token=" + FAKE_GH + "\n"})
        self.commit({"t.txt": "clean\n"})
        self.assertEqual(self.ship("push")[0], 5)
        self.assertFalse(self.remote_has("feat"))

    def test_tags_scanned(self):
        self.feature()
        self.assertEqual(self.ship("push")[0], 0)
        self.git("checkout", "-q", "-b", "tmp")
        self.commit({"t.txt": "token=" + FAKE_GH + "\n"})
        self.git("tag", "-a", "v1", "-m", "t")
        self.git("checkout", "-q", "feat")
        self.assertEqual(self.ship("push", "--tags", "origin", "feat")[0], 5)
        self.assertNotEqual(subprocess.run(["git", "--git-dir", self.remote, "rev-parse", "-q", "--verify", "v1"],
                                           env=ENV, capture_output=True).returncode, 0)

    def test_merge_closed_or_draft(self):
        head = self.pr_setup({"x.py": "1\n"})
        for state, draft in (("CLOSED", False), ("MERGED", False), ("OPEN", True)):
            self.write_view(head, state=state, draft=draft)
            self.assertEqual(self.ship("merge", "7")[0], 6, (state, draft))
        self.assertEqual([c for c in self.gh_calls() if "pr merge" in c], [])

    def test_merge_without_workflows(self):
        """No .github/workflows on the base branch: no CI exists, so an empty check list merges."""
        head = self.pr_setup({"x.py": "1\n"})
        self.write_view(head, [])
        self.assertEqual(self.ship("merge", "7")[0], 6)  # CI exists but has not reported
        self.git("rm", "-q", "-r", ".github")
        self.git("commit", "-q", "-m", "drop ci")
        self.git("push", "-q", "origin", "main")
        code, _, err = self.ship("merge", "7")
        self.assertEqual(code, 0, err)

    def test_merge_no_checks(self):
        head = self.pr_setup({"x.py": "1\n", ".f8-ship.json": json.dumps({"allow_no_checks": True})})
        self.write_view(head, [])
        code, _, err = self.ship("merge", "7")  # the PR's own config does not count
        self.assertEqual(code, 6, err)
        self.assertIn("no checks", err)
        self.git("checkout", "-q", "main")
        self.commit({".f8-ship.json": json.dumps({"allow_no_checks": True})})
        self.git("push", "-q", "origin", "main")
        self.assertEqual(self.ship("merge", "7")[0], 0)

    def test_merge_ledger_unwritable(self):
        self.pr_setup({"x.py": "1\n"})
        self.env["F8_SHIP_LEDGER"] = "/proc/nonexistent/ledger.jsonl"
        code, _, err = self.ship("merge", "7")
        self.assertEqual(code, 2, err)
        self.assertEqual([c for c in self.gh_calls() if "pr merge" in c], [])

    # 8
    def test_pr(self):
        self.feature()
        code, _, err = self.ship("pr", "--title", "t", "--body", "b")
        self.assertEqual(code, 0, err)
        self.assertTrue(self.remote_has("feat"))
        self.assertEqual(self.gh_calls(), ["pr create --title t --body b"])

    def test_pr_refused_push_skips_gh(self):
        self.commit({"b.txt": "b\n"})
        self.assertEqual(self.ship("pr", "--title", "t")[0], 3)
        self.assertEqual(self.gh_calls(), [])


if __name__ == "__main__":
    unittest.main()
