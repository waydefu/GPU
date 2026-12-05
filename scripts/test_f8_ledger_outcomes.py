#!/usr/bin/env python3
"""Offline tests for f8_ledger_outcomes.py (synthetic repo data only; includes the red controls from FREEZE.md)."""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("outcomes", os.path.join(os.path.dirname(__file__), "f8_ledger_outcomes.py"))
O = importlib.util.module_from_spec(spec)
spec.loader.exec_module(O)

NOW = O.parse_time("2026-12-30T00:00:00Z")


def pr(n, merged_at="2026-12-01T00:00:00Z", files=("a.py",), title="feat: x", runs=("success",), **kw):
    d = {"number": n, "title": title, "body": "", "merged": bool(merged_at), "merged_at": merged_at,
         "merge_sha": "abcdef1234567" if n == 1 else None, "files": None if files is None else list(files),
         "check_conclusions": None if runs is None else list(runs), "errors": []}
    d.update(kw)
    return d


def other(n, title, files, at="2026-12-03T00:00:00Z", body=""):
    return {"number": n, "title": title, "body": body, "merged_at": at, "files": files}


def run(prs, others=(), commits=(), now=NOW, fill=True):
    """fill adds 9 unrelated merged PRs so that no analysed file reaches the 20% hub threshold by accident."""
    allp = list(prs) + ([pr(100 + i, files=["filler%d" % i]) for i in range(9)] if fill else [])
    return O.compute({p["number"]: p for p in allp}, list(others), list(commits), now)


class Merged(unittest.TestCase):
    def test_merged_true_false(self):
        r = run([pr(1), pr(2, merged_at=None)])
        self.assertTrue(r[1]["merged"])
        self.assertFalse(r[2]["merged"])

    def test_unmerged_rest_null(self):
        r = run([pr(2, merged_at=None)])[2]
        self.assertEqual([r["reverted"], r["fixed_after"], r["reworked"]], [None, None, None])


class Ci(unittest.TestCase):
    def test_pass_and_fail(self):
        self.assertTrue(run([pr(1, runs=("success", "skipped"))])[1]["ci_never_failed"])
        for bad in ("failure", "timed_out", "cancelled", "action_required"):
            self.assertFalse(run([pr(1, runs=("success", bad))])[1]["ci_never_failed"], bad)

    def test_no_runs_null(self):
        self.assertIsNone(run([pr(1, runs=())])[1]["ci_never_failed"])
        self.assertIsNone(run([pr(1, runs=None)])[1]["ci_never_failed"])


class Reverted(unittest.TestCase):
    def test_revert_pr_mentions_number(self):
        r = run([pr(1)], [other(9, "Revert \"feat: x\"", [], body="Reverts #1")])
        self.assertTrue(r[1]["reverted"])

    def test_revert_commit_mentions_sha(self):
        c = {"sha": "ffff", "message": "Revert change abcdef1", "date": "2026-12-02T00:00:00Z"}
        self.assertTrue(run([pr(1)], [], [c])[1]["reverted"])

    def test_negatives(self):
        # no Revert prefix / other number (#12 must not match #1) / outside the 7 days
        cases = [other(9, "chore: x", [], body="mentions #1"),
                 other(9, "Revert y", [], body="Reverts #12"),
                 other(9, "Revert x", [], body="#1", at="2026-12-09T00:00:00Z")]
        for o in cases:
            self.assertFalse(run([pr(1)], [o])[1]["reverted"], o)


class FixedAfter(unittest.TestCase):
    def test_positive_titles(self):
        for t in ("fix: y", "Hotfix z", "docs: 勘誤", "erratum for x", "修正 foo"):
            r = run([pr(1)], [other(5, t, ["a.py"])])[1]
            self.assertTrue(r["fixed_after"], t)
            self.assertEqual(r["fixed_by"], [5])

    def test_red_hub_only_overlap(self):
        # HANDOFF.md touched by all 3 PRs (>20%): sharing only it must not count
        prs = [pr(1, files=["HANDOFF.md", "a.py"]), pr(2, files=["HANDOFF.md", "b.py"]), pr(3, files=["HANDOFF.md", "c.py"])]
        r = run(prs, [other(5, "fix: y", ["HANDOFF.md", "z.py"])], fill=False)
        self.assertFalse(r[1]["fixed_after"])

    def test_red_over_seven_days(self):
        r = run([pr(1)], [other(5, "fix: y", ["a.py"], at="2026-12-08T00:00:01Z")])
        self.assertFalse(r[1]["fixed_after"])

    def test_red_title_mismatch(self):
        for t in ("feat: y", "prefix: y", "docs: y"):
            self.assertFalse(run([pr(1)], [other(5, t, ["a.py"])])[1]["fixed_after"], t)

    def test_no_shared_file(self):
        self.assertFalse(run([pr(1)], [other(5, "fix: y", ["q.py"])])[1]["fixed_after"])

    def test_before_merge_does_not_count(self):
        r = run([pr(1)], [other(5, "fix: y", ["a.py"], at="2026-11-30T00:00:00Z")])
        self.assertFalse(r[1]["fixed_after"])

    def test_unfetched_candidate_files_is_null(self):
        self.assertIsNone(run([pr(1)], [other(5, "fix: y", None)])[1]["fixed_after"])


class Hub(unittest.TestCase):
    def prs(self, k, n=5):  # k of n PRs touch h.md
        return {i: pr(i, files=["h.md", "x%d" % i] if i <= k else ["x%d" % i]) for i in range(1, n + 1)}

    def test_boundary_exactly_20_percent_is_hub(self):
        self.assertIn("h.md", O.hub_files(self.prs(1)))  # 1 of 5

    def test_below_20_percent_not_hub(self):
        self.assertEqual(O.hub_files(self.prs(1, n=6)), set())  # 1 of 6

    def test_unmerged_and_unknown_files_ignored(self):
        p = self.prs(1, n=7)  # 1 of 7 would not be a hub
        p[2]["merged_at"] = None
        p[3]["files"] = None
        self.assertIn("h.md", O.hub_files(p))  # 1 of 5 known merged


class Reworked(unittest.TestCase):
    FIX = [other(5, "fix: y", ["a.py"])]

    def test_true_via_fix(self):
        self.assertTrue(run([pr(1)], self.FIX)[1]["reworked"])

    def test_true_via_revert(self):
        self.assertTrue(run([pr(1)], [other(9, "Revert x", [], body="#1")])[1]["reworked"])

    def test_false(self):
        self.assertIs(run([pr(1)])[1]["reworked"], False)

    def test_null_when_under_seven_days(self):
        r = run([pr(1)], self.FIX, now=O.parse_time("2026-12-07T00:00:00Z"))[1]
        self.assertIsNone(r["reworked"])
        self.assertTrue(r["fixed_after"])  # fields themselves are still reported

    def test_seven_days_exact_is_complete(self):
        self.assertIs(run([pr(1)], now=O.parse_time("2026-12-08T00:00:00Z"))[1]["reworked"], False)

    def test_null_when_unmerged(self):
        self.assertIsNone(run([pr(2, merged_at=None)])[2]["reworked"])

    def test_null_when_components_unknown(self):
        r = O.compute({1: pr(1, files=None)}, [], [], NOW)[1]
        self.assertIsNone(r["fixed_after"])
        self.assertIsNone(r["reworked"])
        r = O.compute({1: pr(1)}, None, None, NOW)[1]
        self.assertEqual([r["reverted"], r["fixed_after"], r["reworked"]], [None, None, None])


class Fetch(unittest.TestCase):
    def setUp(self):
        self.orig = O.gh_get
        self.addCleanup(setattr, O, "gh_get", self.orig)

    def test_api_failure_gives_null_and_errors(self):
        def boom(path, timeout):
            raise O.ApiError("repos/x/y/pulls/1: HTTP 404")
        O.gh_get = boom
        p = O.fetch_pr("x/y", 1, 5)
        self.assertEqual(p["errors"], ["repos/x/y/pulls/1: HTTP 404"])
        r = O.compute({1: p}, [], [], NOW)[1]
        self.assertEqual([r[f] for f in O.FIELDS], [None] * 5)
        self.assertTrue(r["errors"])

    def test_partial_failure_keeps_other_fields(self):
        def fake(path, timeout):
            if path.startswith("repos/x/y/pulls/1?") or path == "repos/x/y/pulls/1":
                return {"title": "t", "merged_at": "2026-12-01T00:00:00Z", "merge_commit_sha": "s"}
            if "/files" in path:
                return [{"filename": "a.py"}]
            raise O.ApiError("commits: rate limited")
        O.gh_get = fake
        p = O.fetch_pr("x/y", 1, 5)
        self.assertTrue(p["merged"])
        self.assertEqual(p["files"], ["a.py"])
        self.assertIsNone(p["check_conclusions"])
        self.assertEqual(len(p["errors"]), 1)

    def test_pagination(self):
        calls = []

        def fake(path, timeout):
            calls.append(path)
            return list(range(100)) if path.endswith("page=1") else [1]
        O.gh_get = fake
        self.assertEqual(len(O.pages("repos/x/y/z", 5)), 101)
        self.assertEqual(len(calls), 2)


class Collect(unittest.TestCase):
    def test_dedupe_and_earliest(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "proj"))
            rows = [{"type": "pr-link", "sessionId": "s1", "prNumber": 7, "prRepository": "o/r", "prUrl": "u", "timestamp": "2026-12-02T00:00:00Z"},
                    {"type": "pr-link", "sessionId": "s2", "prNumber": 7, "prRepository": "o/r", "prUrl": "u", "timestamp": "2026-12-01T00:00:00Z"},
                    {"type": "user"}, {"type": "pr-link", "sessionId": "s1", "prNumber": 8, "prRepository": "o/r"}]
            with open(os.path.join(d, "proj", "a.jsonl"), "w") as f:
                f.write("\n".join(json.dumps(r) for r in rows) + "\nnot json \"pr-link\"\n")
            found = O.collect(d)
        self.assertEqual(sorted(found), [("o/r", 7), ("o/r", 8)])
        self.assertEqual(found[("o/r", 7)]["sessions"], {"s1", "s2"})
        self.assertEqual(found[("o/r", 7)]["first"], "2026-12-01T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
