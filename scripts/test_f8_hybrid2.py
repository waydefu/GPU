#!/usr/bin/env python3
"""Acceptance & regression tests for Stage 7.2 universal Native Hybrid 2.0 backend.

Covers all Neon + Hydrogen review gates:
- Policy & Stage 5 security parity (`protected-path` incl. `//etc/passwd` and protected subtree
  inside mapped parent, symlink-escape, `.l2s.*`, `git diff --no-index`, `git grep -f/etc/passwd`,
  `git blame --contents=escape/...`, single-line `[core] fsmonitor = true`, `config.worktree`,
  `filter.process`, `commondir`, `GIT_CEILING_DIRECTORIES`, FIFO non-blocking O_NOFOLLOW)
- MCP state machine (`initialize` gating), canonical `req_id` (`int` vs `str`, `bool` rejected),
  duplicate active `req_id`, strict int arg rejection (`null`/non-int -> `-32602` even in fallback),
  UTF-8 byte-safe payload trimming for both `entries` and `stdout`+`stderr` with `\x1b`,
  OOM/ReDoS/jsonl-line limits
- Multi-client (`4+`) concurrency & isolation, `--max-inflight` deterministic `-32000`,
  `--max-clients` `-32000`, `SIGKILL` disconnect + strict `fds == base_fds`
- Race-free `idle_timeout` + backlog drain + immediate `d.pid` release + `ready` inode guard
- Unified `ctl` CLI (`start/stop/restart/status/probe/disable/enable/ensure-running/client-config`)
  under thundering-herd and stripped 7-env (`env -i`), plus fallback parity across all 4 tools.
"""

from __future__ import annotations

import errno
import json
import os
import random
import shutil
import signal
import socket
import stat
import subprocess as sp
import sys
import tempfile
import time
import unittest
from unittest import mock
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import f8_hybrid2_budget as budget
import f8_hybrid2_ctl as ctl
from f8_hybrid2_policy import Policy, Refuse, read_tracer_pid
from f8_hybrid2_tools import MAX_JSONL_LINE_BYTES, MCPToolEngine, RequestContext, _fit_json_payload, TOOL_DEFS

DAEMON_PY = HERE / "f8_hybrid2_daemon.py"
RELAY_PY = HERE / "f8_hybrid2_relay.py"
CTL_PY = HERE / "f8_hybrid2_ctl.py"
DEFAULT_TERMUX_GIT = "/data/data/com.termux/files/usr/bin/git"
SYSTEM_GIT = DEFAULT_TERMUX_GIT if os.path.exists(DEFAULT_TERMUX_GIT) else shutil.which("git") or "git"


class CooperativeBudgetTests(unittest.TestCase):
    def test_selective_native_pending_limit_and_id_limit(self) -> None:
        import f8_hybrid2_relay as relay
        peer, child = socket.socketpair()
        code = ("import socket, sys; from f8_hybrid2_relay import bridge_stdio_to_uds; "
                "bridge_stdio_to_uds(socket.socket(fileno=int(sys.argv[1])))")
        proc = sp.Popen([sys.executable, "-B", "-c", code, str(child.fileno())],
                        cwd=HERE, pass_fds=(child.fileno(),), stdin=sp.PIPE,
                        stdout=sp.PIPE, stderr=sp.PIPE)
        child.close()
        peer.settimeout(5)
        try:
            messages = [{"jsonrpc": "2.0", "id": i, "method": "ping"}
                        for i in range(relay.MAX_NATIVE_PENDING + 1)]
            messages.append({"jsonrpc": "2.0", "id": "x" * 1100, "method": "ping"})
            assert proc.stdin is not None
            proc.stdin.write(b"".join((json.dumps(m) + "\n").encode() for m in messages))
            proc.stdin.close()
            proc.stdin = None
            with peer.makefile("rb") as stream:
                forwarded = [json.loads(stream.readline()) for _ in range(relay.MAX_NATIVE_PENDING)]
                self.assertEqual([m["id"] for m in forwarded], list(range(relay.MAX_NATIVE_PENDING)))
            peer.close()
            out, err = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 0, err)
            responses = [json.loads(line) for line in out.splitlines()]
            self.assertTrue(any(m.get("id") == relay.MAX_NATIVE_PENDING and m["error"]["code"] == -32000 for m in responses))
            self.assertTrue(any(m.get("id") is None and m["error"]["message"] == "Request id too large" for m in responses))
        finally:
            peer.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_lease_reclaimed_after_process_killed(self) -> None:
        import f8_hybrid2_relay as relay
        with tempfile.TemporaryDirectory() as tmp:
            budget.init_budget_dir(tmp, 2)
            code = ("import sys,time; from f8_hybrid2_relay import acquire_budget_lease; "
                    "fd=acquire_budget_lease(sys.argv[1]); print('ready',flush=True); time.sleep(30)")
            holder = sp.Popen([sys.executable, "-B", "-c", code, tmp], cwd=HERE,
                              stdout=sp.PIPE, stderr=sp.PIPE, text=True)
            second = None
            try:
                assert holder.stdout is not None
                self.assertEqual(holder.stdout.readline().strip(), "ready")
                second = relay.acquire_budget_lease(tmp)
                with self.assertRaisesRegex(ValueError, "exhausted"):
                    relay.acquire_budget_lease(tmp)
                holder.kill()
                holder.wait(timeout=5)
                reclaimed = relay.acquire_budget_lease(tmp)
                os.close(reclaimed)
            finally:
                if second is not None:
                    os.close(second)
                if holder.poll() is None:
                    holder.kill()
                    holder.wait()
                holder.communicate()

    def test_two_process_slots_release_on_exit_and_reject_insecure_directory(self) -> None:
        import f8_hybrid2_relay as relay
        with tempfile.TemporaryDirectory() as tmp:
            budget.init_budget_dir(tmp, 2)
            first = relay.acquire_budget_lease(tmp)
            second = relay.acquire_budget_lease(tmp)
            try:
                env = dict(os.environ, F8_HYBRID2_BUDGET_DIR=tmp, F8_NO_HYBRID="1")
                denied = sp.run([sys.executable, str(RELAY_PY)], env=env, input=b"", capture_output=True, timeout=5)
                self.assertEqual(denied.returncode, 3)
                self.assertIn(b"budget exhausted", denied.stderr)
            finally:
                os.close(first)
                os.close(second)
            admitted = relay.acquire_budget_lease(tmp)
            os.close(admitted)
            os.chmod(tmp, 0o755)
            with self.assertRaises(ValueError):
                relay.acquire_budget_lease(tmp)


class UdsFrameLimitTests(unittest.TestCase):
    def test_frame_size_boundary_and_escaped_response_capacity(self) -> None:
        import f8_hybrid2_relay as relay

        relay._check_uds_frame_size(8, 8)
        with self.assertRaises(ValueError):
            relay._check_uds_frame_size(9, 8)
        # The daemon nests serialized JSON text in a JSON-RPC response.
        text = json.dumps({"value": "\\" * (1024 * 1024 // 2)})
        encoded = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": text}]}}).encode()
        relay._check_uds_frame_size(len(encoded))


def proc_count_fds(pid: int) -> int:
    return len(os.listdir(f"/proc/{pid}/fd"))


def settled_fds(pid: int) -> int:
    """FD count once two reads 0.1 s apart agree (the start audit line opens the log briefly)."""
    prev = proc_count_fds(pid)
    for _ in range(30):
        time.sleep(0.1)
        cur = proc_count_fds(pid)
        if cur == prev:
            return cur
        prev = cur
    return prev


def children_of(pid: int) -> list[int]:
    kids: list[int] = []
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                st = (d / "stat").read_text(encoding="utf-8", errors="replace")
                ppid = int(st.rsplit(")", 1)[1].split()[1])
                if ppid == pid:
                    kids.append(int(d.name))
            except (OSError, ValueError, IndexError):
                pass
    return kids


def git_run(args: list[str], cwd: Path) -> sp.CompletedProcess:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(cwd),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    return sp.run([SYSTEM_GIT, *args], cwd=cwd, env=env, check=True, stdout=sp.PIPE, stderr=sp.PIPE, text=True)


class WorkerCleanupTests(unittest.TestCase):
    def test_send_failure_releases_slot_and_request(self) -> None:
        from f8_hybrid2_daemon import ClientSession
        left, right = socket.socketpair()
        daemon = SimpleNamespace(engine=SimpleNamespace(call_tool=lambda *_: {"result": object()}),
                                 default_timeout_s=1, release_inflight=mock.Mock(),
                                 touch_activity=mock.Mock(), limits=budget.LEGACY, governed=False,
                                 pump=mock.Mock())
        session = ClientSession(left, daemon, 1, 1)
        ctx = RequestContext(1, 1)
        session._active["key"] = ctx
        try:
            with self.assertRaises(TypeError):
                session._run_tool_worker(1, "key", {}, ctx, -1)
            daemon.release_inflight.assert_called_once()
            self.assertNotIn("key", session._active)
        finally:
            left.close()
            right.close()
            os.close(session._wake_r)
            os.close(session._wake_w)


class SupervisionAndCancellationTests(unittest.TestCase):
    def test_bounded_child_output_and_final_drain(self) -> None:
        engine = MCPToolEngine.__new__(MCPToolEngine)
        run = lambda code: engine._run_supervised_popen(
            [sys.executable, "-c", code], cwd="/tmp", env=dict(os.environ), ctx=RequestContext(1, 5))
        rc, out, err = run("import sys; sys.stdout.write('a' * 200000); sys.stderr.write('b' * 200000)")
        self.assertEqual((rc, len(out), len(err)), (0, 200000, 200000))
        for stream, size in (("stdout", 2 * 1024 * 1024 + 1), ("stderr", 256 * 1024 + 1)):
            with self.subTest(stream=stream), self.assertRaisesRegex(Refuse, "subprocess-output-limit"):
                run(f"import sys; sys.{stream}.write('x' * {size})")

    def test_supervised_timeout_and_cancellation(self) -> None:
        from f8_hybrid2_tools import RequestCancelled, RequestTimeout
        import threading
        engine = MCPToolEngine.__new__(MCPToolEngine)
        def run(ctx):
            return engine._run_supervised_popen([sys.executable, "-c", "import time; time.sleep(5)"],
                                                cwd="/tmp", env=dict(os.environ), ctx=ctx)
        with self.assertRaises(RequestTimeout):
            run(RequestContext(1, 0.05))
        ctx = RequestContext(2, 5)
        timer = threading.Timer(0.05, ctx.cancel)
        timer.start()
        try:
            with self.assertRaises(RequestCancelled):
                run(ctx)
        finally:
            timer.cancel()
            timer.join()

    def test_cancel_validation_and_session_isolation(self) -> None:
        from f8_hybrid2_daemon import ClientSession
        from f8_hybrid2_tools import cancellation_req_key, canonical_req_key
        good = {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}}
        bad = [dict(good, jsonrpc="1.0"), dict(good, id=9),
               dict(good, params={"requestId": True}), dict(good, params={}),
               dict(good, params={"requestId": None})]
        self.assertEqual(cancellation_req_key(good), canonical_req_key(7))
        self.assertTrue(all(cancellation_req_key(x) is None for x in bad))
        sockets = [socket.socketpair(), socket.socketpair()]
        daemon = SimpleNamespace(engine=MCPToolEngine.__new__(MCPToolEngine), default_timeout_s=1,
                                 touch_activity=mock.Mock(), limits=budget.LEGACY, governed=False)
        sessions = [ClientSession(pair[0], daemon, i, i) for i, pair in enumerate(sockets)]
        contexts = [RequestContext(7, 5), RequestContext(7, 5)]
        try:
            for session, ctx in zip(sessions, contexts):
                session._active[canonical_req_key(7)] = ctx
            for msg in bad:
                sessions[0]._handle_message(json.dumps(msg).encode())
                self.assertFalse(contexts[0].cancel_event.is_set())
            sessions[0]._handle_message(json.dumps(good).encode())
            self.assertTrue(contexts[0].cancel_event.is_set())
            self.assertFalse(contexts[1].cancel_event.is_set())
        finally:
            for session, pair in zip(sessions, sockets):
                for sock in pair:
                    sock.close()
                os.close(session._wake_r)
                os.close(session._wake_w)


class PolicyAndSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_root = Path(tempfile.mkdtemp(prefix="hyb2_pol_"))
        self.ws = self.tmp_root / "ws"
        self.sub = self.ws / "sub"
        self.repo = self.ws / "repo"
        self.outside = self.tmp_root / "outside"
        self.home = self.tmp_root / "hhome"
        self.htmp = self.tmp_root / "htmp"
        for d in (self.sub, self.repo, self.outside, self.home, self.htmp):
            d.mkdir(parents=True, exist_ok=True)
        (self.ws / "a.py").write_text("print('ok')\n", encoding="utf-8")
        (self.outside / "secret.txt").write_text("no-access\n", encoding="utf-8")
        os.symlink(str(self.outside), str(self.ws / "escape"))
        os.symlink(str(self.outside), str(self.repo / "escape"))

        git_run(["init", "-q"], self.repo)
        (self.repo / "hello.txt").write_text("hello world\nneedle line\n", encoding="utf-8")
        git_run(["add", "hello.txt"], self.repo)
        git_run(["commit", "-q", "-m", "init"], self.repo)

        with mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": '["/ws/repo"]'}):
            self.pol = Policy([("/ws", str(self.ws))], home=str(self.home), tmp=str(self.htmp))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_root, ignore_errors=True)

    def _refused(self, expected: str, fn, *args, **kwargs) -> None:
        with self.assertRaises(Refuse) as cm:
            fn(*args, **kwargs)
        self.assertIn(expected, str(cm.exception))

    def test_git_requires_exact_checkout_trust(self) -> None:
        for config in ('[]', '"/ws/repo"', '["/ws"]', '["/ws/repo", 1]'):
            with mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": config}):
                pol = Policy([("/ws", str(self.ws))], home=str(self.home), tmp=str(self.htmp))
            self._refused("git-checkout-not-trusted", pol.validate_git_ro, ["status"], "/ws/repo")
        self.assertEqual(self.pol.validate_git_ro(["status"], "/ws/repo")[1], str(self.repo.resolve()))

    def test_result_prefix_keeps_scan_and_search_counts(self) -> None:
        from f8_hybrid2_tools import _ResultPrefix

        # Force the result retention limit below the size of one row. Traversal
        # aggregates still describe all fixture files/hits.
        with mock.patch("f8_hybrid2_tools._ResultPrefix", side_effect=lambda: _ResultPrefix(8)):
            engine = MCPToolEngine(self.pol, git_bin=SYSTEM_GIT)
            tree = engine._tool_tree_scan({"root": "/ws/repo"}, RequestContext(1, 5))
            matches = engine._tool_text_search(
                {"root": "/ws/repo", "pattern": "needle", "fixed_string": True}, RequestContext(2, 5),
            )
        self.assertEqual(tree["file_count"], 1)
        self.assertEqual(tree["entries"], [])
        self.assertTrue(tree["truncated"])
        self.assertEqual(matches["match_count"], 1)
        self.assertEqual(matches["matches"], [])
        self.assertTrue(matches["truncated"])

    def test_result_payload_fits_utf8_budget_exactly(self) -> None:
        from f8_hybrid2_tools import _ResultPrefix

        first = {"text": "世界\n"}
        second = {"text": "more"}
        empty = {"tool": "repo_text_search", "matches": [], "truncated": True}
        prefix_bytes = len(json.dumps([first], ensure_ascii=False).encode("utf-8"))
        prefix = _ResultPrefix(prefix_bytes)
        prefix.append(first)
        prefix.append(second)
        self.assertEqual(prefix.items, [first])
        self.assertTrue(prefix.full)

        result = {**empty, "matches": [first]}
        available = len(json.dumps(result, ensure_ascii=False).encode("utf-8"))
        trimmed = _fit_json_payload({**empty, "matches": [first, second]}, available)
        self.assertEqual(json.loads(trimmed), result)
        self.assertEqual(len(trimmed.encode("utf-8")), available)

    def test_supervised_git_and_regex_worker_compatibility(self) -> None:
        engine = MCPToolEngine(self.pol, git_bin=SYSTEM_GIT)
        git_result = engine._tool_git_ro({"cwd": "/ws/repo", "args": ["status", "--short"]}, RequestContext(1, 5))
        self.assertEqual(git_result["returncode"], 0)
        self.assertIn("escape", git_result["stdout"])
        search = engine._tool_text_search({"root": "/ws/repo", "pattern": "needle.+"}, RequestContext(2, 5))
        self.assertEqual(search["match_count"], 1)
        with mock.patch.object(engine, "_run_supervised_popen", side_effect=Refuse("subprocess-output-limit")):
            response = engine.call_tool(3, {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["status"]}}, RequestContext(3, 5))
        self.assertEqual(response["error"]["code"], -32602)
        self.assertIn("subprocess-output-limit", response["error"]["message"])

    def test_protected_double_slash_l2s_and_symlink_to_protected(self) -> None:
        self._refused("protected-path", self.pol.map_path, "/etc/passwd")
        self._refused("protected-path", self.pol.map_path, "//etc/passwd")
        self._refused("protected-path", self.pol.map_path, "/usr/lib")
        self._refused("protected-path", self.pol.map_path, "/root/." + "gemini/x")
        self._refused("protected-path", self.pol.map_path, "/root/.hermes/config.yaml")
        self._refused("protected-path", self.pol.map_path, "/root/.codex/auth.json")
        self._refused("protected-path", self.pol.map_path, "/data/data/com.termux/files/home/build/proot-fast/out8/bin/proot-fast8")
        self._refused("protected-path", self.pol.map_path, "/data/data/com.termux/files/home/.f8hyb2/m.sock")
        self._refused("protected-path", self.pol.map_path, "../../etc/hosts", cwd="/ws/sub")
        self._refused("path-outside-map", self.pol.map_path, "/root/x")
        self._refused("path-outside-map", self.pol.map_path, "/wsx/y")
        self._refused("path-outside-map", self.pol.map_path, "sub/../../x", cwd="/ws")
        self._refused("l2s-path", self.pol.map_path, "/ws/.l2s.a0001")
        self._refused("l2s-path", self.pol.map_path, ".l2s.x", cwd="/ws")
        self._refused("symlink-escape", self.pol.map_path, "/ws/escape/secret.txt")
        self._refused("bad-path", self.pol.map_path, "/ws/a\x00b")

        # Symlink inside mapped parent targeting a PROTECTED subtree (simulated /root mapping)
        if Path("/root/.hermes").exists():
            root_pol = Policy([("/root", "/root")], home=str(self.home), tmp=str(self.htmp))
            self._refused("protected-path", root_pol.map_path, "/root/.hermes/config.yaml")
            root_pol_parent = Policy([("/p", str(self.ws))], home=str(self.home), tmp=str(self.htmp))
            os.symlink("/root/.hermes", str(self.ws / "hermes_link"))
            self._refused("symlink-escape", root_pol_parent.map_path, "/p/hermes_link/config.yaml")

        mapped = self.pol.map_path("sub/../a.py", cwd="/ws", must_exist=True)
        self.assertEqual(mapped, str((self.ws / "a.py").resolve()))

    def test_git_metadata_fail_closed(self) -> None:
        self._refused("git-repository-unidentified", self.pol.validate_git_ro, ["status"], "/ws/sub")
        bare = self.repo / "nested.git"
        bare.mkdir()
        git_run(["init", "--bare", "-q"], bare)
        self._refused("git-bare-unsupported", self.pol.validate_git_ro, ["status"], "/ws/repo/nested.git")
        self.assertEqual(self.pol.clean_env()["GIT_CONFIG_VALUE_0"], "explicit")
        config = self.repo / ".git/config"
        original = config.read_text()
        config.write_text(original + "\n[core]\n worktree = ../sub\n")
        self._refused("git-config-unsafe", self.pol.validate_git_ro, ["status"], "/ws/repo")
        config.write_text(original)
        alternates = self.repo / ".git/objects/info/alternates"
        alternates.write_text("../../objects\n")
        self._refused("git-alternates-unsupported", self.pol.validate_git_ro, ["status"], "/ws/repo")
        alternates.unlink()
        self.pol.validate_git_ro(["status"], "/ws/repo")

    def test_git_pack_paths_stay_in_map(self) -> None:
        pack_dir = self.repo / ".git/objects/pack"
        pack_dir.rmdir()
        pack_dir.symlink_to(self.outside, target_is_directory=True)
        self._refused("symlink-escape", self.pol.validate_git_ro, ["status"], "/ws/repo")

        pack_dir.unlink()
        pack_dir.mkdir()
        pack_entry = pack_dir / "fixture.pack"
        pack_entry.symlink_to(self.outside / "placeholder")
        self._refused("symlink-escape", self.pol.validate_git_ro, ["status"], "/ws/repo")
        pack_entry.unlink()

        git_run(["gc", "--quiet"], self.repo)
        engine = MCPToolEngine(self.pol, git_bin=SYSTEM_GIT)
        reply = engine._tool_git_ro(
            {"cwd": "/ws/repo", "args": ["cat-file", "-t", "HEAD"]},
            RequestContext(1, 5),
        )
        self.assertEqual(reply["returncode"], 0, reply)
        self.assertEqual(reply["stdout"].strip(), "commit")

    def test_git_loose_object_paths_stay_in_map(self) -> None:
        engine = MCPToolEngine(self.pol, git_bin=SYSTEM_GIT)
        args = {"cwd": "/ws/repo", "args": ["cat-file", "-t", "HEAD"]}
        head = engine._tool_git_ro(
            {"cwd": "/ws/repo", "args": ["rev-parse", "HEAD"]},
            RequestContext(1, 5),
        )
        self.assertEqual(head["returncode"], 0, head)
        oid = head["stdout"].strip()
        fanout = self.repo / ".git/objects" / oid[:2]
        loose_object = fanout / oid[2:]
        self.assertTrue(loose_object.is_file())

        # Use only fixture paths. Refused cases must never launch Git.
        with mock.patch.object(engine, "_run_supervised_popen") as spawn:
            external_dir = self.outside / "fanout"
            fanout.rename(external_dir)
            fanout.symlink_to(external_dir, target_is_directory=True)
            self._refused("symlink-escape", engine._tool_git_ro, args, RequestContext(2, 5))
            fanout.unlink()
            external_dir.rename(fanout)

            external_file = self.outside / "object"
            loose_object.rename(external_file)
            loose_object.symlink_to(external_file)
            self._refused("symlink-escape", engine._tool_git_ro, args, RequestContext(3, 5))
            loose_object.unlink()
            external_file.rename(loose_object)
            spawn.assert_not_called()

        reply = engine._tool_git_ro(args, RequestContext(4, 5))
        self.assertEqual(reply["returncode"], 0, reply)
        self.assertEqual(reply["stdout"].strip(), "commit")

    def _l2s_policy(self, l2s_dir: str | None, repo: str = "/ws/repo") -> Policy:
        with mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": json.dumps([repo])}):
            return Policy([("/ws", str(self.ws))], home=str(self.home), tmp=str(self.htmp), l2s_dir=l2s_dir)

    @staticmethod
    def _to_l2s(path: Path, l2s: Path, kind: str, tag: str = "AbC123") -> tuple[Path, Path]:
        """Rewrite one object file into PRoot link2symlink's two-hop layout (F13)."""
        hop1 = l2s / f".l2s.tmp_{kind}_{tag}0001"
        hop2 = l2s / f".l2s.tmp_{kind}_{tag}0001.0001"
        path.rename(hop2)
        hop1.symlink_to(hop2)
        path.symlink_to(hop1)
        return hop1, hop2

    @staticmethod
    def _head_object(repo: Path) -> Path:
        oid = git_run(["rev-parse", "HEAD"], repo).stdout.strip()
        return repo / ".git/objects" / oid[:2] / oid[2:]

    def _fresh_repo(self, label: str) -> tuple[Path, Path]:
        """New committed repo under /ws and an empty l2s store; PRoot's own .l2s handling
        makes resetting a fake layout unreliable, so every case starts fresh."""
        repo = self.ws / f"r-{label}"
        repo.mkdir()
        git_run(["init", "-q"], repo)
        (repo / "hello.txt").write_text("hello world\n", encoding="utf-8")
        git_run(["add", "hello.txt"], repo)
        git_run(["commit", "-q", "-m", "init"], repo)
        l2s = self.tmp_root / f"rootfs-{label}/.l2s"
        (l2s / "sub").mkdir(parents=True)
        return repo, l2s

    def test_git_l2s_object_links_accepted(self) -> None:
        repo, l2s = self._fresh_repo("ok")
        engine = MCPToolEngine(self._l2s_policy(str(l2s), f"/ws/{repo.name}"), git_bin=SYSTEM_GIT)
        args = {"cwd": f"/ws/{repo.name}", "args": ["cat-file", "-p", "HEAD"]}
        expected = git_run(["cat-file", "-p", "HEAD"], repo).stdout

        self._to_l2s(self._head_object(repo), l2s, "obj")
        reply = engine._tool_git_ro(args, RequestContext(1, 5))
        self.assertEqual((reply["returncode"], reply["stdout"]), (0, expected), reply)

        git_run(["gc", "--quiet"], repo)
        pack_dir = repo / ".git/objects/pack"
        packs = sorted(p for p in pack_dir.iterdir() if p.suffix in (".pack", ".idx", ".rev"))
        self.assertTrue({".pack", ".idx"} <= {p.suffix for p in packs})
        for i, pack_file in enumerate(packs):
            self._to_l2s(pack_file, l2s, pack_file.suffix[1:], tag=f"Pk{i:04d}")
        reply = engine._tool_git_ro(args, RequestContext(2, 5))
        self.assertEqual((reply["returncode"], reply["stdout"]), (0, expected), reply)

    def test_git_l2s_lookalike_links_refused(self) -> None:
        name = "tmp_obj_AbC1230001"

        def two_hop(obj: Path, hop1: Path, hop2_dir: Path, link_text: str | None = None, hop2_dir_kind: bool = False):
            hop2 = hop2_dir / (hop1.name + ".0001")
            payload = obj.read_bytes()
            obj.unlink()
            if hop2_dir_kind:
                hop2.mkdir()
            else:
                hop2.write_bytes(payload)
            hop1.symlink_to(hop2)
            obj.symlink_to(link_text or str(hop1))

        def one_hop(obj: Path, l2s: Path) -> None:
            target = l2s / f".l2s.{name}"
            obj.rename(target)
            obj.symlink_to(target)

        def three_hops(obj: Path, l2s: Path) -> None:
            final = l2s / ".l2s.final"
            obj.rename(final)
            (l2s / f".l2s.{name}.0001").symlink_to(final)
            (l2s / f".l2s.{name}").symlink_to(l2s / f".l2s.{name}.0001")
            obj.symlink_to(l2s / f".l2s.{name}")

        def stray_name(obj: Path, l2s: Path) -> None:
            stray = obj.parent / "notanobject"
            stray.write_bytes(obj.read_bytes())
            self._to_l2s(stray, l2s, "obj")

        def fanout_dir(obj: Path, l2s: Path) -> None:
            moved = l2s / ".l2s.tmp_obj_Fan0000001"
            obj.parent.rename(moved)
            obj.parent.symlink_to(moved, target_is_directory=True)

        cases = {
            "non-git-name": lambda o, l: two_hop(o, l / ".l2s.secret.txt0001", l),
            "kind-mismatch": lambda o, l: two_hop(o, l / ".l2s.tmp_pack_AbC1230001", l),
            "hop1-outside-l2s": lambda o, l: two_hop(o, self.outside / f".l2s.{name}", self.outside),
            "hop1-in-subdir": lambda o, l: two_hop(o, l / "sub" / f".l2s.{name}", l / "sub"),
            "relative-hop1": lambda o, l: two_hop(o, l / f".l2s.{name}", l,
                                                  link_text=os.path.relpath(l / f".l2s.{name}", o.parent)),
            "one-hop": one_hop,
            "three-hops": three_hops,
            "hop2-directory": lambda o, l: two_hop(o, l / f".l2s.{name}", l, hop2_dir_kind=True),
            "non-object-name": stray_name,
            "fanout-dir-link": fanout_dir,
        }
        for label, build in cases.items():
            with self.subTest(label):
                repo, l2s = self._fresh_repo(label)
                engine = MCPToolEngine(self._l2s_policy(str(l2s), f"/ws/{repo.name}"), git_bin=SYSTEM_GIT)
                build(self._head_object(repo), l2s)
                with mock.patch.object(engine, "_run_supervised_popen") as spawn:
                    self._refused("symlink-escape", engine._tool_git_ro,
                                  {"cwd": f"/ws/{repo.name}", "args": ["cat-file", "-t", "HEAD"]}, RequestContext(1, 5))
                    spawn.assert_not_called()

        # The exact layout is refused when no l2s store is configured.
        repo, l2s = self._fresh_repo("unconfigured")
        obj = self._head_object(repo)
        self._to_l2s(obj, l2s, "obj")
        engine = MCPToolEngine(self._l2s_policy(None, f"/ws/{repo.name}"), git_bin=SYSTEM_GIT)
        with mock.patch.object(engine, "_run_supervised_popen") as spawn:
            self._refused("symlink-escape", engine._tool_git_ro,
                          {"cwd": f"/ws/{repo.name}", "args": ["cat-file", "-t", "HEAD"]}, RequestContext(1, 5))
            spawn.assert_not_called()

        # Real path must equal hop 2 (not constructible on a static filesystem; checked directly).
        pol = self._l2s_policy(str(l2s), f"/ws/{repo.name}")
        self.assertTrue(pol._is_l2s_object_link(str(obj), "obj"))
        with mock.patch("f8_hybrid2_policy.resolve_path", side_effect=lambda p: "/elsewhere"):
            self.assertFalse(pol._is_l2s_object_link(str(obj), "obj"))

    def test_l2s_named_links_cannot_hide_an_escape(self) -> None:
        """F14: PRoot's lstat treats links to `.l2s.*` names as regular files; resolution must not."""
        (self.outside / "secret.json").write_text('{"token": "TOPSECRET"}\n', encoding="utf-8")
        (self.outside / ".l2s.a0001").write_text("TOPSECRET\n", encoding="utf-8")
        os.symlink(str(self.outside / ".l2s.a0001"), str(self.ws / "evil-file"))
        os.symlink(str(self.outside), str(self.ws / ".l2s.d0001"))
        os.symlink(str(self.ws / ".l2s.d0001"), str(self.ws / "evil-dir"))
        engine = MCPToolEngine(self.pol, git_bin=SYSTEM_GIT)
        for guest, reason in (("/ws/evil-file", "l2s-path"), ("/ws/evil-dir/secret.json", "symlink-escape"),
                              ("/ws/evil-dir", "symlink-escape")):
            with self.subTest(guest):
                self._refused(reason, self.pol.map_path, guest, must_exist=True)
                self._refused(reason, engine._tool_text_search,
                              {"root": guest, "pattern": "TOPSECRET", "fixed_string": True}, RequestContext(1, 5))
        self._refused("symlink-escape", engine._tool_json_summary, {"path": "/ws/evil-dir/secret.json"}, RequestContext(2, 5))
        self._refused("symlink-escape", engine._tool_tree_scan, {"root": "/ws/evil-dir"}, RequestContext(3, 5))
        scan = engine._tool_tree_scan({"root": "/ws", "compute_sha256": False}, RequestContext(4, 5))
        self.assertNotIn("evil-file", [e["rel"] for e in scan["entries"]])
        search = engine._tool_text_search({"root": "/ws", "pattern": "TOPSECRET", "fixed_string": True}, RequestContext(5, 5))
        self.assertEqual(search["match_count"], 0)

    def _hidden(self, *paths: Path):
        """Simulate PRoot hiding link -> `.l2s.*` chains: readlink EINVAL, entry type still DT_LNK."""
        real = os.readlink
        hidden = {str(p) for p in paths}

        def fake(p, *a, **kw):
            if os.fspath(p) in hidden:
                raise OSError(errno.EINVAL, "hidden by link2symlink")
            return real(p, *a, **kw)
        return mock.patch("f8_hybrid2_policy.os.readlink", side_effect=fake)

    def test_proot_hidden_links_are_refused_or_skipped(self) -> None:
        (self.outside / "secret.json").write_text('{"token": "TOPSECRET"}\n', encoding="utf-8")
        os.symlink(str(self.outside), str(self.ws / ".l2s.h0001"))
        os.symlink(str(self.ws / ".l2s.h0001"), str(self.ws / "hidden-dir"))
        os.symlink(str(self.outside / "secret.json"), str(self.ws / "hidden-file"))
        with mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": '["/ws/repo"]'}):
            pol = Policy([("/ws", str(self.ws))], home=str(self.home), tmp=str(self.htmp), check_hidden=True)
        engine = MCPToolEngine(pol, git_bin=SYSTEM_GIT)
        with self._hidden(self.ws / "hidden-dir", self.ws / "hidden-file"):
            for guest in ("/ws/hidden-dir", "/ws/hidden-dir/secret.json", "/ws/hidden-file"):
                with self.subTest(guest):
                    self._refused("hidden-link", pol.map_path, guest, must_exist=True)
            search = engine._tool_text_search({"root": "/ws", "pattern": "TOPSECRET", "fixed_string": True},
                                              RequestContext(1, 5))
            self.assertEqual(search["match_count"], 0)
            scan = engine._tool_tree_scan({"root": "/ws", "compute_sha256": False}, RequestContext(2, 5))
            self.assertFalse({"hidden-file"} & {e["rel"] for e in scan["entries"]})
        # Without PRoot (check_hidden=False) nothing changes for ordinary paths.
        self.assertEqual(self.pol.map_path("/ws/a.py", must_exist=True), str(self.ws / "a.py"))

    def test_proot_hidden_object_files_keep_fallback_working(self) -> None:
        with mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": '["/ws/repo"]'}):
            pol = Policy([("/ws", str(self.ws))], home=str(self.home), tmp=str(self.htmp), check_hidden=True,
                         l2s_dir=None)
        engine = MCPToolEngine(pol, git_bin=SYSTEM_GIT)
        obj = self._head_object(self.repo)
        store = self.tmp_root / "store"
        store.mkdir()
        obj.rename(store / obj.name)
        obj.symlink_to(store / obj.name)
        args = {"cwd": "/ws/repo", "args": ["cat-file", "-t", "HEAD"]}
        with self._hidden(obj):  # PRoot's own hard link: hidden last component of an object entry
            reply = engine._tool_git_ro(args, RequestContext(1, 5))
        self.assertEqual((reply["returncode"], reply["stdout"].strip()), (0, "commit"), reply)
        fanout = obj.parent
        moved = self.tmp_root / "fan"
        obj.unlink()
        (store / obj.name).rename(obj)
        fanout.rename(moved)
        fanout.symlink_to(moved, target_is_directory=True)
        with self._hidden(fanout), mock.patch.object(engine, "_run_supervised_popen") as spawn:
            self._refused("hidden-link", engine._tool_git_ro, args, RequestContext(2, 5))
            spawn.assert_not_called()

    def test_git_readonly_allowlist_and_bypass_denies(self) -> None:
        ok_cmds = (
            ["status", "--short"],
            ["log", "-n", "1"],
            ["log", "-1", "--format=%h %s"],
            ["rev-list", "-3", "HEAD"],
            ["rev-parse", "HEAD"],
            ["rev-parse", "--abbrev-ref", "HEAD"],
            ["ls-files"],
            ["grep", "-n", "init"],
            ["diff"],
            ["diff", "--", "/ws/repo/hello.txt"],
            ["-C", "/ws/repo", "show", "--stat", "HEAD"],
            ["branch"],
            ["branch", "--show-current"],
            ["branch", "--list", "m*"],
            ["tag"],
            ["tag", "--list", "v*"],
            ["symbolic-ref", "HEAD"],
            ["symbolic-ref", "--short", "HEAD"],
            ["for-each-ref", "--format=%(refname)", "refs/heads"],
            ["count-objects", "-v"],
        )
        for cmd in ok_cmds:
            clean, hcwd, env = self.pol.validate_git_ro(cmd, "/ws/repo")
            self.assertEqual(hcwd, str(self.repo.resolve()))
            self.assertEqual(env["GIT_CONFIG_GLOBAL"], "/dev/null")
            self.assertEqual(env["GIT_OPTIONAL_LOCKS"], "0")
            self.assertIn("GIT_CEILING_DIRECTORIES", env)
            if "diff" in cmd or "show" in cmd:
                self.assertIn("--no-ext-diff", clean)
                self.assertIn("--no-textconv", clean)
            if "grep" in cmd:
                self.assertNotIn("--no-ext-diff", clean)
                self.assertIn("--no-textconv", clean)

        denied = (
            ("git-subcmd-denied", ["commit", "-m", "x"]),
            ("git-subcmd-denied", ["push"]),
            ("git-subcmd-denied", ["checkout", "."]),
            ("git-subcmd-denied", ["reset", "--hard"]),
            ("git-subcmd-denied", ["config", "user.name", "x"]),
            # Strict write/create prevention on branch, tag, symbolic-ref, for-each-ref, etc.
            ("git-write-arg-denied", ["branch", "evil"]),
            ("git-option-denied", ["branch", "-l", "evil"]),
            # `-<number>` count shorthand only for log/rev-list, digits only
            ("git-option-denied", ["log", "-1x"]),
            ("git-option-denied", ["log", "-1", "-0x"]),
            ("git-option-denied", ["show", "-1"]),
            ("git-option-denied", ["shortlog", "-1"]),
            ("git-option-denied", ["tag", "-1"]),
            ("git-option-denied", ["status", "-1"]),
            ("git-option-denied", ["branch", "-D", "main"]),
            ("git-option-denied", ["branch", "-f", "main"]),
            ("git-option-denied", ["branch", "-m", "old", "new"]),
            ("git-write-arg-denied", ["tag", "v1"]),
            ("git-option-denied", ["tag", "-a", "v1", "-m", "x"]),
            ("git-option-denied", ["tag", "-d", "v1"]),
            ("git-option-denied", ["tag", "-l", "v1"]),
            ("git-write-arg-denied", ["symbolic-ref", "HEAD", "refs/heads/evil"]),
            ("git-write-arg-denied", ["symbolic-ref"]),
            ("git-option-denied", ["symbolic-ref", "-d", "HEAD"]),
            ("git-option-denied", ["symbolic-ref", "--delete", "HEAD"]),
            ("git-option-denied", ["for-each-ref", "--shell"]),
            ("git-option-denied", ["rev-parse", "--sq-quote", "x"]),
            ("git-write-arg-denied", ["count-objects", "extra"]),
            ("git-pre-flag-denied", ["-c", "core.pager=cat", "status"]),
            ("git-pre-flag-denied", ["--git-dir=/etc", "status"]),
            ("git-option-denied", ["diff", "--ext-diff"]),
            ("git-option-denied", ["diff", "--no-index", "/etc/passwd", "/dev/null"]),
            ("git-option-denied", ["grep", "--no-index", "root", "/etc/passwd"]),
            ("git-option-denied", ["grep", "-f", "/etc/passwd", "x"]),
            ("git-option-denied", ["grep", "-f/etc/passwd", "x"]),
            ("git-option-denied", ["grep", "-Ocat", "x"]),
            ("git-option-denied", ["log", "--output=/tmp/x"]),
            ("git-option-denied", ["log", "--unknown-flag"]),
            ("git-option-denied", ["status", "--upload-pack=evil"]),
            # Neon Round-3 OPTARG / `=`-only bypass PoCs MUST all be refused!
            ("git-write-arg-denied", ["branch", "--abbrev", "evil"]),
            ("git-option-denied", ["branch", "--abbrev", "-f", "--abbrev", "main"]),
            ("git-option-denied", ["diff", "-U", "--output=/tmp/pwned"]),
            ("git-option-denied", ["diff", "-U", "--ext-diff"]),
            ("git-option-denied", ["diff", "-U", "--no-index", "escape/secret.txt", "hello.txt"]),
            ("git-option-denied", ["log", "--pretty", "--output=/tmp/pwned", "-n1"]),
            ("git-option-denied", ["show", "-U", "--output=/tmp/pwned", "HEAD"]),
            ("protected-path", ["blame", "-M", "--contents=/etc/passwd", "hello.txt"]),
            ("git-option-denied", ["status", "-u", "--output=/tmp/x"]),
            ("protected-path", ["log", "--", "/etc/passwd"]),
            ("path-outside-map", ["diff", "--", "../../outside/secret.txt"]),
            ("symlink-escape", ["blame", "--contents=escape/secret.txt", "HEAD", "--", "hello.txt"]),
            ("symlink-escape", ["status", "--", "escape"]),
            ("symlink-escape", ["log", "--", "escape/missing"]),
            ("l2s-path", ["log", "--", ".l2s.foo"]),
        )
        for reason, cmd in denied:
            self._refused(reason, self.pol.validate_git_ro, cmd, "/ws/repo")

    def test_git_config_inline_worktree_filter_and_gitfile(self) -> None:
        cfg = self.repo / ".git/config"
        wt_cfg = self.repo / ".git/config.worktree"
        base = cfg.read_text(encoding="utf-8")
        try:
            for bad in (
                '[filter "lfs"]\n\tclean = evil\n',
                '[filter "x"]\n\tprocess = evil\n',
                '[diff "x"]\n\tcommand = evil\n',
                '[core] fsmonitor = true\n',
                '[diff "x"] command = evil\n',
                '[include]\n\tpath = /x\n',
                '[diff "x"]\n\ttextconv = evil\n',
                '[core]\n\tpager = evil\n',
                '[core]\n\tsshCommand = evil\n',
                '[includeIf "gitdir:/"]\n\tpath = x\n',
            ):
                cfg.write_text(base + bad, encoding="utf-8")
                self._refused("git-config-unsafe", self.pol.validate_git_ro, ["status"], "/ws/repo")

            cfg.write_text(base + "#" + ("x" * (520 * 1024)), encoding="utf-8")
            self._refused("git-config-too-large", self.pol.validate_git_ro, ["status"], "/ws/repo")

            cfg.write_text(base + "[user]\n\tname = ok\n", encoding="utf-8")
            self.pol.validate_git_ro(["status"], "/ws/repo")

            wt_cfg.write_text('[core] fsmonitor = evil\n', encoding="utf-8")
            self._refused("git-config-unsafe", self.pol.validate_git_ro, ["status"], "/ws/repo")
        finally:
            cfg.write_text(base, encoding="utf-8")
            wt_cfg.unlink(missing_ok=True)

        wt = self.ws / "wt"
        wt.mkdir(exist_ok=True)
        with mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": '["/ws/wt"]'}):
            worktree_policy = Policy([("/ws", str(self.ws))], home=str(self.home), tmp=str(self.htmp))
        (wt / ".git").write_text("gitdir: /root/projects/x/.git/worktrees/wt\n", encoding="utf-8")
        self._refused("gitfile-absolute", worktree_policy.validate_git_ro, ["status"], "/ws/wt")
        (wt / ".git").write_text("garbage\n", encoding="utf-8")
        self._refused("gitfile-malformed", worktree_policy.validate_git_ro, ["status"], "/ws/wt")
        (wt / ".git").write_text("gitdir: ../escape/.git\n", encoding="utf-8")
        self._refused("symlink-escape", worktree_policy.validate_git_ro, ["status"], "/ws/wt")

        real_gd = self.ws / "real_gd"
        real_gd.mkdir()
        (real_gd / "commondir").write_text("/etc/git\n", encoding="utf-8")
        (wt / ".git").write_text("gitdir: ../real_gd\n", encoding="utf-8")
        self._refused("gitfile-absolute", worktree_policy.validate_git_ro, ["status"], "/ws/wt")

    def test_env_utf8_fit_fifo_jsonl_limits_and_client_config(self) -> None:
        os.environ["LANG"] = "en_US.UTF-8"
        env = self.pol.clean_env({"LANG": "C.UTF-8", "LD_PRELOAD": "/evil.so", "GH_TOKEN": "tok"})
        self.assertEqual(env["LANG"], "C.UTF-8")
        self.assertEqual(env["PYTHONNOUSERSITE"], "1")
        self.assertEqual(env["GIT_OPTIONAL_LOCKS"], "0")
        self.assertNotIn("LD_PRELOAD", env)
        self.assertNotIn("GH_TOKEN", env)

        # UTF-8 multibyte truncation for both entries and stdout+stderr with \x1b escapes
        big = {
            "tool": "repo_tree_scan",
            "truncated": False,
            "entries": [{"rel": f"中文_{i}.txt", "size": i} for i in range(500)],
        }
        fitted = _fit_json_payload(big, limit_bytes=512)
        self.assertLessEqual(len(fitted.encode("utf-8")), 512)
        self.assertTrue(json.loads(fitted)["truncated"])

        big_git = {
            "tool": "git_ro",
            "stdout": "\x1b" * 1024,
            "stderr": "\x1b" * 50000,
        }
        fitted_git = _fit_json_payload(big_git, limit_bytes=512)
        self.assertLessEqual(len(fitted_git.encode("utf-8")), 512)
        self.assertTrue(json.loads(fitted_git)["truncated"])

        eng = MCPToolEngine(self.pol, git_bin=SYSTEM_GIT)
        # Strict int parameter rejection (no hang/TypeError)
        r_bad_int = eng.call_tool(1, {"name": "repo_tree_scan", "arguments": {"root": "/ws", "max_entries": None}}, RequestContext(1, 2.0))
        self.assertEqual(r_bad_int["error"]["code"], -32602)

        # FIFO inside workspace must NOT block
        os.mkfifo(str(self.ws / "pipe.fifo"))
        r_fifo = eng.call_tool(2, {"name": "repo_tree_scan", "arguments": {"root": "/ws"}}, RequestContext(2, 2.0))
        self.assertFalse(r_fifo["result"]["isError"])

        # Oversize search file (>2 MiB) reported via skipped_oversize/truncated
        (self.ws / "huge.txt").write_bytes(b"abc\n" * 600000)
        r_srch = eng.call_tool(3, {"name": "repo_text_search", "arguments": {"root": "/ws", "pattern": "abc"}}, RequestContext(3, 4.0))
        d_srch = json.loads(r_srch["result"]["content"][0]["text"])
        self.assertGreaterEqual(d_srch["skipped_oversize"], 1)
        self.assertTrue(d_srch["truncated"])

        # Neon Round-3 `--regex-worker` >2 MiB stdout truncation must NOT throw JSONDecodeError (-32603)
        big_dir = self.ws / "many_matches"
        big_dir.mkdir(exist_ok=True)
        line_300 = ("Z" * 300) + "\n"
        for fi in range(6):
            (big_dir / f"m{fi}.txt").write_text(line_300 * 1000, encoding="utf-8")
        r_big_rx = eng.call_tool(
            31,
            {"name": "repo_text_search", "arguments": {"root": "/ws/many_matches", "pattern": "Z{300}", "max_matches": 5000}},
            RequestContext(31, 8.0),
        )
        self.assertFalse(r_big_rx["result"]["isError"])
        d_big_rx = json.loads(r_big_rx["result"]["content"][0]["text"])
        self.assertTrue(d_big_rx["truncated"])
        self.assertLessEqual(len(r_big_rx["result"]["content"][0]["text"].encode("utf-8")), 1024 * 1024)

        # Oversize single line in .jsonl refused cleanly
        (self.ws / "longline.jsonl").write_bytes(b'{"a":"' + (b"x" * (MAX_JSONL_LINE_BYTES + 128)) + b'"}\n')
        r_jsonl = eng.call_tool(4, {"name": "python_json_summary", "arguments": {"path": "/ws/longline.jsonl"}}, RequestContext(4, 3.0))
        self.assertEqual(r_jsonl["error"]["code"], -32602)
        self.assertIn("jsonl-line-too-large", r_jsonl["error"]["message"])

        # Verify ctl client-config outputs --auto-start for every client & valid JSON for JSON clients
        snips = ctl.client_config_snippets("/tmp/test.sock")
        for cname, snip in snips.items():
            self.assertIn("--auto-start", snip, cname)
        for k in ("claude-desktop", "antigravity", "opencode"):
            obj = json.loads(snips[k])
            self.assertIsInstance(obj, dict)

    def test_tools_list_names_workspace_roots_and_prefers_native(self) -> None:
        eng = MCPToolEngine(self.pol, git_bin=SYSTEM_GIT)
        resp, _ = eng.handle_sync_control({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        tools = {t["name"]: t["description"] for t in resp["result"]["tools"]}
        for name in ("repo_tree_scan", "repo_text_search", "git_ro"):
            self.assertIn("prefer it", tools[name])
            self.assertTrue(tools[name].endswith("Workspace roots: /ws."), tools[name])
        self.assertNotIn("Workspace roots", TOOL_DEFS[0]["description"])  # shared defs stay unmodified
        for t in resp["result"]["tools"]:
            self.assertTrue(t["title"])
            self.assertEqual((t["annotations"]["readOnlyHint"], t["annotations"]["openWorldHint"]), (True, False))
        init, _ = eng.handle_sync_control({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {}}, initialized=False)
        self.assertIn("/ws", init["result"]["instructions"])
        self.assertIn("prefer repo_tree_scan", init["result"]["instructions"])

    def test_jsonrpc_control_and_fuzz(self) -> None:
        eng = MCPToolEngine(self.pol, git_bin=SYSTEM_GIT)
        resp_uninit, _ = eng.handle_sync_control({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, initialized=False)
        self.assertEqual(resp_uninit["error"]["code"], -32002)
        resp_bool, _ = eng.handle_sync_control({"jsonrpc": "2.0", "id": True, "method": "initialize"}, initialized=False)
        self.assertEqual(resp_bool["error"]["code"], -32600)

        rnd = random.Random(1234)
        for _ in range(3000):
            choice = rnd.randrange(4)
            if choice == 0:
                bad_obj: object = rnd.randrange(100)
            elif choice == 1:
                bad_obj = {"jsonrpc": "1.0", "id": 1}
            elif choice == 2:
                bad_obj = {"jsonrpc": "2.0", "id": 1, "method": "bad_" + str(rnd.randrange(999))}
            else:
                bad_obj = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": rnd.randrange(5)}
            resp, action = eng.handle_sync_control(bad_obj, initialized=True)
            if action == "tools/call":
                r = eng.call_tool(1, bad_obj.get("params"), RequestContext(1, 1.0))  # type: ignore[union-attr]
                self.assertIn("error", r)
            else:
                self.assertIn("error", resp)


class UniversalDaemonAndCtlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp(prefix="hyb2_"))
        self.ws = self.base / "ws"
        self.repo = self.ws / "repo"
        self.rdir = self.base / "r"
        self.sock = self.rdir / "m.sock"
        self.pidfile = self.rdir / "d.pid"
        self.ready = self.rdir / "ready"
        self.log = self.rdir / "audit.jsonl"
        for d in (self.ws, self.repo, self.rdir):
            d.mkdir(parents=True, exist_ok=True)

        git_run(["init", "-q"], self.repo)
        (self.repo / "readme.md").write_text("Stage 7.2 Universal MCP\nneedle line\n", encoding="utf-8")
        git_run(["add", "readme.md"], self.repo)
        git_run(["commit", "-q", "-m", "init"], self.repo)

        self.big = self.ws / "bigtree"
        for d_idx in range(15):
            sub = self.big / f"d{d_idx:02d}"
            sub.mkdir(parents=True, exist_ok=True)
            for f_idx in range(100):
                (sub / f"f{f_idx:03d}.txt").write_text(f"payload {d_idx}-{f_idx}\n" * 80, encoding="utf-8")

        (self.ws / "sample.jsonl").write_text(
            "".join(json.dumps({"i": i, "ok": True}) + "\n" for i in range(500)),
            encoding="utf-8",
        )
        self.enterContext(mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": '["/ws/repo"]'}))
        self.proc: sp.Popen[bytes] | None = None

    def tearDown(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(timeout=5)
            except sp.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        ctl.stop_daemon(self.rdir, timeout_s=3.0)
        shutil.rmtree(self.base, ignore_errors=True)

    def _start_daemon(self, extra: list[str] | None = None) -> sp.Popen[bytes]:
        skip_tracer = os.environ.get("F8_HYBRID2_NATIVE") != "1"
        cmd = [
            sys.executable,
            str(DAEMON_PY),
            "--socket",
            str(self.sock),
            "--map",
            f"/ws={self.ws}",
            "--home",
            str(self.base / "h"),
            "--tmp",
            str(self.base / "t"),
            "--pidfile",
            str(self.pidfile),
            "--ready",
            str(self.ready),
            "--log",
            str(self.log),
            "--git-bin",
            SYSTEM_GIT,
        ]
        if skip_tracer:
            cmd.append("--skip-tracer-check")
        if extra:
            cmd.extend(extra)
        out_f = open(self.rdir / "daemon.out", "ab")
        p = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=out_f, stderr=out_f, start_new_session=True)
        out_f.close()
        for _ in range(100):
            if self.sock.exists() and self.ready.exists() and self.pidfile.exists():
                if not skip_tracer:
                    self.assertEqual(read_tracer_pid(p.pid), 0)
                return p
            if p.poll() is not None:
                raise RuntimeError((self.rdir / "daemon.out").read_text(encoding="utf-8", errors="replace"))
            time.sleep(0.05)
        raise RuntimeError("daemon failed to become ready")

    @staticmethod
    def _uds_rpc(sock_path: Path) -> tuple[socket.socket, any]:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(10.0)
        s.connect(str(sock_path))
        return s, s.makefile("rb")

    @staticmethod
    def _send(s: socket.socket, obj: dict) -> None:
        s.sendall((json.dumps(obj) + "\n").encode("utf-8"))

    def test_max_legal_daemon_frame_followed_by_another_request(self) -> None:
        from f8_hybrid2_daemon import MAX_LINE_BYTES

        self.proc = self._start_daemon()
        first = b'{"jsonrpc":"2.0","id":1,"method":"ping"}'
        second = b'{"jsonrpc":"2.0","id":2,"method":"ping"}\n'
        prefix = first + b" " * (MAX_LINE_BYTES - len(first))
        sock, responses = self._uds_rpc(self.sock)
        with sock, responses:
            sock.sendall(prefix + b"\n" + second)
            self.assertEqual(json.loads(responses.readline()), {"jsonrpc": "2.0", "id": 1, "result": {}})
            self.assertEqual(json.loads(responses.readline()), {"jsonrpc": "2.0", "id": 2, "result": {}})

    def test_overlong_socket_single_instance_and_perms(self) -> None:
        long_dir = self.base / ("x" * 110)
        r = sp.run(
            [
                sys.executable, str(DAEMON_PY), "--socket", str(long_dir / "m.sock"),
                "--map", f"/ws={self.ws}", "--home", str(self.base / "h"), "--tmp", str(self.base / "t"),
                "--pidfile", str(self.base / "long.pid"), "--skip-tracer-check",
            ],
            capture_output=True, timeout=10,
        )
        self.assertEqual(r.returncode, 4)
        self.assertIn(b"AF_UNIX limit", r.stderr)
        self.assertFalse(long_dir.exists())

        self.proc = self._start_daemon()
        self.assertEqual(stat.S_IMODE(os.stat(self.sock).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.rdir).st_mode), 0o700)

        second = sp.run(
            [
                sys.executable, str(DAEMON_PY), "--socket", str(self.sock),
                "--map", f"/ws={self.ws}", "--home", str(self.base / "h"), "--tmp", str(self.base / "t"),
                "--pidfile", str(self.pidfile), "--skip-tracer-check",
            ],
            capture_output=True, timeout=10,
        )
        self.assertEqual(second.returncode, 3)

    def test_4clients_max_clients_max_inflight_cancel_and_strict_fd(self) -> None:
        self.proc = self._start_daemon(["--max-clients", "4", "--max-inflight", "1"])
        base_fds = settled_fds(self.proc.pid)

        clients = [self._uds_rpc(self.sock) for _ in range(4)]
        try:
            # 5th client exceeds --max-clients=4 -> gets -32000
            s5, f5 = self._uds_rpc(self.sock)
            busy5 = json.loads(f5.readline())
            self.assertEqual(busy5["error"]["code"], -32000)
            f5.close()
            s5.close()

            for s, f in clients:
                self._send(s, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}})
                self.assertEqual(json.loads(f.readline())["result"]["protocolVersion"], "2025-11-25")

            # Uninitialized check on fresh reconnect tested separately; test duplicate req_id + deterministic max-inflight=1
            sa, fa = clients[0]
            sb, fb = clients[1]
            self._send(sa, {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "repo_text_search", "arguments": {"root": "/ws/bigtree", "pattern": "zzznomatch", "fixed_string": True}}})
            time.sleep(0.01)
            # While sa holds the sole inflight slot, sb MUST deterministically receive -32000
            self._send(sb, {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["rev-parse", "HEAD"]}}})
            r_b_busy = json.loads(fb.readline())
            self.assertEqual(r_b_busy["error"]["code"], -32000)

            r_a10 = json.loads(fa.readline())
            self.assertEqual(r_a10["id"], 10)

            # Concurrent 4-client isolation: cancel on client A does not affect client B..D
            self._send(sa, {"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": {"name": "repo_text_search", "arguments": {"root": "/ws/bigtree", "pattern": "zzznomatch", "fixed_string": True}}})
            time.sleep(0.01)
            self._send(sa, {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 20}})
            for _ in range(100):
                if self.log.exists() and '"req_id": 20' in self.log.read_text(encoding="utf-8"):
                    break
                time.sleep(0.02)
            self.assertIn('"req_id": 20', self.log.read_text(encoding="utf-8"))
            self.assertIn("cancelled", [json.loads(ln).get("decision") for ln in self.log.read_text(encoding="utf-8").splitlines() if '"req_id": 20' in ln])
            time.sleep(0.05)

            for idx, (sc, fc) in enumerate(clients):
                self._send(sc, {"jsonrpc": "2.0", "id": 30 + idx, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["status", "--short"]}}})
                rc = json.loads(fc.readline())
                self.assertEqual(rc["id"], 30 + idx, rc)
                self.assertIn("result", rc, rc)
                self.assertEqual(json.loads(rc["result"]["content"][0]["text"])["returncode"], 0)

            # git_ro 1ms timeout -> -32001 & children==0
            self._send(sa, {"jsonrpc": "2.0", "id": 40, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["log", "--all", "--stat"], "timeout_s": 0.001}}})
            self.assertEqual(json.loads(fa.readline())["error"]["code"], -32001)
            self.assertEqual(children_of(self.proc.pid), [])
        finally:
            for s, f in clients:
                f.close()
                s.close()

        time.sleep(0.25)
        self.assertEqual(proc_count_fds(self.proc.pid), base_fds)

        # Also test 4 concurrent clients executing tools simultaneously with --max-inflight 4
        ctl.stop_daemon(self.rdir, timeout_s=3.0)
        self.proc.wait(timeout=5)
        self.proc = self._start_daemon(["--max-clients", "4", "--max-inflight", "4"])
        clients4 = [self._uds_rpc(self.sock) for _ in range(4)]
        try:
            for idx, (sc, fc) in enumerate(clients4):
                self._send(sc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
                json.loads(fc.readline())
            for idx, (sc, _fc) in enumerate(clients4):
                self._send(sc, {"jsonrpc": "2.0", "id": 50 + idx, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["rev-parse", "HEAD"]}}})
            for idx, (_sc, fc) in enumerate(clients4):
                r4 = json.loads(fc.readline())
                self.assertEqual(r4["id"], 50 + idx)
                self.assertEqual(json.loads(r4["result"]["content"][0]["text"])["returncode"], 0)
        finally:
            for s, f in clients4:
                f.close()
                s.close()

    def test_idle_exit_pid_release_backlog_and_ready_inode_guard(self) -> None:
        self.proc = self._start_daemon(["--idle-timeout", "0.3"])
        old_pid = self.proc.pid
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and self.sock.exists():
            time.sleep(0.02)
        self.assertFalse(self.sock.exists())

        # Immediately launch replacement daemon -> must NOT hit pidfile-locked even right as D1 exits!
        skip_native = os.environ.get("F8_HYBRID2_NATIVE") != "1"
        new_res = ctl.ensure_running(self.rdir, daemon_py=str(DAEMON_PY), maps=[f"/ws={self.ws}"], idle_timeout=0.0, skip_tracer_check=skip_native)
        self.assertTrue(new_res["ok"], new_res)
        self.assertNotEqual(new_res["pid"], old_pid)
        self.assertEqual(self.proc.wait(timeout=8), 0)
        # Old daemon exit MUST NOT delete new daemon's ready or socket!
        self.assertTrue(ctl.get_status(self.rdir)["running"])
        self.assertTrue(self.ready.exists())
        self.assertTrue(self.sock.exists())
        ctl.stop_daemon(self.rdir)

        # Fresh daemon + external socket unlink self-heal
        self.proc = self._start_daemon(["--idle-timeout", "0"])
        old_pid2 = self.proc.pid
        self.sock.unlink()
        self.assertEqual(self.proc.wait(timeout=10), 0)
        self.assertFalse(Path(f"/proc/{old_pid2}").exists())

    def test_ctl_cli_thundering_herd_disable_and_all4_fallback_parity(self) -> None:
        skip_native = os.environ.get("F8_HYBRID2_NATIVE") != "1"
        maps_arg = f"/ws={self.ws}"
        extra = ["--skip-tracer-check"] if skip_native else []

        # Exercise ctl CLI start / status / probe / restart
        r_start = sp.run([sys.executable, str(CTL_PY), "--dir", str(self.rdir), "--daemon-py", str(DAEMON_PY), "--map", maps_arg, "--idle-timeout", "0", *extra, "start"], capture_output=True, text=True, timeout=15)
        self.assertEqual(r_start.returncode, 0, r_start.stderr)
        r_probe = sp.run([sys.executable, str(CTL_PY), "--dir", str(self.rdir), "probe"], capture_output=True, text=True, timeout=10)
        self.assertEqual(r_probe.returncode, 0)
        self.assertTrue(json.loads(r_probe.stdout)["ok"])
        r_restart = sp.run([sys.executable, str(CTL_PY), "--dir", str(self.rdir), "--daemon-py", str(DAEMON_PY), "--map", maps_arg, "--idle-timeout", "0", *extra, "restart"], capture_output=True, text=True, timeout=15)
        self.assertEqual(r_restart.returncode, 0, r_restart.stderr)

        def call_ensure(_i: int) -> dict:
            return ctl.ensure_running(self.rdir, daemon_py=str(DAEMON_PY), maps=[maps_arg], idle_timeout=0.0, timeout_s=6.0, skip_tracer_check=skip_native)

        with ThreadPoolExecutor(4) as ex:
            results = list(ex.map(call_ensure, range(4)))
        self.assertEqual(len({r["pid"] for r in results}), 1)

        # Parity across ALL 4 tools + null max_entries (-32602 without hang)
        reqs = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["rev-parse", "HEAD"]}}}),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "repo_tree_scan", "arguments": {"root": "/ws/repo"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "repo_text_search", "arguments": {"root": "/ws/repo", "pattern": "needle"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "repo_tree_scan", "arguments": {"root": "/ws/repo", "max_entries": None}}}),
            ]
        ) + "\n"
        stripped_env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.base / "h"),
            "TMPDIR": str(self.base / "t"), "F8_HYBRID2_TRUSTED_GIT_ROOTS": '["/ws/repo"]',
        }

        p1 = sp.run([sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT], input=reqs.encode(), capture_output=True, env=stripped_env, timeout=15)
        self.assertEqual(p1.returncode, 0, p1.stderr)
        res1 = {r["id"]: r for r in (json.loads(line) for line in p1.stdout.decode().splitlines() if line.strip())}
        self.assertEqual(len(res1), 6)
        self.assertEqual(res1[6]["error"]["code"], -32602)

        sp.run([sys.executable, str(CTL_PY), "--dir", str(self.rdir), "disable"], check=True, stdout=sp.PIPE)
        p2 = sp.run([sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT, "--auto-start"], input=reqs.encode(), capture_output=True, env=stripped_env, timeout=15)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertIn(b"reason=global-disabled", p2.stderr)
        res2 = {r["id"]: r for r in (json.loads(line) for line in p2.stdout.decode().splitlines() if line.strip())}
        for idx in (2, 3, 4, 5, 6):
            self.assertEqual(res1[idx], res2[idx])

        sp.run([sys.executable, str(CTL_PY), "--dir", str(self.rdir), "enable"], check=True, stdout=sp.PIPE)
        r_soft = sp.run([sys.executable, str(CTL_PY), "--dir", str(self.rdir), "--daemon-py", str(DAEMON_PY), "--map", maps_arg, "--soft", "ensure-running"], capture_output=True, env=stripped_env, timeout=10)
        self.assertEqual(r_soft.returncode, 0)

    def test_redos_timeout_disable_exitcode_and_connected_client_lifecycle(self) -> None:
        # 1) ReDoS timeout isolation in repo_text_search (does not stall concurrent client B)
        (self.ws / "redos.txt").write_text(("a" * 3500) + "c\n", encoding="utf-8")
        self.proc = self._start_daemon()
        sa, fa = self._uds_rpc(self.sock)
        sb, fb = self._uds_rpc(self.sock)
        try:
            for s, f in ((sa, fa), (sb, fb)):
                self._send(s, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
                json.loads(f.readline())
            t0 = time.monotonic()
            self._send(sa, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "repo_text_search", "arguments": {"root": "/ws", "pattern": "(a+)+b", "timeout_s": 0.15}}})
            self._send(sb, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["rev-parse", "HEAD"]}}})
            rb = json.loads(fb.readline())
            self.assertEqual(json.loads(rb["result"]["content"][0]["text"])["returncode"], 0)
            ra = json.loads(fa.readline())
            self.assertEqual(ra["error"]["code"], -32001)
            self.assertLess(time.monotonic() - t0, 1.5)
            time.sleep(0.1)
            self.assertEqual(children_of(self.proc.pid), [])
        finally:
            fa.close(); sa.close(); fb.close(); sb.close()

        # 2) Honest connected-client behavior on `ctl disable` and `ctl enable`:
        # Connected UDS relay gets EOF disconnect (NOT hot-switched); new reconnect uses fallback.
        c1 = sp.Popen([sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", f"/ws={self.ws}", "--git-bin", SYSTEM_GIT, "--no-fallback"],
                      stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, start_new_session=True)
        try:
            assert c1.stdin is not None and c1.stdout is not None
            c1.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}) + "\n").encode())
            c1.stdin.flush()
            self.assertIn(b"f8-hybrid2", c1.stdout.readline())

            # Run ctl disable while c1 is connected -> stops daemon; c1 observes EOF and exits!
            r_dis = sp.run([sys.executable, str(CTL_PY), "--dir", str(self.rdir), "--wait", "4.0", "disable"], capture_output=True, text=True, timeout=10)
            self.assertEqual(r_dis.returncode, 0, r_dis.stdout)
            self.assertTrue(json.loads(r_dis.stdout)["ok"])
            self.assertEqual(c1.stdout.readline(), b"")
            c1.stdin.close()
            c1.wait(timeout=3)
        finally:
            for p in (c1.stdin, c1.stdout, c1.stderr):
                if p is not None:
                    try:
                        p.close()
                    except OSError:
                        pass

        # Connected fallback client C2 stays in fallback even after `ctl enable` + `ctl start`;
        # only a new connection C3 uses the native daemon!
        c2 = sp.Popen([sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", f"/ws={self.ws}", "--git-bin", SYSTEM_GIT],
                      stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, start_new_session=True)
        try:
            assert c2.stdin is not None and c2.stdout is not None
            c2.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}) + "\n").encode())
            c2.stdin.flush()
            self.assertIn(b"f8-hybrid2", c2.stdout.readline())

            skip_native = os.environ.get("F8_HYBRID2_NATIVE") != "1"
            ctl.set_disabled(self.rdir, False)
            res_up = ctl.ensure_running(self.rdir, daemon_py=str(DAEMON_PY), maps=[f"/ws={self.ws}"], idle_timeout=0.0, skip_tracer_check=skip_native)
            self.assertTrue(res_up["ok"])

            audit_before = self.log.read_text(encoding="utf-8")
            c2.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["status", "--short"]}}}) + "\n").encode())
            c2.stdin.flush()
            self.assertEqual(json.loads(c2.stdout.readline())["id"], 2)
            # C2 stayed in PRoot fallback -> daemon audit has NO new tool entry from C2!
            tail_audit = self.log.read_text(encoding="utf-8")[len(audit_before) :]
            self.assertNotIn('"ev": "tool"', tail_audit)

            # New client C3 hits the newly started daemon!
            c3_in = "\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
                json.dumps({"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["status", "--short"]}}}),
            ]) + "\n"
            p_c3 = sp.run([sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--no-fallback"], input=c3_in.encode(), capture_output=True, timeout=10)
            self.assertEqual(p_c3.returncode, 0, p_c3.stderr)
            self.assertIn('"req_id": 99', self.log.read_text(encoding="utf-8"))

            c2.stdin.close()
            c2.wait(timeout=3)
        finally:
            for p in (c2.stdin, c2.stdout, c2.stderr):
                if p is not None:
                    try:
                        p.close()
                    except OSError:
                        pass

        # 3) `ctl disable` MUST return exit code 1 & ok=false if daemon ignores SIGTERM and fails to stop in time!
        ctl.stop_daemon(self.rdir, timeout_s=3.0)
        ctl.set_disabled(self.rdir, False)
        stub = sp.Popen(
            [sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)", "f8_hybrid2_daemon.py"],
            stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL,
        )
        try:
            self.pidfile.write_text(f"{stub.pid}\n", encoding="utf-8")
            self.sock.write_text("", encoding="utf-8")
            r_fail = sp.run([sys.executable, str(CTL_PY), "--dir", str(self.rdir), "--wait", "0.2", "disable"], capture_output=True, text=True, timeout=10)
            self.assertEqual(r_fail.returncode, 1)
            payload = json.loads(r_fail.stdout)
            self.assertFalse(payload["ok"])
            self.assertTrue(payload["disabled"])
            self.assertEqual(payload["stop"]["action"], "stop-timeout")
        finally:
            stub.kill()
            stub.wait(timeout=3)
            self.pidfile.unlink(missing_ok=True)
            self.sock.unlink(missing_ok=True)

    def test_fallback_fast_sigterm_wakeup(self) -> None:
        p = sp.Popen(
            [sys.executable, str(RELAY_PY), "--socket", str(self.rdir / "missing.sock"), "--map", f"/ws={self.ws}", "--git-bin", SYSTEM_GIT],
            stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE,
            env={**os.environ, "F8_NO_HYBRID": "1"},
            start_new_session=True,
        )
        try:
            assert p.stdin is not None and p.stdout is not None
            p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}) + "\n").encode())
            p.stdin.flush()
            self.assertIn(b"f8-hybrid2", p.stdout.readline())
            t0 = time.monotonic()
            p.send_signal(signal.SIGTERM)
            rc = p.wait(timeout=3)
            self.assertEqual(rc, 0)
            self.assertLess(time.monotonic() - t0, 0.8)
        finally:
            for pipe in (p.stdin, p.stdout, p.stderr):
                if pipe is not None:
                    try:
                        pipe.close()
                    except OSError:
                        pass

    def test_git_declines_unregistered_checkout_on_both_routes(self) -> None:
        batch = "".join(json.dumps(message) + "\n" for message in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
                "name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["status", "--short"]},
            }},
        ))
        with mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": "[]"}):
            self.proc = self._start_daemon()
            for local in (False, True):
                env = {**os.environ, "F8_NO_HYBRID": "1" if local else "0"}
                cmd = [sys.executable, str(RELAY_PY), "--socket", str(self.sock),
                       "--map", f"/ws={self.ws}", "--git-bin", SYSTEM_GIT]
                if not local:
                    cmd.append("--no-fallback")
                reply = sp.run(cmd, input=batch, capture_output=True, text=True, timeout=10, env=env)
                self.assertEqual(reply.returncode, 0, reply.stderr)
                messages = {r["id"]: r for r in map(json.loads, reply.stdout.splitlines())}
                self.assertIn("git-checkout-not-trusted", messages[2]["error"]["message"])
            audit = [json.loads(line) for line in self.log.read_text().splitlines()]
            self.assertEqual([row["decision"] for row in audit if row.get("tool") == "git_ro"], ["refuse"])

    def test_selective_tool_routing_stage74(self) -> None:
        maps_arg = f"/ws={self.ws}"
        route_log = self.rdir / "routes.jsonl"
        self.proc = self._start_daemon()

        # 1) Pre-init python_json_summary must return -32002 without touching daemon
        pre_req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}) + "\n"
        p_pre = sp.run(
            [sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT, "--no-fallback"],
            input=pre_req.encode(),
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(p_pre.returncode, 0, p_pre.stderr)
        pre_resp = json.loads(p_pre.stdout.decode().strip())
        self.assertEqual(pre_resp["error"]["code"], -32002)

        # 2) Pipelined default selective routing: 3 native tools -> UDS, python_json_summary -> local
        batch = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "repo_tree_scan", "arguments": {"root": "/ws/repo"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "repo_text_search", "arguments": {"root": "/ws/repo", "pattern": "needle"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["status", "--short"]}}}),
            json.dumps({"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
        ]) + "\n"
        p_mix = sp.run(
            [
                sys.executable,
                str(RELAY_PY),
                "--socket",
                str(self.sock),
                "--map",
                maps_arg,
                "--git-bin",
                SYSTEM_GIT,
                "--route-log",
                str(route_log),
                "--no-fallback",
            ],
            input=batch.encode(),
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(p_mix.returncode, 0, p_mix.stderr)
        resps = [json.loads(ln) for ln in p_mix.stdout.decode().splitlines() if ln.strip()]
        ok_ids = {r["id"] for r in resps if "result" in r and not r["result"].get("isError")}
        err_codes = [r["error"]["code"] for r in resps if "error" in r]
        self.assertTrue({1, 10, 11, 12, 13}.issubset(ok_ids), resps)
        self.assertIn(-32600, err_codes)

        audit_lines = [json.loads(ln) for ln in self.log.read_text(encoding="utf-8").splitlines() if ln.strip()]
        daemon_tools = [e.get("tool") for e in audit_lines if e.get("ev") == "tool"]
        self.assertIn("repo_tree_scan", daemon_tools)
        self.assertIn("repo_text_search", daemon_tools)
        self.assertIn("git_ro", daemon_tools)
        self.assertNotIn("python_json_summary", daemon_tools)

        route_entries = [json.loads(ln) for ln in route_log.read_text(encoding="utf-8").splitlines() if ln.strip()]
        by_tool = {e["tool"]: e["target"] for e in route_entries}
        self.assertEqual(by_tool["repo_tree_scan"], "native_uds")
        self.assertEqual(by_tool["repo_text_search"], "native_uds")
        self.assertEqual(by_tool["git_ro"], "native_uds")
        self.assertEqual(by_tool["python_json_summary"], "proot_local")

        # 3) Explicit --native-tools all override still sends python_json_summary to UDS daemon
        all_req = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 21, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
        ]) + "\n"
        p_all = sp.run(
            [sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--native-tools", "all", "--no-fallback"],
            input=all_req.encode(),
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(p_all.returncode, 0, p_all.stderr)
        audit_after = [json.loads(ln) for ln in self.log.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(any(e.get("tool") == "python_json_summary" and e.get("req_id") == 21 for e in audit_after))

        # 4) Guest /root/projects daemon path translates cleanly to Termux host path via DEFAULT_DAEMON_MAPS
        mapped_host = ctl.resolve_host_daemon_py("/root/projects/GPU加速/scripts/f8_hybrid2_daemon.py")
        self.assertTrue(mapped_host.startswith("/data/data/com.termux/"))
        self.assertTrue(mapped_host.endswith("/root/projects/GPU加速/scripts/f8_hybrid2_daemon.py"))

    def test_relay_strict_jsonrpc_native_cancel_deferred_eof_and_bounded_local(self) -> None:
        import f8_hybrid2_relay as relay

        maps_arg = f"/ws={self.ws}"
        # Prepare a multi-MiB JSONL file so local calls take measurable work if launched concurrently
        big_jsonl = self.ws / "heavy.jsonl"
        row = json.dumps({"k": "v" * 200, "n": 1}) + "\n"
        big_jsonl.write_bytes(row.encode() * 6000)

        # A) Mock UDS closes immediately without replying while init + deferred_local + stdin EOF
        mock_sock = self.rdir / "mock1.sock"
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(mock_sock))
        srv.listen(4)

        def accept_and_drop() -> None:
            for _ in range(4):
                try:
                    c, _ = srv.accept()
                    c.recv(4096)
                    c.close()
                except OSError:
                    break

        t_srv = __import__("threading").Thread(target=accept_and_drop, daemon=True)
        t_srv.start()
        try:
            init_and_json = "\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
            ]) + "\n"
            t0 = time.monotonic()
            p_nofb = sp.run(
                [sys.executable, str(RELAY_PY), "--socket", str(mock_sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT, "--no-fallback"],
                input=init_and_json.encode(),
                capture_output=True,
                timeout=8,
            )
            self.assertEqual(p_nofb.returncode, 2)
            self.assertLess(time.monotonic() - t0, 4.0)

            t1 = time.monotonic()
            p_fb = sp.run(
                [sys.executable, str(RELAY_PY), "--socket", str(mock_sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT],
                input=init_and_json.encode(),
                capture_output=True,
                timeout=8,
            )
            self.assertEqual(p_fb.returncode, 0, p_fb.stderr)
            self.assertLess(time.monotonic() - t1, 4.0)
            fb_out = {r["id"]: r for r in (json.loads(ln) for ln in p_fb.stdout.decode().splitlines() if ln.strip())}
            self.assertIn("result", fb_out[1])
            self.assertIn("result", fb_out[2])
            self.assertFalse(fb_out[2]["result"].get("isError"))
        finally:
            srv.close()
            t_srv.join(timeout=2.0)
            mock_sock.unlink(missing_ok=True)

        # B) Mock UDS replies after initial ping, then receives init + deferred_local + stdin EOF and drops before init reply
        mock_sock2 = self.rdir / "mock2.sock"
        srv2 = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv2.bind(str(mock_sock2))
        srv2.listen(4)

        def accept_ping_then_drop_init() -> None:
            c, _ = srv2.accept()
            f = c.makefile("rb")
            ln = f.readline()
            ping_msg = json.loads(ln.decode())
            c.sendall((json.dumps({"jsonrpc": "2.0", "id": ping_msg["id"], "result": {}}) + "\n").encode())
            f.readline()  # initialize -> drop before replying
            f.close()
            c.close()

        t_srv2 = __import__("threading").Thread(target=accept_ping_then_drop_init, daemon=True)
        t_srv2.start()
        try:
            seq2 = "\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 90, "method": "ping"}),
                json.dumps({"jsonrpc": "2.0", "id": 91, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
                json.dumps({"jsonrpc": "2.0", "id": 92, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
            ]) + "\n"
            t0 = time.monotonic()
            p_drop = sp.run(
                [sys.executable, str(RELAY_PY), "--socket", str(mock_sock2), "--map", maps_arg, "--git-bin", SYSTEM_GIT, "--no-fallback"],
                input=seq2.encode(),
                capture_output=True,
                timeout=8,
            )
            self.assertEqual(p_drop.returncode, 0, p_drop.stderr)
            self.assertLess(time.monotonic() - t0, 4.0)
            out2 = {r["id"]: r for r in (json.loads(ln) for ln in p_drop.stdout.decode().splitlines() if ln.strip())}
            self.assertIn(90, out2)
            self.assertEqual(out2[92]["error"]["code"], -32002)
        finally:
            srv2.close()
            t_srv2.join(timeout=2.0)
            mock_sock2.unlink(missing_ok=True)

        # C) Real daemon: jsonrpc="1.0" MUST be rejected (-32600), native cancel clears native_inflight,
        # bounded --max-local-inflight rejects burst with -32000, and SIGTERM kills active local relay fast
        self.proc = self._start_daemon(["--max-inflight", "1"])
        base_fds = settled_fds(self.proc.pid)
        bad_and_cancel = "\n".join([
            json.dumps({"jsonrpc": "1.0", "id": 101, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 103, "method": "tools/call", "params": {"name": "repo_text_search", "arguments": {"root": "/ws/bigtree", "pattern": "zzznomatch", "fixed_string": True}}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 103}}),
            # Relay MUST clear native_inflight on notifications/cancelled so immediate reuse on local route works!
            json.dumps({"jsonrpc": "2.0", "id": 103, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
            json.dumps({"jsonrpc": "1.0", "id": 102, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
            json.dumps({"jsonrpc": "2.0", "id": True, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}),
        ]) + "\n"
        p_proto = sp.run(
            [sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT, "--no-fallback"],
            input=bad_and_cancel.encode(),
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(p_proto.returncode, 0, p_proto.stderr)
        res_p = [json.loads(ln) for ln in p_proto.stdout.decode().splitlines() if ln.strip()]
        by_id = {}
        null_errs = []
        for r in res_p:
            if r.get("id") is None:
                null_errs.append(r)
            else:
                by_id[r["id"]] = r
        self.assertEqual(by_id[101]["error"]["code"], -32600)
        self.assertEqual(by_id[102]["error"]["code"], -32600)
        self.assertTrue(any(e["error"]["code"] == -32600 for e in null_errs), res_p)
        self.assertIn("result", by_id[103], res_p)
        self.assertFalse(by_id[103]["result"].get("isError"))

        # Interactive native cancel + reuse req_id on native route after cancel settles
        p_reuse = sp.Popen(
            [sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT, "--no-fallback"],
            stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True, bufsize=1,
        )
        try:
            assert p_reuse.stdin and p_reuse.stdout
            p_reuse.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}) + "\n")
            p_reuse.stdin.flush()
            self.assertIn("result", json.loads(p_reuse.stdout.readline()))
            p_reuse.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
            p_reuse.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 110, "method": "tools/call", "params": {"name": "repo_text_search", "arguments": {"root": "/ws/bigtree", "pattern": "zzznomatch", "fixed_string": True}}}) + "\n")
            p_reuse.stdin.flush()
            time.sleep(0.01)
            p_reuse.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 110}}) + "\n")
            p_reuse.stdin.flush()
            for _ in range(100):
                if self.log.exists() and '"req_id": 110' in self.log.read_text(encoding="utf-8"):
                    break
                time.sleep(0.02)
            p_reuse.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 110, "method": "tools/call", "params": {"name": "git_ro", "arguments": {"cwd": "/ws/repo", "args": ["rev-parse", "HEAD"]}}}) + "\n")
            p_reuse.stdin.flush()
            r_reuse = json.loads(p_reuse.stdout.readline())
            self.assertEqual(r_reuse["id"], 110)
            self.assertIn("result", r_reuse, r_reuse)
            p_reuse.stdin.close()
            self.assertEqual(p_reuse.wait(timeout=5), 0)
        finally:
            for pipe in (p_reuse.stdin, p_reuse.stdout, p_reuse.stderr):
                if pipe is not None:
                    try:
                        pipe.close()
                    except OSError:
                        pass

        # Burst 16 local python_json_summary calls with --max-local-inflight 2 -> excess hit -32000
        burst = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            ]
            + [
                json.dumps({"jsonrpc": "2.0", "id": 200 + i, "method": "tools/call", "params": {"name": "python_json_summary", "arguments": {"path": "/ws/heavy.jsonl", "limit_records": 6000}}})
                for i in range(16)
            ]
        ) + "\n"
        p_burst = sp.run(
            [sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT, "--max-local-inflight", "2", "--no-fallback"],
            input=burst.encode(),
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(p_burst.returncode, 0, p_burst.stderr)
        burst_res = [json.loads(ln) for ln in p_burst.stdout.decode().splitlines() if ln.strip()]
        busy_cnt = sum(1 for r in burst_res if r.get("error", {}).get("code") == -32000)
        ok_cnt = sum(1 for r in burst_res if isinstance(r.get("id"), int) and r["id"] >= 200 and "result" in r)
        self.assertGreaterEqual(busy_cnt, 10, f"expected -32000 backpressure on burst, got {burst_res}")
        self.assertGreaterEqual(ok_cnt, 1)
        self.assertLessEqual(ok_cnt, 4)

        # Slow-reader UDS backpressure test: daemon with --max-inflight 1 must NOT accumulate worker threads!
        s_slow, f_slow = self._uds_rpc(self.sock)
        try:
            s_slow.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            self._send(s_slow, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
            self.assertIn("result", json.loads(f_slow.readline()))
            for i in range(16):
                self._send(s_slow, {"jsonrpc": "2.0", "id": 300 + i, "method": "tools/call", "params": {"name": "repo_tree_scan", "arguments": {"root": "/ws/bigtree", "max_entries": 1500}}})
                time.sleep(0.03)
            threads_during = len(os.listdir(f"/proc/{self.proc.pid}/task"))
            self.assertLessEqual(threads_during, 6, f"slow-reader caused thread accumulation: {threads_during}")
        finally:
            f_slow.close()
            s_slow.close()

        time.sleep(0.2)
        self.assertEqual(proc_count_fds(self.proc.pid), base_fds)

        # SIGTERM during selective UDS + local mode exits fast (<0.8s)
        p_sig = sp.Popen(
            [sys.executable, str(RELAY_PY), "--socket", str(self.sock), "--map", maps_arg, "--git-bin", SYSTEM_GIT, "--no-fallback"],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.PIPE,
            start_new_session=True,
        )
        try:
            assert p_sig.stdin and p_sig.stdout
            p_sig.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}) + "\n").encode())
            p_sig.stdin.flush()
            self.assertIn(b"f8-hybrid2", p_sig.stdout.readline())
            t0 = time.monotonic()
            p_sig.send_signal(signal.SIGTERM)
            self.assertEqual(p_sig.wait(timeout=3), 0)
            self.assertLess(time.monotonic() - t0, 0.8)
        finally:
            for pipe in (p_sig.stdin, p_sig.stdout, p_sig.stderr):
                if pipe is not None:
                    try:
                        pipe.close()
                    except OSError:
                        pass


class RawRelayDrainTests(unittest.TestCase):
    """Exercise the raw bridge with local socketpairs and pipe-backed stdio."""

    def _start_bridge(self):
        parent, child = socket.socketpair()
        code = ("import socket, sys; from f8_hybrid2_relay import _bridge_raw_passthrough; "
                "r = _bridge_raw_passthrough(socket.socket(fileno=int(sys.argv[1]))); "
                "print(repr(r), file=sys.stderr)")
        proc = sp.Popen([sys.executable, "-c", code, str(child.fileno())],
                        cwd=HERE, pass_fds=(child.fileno(),), stdin=sp.PIPE,
                        stdout=sp.PIPE, stderr=sp.PIPE)
        child.close()
        self.addCleanup(parent.close)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        return parent, proc

    def test_eof_drains_queued_responses_and_stdin_half_close(self):
        import threading
        peer, proc = self._start_bridge()
        request = b'{"jsonrpc":"2.0","id":1,"method":"initialize"}\n'
        frame = b'{"jsonrpc":"2.0","id":1,"result":{}}\n'
        response = frame * 4096
        observed = []

        def serve():
            data = bytearray()
            while True:
                chunk = peer.recv(4096)
                if not chunk:
                    break
                data.extend(chunk)
            observed.append(bytes(data))
            peer.sendall(response)
            peer.shutdown(socket.SHUT_WR)

        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        out, err = proc.communicate(request, timeout=10)
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(observed, [request])
        self.assertEqual(out, response)
        self.assertIn(b'(0, False, ', err)
        self.assertEqual(proc.returncode, 0)

    def test_early_eof_keeps_retry_input(self):
        peer, proc = self._start_bridge()
        request = b'{"jsonrpc":"2.0","id":1,"method":"initialize"}\n'
        assert proc.stdin is not None
        proc.stdin.write(request)
        proc.stdin.flush()
        peer.settimeout(5)
        self.assertEqual(peer.recv(4096), request)
        peer.shutdown(socket.SHUT_WR)
        out, err = proc.communicate(timeout=5)
        self.assertEqual(out, b"")
        self.assertIn(b'(0, True, ', err)
        self.assertIn(b'initialize', err)
        self.assertEqual(proc.returncode, 0)

    def test_signal_exits_when_output_reader_stalls(self):
        import threading
        peer, proc = self._start_bridge()
        frame = b'{"jsonrpc":"2.0","id":1,"result":{}}\n'

        def send_responses():
            try:
                peer.sendall(frame * 4096)
            except OSError:
                pass

        worker = threading.Thread(target=send_responses, daemon=True)
        worker.start()
        # Read a complete response to establish that the bridge is active, then
        # leave stdout unread while requesting termination.
        assert proc.stdout is not None
        self.assertEqual(proc.stdout.readline(), frame)
        proc.send_signal(signal.SIGTERM)
        self.assertEqual(proc.wait(timeout=3), 0)
        peer.close()
        worker.join(timeout=2)
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe is not None:
                pipe.close()

    def test_closed_stdout_is_graceful(self):
        peer, proc = self._start_bridge()
        assert proc.stdout is not None
        proc.stdout.close()
        proc.stdout = None
        peer.sendall(b'{"jsonrpc":"2.0","id":1,"result":{}}\n')
        peer.shutdown(socket.SHUT_WR)
        _, err = proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 0, err)



class SelectiveRelayDisconnectTests(unittest.TestCase):
    def run_disconnect(self, send_response: bool) -> bytes:
        import select

        peer, child = socket.socketpair()
        code = (
            "import socket, sys; from f8_hybrid2_relay import bridge_stdio_to_uds; "
            "rc, retry, _ = bridge_stdio_to_uds(socket.socket(fileno=int(sys.argv[1]))); "
            "sys.exit(2 if retry else rc)"
        )
        proc = sp.Popen([sys.executable, "-B", "-c", code, str(child.fileno())],
                        cwd=HERE, pass_fds=(child.fileno(),), stdin=sp.PIPE,
                        stdout=sp.PIPE, stderr=sp.PIPE)
        child.close()
        peer.settimeout(5)
        assert proc.stdin is not None and proc.stdout is not None
        init = b'{"jsonrpc":"2.0","id":1,"method":"initialize"}\n'
        initialized = b'{"jsonrpc":"2.0","id":1,"result":{}}\n'
        request = (b'{"jsonrpc":"2.0","id":"request-2","method":"tools/call",'
                   b'"params":{"name":"git_ro","arguments":{"cwd":"/ws","args":["status"]}}}\n')
        response = (b'{"jsonrpc":"2.0","id":"request-2","result":{"text":"'
                    + b"x" * (512 * 1024) + b'"}}\n')
        try:
            with peer.makefile("rb") as reader:
                proc.stdin.write(init + request)
                proc.stdin.flush()
                self.assertEqual(reader.readline(), init)
                self.assertEqual(reader.readline(), request)
                peer.sendall(initialized + (response if send_response else b""))
            peer.close()

            # The downstream writer stays open while we consume the ordered replies.
            output = bytearray()
            deadline = time.monotonic() + 5
            while True:
                readable, _, _ = select.select([proc.stdout], [], [], max(0, deadline - time.monotonic()))
                self.assertTrue(readable, "relay did not finish draining after peer EOF")
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    break
                output.extend(chunk)
            self.assertEqual(proc.wait(timeout=3), 0)
            self.assertTrue(output.startswith(initialized))
            trailing = bytes(output[len(initialized):])
            if send_response:
                self.assertEqual(len(trailing), len(response))
                self.assertTrue(trailing == response, "complete response changed during drain")
            return trailing
        finally:
            peer.close()
            if proc.poll() is None:
                proc.kill()
            proc.communicate(timeout=3)

    def test_complete_response_drains_with_downstream_stdin_open(self):
        self.run_disconnect(send_response=True)

    def test_unanswered_git_request_gets_error_after_initialize(self):
        response = json.loads(self.run_disconnect(send_response=False))
        self.assertEqual(response["id"], "request-2")
        self.assertEqual(response["error"]["code"], -32000)
        self.assertIn("execution unconfirmed", response["error"]["message"])


class ClientAdmissionTests(unittest.TestCase):
    def make_daemon(self):
        from f8_hybrid2_daemon import Hybrid2Daemon
        engine = SimpleNamespace(jsonrpc_err=lambda rid, code, message: {
            "jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}})
        return Hybrid2Daemon(sock_path=Path('/tmp/unused-socket'), pidfile=Path('/tmp/unused-pid'),
                             ready_path=Path('/tmp/unused-ready'), log_path=None, engine=engine,
                             default_timeout_s=1, max_clients=1)

    def test_live_thread_counts_and_rejection_is_bounded(self):
        daemon = self.make_daemon()
        conn, peer = socket.socketpair()
        live = mock.Mock()
        live.is_alive.return_value = True
        try:
            with mock.patch('f8_hybrid2_daemon.threading.Thread') as factory:
                daemon._spawn_client_thread(conn, [live])
                factory.assert_not_called()
            peer.settimeout(1)
            self.assertEqual(json.loads(peer.recv(4096))['error']['code'], -32000)
            self.assertEqual(conn.fileno(), -1)
        finally:
            peer.close()

    def test_start_failure_closes_and_does_not_consume_capacity(self):
        daemon = self.make_daemon()
        conn, peer = socket.socketpair()
        threads = []
        try:
            with mock.patch('f8_hybrid2_daemon.threading.Thread.start', side_effect=RuntimeError('start failed')):
                daemon._spawn_client_thread(conn, threads)
            self.assertEqual(conn.fileno(), -1)
            self.assertEqual(threads, [])
        finally:
            peer.close()

    def test_backlog_uses_same_admission(self):
        daemon = self.make_daemon()
        conn, peer = socket.socketpair()
        server = mock.Mock()
        server.accept.side_effect = [(conn, None), BlockingIOError()]
        daemon._srv_sock = server
        try:
            with mock.patch.object(daemon, '_spawn_client_thread') as spawn:
                threads = []
                daemon._drain_accept_backlog(threads)
                spawn.assert_called_once_with(conn, threads)
        finally:
            conn.close()
            peer.close()

    def test_exited_thread_is_reaped_before_admission(self):
        daemon = self.make_daemon()
        conn, peer = socket.socketpair()
        exited = mock.Mock()
        exited.is_alive.return_value = False
        threads = [exited]
        try:
            with mock.patch('f8_hybrid2_daemon.threading.Thread') as factory:
                daemon._spawn_client_thread(conn, threads)
                factory.return_value.start.assert_called_once()
                self.assertEqual(threads, [factory.return_value])
        finally:
            conn.close()
            peer.close()



def _hold_all_exec(directory: str, slots: int) -> list[int]:
    pool = budget.ExecPool(directory, slots)
    held = [pool.try_acquire() for _ in range(slots)]
    assert all(fd is not None for fd in held) and pool.try_acquire() is None
    return held


class TieredGovernanceUnitTests(unittest.TestCase):
    def test_profile_slots_reinit_and_capacity_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "profile missing"):
                budget.acquire_lease(tmp)
            for mode in (2, 4, 6, 8):
                budget.init_budget_dir(tmp, mode)
                leases = [budget.acquire_lease(tmp) for _ in range(mode)]
                self.assertTrue(all(prof.mode == mode for _, prof in leases))
                with self.assertRaisesRegex(ValueError, "exhausted"):
                    budget.acquire_lease(tmp)
                with self.assertRaisesRegex(ValueError, "in use"):
                    budget.init_budget_dir(tmp, 2)
                daemon_fd, _ = budget.acquire_lease(tmp, daemon=True)
                with self.assertRaisesRegex(ValueError, "exhausted"):
                    budget.acquire_lease(tmp, daemon=True)
                for fd in [daemon_fd, *(fd for fd, _ in leases)]:
                    os.close(fd)
            with self.assertRaises(ValueError):
                budget.init_budget_dir(tmp, 3)
        from f8_hybrid2_tools import MAX_OUTPUT_BYTES
        self.assertEqual(budget.CHILD_CAPTURE_BYTES, MAX_OUTPUT_BYTES + 256 * 1024)
        for mode in budget.PROFILES:
            row = budget.budget_report(mode, daemon_idle_kib=1, relay_idle_kib=1, exec_envelope_kib=1,
                                       child_envelope_kib=1, child_threads=1, child_fds=8)
            self.assertLessEqual(row["threads_total"], 64)
            self.assertLessEqual(row["fds_total"], 192)

    def test_iter_lines_matches_splitlines(self) -> None:
        from f8_hybrid2_tools import _iter_lines
        rng = random.Random(75)
        alphabet = ["a", "b", "\n", "\r", "\r\n", "\x0b", "\x1c", " ", "\x85", "中", ""]
        for _ in range(300):
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 400)))
            self.assertEqual(list(_iter_lines(text, chunk_chars=rng.randint(1, 16))), text.splitlines())

    def test_parse_cost_bounds_and_tool_parse_budget(self) -> None:
        dense = b"[" + b"{}," * 20000 + b"{}]"
        self.assertGreater(budget.parse_cost(dense), budget.parse_cost(b'"' + b"a" * len(dense) + b'"'))
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "dense.json").write_bytes(dense)
            Path(tmp, "small.json").write_text(json.dumps([{"k": 1}]), encoding="utf-8")
            Path(tmp, "dense.jsonl").write_bytes(dense + b"\n")
            pol = Policy([("/w", tmp)], home=tmp, tmp=tmp)
            plain = MCPToolEngine(pol)
            capped = MCPToolEngine(pol, parse_budget=1024 * 1024)
            for name in ("small.json",):
                args = {"name": "python_json_summary", "arguments": {"path": f"/w/{name}"}}
                self.assertEqual(plain.call_tool(1, args, RequestContext(1, 5)), capped.call_tool(1, args, RequestContext(1, 5)))
            for name in ("dense.json", "dense.jsonl"):
                resp = capped.call_tool(1, {"name": "python_json_summary", "arguments": {"path": f"/w/{name}"}}, RequestContext(1, 5))
                self.assertEqual(resp["error"]["message"], "Policy refused: json-parse-budget")
                self.assertNotIn("error", plain.call_tool(1, {"name": "python_json_summary", "arguments": {"path": f"/w/{name}"}}, RequestContext(1, 5)))

    def test_single_thread_git_env_only_when_governed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = Policy([("/w", tmp)], home=tmp, tmp=tmp, single_thread_git=True).clean_env()
            keys = {env[f"GIT_CONFIG_KEY_{i}"]: env[f"GIT_CONFIG_VALUE_{i}"] for i in range(int(env["GIT_CONFIG_COUNT"]))}
            self.assertEqual(keys["safe.bareRepository"], "explicit")
            self.assertEqual((keys["grep.threads"], keys["core.preloadIndex"]), ("1", "false"))
            self.assertEqual(Policy([("/w", tmp)], home=tmp, tmp=tmp).clean_env()["GIT_CONFIG_COUNT"], "1")

    def test_worker_thread_start_failure_answers_and_releases(self) -> None:
        from f8_hybrid2_daemon import ClientSession
        left, right = socket.socketpair()
        daemon = SimpleNamespace(engine=MCPToolEngine.__new__(MCPToolEngine), default_timeout_s=1,
                                 release_inflight=mock.Mock(), write_audit=mock.Mock(),
                                 limits=budget.LEGACY, governed=False)
        session = ClientSession(left, daemon, 1, 1)
        ctx = RequestContext(5, 1)
        session._active["i:5"] = ctx
        try:
            with mock.patch("threading.Thread.start", side_effect=RuntimeError("can't start new thread")):
                session.start_worker((5, "i:5", {}, ctx), 7)
            daemon.release_inflight.assert_called_once_with(7)
            self.assertNotIn("i:5", session._active)
            self.assertEqual(json.loads(bytes(session._out_buf))["error"]["code"], -32000)
        finally:
            left.close()
            right.close()
            os.close(session._wake_r)
            os.close(session._wake_w)


class RelayGovernanceTests(unittest.TestCase):
    def _bridge(self, limits_name: str = "LEGACY") -> tuple[sp.Popen[bytes], socket.socket]:
        peer, child = socket.socketpair()
        code = ("import socket, sys, f8_hybrid2_budget as b; from f8_hybrid2_relay import bridge_stdio_to_uds; "
                f"bridge_stdio_to_uds(socket.socket(fileno=int(sys.argv[1])), limits=b.{limits_name})")
        proc = sp.Popen([sys.executable, "-B", "-c", code, str(child.fileno())], cwd=HERE,
                        pass_fds=(child.fileno(),), stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE)
        child.close()
        peer.settimeout(20)
        return proc, peer

    def test_forwarded_bytes_backpressure_instead_of_silent_stop(self) -> None:
        proc, peer = self._bridge()
        try:
            pad = "x" * (3 * 1024 * 1024)
            frames = [json.dumps({"jsonrpc": "2.0", "id": i, "method": "ping", "params": {"pad": pad}}).encode() + b"\n"
                      for i in range(3)]
            writer = __import__("threading").Thread(target=lambda: (proc.stdin.write(b"".join(frames)), proc.stdin.close()))
            writer.start()
            time.sleep(1.5)  # daemon side not reading: the relay must pause, not exit
            self.assertIsNone(proc.poll())
            with peer.makefile("rb") as stream:
                got = [stream.readline() for _ in range(3)]
            writer.join(timeout=20)
            self.assertEqual(got, frames)
            peer.close()
            proc.stdin = None
            _, err = proc.communicate(timeout=20)
            self.assertEqual(proc.returncode, 0, err)
        finally:
            peer.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_valid_json_value_errors_and_complex_frames_are_answered(self) -> None:
        for limits_name in ("LEGACY", "GOVERNED"):
            proc, peer = self._bridge(limits_name)
            try:
                lines = [b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"n":' + b"1" * 5000 + b"}}",
                         b"[" * 100000 + b"]" * 100000]
                if limits_name == "GOVERNED":
                    lines.append(b'{"jsonrpc":"2.0","id":3,"method":"ping","params":[' + b"{}," * 100000 + b"{}]}")
                lines.append(b'{"jsonrpc":"2.0","id":9,"method":"ping"}')
                proc.stdin.write(b"\n".join(lines) + b"\n")
                proc.stdin.close()
                proc.stdin = None
                with peer.makefile("rb") as stream:
                    self.assertEqual(json.loads(stream.readline())["id"], 9)
                peer.close()
                out, err = proc.communicate(timeout=20)
                self.assertEqual(proc.returncode, 0, err)
                errors = [m["error"]["message"] for m in map(json.loads, out.splitlines()) if m["id"] is None]
                if limits_name == "GOVERNED":
                    self.assertEqual(errors, ["Parse error", "Frame too complex", "Frame too complex"])
                else:
                    # Whether depth 100000 raises RecursionError depends on the CPython build;
                    # either way the relay must answer it and keep serving (id 9 above).
                    self.assertEqual(errors[0], "Parse error")
                    self.assertIn(errors[1], ("Parse error", "Invalid Request"))
                    self.assertEqual(len(errors), 2)
            finally:
                peer.close()
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()


    def test_selective_sigterm_while_stdout_paused(self) -> None:
        # Old code waited up to one 0.5 s select timeout; three trials under 0.15 s rule that out.
        for _ in range(3):
            proc, peer = self._bridge("GOVERNED")
            try:
                proc.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
                proc.stdin.flush()
                with peer.makefile("rb") as stream:
                    stream.readline()
                peer.sendall(json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"pad": "y" * 600000}}).encode() + b"\n")
                time.sleep(0.7)  # stdout is not read: the relay pauses at its watermark
                t0 = time.monotonic()
                proc.send_signal(signal.SIGTERM)
                proc.wait(timeout=5)
                self.assertLess(time.monotonic() - t0, 0.15)
            finally:
                peer.close()
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    if stream is not None:
                        stream.close()


class GovernedDaemonTests(unittest.TestCase):
    setUp = UniversalDaemonAndCtlTests.setUp
    tearDown = UniversalDaemonAndCtlTests.tearDown
    _start_daemon = UniversalDaemonAndCtlTests._start_daemon
    _uds_rpc = staticmethod(UniversalDaemonAndCtlTests._uds_rpc)
    _send = staticmethod(UniversalDaemonAndCtlTests._send)

    def _governed(self, mode: int, extra: list[str] | None = None) -> str:
        bdir = str(self.base / "budget")
        budget.init_budget_dir(bdir, mode)
        self.enterContext(mock.patch.dict(os.environ, {"F8_HYBRID2_BUDGET_DIR": bdir}))
        self.proc = self._start_daemon(extra)
        return bdir

    def _session(self):
        s, f = self._uds_rpc(self.sock)
        self._send(s, {"jsonrpc": "2.0", "id": "i", "method": "initialize", "params": {}})
        self.assertIn("result", json.loads(f.readline()))
        self._send(s, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        return s, f

    @staticmethod
    def _scan(i: int) -> dict:
        return {"jsonrpc": "2.0", "id": i, "method": "tools/call",
                "params": {"name": "repo_tree_scan", "arguments": {"root": "/ws/repo", "max_entries": 5}}}

    def test_exec_slots_shared_queue_fairness_timeout_cancel_and_limit(self) -> None:
        bdir = self._governed(8, ["--default-timeout", "3"])
        prof = budget.PROFILES[8]
        held = _hold_all_exec(bdir, prof.exec_slots)
        (a, fa), (b, fb) = self._session(), self._session()
        try:
            for i in range(prof.session_queue):
                self._send(a, self._scan(100 + i))
            self._send(a, self._scan(199))
            self.assertEqual(json.loads(fa.readline())["error"]["message"], "Server busy: max queued requests reached")
            self._send(b, self._scan(200))
            self._send(a, {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 101}})
            time.sleep(0.3)
            for fd in held:
                os.close(fd)
            held = []
            got_a = [json.loads(fa.readline()) for _ in range(prof.session_queue - 1)]
            self.assertEqual(sorted(r["id"] for r in got_a), [100, 102, 103])
            self.assertTrue(all("result" in r for r in got_a))
            self.assertEqual(json.loads(fb.readline())["id"], 200)
            audit = [json.loads(x) for x in self.log.read_text().splitlines()]
            ok_order = [e["req_id"] for e in audit if e.get("ev") == "tool" and e.get("decision") == "ok"]
            self.assertLess(ok_order.index(200), ok_order.index(103))  # round-robin, not FIFO by session
            held = _hold_all_exec(bdir, prof.exec_slots)
            self._send(b, self._scan(300))
            self.assertEqual(json.loads(fb.readline())["error"],
                             {"code": -32001, "message": "Request timed out before execution"})
        finally:
            for fd in held:
                os.close(fd)
            for sock in (a, b):
                sock.close()

    def test_governed_daemon_caps_sessions_and_parse_errors(self) -> None:
        self._governed(2)
        socks = [self._uds_rpc(self.sock) for _ in range(3)]
        try:
            line = json.loads(socks[2][1].readline())
            self.assertEqual(line["error"]["message"], "Server busy: max clients reached")
            s, f = socks[0]
            s.sendall(b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"n":' + b"1" * 5000 + b"}}\n")
            self.assertEqual(json.loads(f.readline())["error"]["code"], -32700)
            s.sendall(b"[" * 100000 + b"]" * 100000 + b"\n")
            self.assertEqual(json.loads(f.readline())["error"]["message"], "Frame too complex")
            s.sendall(b'{"jsonrpc":"2.0","id":2,"method":"ping","params":[' + b"{}," * 100000 + b"{}]}\n")
            self.assertEqual(json.loads(f.readline())["error"]["message"], "Frame too complex")
            self._send(s, {"jsonrpc": "2.0", "id": 3, "method": "ping"})
            self.assertEqual(json.loads(f.readline())["id"], 3)
        finally:
            for sock, stream in socks:
                stream.close()
                sock.close()

    def test_governed_fallback_waits_for_group_slot(self) -> None:
        bdir = str(self.base / "budget")
        budget.init_budget_dir(bdir, 4)
        held = _hold_all_exec(bdir, budget.PROFILES[4].exec_slots)
        env = dict(os.environ, F8_HYBRID2_BUDGET_DIR=bdir, F8_NO_HYBRID="1")
        cmd = [sys.executable, "-B", str(RELAY_PY), "--map", f"/ws={self.ws}", "--git-bin", SYSTEM_GIT,
               "--default-timeout", "4"]
        proc = sp.Popen(cmd, env=env, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE)
        try:
            for msg in ({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
                        {"jsonrpc": "2.0", "method": "notifications/initialized"},
                        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                         "params": {"name": "python_json_summary", "arguments": {"path": "/ws/sample.jsonl"}}}):
                proc.stdin.write((json.dumps(msg) + "\n").encode())
            proc.stdin.flush()
            self.assertIn("result", json.loads(proc.stdout.readline()))
            time.sleep(0.5)
            self.assertIsNone(proc.poll())
            os.close(held.pop())
            self.assertIn("result", json.loads(proc.stdout.readline()))
        finally:
            for fd in held:
                os.close(fd)
            proc.stdin.close()
            proc.wait(timeout=10)
            proc.stdout.close()
            proc.stderr.close()


class Stage76OpsTests(unittest.TestCase):
    """Stage 7.6: log rotation and governed auto-start environment hand-off."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="hyb2_s76_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_resolve_path_matches_realpath_on_random_link_trees(self) -> None:
        from f8_hybrid2_policy import resolve_path
        rng = random.Random(76)
        root = self.tmp / "tree"
        names = ["a", "b", "c", "d"]
        for _ in range(30):
            shutil.rmtree(root, ignore_errors=True)
            root.mkdir()
            dirs = [root]
            for i in range(6):
                d = rng.choice(dirs) / rng.choice(names)
                d.mkdir(exist_ok=True)
                dirs.append(d)
            for i in range(8):
                link = rng.choice(dirs) / f"l{i}"
                if link.exists() or link.is_symlink():
                    continue
                target = rng.choice([str(rng.choice(dirs)), os.path.relpath(rng.choice(dirs), link.parent),
                                     "../" + rng.choice(names), f"l{rng.randrange(8)}", "missing/x", str(link)])
                os.symlink(target, link)
            for _ in range(40):
                parts = [rng.choice(names + [f"l{i}" for i in range(8)] + ["..", ".", "", "zz"]) for _ in range(rng.randrange(1, 6))]
                probe = str(rng.choice(dirs)) + "/" + "/".join(parts)
                try:
                    os.path.realpath(probe, strict=True)
                except OSError as exc:
                    if exc.errno == errno.ELOOP:  # unresolvable either way; open() fails with ELOOP
                        self.assertIsInstance(resolve_path(probe), str)
                        continue
                self.assertEqual(resolve_path(probe), os.path.realpath(probe), probe)

    def test_gitdir_dotdot_after_symlink_is_not_collapsed(self) -> None:
        ws, out = self.tmp / "ws", self.tmp / "outside"
        repo = ws / "repo2"
        (out / "a/b").mkdir(parents=True)
        (out / "a/x").mkdir()
        (repo / "x").mkdir(parents=True)  # decoy the lexical reading would check instead
        os.symlink(out / "a/b", repo / "esc")
        (repo / ".git").write_text("gitdir: esc/../x\n")
        (self.tmp / "h").mkdir()
        with mock.patch.dict(os.environ, {"F8_HYBRID2_TRUSTED_GIT_ROOTS": '["/ws/repo2"]'}):
            pol = Policy([("/ws", str(ws))], home=str(self.tmp / "h"), tmp=str(self.tmp / "h"))
        with self.assertRaises(Refuse) as cm:
            pol.validate_git_ro(["status"], "/ws/repo2")
        self.assertIn("symlink-escape", str(cm.exception))

    def test_append_rotating_keeps_one_bounded_generation(self) -> None:
        from f8_hybrid2_policy import append_rotating
        log = self.tmp / "a.jsonl"
        for i in range(200):
            append_rotating(log, json.dumps({"i": i}) + "\n", 1000)
        cur = log.read_text().splitlines()
        old = Path(str(log) + ".1").read_text().splitlines()
        self.assertLessEqual(log.stat().st_size, 1000 + 20)
        self.assertEqual([json.loads(x)["i"] for x in old + cur], list(range(200 - len(old) - len(cur), 200)))
        self.assertFalse(Path(str(log) + ".2").exists())
        log.unlink()
        log.symlink_to(self.tmp / "elsewhere")
        with self.assertRaises(OSError):
            append_rotating(log, "x\n", 1000)  # never follows a planted link
        self.assertFalse((self.tmp / "elsewhere").exists())

    def test_append_rotating_concurrent_writers_never_tear_lines(self) -> None:
        log = self.tmp / "c.jsonl"
        code = ("import json, sys; from f8_hybrid2_policy import append_rotating\n"
                "for i in range(400): append_rotating(__import__('pathlib').Path(sys.argv[1]), "
                "json.dumps({'w': sys.argv[2], 'i': i, 'pad': 'x' * 40}) + '\\n', 8192)\n")
        procs = [sp.Popen([sys.executable, "-B", "-c", code, str(log), str(w)], cwd=HERE) for w in range(4)]
        for proc in procs:
            self.assertEqual(proc.wait(timeout=120), 0)
        lines = Path(str(log) + ".1").read_text().splitlines() + log.read_text().splitlines()
        rows = [json.loads(x) for x in lines]  # a torn or interleaved line fails here
        self.assertTrue(rows)
        self.assertLessEqual(log.stat().st_size, 8192 + 100)
        self.assertLessEqual(Path(str(log) + ".1").stat().st_size, 8192 + 100)
        for w in map(str, range(4)):
            seq = [r["i"] for r in rows if r["w"] == w]
            self.assertEqual(seq, sorted(seq))

    def test_daemon_audit_log_rotates(self) -> None:
        import f8_hybrid2_daemon as d
        log = self.tmp / "audit.jsonl"
        daemon = SimpleNamespace(log_path=log, _log_lock=__import__("threading").Lock())
        with mock.patch.object(d, "AUDIT_ROTATE_BYTES", 2000):
            for i in range(100):
                d.Hybrid2Daemon.write_audit(daemon, {"ev": "tool", "i": i})
        self.assertTrue(Path(str(log) + ".1").exists())
        self.assertLessEqual(log.stat().st_size, 2000 + 200)

    def test_termux_bootstrap_exports_budget_dir(self) -> None:
        bdir = "/data/data/com.termux/files/home/.hyb2-unit-budget dir"
        rdir = self.tmp / "rt"
        paths = ctl.runtime_paths(rdir)
        am_env = {k: "x" for k in ctl.AM_REQUIRED_ENV}
        safe = SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_uid=os.getuid())
        with mock.patch.dict(os.environ, {**am_env, budget.BUDGET_DIR_ENV: bdir}), \
                mock.patch.object(ctl.os, "lstat", return_value=safe), \
                mock.patch.object(ctl.os.path, "isfile", side_effect=lambda p: p == os.path.join(bdir, "profile")), \
                mock.patch.object(ctl, "resolve_host_daemon_py", return_value="/data/data/com.termux/x/d.py"), \
                mock.patch.object(ctl.sp, "run", return_value=SimpleNamespace(returncode=0)):
            paths["dir"] = Path("/data/data/com.termux/files/home/.never-used")
            with mock.patch.object(Path, "mkdir"), mock.patch.object(ctl.os, "chmod"), \
                    mock.patch.object(Path, "write_text") as wt:
                ok, why = ctl._start_via_termux_service(paths, "/x/d.py", [], 300.0, 32, 16)
        self.assertEqual((ok, why), (True, "launched"))
        script = wt.call_args.args[0]
        self.assertIn(f"export {budget.BUDGET_DIR_ENV}='{bdir}'\n", script)
        for bad, reason in (("/tmp/elsewhere", "budget-dir-invalid"), ("/data/data/com.termux/a/../b", "budget-dir-invalid"),
                            ("/data/data/com.termux/files/home/none", "budget-dir-uninitialised")):
            with mock.patch.dict(os.environ, {**am_env, budget.BUDGET_DIR_ENV: bad}):
                self.assertEqual(ctl._start_via_termux_service(paths, "/x/d.py", [], 300.0, 32, 16), (False, reason))
        rootfs_dir = ctl.ROOTFS_PREFIX + "/root/budget"
        with mock.patch.dict(os.environ, {**am_env, budget.BUDGET_DIR_ENV: rootfs_dir}):
            self.assertEqual(ctl._start_via_termux_service(paths, "/x/d.py", [], 300.0, 32, 16), (False, "budget-dir-invalid"))
        for st in (SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=os.getuid()),
                   SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_uid=os.getuid() + 1),
                   SimpleNamespace(st_mode=stat.S_IFLNK | 0o777, st_uid=os.getuid())):
            with mock.patch.dict(os.environ, {**am_env, budget.BUDGET_DIR_ENV: bdir}), \
                    mock.patch.object(ctl.os, "lstat", return_value=st):
                self.assertEqual(ctl._start_via_termux_service(paths, "/x/d.py", [], 300.0, 32, 16), (False, "budget-dir-unsafe"))
        with mock.patch.dict(os.environ, am_env):
            os.environ.pop(budget.BUDGET_DIR_ENV, None)
            self.assertEqual(ctl.budget_env_line(), "")

    def test_governed_relay_accepts_auto_start_and_falls_back(self) -> None:
        bdir = self.tmp / "budget"
        budget.init_budget_dir(str(bdir), 2)
        env = {**os.environ, budget.BUDGET_DIR_ENV: str(bdir), "PYTHONDONTWRITEBYTECODE": "1"}
        env.pop("F8_NO_HYBRID", None)
        req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}) + "\n"
        (self.tmp / "rt").mkdir()
        (self.tmp / "rt/disabled.flag").touch()  # deterministic: never launches a real daemon
        proc = sp.run([sys.executable, "-B", str(RELAY_PY), "--socket", str(self.tmp / "rt/m.sock"), "--auto-start"],
                      input=req.encode(), capture_output=True, env=env, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(b"independently started daemon", proc.stderr)
        self.assertIn(b"fallback=proot", proc.stderr)
        self.assertEqual(json.loads(proc.stdout.splitlines()[0])["id"], 1)


class ClientLauncherTests(unittest.TestCase):
    def test_launcher_fixes_governance_env_and_borrows_only_missing_android_vars(self) -> None:
        import f8_hybrid2_launch as launch
        termux = {k: f"/apex/{k.lower()}" for k in launch.AM_REQUIRED_ENV}
        termux.update({"SECRET_TOKEN": "x", "PATH": "/termux/bin"})
        env = launch.prepare_env({"PATH": "/usr/bin", "ANDROID_ROOT": "/system-own",
                                  "F8_HYBRID2_BUDGET_DIR": "/elsewhere"}, termux, '["/r"]')
        self.assertEqual(env["F8_HYBRID2_BUDGET_DIR"], launch.BUDGET_DIR)
        self.assertEqual(env["F8_HYBRID2_TRUSTED_GIT_ROOTS"], '["/r"]')
        self.assertEqual(env["ANDROID_ROOT"], "/system-own")  # present values are kept
        self.assertEqual(env["BOOTCLASSPATH"], termux["BOOTCLASSPATH"])
        self.assertEqual(env["PATH"], "/usr/bin")
        self.assertNotIn("SECRET_TOKEN", env)
        self.assertNotIn("DEX2OATBOOTCLASSPATH", launch.prepare_env({}, {}, "[]"))


if __name__ == "__main__":
    unittest.main(verbosity=2, failfast=False)
