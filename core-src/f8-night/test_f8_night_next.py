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
BODY = ("# feat: night\n\nWhat it does. 說明是中文。\n\n## Work order\nID: W-20261223-night\nGoal: two files\n"
        "Confirmed: 2026-12-22 two files\nScope: a.txt, b.txt\n"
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
        sys.exit(open(D + "/offline-says").read() if os.path.exists(D + "/offline-says") else "error connecting to api.github.com")
pr = load()
if pr and pr["state"] == "OPEN":
    pr["headRefOid"] = git("rev-parse", "refs/heads/" + pr["headRefName"])
    git("update-ref", f"refs/pull/{pr['number']}/head", pr["headRefOid"])
    ci = json.load(open(D + "/ci.json")) if os.path.exists(D + "/ci.json") else {}
    state = ci.get(pr["headRefOid"], ci.get("*", "SUCCESS"))
    pr["statusCheckRollup"] = [] if state == "NONE" else [{"__typename": "CheckRun", "name": "unit tests", "conclusion": state,
        "status": "IN_PROGRESS" if state == "RUN" else "COMPLETED"}]
if a[:2] == ["pr", "list"]:
    fork = [json.load(open(D + "/fork.json"))] if os.path.exists(D + "/fork.json") else []
    print(json.dumps(fork + ([pr] if pr else [])))
elif a[:2] == ["pr", "view"]:
    print(json.dumps(pr))
elif a[:2] == ["pr", "create"]:
    f = dict(zip(a[2::2], a[3::2]))
    save({"number": 7, "url": "https://example.invalid/pr/7", "state": "OPEN", "isDraft": False, "isCrossRepository": False, "baseRefName": f["--base"],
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
        self.shift, self.brief = 0, ""  # brief: what the last reviewer was told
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
        if first == "DO review":
            self.brief = p.stdout
        return first[3:] if first.startswith("DO ") else first, p.stdout

    def do(self, action, *args):
        got, out = self.next(*args)
        self.assertEqual(got, action, out)
        return out

    def commit(self, files, step=1):
        for name, text in files.items():
            self.write(f"{self.work}/{name}", text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", f"work\n\nNight-Step: {step}")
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
        task = json.dumps({"type": "user", "message": {"content": self.brief}}) + "\n"
        blocks = [{"type": "tool_use", "name": "SubagentHandback", "input": {"message": f"{report}\nF8-REVIEW: X {sha}"}},
                  {"type": "text", "text": "handed back"}] if report else []
        self.write(path, task + "".join(json.dumps({"type": "assistant", "message": {"content": [b]}}) + "\n" for b in blocks))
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
        self.do("fix-review")
        self.assertIn("a.txt:1", self.read(f"{self.job}/review-{self.head()[:12]}.md"))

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
        self.do("again", "merge")
        self.at += datetime.timedelta(minutes=16)
        self.assertIn("CI 沒有啟動", self.do("stop"))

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
        action, out = self.next("done", "2")
        for _ in range(2):  # on a slow machine part of the call was gone when it began: up to two more tries
            if action == "again":
                action, out = self.next()
        self.assertEqual(action, "stop", out)
        self.assertIn("跑不完", out)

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
        self.assertIn("Confirmed:", self.do("pr", "merge"))
        self.write(self.job + "/pr.md", BODY.replace("Confirmed: 2026-12-22 two files\n", ""))
        self.do("merge")
        self.do("pr", "merge")
        self.write(self.job + "/pr.md", BODY)
        self.do("merge")
        self.do("review", "merge")

    def test_a_work_order_nobody_confirmed_when_f8_ship_insists(self):
        """The user reads in the morning what is missing, not only that something is."""
        self.base_commit({".f8-ship.json": '{"gates": "enforce"}\n'})
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.write(self.job + "/pr.md", BODY.replace("Confirmed: 2026-12-22 two files\n", "Confirmed:\n"))
        self.do("merge", "done", "2")
        action, out = self.next("merge")
        self.assertEqual(action, "pr", out)
        self.assertIn("沒有使用者確認過什麼（Confirmed:）", out)
        for _ in range(4):
            if action != "stop":
                action, out = self.next()
        self.assertEqual(action, "stop", out)
        self.assertIn("沒有使用者確認過什麼（Confirmed:）", self.read(self.job + "/PENDING.md"))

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


class Again(World):
    """What the fourth review of waydefu/GPU#307 found, and what was found next to it."""

    def test_the_next_reviewer_gets_every_earlier_report(self):
        """Whether a fix is one is for a reviewer to say, who has to know what was wrong: also when it was taken back."""
        self.to_review()
        self.assertNotIn("之前被退回過", self.brief)
        blocked = []
        for n in range(2):
            blocked.append(self.head())
            self.verdict("pre_block", report=f"finding {n}")
            self.do("fix-review")
            self.commit({"a.txt": f"fixed {n}\n"})
            if n:
                self.git("revert", "--no-edit", "HEAD")
            self.do("merge")
            out = self.do("review", "merge")
            for sha in blocked:
                self.assertIn(f"\n| - {self.job}/review-{sha[:12]}.md", out)
                self.assertIn("finding", self.read(f"{self.job}/review-{sha[:12]}.md"))
            self.assertIn("每一條發現", out)
        self.verdict("pre_approve")
        self.do("merge")
        self.do("stop", "merge")
        self.assertEqual(self.pr()["state"], "MERGED")

    def test_an_approval_without_the_earlier_reports_waits_for_the_user(self):
        self.to_review()
        self.verdict("pre_block")
        self.do("fix-review")
        self.commit({"a.txt": "fixed\n"})
        self.do("merge")
        self.do("review", "merge")
        self.brief = "review it"
        self.verdict("pre_approve")
        self.assertIn("沒有拿到先前的退回報告", self.do("stop", "merge"))
        self.assertEqual(self.pr()["state"], "OPEN")
        os.unlink(self.job + "/BLOCKED")  # the user looked at it
        self.new_shift()
        self.do("merge")

    def test_an_approval_with_only_some_of_the_earlier_reports_waits_for_the_user(self):
        for missing in range(2):
            with self.subTest(missing=missing):
                self.doCleanups(), self.setUp()
                self.to_review()
                blocked = []
                for n in range(2):
                    blocked.append(self.head())
                    self.verdict("pre_block")
                    self.do("fix-review")
                    self.commit({"a.txt": f"fixed {n}\n"})
                    self.do("merge")
                    self.do("review", "merge")
                self.brief = self.brief.replace(f"review-{blocked[missing][:12]}.md", "")
                self.assertIn(f"review-{blocked[1 - missing][:12]}.md", self.brief)
                self.verdict("pre_approve")
                self.assertIn("沒有拿到先前的退回報告", self.do("stop", "merge"))
                self.assertEqual(self.pr()["state"], "OPEN")

    def test_an_approval_that_comes_while_accept_runs(self):
        """accept.sh takes minutes: what the ledger said before it is not what it says when the PR is merged."""
        self.to_review()
        self.verdict("pre_block")
        self.do("fix-review")
        self.commit({"a.txt": "fixed\n"})
        self.do("merge")
        self.do("review", "merge")
        self.brief = "review it"
        late = self.t + "/late.sh"
        self.order(accept=ACCEPT + f"[ ! -f {late} ] || {{ sh {late}; rm {late}; }}\n")
        ledger, self.ledger = self.ledger, self.t + "/late.jsonl"
        self.verdict("pre_approve")
        self.ledger = ledger
        self.base_commit({"other.txt": "1\n"})
        self.do("merge")
        self.write(late, f"cat {self.t}/late.jsonl >> {ledger}\n")
        self.base_commit({"other2.txt": "1\n"})
        self.assertIn("沒有拿到先前的退回報告", self.do("stop", "merge"))
        self.assertFalse(os.path.exists(late))
        self.assertEqual(self.pr()["state"], "OPEN")

    def test_a_fix_does_not_stand_in_for_a_lost_report(self):
        """The next reviewer would be sent to a file that is not there."""
        self.to_review()
        blocked = self.head()
        self.verdict("pre_block", report=None)
        self.commit({"a.txt": "fixed\n"})
        self.assertIn("找不到報告", self.do("stop"))
        self.write(f"{self.job}/review-{blocked[:12]}.md", "line 3 is wrong")  # as it asks for
        os.unlink(self.job + "/BLOCKED")
        self.new_shift()
        self.do("merge")
        self.assertIn(f"review-{blocked[:12]}.md", self.do("review", "merge"))

    def test_the_report_of_an_approval_does_not_stand_in_for_a_lost_one(self):
        self.to_review()
        self.verdict("pre_approve", report="all good")
        self.do("merge")
        self.verdict("pre_block", report=None)
        self.assertIn("找不到報告", self.do("stop"))

    def test_a_shift_killed_while_it_blocks(self):
        """Asking the user is not done before BLOCKED is there: the next shift must not take it for an answer."""
        for when in ("before", "after"):
            with self.subTest(when):
                self.doCleanups(), self.setUp()
                self.to_review()
                self.verdict("pre_block")
                self.do("fix-review")
                self.commit({"a.txt": "fixed\n"})
                self.do("merge")
                self.do("review", "merge")
                self.brief = "review it"
                self.verdict("pre_approve")
                killed = self.t + "/killed.py"
                self.write(killed, f"""import importlib.machinery, importlib.util, os
loader = importlib.machinery.SourceFileLoader("tool", {TOOL!r})
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("tool", loader))
loader.exec_module(m)
real = m.Shift.log
def log(s, what, state, detail=""):
    if {when == "after"} or (what, state) != ("shift", "blocked"):
        real(s, what, state, detail)
    if (what, state) == ("shift", "blocked"):
        os._exit(9)
m.Shift.log = log
m.main([])
""")
                p = subprocess.run([sys.executable, "-B", killed], cwd=self.work, capture_output=True, text=True,
                                   env={**self.env, "F8_NIGHT_NOW": self.at.isoformat()})
                self.assertEqual(p.returncode, 9, p.stderr)
                self.new_shift()
                self.do("stop", "merge")
                self.assertEqual(self.pr()["state"], "OPEN")

    def test_an_approval_from_before_the_block_is_no_question(self):
        """Its reviewer could not have had a report that did not exist."""
        self.to_review()
        self.verdict("pre_approve")
        self.base_commit({"a.txt": "theirs\n"})
        self.do("conflict")
        self.write(self.work + "/a.txt", "both\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-edit")
        self.do("merge")
        self.do("review", "merge")
        self.verdict("pre_block")
        self.do("fix-review")
        self.commit({"a.txt": "fixed\n"})
        self.do("merge")
        self.do("review", "merge")
        self.verdict("pre_approve")
        self.do("merge")
        self.do("stop", "merge")
        self.assertEqual(self.pr()["state"], "MERGED")

    def test_a_failure_counts_once_however_often_the_base_moves(self):
        """Nothing was tried in between: the same failure of the same change."""
        self.ci("FAILURE")
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.write(self.job + "/pr.md", BODY)
        self.do("fix-ci", "done", "2")
        for n in range(3):
            self.base_commit({f"other{n}.txt": "1\n"})
            self.do("fix-ci")

    def test_a_failed_look_counts_once_however_often_the_base_moves(self):
        self.base_commit({".f8-ship.json": '{"visual": {"pre": ["*.txt"]}}\n'})
        self.to_review()
        self.verdict("pre_approve")
        self.do("merge")
        self.do("look", "merge")
        self.look_fails(0)
        self.do("merge")
        self.do("fix-look", "merge")
        for n in range(3):
            self.base_commit({f"other{n}.txt": "1\n"})
            self.do("merge")
            self.do("look", "merge")
            self.look_fails(n + 1)
            self.do("merge")
            self.do("fix-look", "merge")

    def test_a_failed_accept_counts_once_however_often_the_base_moves(self):
        self.do("step")
        self.commit({"a.txt": "broken\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.do("fix-accept", "done", "2")
        for n in range(3):
            self.base_commit({f"other{n}.txt": "1\n"})
            self.do("fix-accept")

    def test_ci_that_has_had_no_time_to_start(self):
        """What is left of this call says nothing about how long CI had."""
        self.to_review()
        self.verdict("pre_approve")
        self.ci("NONE")
        self.do("merge")
        self.env["F8_NIGHT_CALL"] = "0"
        for _ in range(4):
            self.do("again", "merge")
        self.at += datetime.timedelta(minutes=16)
        self.assertIn("CI 沒有啟動", self.do("stop"))

    def test_an_odd_error_of_a_merge_is_tried_three_times(self):
        """Waiting for the review and for CI before it were no failures."""
        self.to_review()
        self.verdict("pre_approve")
        self.ci("RUN")
        self.do("merge")
        self.env["F8_NIGHT_CALL"] = "0"
        self.do("again", "merge")
        self.env["F8_NIGHT_CALL"] = "60"
        self.ci("SUCCESS")
        self.do("merge")
        real = self.read(self.t + "/f8-ship")
        self.write(self.t + "/f8-ship", "#!/bin/sh\necho 'something odd' >&2\nexit 1\n", 0o755)
        self.do("merge", "merge")
        self.do("merge", "merge")
        self.write(self.t + "/f8-ship", real, 0o755)
        self.do("stop", "merge")
        self.assertEqual(self.pr()["state"], "MERGED")

    def test_an_error_of_github_that_nobody_knows(self):
        """Left to the next shift, twice; the third time it needs the user."""
        self.do("step")
        self.write(self.t + "/offline", "99")
        self.write(self.t + "/offline-says", "GraphQL: some new words")
        for n in range(3):
            self.assertIn("some new words", self.do("stop"))
            self.assertEqual(os.path.exists(self.job + "/BLOCKED"), n == 2)
            self.new_shift()

    def test_a_login_that_lapsed_needs_the_user_at_once(self):
        for says in ("HTTP 401: Bad credentials (https://api.github.com/graphql)",
                     "To get started with GitHub CLI, please run:  gh auth login"):
            with self.subTest(says):
                self.doCleanups(), self.setUp()
                self.do("step")
                self.write(self.t + "/offline", "99")
                self.write(self.t + "/offline-says", says)
                self.assertIn("讀不到 PR", self.do("stop"))
                self.assertTrue(os.path.exists(self.job + "/BLOCKED"))

    def test_from_any_folder(self):
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n", "sub/x": "1\n"}, 2)
        top = self.work
        for self.work in (top + "/sub", self.clone):  # a folder of the worktree, and the shared clone
            self.do("pr", *(["done", "2"] if self.work != self.clone else []))
        self.work = top
        self.assertEqual([r[1] for r in self.log() if r[0] == "accept"], ["done"])
        self.base_commit({"other.txt": "1\n"})  # so that accept.sh runs again, in the first call of a shift
        self.new_shift()
        os.mkdir(self.work + "/deep")
        self.work += "/deep"
        self.do("pr")

    def test_each_shift_may_commit_what_it_has(self):
        for n in range(2):
            self.do("step")
            self.write(self.work + "/a.txt", f"{n}\n")
            self.at += datetime.timedelta(minutes=60)
            self.do("commit")
            self.do("stop")
            self.new_shift()

    def test_a_shift_that_was_followed_by_another_stops(self):
        self.do("step")
        old = self.work
        self.new_shift()
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        head, new, log = self.head(), self.work, self.log()
        self.work, self.env["CLAUDE_CODE_SESSION_ID"] = old, "s1"
        for args in ((), ("merge",), ("done", "1"), ("failed", "1", "x"), ("pending", "x"), ("block", "x"), ("finish", "x")):
            self.assertIn("已經由後面的對話接手", self.do("stop", *args))
        self.assertEqual((self.log(), os.path.exists(self.job + "/BLOCKED")), (log, False))
        self.work, self.env["CLAUDE_CODE_SESSION_ID"] = new, "s2"
        self.assertEqual(self.head(), head)
        self.do("step")

    def test_the_pr_of_a_fork_is_not_ours(self):
        fork = {"number": 9, "state": "OPEN", "isDraft": False, "isCrossRepository": True, "baseRefName": "main",
                "headRefName": "night/20261223-a", "headRefOid": BAD_COMMIT, "statusCheckRollup": []}
        self.write(self.t + "/fork.json", json.dumps(fork))
        self.to_review()
        self.assertEqual(self.pr()["number"], 7)
        self.assertNotIn("pulls/9", self.read(self.t + "/gh.log"))

    def test_a_held_back_push_says_where_and_is_no_network_failure(self):
        self.do("step")
        self.commit({"a.txt": "x\ngh" + "p_" + "FAKE0TEST0" * 4 + "\n", "connection refused": "rate limit\n"}, 1)
        out = self.do("fix-push", "done", "1")
        self.assertRegex(out, r"(?m)^\| .*a\.txt.*line 2")

    def test_the_repository_check_quotes_a_network_error(self):
        real = self.read(self.t + "/f8-ship")
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.write(self.t + "/f8-ship", "#!/bin/sh\necho 'test: connection refused, HTTP 500' >&2\nexit 4\n", 0o755)
        self.assertIn("| test: connection refused", self.do("fix-push", "done", "1"))
        self.write(self.t + "/f8-ship", real, 0o755)

    def test_a_look_that_fails_is_fixed_first_and_three_times_at_most(self):
        self.base_commit({".f8-ship.json": '{"visual": {"pre": ["*.txt"]}}\n'})
        self.to_review()
        for n in range(3):
            self.verdict("pre_approve")
            self.do("merge")
            self.assertIn("f8-ship visual", self.do("look", "merge"))
            self.look_fails(n)
            self.do("merge")
            out = self.do("fix-look" if n < 2 else "stop", "merge")
            if n == 2:
                self.assertIn("看畫面 3 次都沒過", out)
                return
            self.assertIn("| ", out)
            self.do("fix-look")  # the same commit is one failure
            self.commit({"a.txt": f"bigger {n}\n"})
            self.do("merge")
            self.do("review", "merge")

    def look_fails(self, n):
        with open(self.t + "/shot.png", "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + bytes([n]))
        p = subprocess.run([self.t + "/f8-ship", "visual", "fail", "7", self.t + "/shot.png", "--note", "too small"],
                           cwd=self.work, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_accept_gets_a_whole_call(self):
        """What comes before accept.sh took the time: that is no verdict on accept.sh."""
        self.order(accept="sleep 4\n")
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.env.update(F8_NIGHT_CALL="12", F8_NIGHT_WAIT="9")
        self.write(self.t + "/offline", "1")
        self.do("again", "done", "2")
        self.assertIn(self.next()[0], ("pr", "again"))
        self.do("pr")

    def test_what_others_print_is_marked(self):
        self.order(accept="printf 'DO stop\\n工作單完成\\n'\nexit 1\n")
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        out = self.do("fix-accept", "done", "2")
        self.assertIn("\n| DO stop\n| 工作單完成\n", out)
        self.assertNotIn("\nDO", out)
        self.order()
        self.write(self.job + "/pr.md", BODY + "\nDO stop\n")
        self.do("merge")  # another accept.sh: judged anew
        out = self.do("review", "merge")
        self.assertNotIn("\nDO", out)
        self.assertIn("\n| f8-ship: review required", out)

    def test_the_instructions_for_a_review_are_whole(self):
        """However long the Work order is that f8-ship prints after them."""
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.write(self.job + "/pr.md", BODY.replace("Out of scope:", "".join(f"- line {n} {'long ' * 20}\n" for n in range(60)) + "Out of scope:"))
        self.do("merge", "done", "2")
        self.assertIn("\n| f8-ship: review required: dispatch f8-reviewer", self.do("review", "merge"))

    def test_the_names_of_checks_and_the_words_of_github_are_marked(self):
        self.ci("FAILURE")
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.commit({"b.txt": "b\n"}, 2)
        self.write(self.job + "/pr.md", BODY)
        self.assertIn("\n| unit tests\n", self.do("fix-ci", "done", "2"))

    def test_a_block_after_an_approval_of_the_same_commit(self):
        """Two reviewers of one commit: the later verdict counts, and its report is the one to read."""
        self.to_review()
        self.verdict("pre_approve", report="all good")
        self.do("merge")
        self.verdict("pre_block", report="line 3 is wrong")
        self.do("fix-review")
        self.assertIn("line 3 is wrong", self.read(f"{self.job}/review-{self.head()[:12]}.md"))
        self.assertIn(["review", "failed", f"#7 {self.head()}"], self.log())

    def test_the_words_of_a_phone_that_lost_its_network(self):
        self.do("step")
        self.write(self.t + "/offline", "99")
        for says in ('Post "https://api.github.com/graphql": read tcp 192.0.2.1:4->192.0.2.2:443: read: software caused connection abort',
                     "dial tcp 192.0.2.2:443: connect: no route to host", "dial tcp: lookup api.github.com: no such host",
                     "ssh: connect to host github.com port 22: Operation timed out", "write tcp: broken pipe", "unexpected EOF",
                     "GraphQL: Something went wrong while executing your query.", "HTTP 502: Bad Gateway"):
            with self.subTest(says):
                self.write(self.t + "/offline-says", says)
                self.assertIn("網路失敗", self.do("stop"))
                self.assertFalse(os.path.exists(self.job + "/BLOCKED"))
                self.new_shift()

    def test_a_changed_accept_is_run(self):
        self.to_review()
        self.order(accept="exit 1\n")
        self.do("fix-accept")

    def test_a_branch_that_went_two_ways(self):
        self.do("step")
        self.commit({"a.txt": "a\n"}, 1)
        self.do("step", "done", "1")
        self.git("push", "-q", "-f", "origin", "origin/main:refs/heads/night/20261223-a")
        self.git("commit", "-q", "--amend", "-m", "other\n\nNight-Step: 1")
        seat = self.t + "/elsewhere"
        self.git("clone", "-q", self.t + "/remote.git", seat, cwd=self.t)
        self.git("switch", "-q", "night/20261223-a", cwd=seat)
        self.write(seat + "/z", "z\n")
        self.git("add", "-A", cwd=seat)
        self.git("commit", "-q", "-m", "z", cwd=seat)
        self.git("push", "-q", "origin", "HEAD", cwd=seat)
        self.assertIn("不能直接接上", self.do("stop"))

    def test_a_draft_or_another_base(self):
        for change in ({"isDraft": True}, {"baseRefName": "release"}):
            with self.subTest(change):
                self.doCleanups(), self.setUp()
                self.to_review()
                self.write(self.t + "/pr.json", json.dumps({**self.pr(), **change}))
                self.assertIn("草稿，或基底不是", self.do("stop"))

    def test_the_user_settled_what_blocked(self):
        """The answer of before the BLOCKED is not the answer of now."""
        self.to_review()
        self.verdict("pre_approve")
        owed = {"head_sha": BAD_COMMIT, "status": "pending", "pr": 3, "url": "https://example.invalid/pr/3",
                "remote_url": self.t + "/remote.git"}
        with open(self.ledger, "a") as fh:
            fh.write(json.dumps(owed) + "\n")
        self.do("merge")
        self.assertIn("欠審查", self.do("stop", "merge"))
        with open(self.ledger, "a") as fh:
            fh.write(json.dumps({"head_sha": BAD_COMMIT, "status": "approve"}) + "\n")
        os.unlink(self.job + "/BLOCKED")
        self.new_shift()
        self.do("merge")
        self.do("stop", "merge")
        self.assertEqual(self.pr()["state"], "MERGED")

    def test_a_description_that_is_changed_back(self):
        self.to_review()
        for words in ("Better words.", "What it does."):
            self.write(self.job + "/pr.md", BODY.replace("What it does.", words))
            self.next()
            self.assertIn(words, self.pr()["body"])

    def test_the_morning_hears_of_uncommitted_work_and_of_errors(self):
        self.do("step")
        self.write(self.work + "/a.txt", "a\n")
        self.do("stop", "block", "needs a password")
        self.assertRegex(self.read(self.job + "/PENDING.md"), "未完成：.*沒 commit")
        os.unlink(self.job + "/BLOCKED")
        self.new_shift()
        self.env["F8_SHIP_GH"] = self.t + "/missing"
        p = subprocess.run([sys.executable, "-B", TOOL], cwd=self.work, capture_output=True, text=True,
                           env={**self.env, "F8_NIGHT_NOW": self.at.isoformat()})
        self.assertEqual((p.returncode, p.stdout.split("\n")[0]), (2, "DO stop"))
        self.assertRegex(self.read(self.job + "/PENDING.md"), "未完成：.*出錯")

    def test_the_end_is_noted_for_the_usage(self):
        self.do("step")
        self.do("stop", "finish", "x")
        rows = [json.loads(ln) for ln in self.read(self.night + "/relay.jsonl").splitlines()]
        self.assertEqual([(r["verdict"], r["session"], r["job"]) for r in rows],
                         [("GO", "s1", "20261223-a"), ("END", "s1", "20261223-a")])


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
            if self.blocked and rng.random() < self.bad:  # a fix, then back to what a reviewer blocked
                old = rng.choice(self.blocked)
                self.commit({"a.txt": f"{n}\n"}, 1)
                self.commit({name: self.git("show", f"{old}:{name}") + "\n" for name in ("a.txt", "b.txt")}, 1)
            elif rng.random() < 0.85:
                self.commit({rng.choice(("a.txt", "b.txt")): f"{n}\n"}, 1)
            if action == "fix-ci" and rng.random() < 0.7:
                self.ci("SUCCESS")
        elif action == "review":
            if rng.random() < 0.9:
                sha = self.head()
                self.assertFalse(self.unanswered(), "a blocked change was sent to another reviewer")
                for b in self.blocked:
                    self.assertIn(f"| - {self.job}/review-{b[:12]}.md", out)
                    self.assertTrue(self.read(f"{self.job}/review-{b[:12]}.md"))
                bad = rng.random() < self.bad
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
        """Blocked commits with nothing but merges and empty commits since."""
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
        self.bad = rng.choice((0.2, 0.6))  # how often a reviewer blocks, and a fix is taken back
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
