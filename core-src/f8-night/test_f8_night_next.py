#!/usr/bin/env python3
"""Tests for f8-night-next: the real f8-ship, real git repositories, a fake gh that keeps one pull request, and an agent
that does what is printed. `Walks` drives random nights through it and checks what must hold in each of them."""
import datetime
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.environ.get("F8_NIGHT_NEXT_UNDER_TEST") or os.path.join(HERE, "f8-night-next")  # red control
HOOKS = os.path.join(HERE, "..", "git-hooks")
SHIP = os.environ.get("F8_SHIP_UNDER_TEST") or os.path.join(HOOKS, "f8-ship")
ACCEPT = 'cd "$F8_JUDGE_WORKTREE" && test -f a.txt && test -f b.txt && ! grep -q broken a.txt b.txt\n'
BODY = ("# feat: night\n\nWhat it does. 說明是中文。\n\n## Work order\nID: W-20261223-night\nGoal: two files\nScope: a.txt, b.txt\n"
        "Acceptance:\n- `test -f a.txt`\nOut of scope: none\n")
BAD_COMMIT = "0" * 40
GH = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
D = os.environ["FAKE"]
a = sys.argv[1:]
def load():
    try: return json.load(open(D + "/pr.json"))
    except FileNotFoundError: return None
def save(p): json.dump(p, open(D + "/pr.json", "w"))
def git(*c): return subprocess.run(["git", "--git-dir", D + "/remote.git", *c], check=True, capture_output=True, text=True).stdout.strip()
open(D + "/gh.log", "a").write(" ".join(a) + "\n")
if os.path.exists(D + "/offline"):
    n = int(open(D + "/offline").read())
    if n:
        open(D + "/offline", "w").write(str(n - 1))
        sys.exit("error connecting to api.github.com")
pr = load()
if pr and pr["state"] == "OPEN":
    pr["headRefOid"] = git("rev-parse", "refs/heads/" + pr["headRefName"])
    git("update-ref", f"refs/pull/{pr['number']}/head", pr["headRefOid"])
    ci = json.load(open(D + "/ci.json")) if os.path.exists(D + "/ci.json") else {}
    state = ci.get(pr["headRefOid"], ci.get("*", "SUCCESS"))
    pr["statusCheckRollup"] = [] if state == "NONE" else [{"__typename": "CheckRun", "name": "unit tests", "conclusion": state,
        "status": "IN_PROGRESS" if state == "RUN" else "COMPLETED"}]
if a[:2] == ["pr", "list"]:
    print(json.dumps([pr] if pr else []))
elif a[:2] == ["pr", "view"]:
    print(json.dumps(pr))
elif a[:2] == ["pr", "create"]:
    f = dict(zip(a[2::2], a[3::2]))
    save({"number": 7, "url": "https://example.invalid/pr/7", "state": "OPEN", "isDraft": False, "baseRefName": f["--base"],
          "headRefName": f["--head"], "headRefOid": git("rev-parse", "refs/heads/" + f["--head"]), "title": f["--title"],
          "body": open(f["--body-file"]).read(), "statusCheckRollup": []})
elif a[:2] == ["pr", "merge"]:
    if a[a.index("--match-head-commit") + 1] != pr["headRefOid"]: sys.exit("head moved")
    tree = git("merge-tree", "--write-tree", "main", pr["headRefOid"])
    c = git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit-tree", tree, "-p", "main", "-p", pr["headRefOid"], "-m", "m")
    git("update-ref", "refs/heads/main", c)
    pr["state"] = "MERGED"
    save(pr)
elif a[0] == "api" and "PATCH" in a:
    pr["body"] = open(next(x for x in a if x.startswith("body=@"))[6:]).read()
    save(pr)
elif a[0] == "api":
    print("[]")
'''


class World(unittest.TestCase):
    """One night: a bare remote, the shared clone, a worktree per shift, a folder with one work order."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.t, self.night, self.clone, self.ledger = t, t + "/night", t + "/clone", t + "/ledger.jsonl"
        self.job = self.night + "/20261223-a"
        self.at = datetime.datetime.fromisoformat("2026-12-23T00:00:00+08:00")
        self.shift = 0
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "F8_"))}
        self.env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1", HOME=t, FAKE=t,
                        F8_NIGHT_DIR=self.night, F8_NIGHT_WAIT="0", F8_NIGHT_POLL="0", F8_NIGHT_CALL="60",
                        F8_NIGHT_SHIP=t + "/f8-ship", F8_SHIP_GH=t + "/gh", F8_SHIP_LEDGER=self.ledger,
                        F8_SHIP_SCAN=os.path.join(HOOKS, "f8-prepush-scan"), F8_DEPLOY_STATE_DIR=t + "/deploy")
        self.write(t + "/gh", GH, 0o755)
        self.write(t + "/f8-ship", f'#!/bin/sh\nexec "{sys.executable}" -B "{SHIP}" "$@"\n', 0o755)
        self.git("init", "-q", "--bare", "-b", "main", t + "/remote.git", cwd=t)
        self.git("clone", "-q", t + "/remote.git", self.clone, cwd=t)
        self.git("switch", "-q", "-c", "main", cwd=self.clone)
        self.base_commit({"README.md": "x\n", ".github/workflows/ci.yml": "on: push\n", "a.txt": None})
        self.git("fetch", "-q", cwd=self.clone)
        self.order()
        self.new_shift()

    # ---- the world
    @staticmethod
    def write(path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        os.chmod(path, mode)

    @staticmethod
    def read(path):
        try:
            with open(path) as fh:
                return fh.read()
        except FileNotFoundError:
            return ""

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.work, env=self.env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def base_commit(self, files):
        """Somebody else's work lands on main."""
        seat = self.t + "/other"
        if not os.path.exists(seat):
            self.git("clone", "-q", self.t + "/remote.git", seat, cwd=self.t)
            if not self.git("branch", "-r", cwd=seat):
                self.git("switch", "-q", "-C", "main", cwd=seat)
        else:
            self.git("pull", "-q", "origin", "main", cwd=seat)
        for name, text in files.items():
            if text is not None:
                self.write(f"{seat}/{name}", text)
        self.git("add", "-A", cwd=seat)
        self.git("commit", "-q", "-m", "base", cwd=seat)
        self.git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=seat)

    def order(self, head="", accept=ACCEPT):
        self.write(self.job + "/accept.sh", accept)
        sha = hashlib.sha256(accept.encode()).hexdigest()
        repo = os.path.basename(self.t) + "/remote"
        self.write(self.job + "/JOB.md", f"---\nrepo: {repo}\nexpires: 2026-12-23T08:00+08:00\naccept_sha256: {sha}\n{head}---\n"
                   "# order\n\n## 步驟\n\n### 步驟 1：a\n\n- 做什麼：a.txt\n\n### 步驟 2：b\n\n- 做什麼：b.txt\n\n## PR\n\n- 標題：x\n")

    def new_shift(self):
        """The next session of the schedule, in its own worktree of the shared clone."""
        self.shift += 1
        if self.shift > 1:
            self.at = self.at.replace(minute=0) + datetime.timedelta(hours=1)
        self.work = f"{self.t}/w{self.shift}"
        self.git("fetch", "-q", cwd=self.clone)
        self.git("worktree", "add", "-q", "--detach", self.work, "origin/main", cwd=self.clone)
        self.env["CLAUDE_CODE_SESSION_ID"] = f"s{self.shift}"

    def next(self, *args):
        """(action, whole output)."""
        p = subprocess.run([sys.executable, "-B", TOOL, *args], cwd=self.work, capture_output=True, text=True,
                           env={**self.env, "F8_NIGHT_NOW": self.at.isoformat()})
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)
        first = p.stdout.split("\n", 1)[0]
        return first[3:] if first.startswith("DO ") else first, p.stdout

    def do(self, action, *args):
        got, out = self.next(*args)
        self.assertEqual(got, action, out)
        return out

    def commit(self, files, step=1):
        for name, text in files.items():
            self.write(f"{self.work}/{name}", text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"work\n\nNight-Step: {step}")
        return self.git("rev-parse", "HEAD")

    def head(self):
        return self.git("rev-parse", "HEAD")

    def pr(self):
        return json.loads(self.read(self.t + "/pr.json") or "null")

    def ci(self, state, sha="*"):
        known = json.loads(self.read(self.t + "/ci.json") or "{}")
        self.write(self.t + "/ci.json", json.dumps({**known, sha: state}))

    def verdict(self, status, sha=None, report="the report"):
        """What the SubagentStop hook writes, and the reviewer's transcript: the report is in the hand-back only."""
        sha = sha or self.head()
        path = f"{self.t}/reviewer-{sha[:12]}.jsonl"
        blocks = [{"type": "tool_use", "name": "SubagentHandback", "input": {"message": f"{report}\nF8-REVIEW: X {sha}"}},
                  {"type": "text", "text": "handed back"}] if report else []
        self.write(path, "".join(json.dumps({"type": "assistant", "message": {"content": [b]}}) + "\n" for b in blocks))
        with open(self.ledger, "a") as fh:
            fh.write(json.dumps({"head_sha": sha, "status": status, "transcript": path}) + "\n")

    def requested(self):
        """The commits a review was asked for, in order."""
        rows = [json.loads(ln) for ln in self.read(self.ledger).splitlines()]
        return [r["head_sha"] for r in rows if r.get("status") == "requested"]

    def log(self):
        return [ln.split(" | ", 3)[1:] for ln in self.read(self.job + "/LOG.md").splitlines()]

    def to_review(self):
        """The two steps, the PR, up to the first review."""
        self.do("step", )
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.do("pr", "done", "2")
        self.write(self.job + "/pr.md", BODY)
        self.do("merge")
        return self.do("review", "merge")


class Night(World):
    def test_a_quiet_night(self):
        out = self.to_review()
        self.assertIn(self.head(), out)
        self.assertIn("git diff", out)
        self.assertIn("run_in_background: false", out)
        self.assertEqual(self.pr()["title"], "feat: night")
        self.assertNotIn("# feat", self.pr()["body"])
        self.assertIn("說明是中文", self.pr()["body"])
        self.verdict("pre_approve")
        self.do("merge")
        out = self.do("stop", "merge")
        self.assertIn("已合併", out)
        self.assertEqual(self.pr()["state"], "MERGED")
        self.assertTrue(os.path.exists(self.job + "/DONE"))
        self.assertIn("f8-deploy status", self.read(self.job + "/PENDING.md"))
        self.assertNotIn("未完成", self.read(self.job + "/PENDING.md"))
        self.assertIn("the report", self.read(f"{self.job}/review-{self.git('rev-parse', 'HEAD')[:12]}.md"))
        self.do("stop")  # asked once more: nothing new is noted
        self.assertEqual([r[1] for r in self.log() if r[0] == "shift"], ["done"])

    def test_a_block_survives_a_moved_base(self):
        """The third review of waydefu/GPU#307: merging the base gave the blocked change a new sha and a new reviewer."""
        for when in ("same shift", "next shift"):
            with self.subTest(when):
                if when == "next shift":
                    self.tearDown(), self.doCleanups(), self.setUp()
                self.to_review()
                blocked = self.head()
                self.verdict("pre_block", report="line 3 is wrong")
                self.base_commit({"other.txt": "1\n"})
                if when == "next shift":
                    self.do("stop", "finish", "time")
                    self.new_shift()
                out = self.do("fix-review")
                self.assertIn(blocked, out)
                self.assertIn("line 3 is wrong", self.read(f"{self.job}/review-{blocked[:12]}.md"))
                self.git("merge", "-q", "--no-edit", "origin/main")  # not an answer to the review
                self.git("commit", "-q", "--allow-empty", "-m", "nor is this")
                self.do("fix-review")
                self.assertEqual(self.requested(), [blocked])
                self.commit({"a.txt": "fixed\n"})
                self.do("merge")
                self.do("review", "merge")
                self.assertEqual(self.requested(), [blocked, self.head()])

    def test_the_merge_verb_does_not_merge_a_blocked_change(self):
        self.to_review()
        self.verdict("pre_block")
        self.do("fix-review", "merge")
        self.assertEqual(self.pr()["state"], "OPEN")

    def test_three_blocks_wait_for_the_user_and_count_again_after(self):
        self.to_review()
        for i in range(3):
            self.verdict("pre_block")
            if i == 2:
                out = self.do("stop")
                self.assertIn("Class analysis", out)
                break
            self.do("fix-review")
            self.commit({"a.txt": f"try {i}\n"})
            self.do("merge")
            self.do("review", "merge")
        self.assertIn("退回 3 次", self.read(self.job + "/BLOCKED"))
        self.new_shift()
        self.assertIn("BLOCKED", self.do("stop"))
        os.unlink(self.job + "/BLOCKED")
        self.do("fix-review")

    def test_a_blocked_review_without_a_report(self):
        self.to_review()
        self.verdict("pre_block", report=None)
        self.write(f"{self.t}/reviewer-{self.head()[:12]}.jsonl", json.dumps(
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "reading the diff"}]}}) + "\n")
        self.assertIn("找不到報告", self.do("stop"))  # not: some other text of the reviewer

    def test_the_findings_of_the_ledger_stand_in_for_a_lost_report(self):
        self.to_review()
        self.verdict("pre_block", report=None)
        with open(self.ledger, "a") as fh:
            fh.write(json.dumps({"head_sha": self.head(), "findings": [{"sev": "major", "loc": "a.txt:1"}]}) + "\n")
        self.assertIn("a.txt:1", self.do("fix-review"))

    def test_a_verdict_that_is_never_recorded(self):
        self.to_review()
        self.do("review")
        self.assertIn("沒有被記下來", self.do("stop"))
        self.assertTrue(os.path.exists(self.job + "/BLOCKED"))

    def test_an_approval_carries_over_a_moved_base(self):
        self.to_review()
        first = self.head()
        self.verdict("pre_approve")
        self.base_commit({"other.txt": "1\n"})
        self.do("merge")
        self.do("stop", "merge")
        self.assertEqual((self.pr()["state"], self.requested()), ("MERGED", [first]))

    def test_an_approval_lapses_when_the_base_changed_the_file(self):
        self.base_commit({"a.txt": "1\n2\n3\n4\n5\n6\n7\n8\n"})
        self.do("step")
        self.commit({"a.txt": "one\n2\n3\n4\n5\n6\n7\n8\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.write(self.job + "/pr.md", BODY)
        self.do("merge", "done", "2")
        self.do("review", "merge")
        self.verdict("pre_approve")
        self.base_commit({"a.txt": "1\n2\n3\n4\n5\n6\n7\neight\n"})
        self.do("merge")
        self.do("review", "merge")
        self.assertEqual(len(self.requested()), 2)

    def test_a_conflict_with_the_base(self):
        self.to_review()
        self.verdict("pre_approve")
        self.base_commit({"a.txt": "theirs\n"})
        self.assertIn("a.txt", self.do("conflict"))
        self.write(self.work + "/a.txt", "a\ntheirs\n")
        self.git("add", "a.txt")
        self.do("commit")
        self.git("commit", "-q", "--no-edit")
        self.do("merge")
        self.do("review", "merge")  # what was approved is not what is here now

    def test_ci(self):
        self.ci("RUN")
        self.to_review()
        self.verdict("pre_approve")
        self.do("merge")
        self.env["F8_NIGHT_CALL"] = "0"
        self.do("again", "merge")
        self.do("again")
        self.env["F8_NIGHT_CALL"] = "60"
        self.ci("SUCCESS")
        self.do("merge")
        self.do("stop", "merge")
        self.assertEqual(self.pr()["state"], "MERGED")

    def test_failed_ci_is_fixed_before_a_review_and_three_times_at_most(self):
        self.ci("FAILURE")
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.write(self.job + "/pr.md", BODY)
        self.assertIn("unit tests", self.do("fix-ci", "done", "2"))
        self.assertEqual(self.requested(), [])
        self.do("fix-ci")  # the same commit is one failure
        self.commit({"a.txt": "a2\n"})
        self.do("fix-ci")
        self.commit({"a.txt": "a3\n"})
        self.assertIn("失敗了 3 次", self.do("stop"))

    def test_ci_that_never_starts(self):
        self.ci("NONE")
        self.to_review()
        self.verdict("pre_approve")
        self.do("merge")
        self.env["F8_NIGHT_CALL"] = "0"
        self.assertIn("CI 沒有啟動", self.do("stop", "merge"))

    def test_a_network_failure_is_tried_again_then_left_to_the_next_shift(self):
        self.to_review()
        self.verdict("pre_approve")
        self.write(self.t + "/offline", "1")
        self.do("merge")
        self.write(self.t + "/offline", "99")
        self.assertIn("網路失敗", self.do("stop"))
        self.assertFalse(os.path.exists(self.job + "/BLOCKED"))
        self.assertIn("未完成：", self.read(self.job + "/PENDING.md"))
        os.unlink(self.t + "/offline")
        self.new_shift()
        self.do("merge")
        self.do("stop", "merge")
        self.assertEqual(self.pr()["state"], "MERGED")

    def test_the_text_of_a_pr_is_no_network_failure(self):
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.write(self.job + "/pr.md", BODY.replace("two files", "retry on rate limit, review owed"))
        self.do("merge", "done", "2")
        self.do("review", "merge")

    def test_the_remote_is_gone(self):
        self.do("step")
        os.rename(self.t + "/remote.git", self.t + "/away")
        self.assertIn("網路失敗", self.do("stop"))
        self.assertFalse(os.path.exists(self.job + "/BLOCKED"))


class Steps(World):
    def test_the_step_and_its_text(self):
        out = self.do("step")
        self.assertIn("步驟 1：a", out)
        self.assertNotIn("步驟 2：b", out)
        self.assertNotIn("標題", out)
        self.assertEqual(self.git("branch", "--show-current"), "night/20261223-a")

    def test_done_needs_a_commit_of_that_step(self):
        self.do("step")
        self.assertIn("沒有記成完成", self.next("done", "1")[1])
        self.commit({"a.txt": "a\n"}, 3)
        self.assertIn("沒有記成完成", self.next("done", "1")[1])
        self.commit({"a.txt": "a2\n"}, 1)
        self.write(self.work + "/stray", "x")
        self.assertIn("沒有記成完成", self.next("done", "1")[1])
        os.unlink(self.work + "/stray")
        self.do("step", "done", "1")

    def test_a_commit_that_nobody_confirmed_is_checked_first(self):
        self.do("step")
        sha = self.commit({"a.txt": "a\n"}, 1)
        self.do("stop", "finish", "killed")
        self.new_shift()
        self.assertIn("步驟 1", self.do("check"))
        self.assertEqual(self.head(), sha)
        self.assertIn("步驟 2", self.do("step", "done", "1"))

    def test_a_failed_step_is_done_again_and_three_times_at_most(self):
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "failed", "1", "red")
        self.do("step", "failed", "1", "red")
        self.assertIn("步驟 1 失敗了 3 次", self.do("stop", "failed", "1", "red"))
        os.unlink(self.job + "/BLOCKED")
        self.new_shift()
        self.do("step")

    def test_no_progress_three_times(self):
        """Shifts that die on the same step."""
        for _ in range(3):
            self.do("step")
            self.new_shift()
        self.assertIn("沒有進展", self.do("stop"))

    def test_uncommitted_work(self):
        self.do("step")
        self.write(self.work + "/a.txt", "a\n")
        self.do("commit")
        self.at += datetime.timedelta(minutes=60)
        self.assertIn("60 minutes", self.do("commit"))
        self.assertIn("沒 commit", self.do("stop"))
        self.assertIn("沒 commit", self.read(self.job + "/PENDING.md"))

    def test_the_hour_is_over(self):
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.at += datetime.timedelta(minutes=60)
        self.do("stop", "done", "1")
        self.assertEqual(self.git("rev-parse", "origin/night/20261223-a"), self.head())  # pushed all the same
        self.new_shift()
        self.assertIn("步驟 2", self.do("step"))

    def test_handoff_after_a_step(self):
        self.order("handoff_after: 1\n")
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.assertIn("交棒", self.do("stop", "done", "1"))
        self.new_shift()
        self.assertIn("步驟 2", self.do("step"))

    def test_accept_fails(self):
        self.do("step")
        self.commit({"a.txt": "broken\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.do("fix-accept", "done", "2")
        self.assertIsNone(self.pr())
        self.commit({"a.txt": "still broken\n"}, 1)
        self.do("fix-accept")
        self.commit({"a.txt": "broken again\n"}, 1)
        self.assertIn("accept.sh 失敗了 3 次", self.do("stop"))

    def test_accept_runs_again_after_the_base_moved(self):
        self.to_review()
        self.verdict("pre_approve")
        self.base_commit({"other.txt": "1\n"})
        self.do("merge")
        self.assertEqual(sum(r[:2] == ["accept", "done"] for r in self.log()), 2)

    def test_accept_that_does_not_end(self):
        self.order(accept="sleep 30\n")
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.env["F8_NIGHT_CALL"] = "1"
        self.assertIn("跑不完", self.do("stop", "done", "2"))

    def test_the_pr_description(self):
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.assertIn("## Work order", self.do("pr", "done", "2"))
        self.write(self.job + "/pr.md", "only a title\n")
        self.do("pr")
        self.write(self.job + "/pr.md", BODY)
        self.do("merge")
        self.write(self.job + "/pr.md", BODY.replace("What it does.", "Better words."))
        self.do("merge")
        self.assertIn("Better words.", self.pr()["body"])

    def test_a_missing_work_order_when_f8_ship_insists(self):
        self.base_commit({".f8-ship.json": '{"gates": "enforce"}\n'})
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.write(self.job + "/pr.md", "# t\n\nno order\n")
        self.do("merge", "done", "2")
        self.do("pr", "merge")
        self.write(self.job + "/pr.md", BODY)
        self.do("merge")
        self.do("review", "merge")

    def test_a_closed_pr_waits_for_the_user(self):
        self.to_review()
        self.write(self.t + "/pr.json", json.dumps({**self.pr(), "state": "CLOSED"}))
        self.assertIn("被關掉", self.do("stop"))

    def test_a_pr_merged_before_the_shift_ended(self):
        self.to_review()
        self.write(self.t + "/pr.json", json.dumps({**self.pr(), "state": "MERGED"}))
        self.new_shift()
        self.do("stop")
        self.assertTrue(os.path.exists(self.job + "/DONE"))

    def test_another_pr_owes_a_review(self):
        self.to_review()
        self.verdict("pre_approve")
        with open(self.ledger, "a") as fh:
            fh.write(json.dumps({"head_sha": BAD_COMMIT, "status": "pending", "pr": 3, "url": "https://example.invalid/pr/3",
                                 "remote_url": self.t + "/remote.git"}) + "\n")
        self.do("merge")
        self.assertIn("欠審查", self.do("stop", "merge"))

    def test_the_look_at_the_interface(self):
        self.base_commit({".f8-ship.json": '{"visual": {"pre": ["*.txt"]}}\n'})
        self.to_review()
        self.verdict("pre_approve")
        self.do("merge")
        self.assertIn("f8-ship visual", self.do("look", "merge"))
        self.do("merge")  # what the look found is asked of f8-ship
        self.do("look", "merge")
        self.do("merge")
        self.do("stop", "merge")
        self.assertTrue(os.path.exists(self.job + "/BLOCKED"))

    def test_a_push_that_is_held_back(self):
        self.do("step")
        self.commit({"a.txt": "gh" + "p_" + "FAKE0TEST0" * 4 + "\n"}, 1)
        self.assertIn("檢查擋下", self.do("fix-push", "done", "1"))

    def test_notes_and_blocks_of_the_agent(self):
        self.do("step")
        self.next("pending", "run this:\n f8-deploy")
        self.next("pending", "run this: f8-deploy")
        self.assertIn("要用付費服務", self.do("stop", "block", "要用付費服務"))
        text = self.read(self.job + "/PENDING.md")
        self.assertEqual(text.count("run this: f8-deploy"), 1)
        self.assertIn("要用付費服務", text)
        self.assertEqual(self.read(self.job + "/BLOCKED"), "要用付費服務\n")

    def test_without_an_order(self):
        self.write(self.job + "/DONE", "")
        self.assertIn("DONE", self.do("stop"))
        self.assertEqual(self.git("branch", "--list", "night/*"), "")
        for args in (["done", "1"], ["finish", "x"], ["nonsense"], ["done", "x"], ["failed", "1", " "]):
            p = subprocess.run([sys.executable, "-B", TOOL, *args], cwd=self.work, capture_output=True, env=self.env)
            self.assertEqual(p.returncode, 2, args)
        self.assertEqual(self.read(self.job + "/LOG.md"), "")

    def test_an_unforeseen_error_ends_the_shift(self):
        self.do("step")
        self.env["F8_NIGHT_SHIP"] = self.t + "/missing"
        self.commit({"a.txt": "a\n"}, 1)
        p = subprocess.run([sys.executable, "-B", TOOL, "done", "1"], cwd=self.work, capture_output=True, text=True,
                           env={**self.env, "F8_NIGHT_NOW": self.at.isoformat()})
        self.assertEqual((p.returncode, p.stdout.split("\n")[0]), (2, "DO stop"))


class Walks(World):
    """Whole nights with things going wrong at random. The seed of a failed one is in its message."""
    SEEDS = range(*map(int, os.environ.get("F8_NIGHT_WALKS", "0-12").split("-")))  # first-end

    def agent(self, rng, action, out):
        """Do what was printed, sometimes badly. Returns the next call."""
        n = self.tick
        if action in ("step", "check"):
            step = re.search(r"步驟 ([0-9]+)", out)[1]
            if action == "step":
                self.commit({"ab"[int(step) - 1] + ".txt": f"{n}\n"}, step)
            return ("failed", step, "red") if rng.random() < 0.1 else ("done", step)
        if action == "commit":
            self.git("commit", "-q", "--no-edit") if self.merging() else self.commit({}, 1)
        elif action == "conflict":
            for name in self.git("diff", "--name-only", "--diff-filter=U").split():
                self.write(f"{self.work}/{name}", f"both {n}\n")
            self.git("add", "-A")
            if rng.random() < 0.7:
                self.git("commit", "-q", "--no-edit")
        elif action == "pr":
            self.write(self.job + "/pr.md", BODY)
        elif action.startswith("fix-"):
            if rng.random() < 0.85:
                self.commit({rng.choice(("a.txt", "b.txt")): f"{n}\n"}, 1)
            if action == "fix-ci" and rng.random() < 0.7:
                self.ci("SUCCESS")
        elif action == "review":
            if rng.random() < 0.9:
                sha = self.head()
                self.assertFalse(self.unanswered(), "a blocked change was sent to another reviewer")
                bad = rng.random() < 0.35
                self.verdict("pre_block" if bad else "pre_approve", sha)
                if bad:
                    self.blocked.append(sha)
        elif action == "merge":
            return ("merge",)
        return ()

    def merging(self):
        return subprocess.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=self.work, env=self.env,
                              capture_output=True).returncode == 0

    def unanswered(self, at="HEAD", base="origin/main"):
        """Blocked commits with the same change in `at`: nothing but merges and empty commits since."""
        self.git("fetch", "-q")
        return [b for b in self.blocked if not self.git("log", "--no-merges", "--format=", "--name-only", f"{b}..{at}",
                                                        f"^{base}")]

    def test_random_nights(self):
        ends = []
        for seed in self.SEEDS:
            if seed != self.SEEDS[0]:
                self.doCleanups()
                self.setUp()
            with self.subTest(seed=seed):
                ends.append(self.walk(random.Random(seed)))
        print("nights:", *ends, file=sys.stderr)
        if len(self.SEEDS) >= 12:
            self.assertIn("merged", ends)  # the walks reach the end, not only the first obstacle

    def walk(self, rng):
        self.blocked, self.tick, call = [], 0, ()
        while self.shift <= 8:
            self.tick += 1
            self.assertLess(self.tick, 150, "no end")
            was = (self.pr() or {}).get("state")
            action, out = self.next(*call)
            now = self.pr()
            if was == "OPEN" and now["state"] == "MERGED":
                self.assertFalse(self.unanswered(now["headRefOid"], "origin/main^1"), "a blocked change was merged")
                self.assertEqual(json.loads(self.read(self.ledger).splitlines()[-1])["status"], "approve")
            call = () if action in ("stop", "again") else self.agent(rng, action, out)
            self.at += datetime.timedelta(minutes=rng.choice((1, 5, 15)))
            if action == "again":
                self.ci("SUCCESS")
            luck = rng.random()  # what the world does meanwhile
            if luck < 0.12:
                self.base_commit({f"other{self.tick}.txt": "x\n"})
            elif luck < 0.17:
                self.base_commit({rng.choice(("a.txt", "b.txt")): f"base {self.tick}\n"})
            elif luck < 0.22:
                self.ci(rng.choice(("FAILURE", "RUN", "SUCCESS")))
                self.env["F8_NIGHT_CALL"] = "2"
            elif luck < 0.27:
                self.write(self.t + "/offline", rng.choice(("1", "2")))
            if os.path.exists(self.job + "/DONE"):
                self.assertEqual(self.pr()["state"], "MERGED")
                return "merged"
            if os.path.exists(self.job + "/BLOCKED"):
                self.assertIn("卡住：", self.read(self.job + "/PENDING.md"))
                return "blocked"
            if action == "stop" or luck > 0.95:  # the shift ended, or was killed
                if action == "stop":
                    self.assertIn("未完成：", self.read(self.job + "/PENDING.md"))
                if self.at.hour >= 7:
                    break
                self.new_shift()
                call = ()
        return "morning"


if __name__ == "__main__":
    unittest.main()
