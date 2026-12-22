#!/usr/bin/env python3
import contextlib
import datetime
import importlib.util
import io
import json
import os
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("c", os.path.join(os.path.dirname(__file__), "f8_cost_share.py"))
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)

D = datetime.date
SYS, APP = "-root-projects-waydefu-GPU", "-root-projects-shop"


def msg(ts, mid, model="claude-sonnet-5-5", req="r", **usage):
    return json.dumps({"timestamp": ts, "type": "assistant", "requestId": req,
                       "message": {"id": mid, "role": "assistant", "model": model, "usage": usage}}) + "\n"


def write(root, rel, *lines):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("".join(lines))


def one(root, first, last, **kw):
    return C.measure(root, [(first, last)], **kw)[0]


class Cost(unittest.TestCase):
    def test_each_token_kind_at_its_price(self):
        m = 1_000_000
        self.assertAlmostEqual(C.cost("claude-sonnet-5-5", {"input_tokens": m}), 2.0)
        self.assertAlmostEqual(C.cost("claude-sonnet-5-5", {"output_tokens": m}), 10.0)
        self.assertAlmostEqual(C.cost("claude-sonnet-5-5", {"cache_read_input_tokens": m}), 0.10)
        self.assertAlmostEqual(C.cost("claude-fable-5-2", {"cache_read_input_tokens": m}), 0.20)
        self.assertAlmostEqual(C.cost("claude-opus-5-5", {"output_tokens": m}), 20.0)

    def test_the_5_6_models_and_mythos_have_a_price(self):
        m = 1_000_000
        each = {"input_tokens": m, "output_tokens": m, "cache_read_input_tokens": m}
        for model, dollars in (("claude-opus-5-6", 24.20), ("claude-sonnet-5-6", 12.10), ("claude-mythos-5-2", 48.20)):
            self.assertAlmostEqual(C.cost(model, each), dollars, msg=model)

    def test_cache_writes_by_lifetime(self):
        m = 1_000_000
        hour = {"cache_creation_input_tokens": m, "cache_creation": {"ephemeral_1h_input_tokens": m}}
        five = {"cache_creation_input_tokens": m, "cache_creation": {"ephemeral_5m_input_tokens": m}}
        self.assertAlmostEqual(C.cost("claude-fable-5-2", hour), 16.0)
        self.assertAlmostEqual(C.cost("claude-fable-5-2", five), 10.0)
        self.assertAlmostEqual(C.cost("claude-fable-5-2", {"cache_creation_input_tokens": m}), 10.0)  # no split
        mixed = {"cache_creation_input_tokens": m, "cache_creation": {"ephemeral_1h_input_tokens": m // 2}}
        self.assertAlmostEqual(C.cost("claude-fable-5-2", mixed), 13.0)

    def test_haiku_price_steps_up_over_100k_prompt(self):
        small = {"input_tokens": 100_000, "output_tokens": 1_000_000}
        big = {"input_tokens": 1, "cache_read_input_tokens": 100_000, "output_tokens": 1_000_000}
        self.assertAlmostEqual(C.cost("claude-haiku-5-5", small), 0.01 + 0.50)
        self.assertAlmostEqual(C.cost("claude-haiku-5-5", big), (1 * 0.50 + 100_000 * 0.05) / 1e6 + 2.50)

    def test_unknown_model_has_no_price_and_dated_id_matches_family(self):
        self.assertIsNone(C.cost("claude-opus-5", {"output_tokens": 5}))  # not "claude-opus-5-5"
        self.assertIsNone(C.cost("<synthetic>", {"output_tokens": 5}))
        self.assertIsNone(C.cost(None, {"output_tokens": 5}))
        self.assertAlmostEqual(C.cost("claude-opus-5-5-20261101", {"output_tokens": 1_000_000}), 20.0)

    def test_null_token_counts_are_zero_tokens(self):
        self.assertAlmostEqual(C.cost("claude-sonnet-5-5", {"input_tokens": None, "output_tokens": 1_000_000}), 10.0)


class Names(unittest.TestCase):
    def test_project_and_worktree_suffix(self):
        root = "/x/projects"
        self.assertEqual(C.project_of(root, f"{root}/{SYS}--claude-worktrees-a-b/s/subagents/agent-1.jsonl"), SYS)
        self.assertEqual(C.project_of(root, f"{root}/{APP}/s.jsonl"), APP)

    def test_system_is_by_name_part(self):
        self.assertTrue(C.is_system(SYS))
        self.assertTrue(C.is_system("-root-projects-agent-skills"))
        self.assertTrue(C.is_system("-root-projects-GPU--"))  # /root/projects/GPU加速: non-ASCII is stored as -
        self.assertTrue(C.is_system("-root-projects-GPU---src-upstream"))
        self.assertTrue(C.is_system("-root-projects-gpu-widgets-20261212"))
        self.assertFalse(C.is_system(APP))
        self.assertFalse(C.is_system("-root-projects-gpushop"))  # a product whose name merely starts with gpu
        self.assertFalse(C.is_system("-root--config-Claude-scratch-workspaces-x"))
        self.assertTrue(C.is_system(APP, system=("SHOP",)))

    def test_day_is_taipei(self):
        self.assertEqual(C.day_of("2026-12-14T15:59:59Z"), D(2026, 12, 14))
        self.assertEqual(C.day_of("2026-12-14T16:00:00Z"), D(2026, 12, 15))
        self.assertIsNone(C.day_of(None))
        self.assertIsNone(C.day_of("yesterday"))

    def test_windows_oldest_first_and_adjacent(self):
        self.assertEqual(C.windows(D(2026, 12, 15), 5, 3),
                         [(D(2026, 12, 1), D(2026, 12, 5)), (D(2026, 12, 6), D(2026, 12, 10)),
                          (D(2026, 12, 11), D(2026, 12, 15))])
        self.assertEqual(C.windows(D(2026, 12, 15), 1, 1), [(D(2026, 12, 15), D(2026, 12, 15))])


class Measure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name

    def test_share_is_system_over_all(self):
        write(self.root, f"{SYS}/a.jsonl", msg("2026-12-12T03:00:00Z", "m1", output_tokens=300_000))        # $3
        write(self.root, f"{SYS}--claude-worktrees-w/b/subagents/agent-1.jsonl",
              msg("2026-12-12T04:00:00Z", "m2", output_tokens=100_000))                                     # $1
        write(self.root, f"{APP}/c.jsonl", msg("2026-12-13T03:00:00Z", "m3", output_tokens=600_000))        # $6
        r = one(self.root, D(2026, 12, 11), D(2026, 12, 15))
        self.assertAlmostEqual(r["system"], 4.0)
        self.assertAlmostEqual(r["other"], 6.0)
        self.assertAlmostEqual(r["share"], 0.4)
        self.assertEqual(list(r["projects"]), [APP, SYS])  # largest first, worktree folded into its repository

    def test_red_controls_all_system_and_no_system(self):
        write(self.root, f"{SYS}/a.jsonl", msg("2026-12-12T03:00:00Z", "m1", output_tokens=1000))
        self.assertAlmostEqual(one(self.root, D(2026, 12, 12), D(2026, 12, 12))["share"], 1.0)
        self.assertAlmostEqual(one(self.root, D(2026, 12, 12), D(2026, 12, 12), system=("nothing",))["share"], 0.0)

    def test_same_response_counts_once(self):
        a = msg("2026-12-12T03:00:00Z", "m1", output_tokens=100_000)
        write(self.root, f"{APP}/a.jsonl", a, a)                      # one line per content block
        write(self.root, f"{APP}/resumed.jsonl", a)                   # and again in a resumed session
        write(self.root, f"{APP}/a.jsonl", msg("2026-12-12T03:00:01Z", "m1", req="other", output_tokens=100_000))
        self.assertAlmostEqual(one(self.root, D(2026, 12, 12), D(2026, 12, 12))["total"], 2.0)

    def test_messages_without_an_id_are_not_merged(self):
        a = json.dumps({"timestamp": "2026-12-12T03:00:00Z", "message": {
            "role": "assistant", "model": "claude-sonnet-5-5", "usage": {"output_tokens": 100_000}}}) + "\n"
        write(self.root, f"{APP}/a.jsonl", a, a)
        self.assertAlmostEqual(one(self.root, D(2026, 12, 12), D(2026, 12, 12))["total"], 2.0)

    def test_window_edges_in_taipei(self):
        write(self.root, f"{APP}/a.jsonl",
              msg("2026-12-11T15:59:59Z", "before", output_tokens=100_000),   # 12-11 23:59 Taipei
              msg("2026-12-11T16:00:00Z", "first", output_tokens=100_000),    # 12-12 00:00
              msg("2026-12-12T15:59:59Z", "last", output_tokens=100_000),     # 12-12 23:59
              msg("2026-12-12T16:00:00Z", "after", output_tokens=100_000))    # 12-13 00:00
        self.assertAlmostEqual(one(self.root, D(2026, 12, 12), D(2026, 12, 12))["total"], 2.0)

    def test_each_message_lands_in_one_window(self):
        write(self.root, f"{SYS}/a.jsonl", msg("2026-12-05T03:00:00Z", "old", output_tokens=100_000))
        write(self.root, f"{APP}/a.jsonl", msg("2026-12-06T03:00:00Z", "new", output_tokens=100_000))
        res = C.measure(self.root, C.windows(D(2026, 12, 10), 5, 2))
        self.assertEqual([round(r["share"], 3) for r in res], [1.0, 0.0])
        self.assertAlmostEqual(sum(r["total"] for r in res), 2.0)

    def test_unpriced_is_reported_and_left_out_of_both_sides(self):
        write(self.root, f"{SYS}/a.jsonl", msg("2026-12-12T03:00:00Z", "m1", model="claude-opus-5", output_tokens=10**9),
              msg("2026-12-12T03:00:01Z", "m2", output_tokens=100_000))
        write(self.root, f"{APP}/a.jsonl", msg("2026-12-12T03:00:00Z", "m3", output_tokens=100_000))
        r = one(self.root, D(2026, 12, 12), D(2026, 12, 12))
        self.assertEqual(r["unpriced"], {"claude-opus-5": 1})
        self.assertAlmostEqual(r["share"], 0.5)

    def test_nothing_measured_is_not_zero_percent(self):
        write(self.root, f"{APP}/a.jsonl", msg("2026-12-01T03:00:00Z", "m1", output_tokens=1000))
        r = one(self.root, D(2026, 12, 12), D(2026, 12, 12))
        self.assertIsNone(r["share"])
        self.assertEqual(r["total"], 0)

    def test_broken_and_foreign_lines_are_skipped(self):
        write(self.root, f"{APP}/a.jsonl", '{"usage": broken\n', '"usage" but a string\n',
              json.dumps({"timestamp": "2026-12-12T03:00:00Z", "message": {"role": "user", "usage": {"output_tokens": 9}}}) + "\n",
              json.dumps({"timestamp": "2026-12-12T03:00:00Z", "message": {"role": "assistant", "usage": "n/a"}}) + "\n",
              msg("not a time", "m0", output_tokens=100_000),
              msg("2026-12-12T03:00:00Z", "m1", output_tokens=100_000))
        write(self.root, f"{APP}/notes.txt", msg("2026-12-12T03:00:00Z", "m9", output_tokens=100_000))
        self.assertAlmostEqual(one(self.root, D(2026, 12, 12), D(2026, 12, 12))["total"], 1.0)

    def test_missing_root_is_an_error_not_an_empty_answer(self):
        with self.assertRaises(SystemExit):
            C.measure(os.path.join(self.root, "nope"), [(D(2026, 12, 12), D(2026, 12, 12))])


class Cli(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = C.main(list(argv))
        return rc, out.getvalue()

    def test_json_and_text(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, f"{SYS}/a.jsonl", msg("2026-12-12T03:00:00Z", "m1", output_tokens=100_000))
            write(root, f"{APP}/a.jsonl", msg("2026-12-12T03:00:00Z", "m2", output_tokens=300_000))
            rc, out = self.run_cli("--root", root, "--from", "2026-12-11", "--to", "2026-12-15", "--json")
            data = json.loads(out)
            self.assertEqual(rc, 0)
            self.assertEqual((data["limit"], data["build_out_ends"]), (0.15, "2027-01-31"))
            self.assertEqual((data["windows"][0]["from"], data["windows"][0]["to"]), ("2026-12-11", "2026-12-15"))
            self.assertAlmostEqual(data["windows"][0]["share"], 0.25)
            rc, out = self.run_cli("--root", root, "--to", "2026-12-15", "--days", "5", "--trend", "2")
            self.assertIn("2026-12-06..2026-12-10", out)
            self.assertIn("share n/a (nothing measured)", out)
            self.assertIn("2026-12-11..2026-12-15", out)
            self.assertIn("share 25.0%", out)

    def test_bad_arguments(self):
        for argv in (["--from", "2026-12-11"], ["--from", "2026-12-16", "--to", "2026-12-15"],
                     ["--to", "12/15"], ["--days", "0"], ["--trend", "0"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                C.main(argv)


if __name__ == "__main__":
    unittest.main()
