#!/usr/bin/env python3
"""Offline tests for f8_task_ledger.py on synthetic transcripts (includes the red controls from FREEZE.md)."""
import importlib.util
import itertools
import json
import os
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("ledger", os.path.join(os.path.dirname(__file__), "f8_task_ledger.py"))
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
ids = itertools.count(1)


def human(text, uuid=None):
    return {"type": "user", "turnOrigin": "human", "uuid": uuid or f"u{next(ids)}", "timestamp": "2026-12-05T00:00:00Z",
            "cwd": "/w", "message": {"content": text}}


def say(text=None, tool=None, stop="end_turn", mid=None, tokens=10, model="m", effort="high"):
    content = [{"type": "text", "text": text}] if text else []
    if tool:
        content.append({"type": "tool_use", "id": tool[0], "name": tool[1], "input": tool[2]})
    return {"type": "assistant", "timestamp": "2026-12-05T00:00:01Z", "effort": effort,
            "message": {"id": mid or f"m{next(ids)}", "model": model, "stop_reason": stop, "content": content,
                        "usage": {"input_tokens": 1, "cache_read_input_tokens": tokens, "output_tokens": 2,
                                  "output_tokens_details": {"thinking_tokens": 1}}}}


def bash(tool_id, command):
    return say(tool=(tool_id, "Bash", {"command": command}), stop="tool_use")


def result(tool_id, error=False, reject=False):
    o = {"type": "user", "timestamp": "2026-12-05T00:00:02Z",
         "message": {"content": [{"type": "tool_result", "tool_use_id": tool_id, "is_error": error}]}}
    if reject:
        o["permissionDecision"] = {"decision": "reject", "source": "hook"}
    return o


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def write(self, rows, name="s1"):
        path = os.path.join(self.dir.name, name + ".jsonl")
        with open(path, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        return path

    def tasks(self, rows, **kw):
        path = self.write(rows)
        return L.build_tasks("s1", L.parse_session(path, **kw))

    MERGE_THEN_MORE = [human("fix it"), bash("t1", "git push && gh pr merge 1 --merge"), result("t1"), say("done"),
                       human("now another thing"), say("ok")]

    def test_merge_closes_task(self):
        tasks = self.tasks(self.MERGE_THEN_MORE)
        self.assertEqual([(t["first_turn"], t["last_turn"], t["delivered"], t["kind"]) for t in tasks],
                         [(1, 1, "merged", "deliver"), (2, 2, "none", "qa")])

    def test_red_control_without_close_rule_tasks_are_not_split(self):
        saved, L.CLOSE_EVENTS = L.CLOSE_EVENTS, set()
        try:
            self.assertEqual(len(self.tasks(self.MERGE_THEN_MORE)), 1)
        finally:
            L.CLOSE_EVENTS = saved

    def test_text_mentioning_a_merge_is_not_a_delivery(self):
        for cmd in ("cat > x.md <<'E'\ngh pr merge 1\ngit push\nE", 'echo "a && gh pr merge 1; git push"',
                    "grep -n 'gh pr merge' notes.md", "git push --dry-run", "git push -n origin x"):
            self.assertEqual(L.command_events(cmd), set(), cmd)

    def test_events(self):
        self.assertEqual(L.command_events("cd r && git -C . commit -m 'a; b' && X=1 git push -u origin b"),
                         {"commit", "push"})
        self.assertEqual(L.command_events("gh pr create --title t\ngh pr merge 3 --merge"), {"pr_opened", "merged"})
        self.assertEqual(L.command_events("cp -p f ~/.local/bin/f8-x"), {"deployed"})
        self.assertEqual(L.command_events("cp -p f /root/.claude/projects/p/memory/x.md"), set())

    def test_failed_merge_is_not_a_delivery(self):
        tasks = self.tasks([human("merge"), bash("t1", "gh pr merge 1 --merge"), result("t1", error=True, reject=True),
                            say("blocked"), human("next"), say("ok")])
        self.assertEqual(len(tasks), 1)
        self.assertEqual((tasks[0]["delivered"], tasks[0]["tool_errors"], tasks[0]["blocked"]), ("none", 1, 1))

    def test_write_to_live_path_is_a_deploy(self):
        tasks = self.tasks([human("install"), say(tool=("t1", "Write", {"file_path": "/root/.claude/hooks/x.py"}),
                                                  stop="tool_use"), result("t1"), say("ok")])
        self.assertEqual((tasks[0]["delivered"], tasks[0]["kind"]), ("deployed", "deliver"))

    def test_new_task_scope_closes_previous_task(self):
        plan = say(tool=("t1", "mcp__ccd_turn__update_plan", {"scope": "new_task"}), stop="tool_use")
        tasks = self.tasks([human("a"), say("ok"), human("b"), plan, result("t1"), say("ok")])
        self.assertEqual([(t["first_turn"], t["last_turn"]) for t in tasks], [(1, 1), (2, 2)])

    def test_kinds_and_end_state(self):
        edit = say(tool=("t1", "Edit", {"file_path": "/w/a.py"}), stop="tool_use")
        self.assertEqual(self.tasks([human("q"), say("answer")])[0]["kind"], "qa")
        self.assertEqual(self.tasks([human("q"), bash("t1", "ls"), result("t1"), say("x")])[0]["kind"], "investigate")
        self.assertEqual(self.tasks([human("q"), edit, result("t1"), say("x")])[0]["kind"], "change")
        cut = self.tasks([human("q"), bash("t1", "ls"), {"type": "user", "message": {"content": L.INTERRUPT + "]"}}])[0]
        self.assertEqual((cut["ended"], cut["interrupted"]), ("interrupted", 1))
        self.assertEqual(self.tasks([human("q"), bash("t1", "ls")])[0]["ended"], "unfinished")

    def test_usage_counts_each_message_once(self):
        rows = [human("q"), say("part 1", mid="same", stop="tool_use"), say("part 2", mid="same")]
        self.assertEqual(self.tasks(rows)[0]["usage"]["cache_read"], 10)
        self.assertEqual(self.tasks(rows)[0]["usage"]["thinking"], 1)
        self.assertEqual(self.tasks(rows, dedupe=False)[0]["usage"]["cache_read"], 20)   # red control: no dedupe doubles

    def test_subagent_usage_goes_to_the_spawning_turn(self):
        path = self.write([human("a"), say("ok"), human("b"), say(tool=("agent1", "Agent", {}), stop="tool_use"),
                           result("agent1"), say("ok")])
        sub = os.path.join(path[:-6], "subagents")
        os.makedirs(sub)
        with open(os.path.join(sub, "agent-x.meta.json"), "w") as f:
            json.dump({"toolUseId": "agent1", "agentType": "f8-scout"}, f)
        with open(os.path.join(sub, "agent-x.jsonl"), "w") as f:
            f.write(json.dumps(say("sub", tokens=500, model="h", effort="low")) + "\n")
        turns = L.parse_session(path)
        self.assertEqual([(t["subagents"], t["sub_usage"]["cache_read"]) for t in turns], [(0, 0), (1, 500)])
        self.assertEqual(turns[1]["mix"]["h|low"], 1)

    def test_workflow_agent_without_meta_is_placed_by_time(self):
        late = human("b")
        late["timestamp"] = "2026-12-05T01:00:00Z"
        path = self.write([human("a"), say("ok"), late, say("ok")])
        sub = os.path.join(path[:-6], "subagents", "workflows", "wf_1")
        os.makedirs(sub)
        row = say("sub", tokens=300)
        row["timestamp"] = "2026-12-05T01:00:05Z"
        with open(os.path.join(sub, "agent-y.jsonl"), "w") as f:
            f.write(json.dumps(row) + "\n")
        self.assertEqual([t["sub_usage"]["cache_read"] for t in L.parse_session(path)], [0, 300])

    def test_approval_only(self):
        rows = [human("do it"), say("Merge it？"), human("好，合併"), say("done"),
                human("好"), say("ok"), human("這是一則超過二十個字的訊息所以不算是單純的核准回覆喔"), say("Next?")]
        self.assertEqual(self.tasks(rows)[0]["approval_only"], 1)
        self.assertEqual(self.tasks(rows)[0]["interventions"], 4)

    def test_forked_session_turns_are_counted_once(self):
        a = self.write([human("q", uuid="same"), say("x", mid="mm")], "a")
        b = self.write([human("q", uuid="same"), say("x", mid="mm"), human("more"), say("y")], "b")
        os.utime(a, (1, 1))                      # b is newer, so it is read first and keeps the shared turn
        tasks = L.ledger([a, b])
        self.assertEqual(sum(t["interventions"] for t in tasks), 2)
        self.assertEqual(sum(t["usage"]["api_calls"] for t in tasks), 2)

    def test_unknown_fields_are_null_not_zero(self):
        task = self.tasks([human("q"), say("a")])[0]
        self.assertTrue(all(task[k] is None for k in ("ci_first_pass", "reworked", "one_shot")))


if __name__ == "__main__":
    unittest.main()
