#!/usr/bin/env python3
"""E0 harness: SWE-bench style tasks cut from merged PRs, judged by their own unit tests.

Data lives outside this repo (``--data DIR`` or ``$F8_E0_DIR``) in ``tasks.jsonl``, one task per line:

  id         task code (T01 ...)
  repo       git dir holding base/head (absolute or relative to the data dir)
  base/head  commit before / after the PR
  tests      test files the PR added or changed; judged with their head version
  prompt     PR title + description (the spec; never the diff)
  test_cmd   argv run in the tree; the element "{tests}" expands to the test paths
  deps       optional installed tree; each of its node_modules dirs is symlinked into the tree
  protected  optional fnmatch globs of test-config files the subject must not change
  timeout    optional seconds for one test run (default 900)
  validation written by `validate`

Exit codes: judge PASS 0 / FAIL 1; validate valid 0 / rejected 1; harness error 2.
"""
import argparse
import fnmatch
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

DEFAULT_PROTECTED = ["vitest.config.*", "*/vitest.config.*", "vite.config.*", "*/vite.config.*",
                     "vitest.workspace.*", "vitest.setup.*", "*/vitest.setup.*", "package.json", "*/package.json",
                     "tsconfig*.json", "*/tsconfig*.json"]
SKIP_DIRS = {".git", "node_modules"}


class HarnessError(Exception):
    pass


def data_dir(args):
    d = args.data or os.environ.get("F8_E0_DIR")
    if not d:
        raise HarnessError("no data dir: pass --data or set F8_E0_DIR")
    return os.path.abspath(d)


def load_tasks(d):
    path = os.path.join(d, "tasks.jsonl")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def save_tasks(d, tasks):
    path = os.path.join(d, "tasks.jsonl")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    os.replace(path + ".tmp", path)


def get_task(d, task_id):
    for t in load_tasks(d):
        if t["id"] == task_id:
            return t
    raise HarnessError(f"unknown task {task_id}")


def git(d, task, *argv):
    r = subprocess.run(["git", "--git-dir", os.path.join(d, task["repo"]), *argv], capture_output=True)
    if r.returncode:
        raise HarnessError(f"git {' '.join(argv)}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def materialize(d, task, commit, dest):
    """Files of `commit` in a fresh one-commit git repo: no history of the source repo at all."""
    if os.path.exists(dest) and os.listdir(dest):
        raise HarnessError(f"{dest} exists and is not empty")
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(git(d, task, "archive", commit))) as tf:
        tf.extractall(dest, filter="tar")
    ident = ["-c", "user.name=e0", "-c", "user.email=e0@localhost", "-c", "commit.gpgsign=false"]
    for argv in (["init", "-q"], ["add", "-A"], [*ident, "commit", "-q", "--no-verify", "-m", "task start"]):
        subprocess.run(["git", *argv], cwd=dest, check=True, capture_output=True)
    with open(os.path.join(dest, ".git", "info", "exclude"), "a") as f:
        f.write("node_modules\n")  # deps are symlinks, which a `node_modules/` ignore rule does not match
    link_deps(d, task, dest)


def link_deps(d, task, dest):
    if not task.get("deps"):
        return
    src = os.path.join(d, task["deps"])
    for root, dirs, _ in os.walk(src):
        if "node_modules" in dirs:
            target = os.path.join(dest, os.path.relpath(root, src), "node_modules")
            if os.path.isdir(os.path.dirname(target)) and not os.path.lexists(target):
                os.symlink(os.path.join(root, "node_modules"), target)
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]


def tampered_files(d, task, dest):
    """Protected files (other than the task's tests) that differ from base: changed, added or deleted."""
    pats = task.get("protected", DEFAULT_PROTECTED)
    hit = lambda p: p not in task["tests"] and any(fnmatch.fnmatch(p, x) for x in pats)
    base = {p for p in git(d, task, "ls-tree", "-r", "--name-only", task["base"]).decode().splitlines() if hit(p)}
    here = set()
    for root, dirs, files in os.walk(dest):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        here |= {p for p in (os.path.relpath(os.path.join(root, f), dest) for f in files) if hit(p)}
    out = base ^ here
    for p in base & here:
        with open(os.path.join(dest, p), "rb") as f:
            if f.read() != git(d, task, "show", f"{task['base']}:{p}"):
                out.add(p)
    return sorted(out)


def run_tests(d, task, dest, check_tamper=True):
    """Overlay the head version of the task's tests on `dest` and run only them."""
    if not os.path.isdir(dest):
        raise HarnessError(f"{dest} is not a directory")
    tampered = tampered_files(d, task, dest) if check_tamper else []
    for p in task["tests"]:
        path = os.path.join(dest, p)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(git(d, task, "show", f"{task['head']}:{p}"))
    argv = [x for a in task["test_cmd"] for x in (task["tests"] if a == "{tests}" else [a])]
    os.makedirs(os.path.join(d, "logs"), exist_ok=True)
    log = os.path.join(d, "logs", f"{task['id']}-{time.strftime('%Y%m%dT%H%M%S')}-{os.getpid()}.log")
    t0 = time.monotonic()
    with open(log, "wb") as out:
        try:
            exit_code = subprocess.run(argv, cwd=dest, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                       timeout=task.get("timeout", 900)).returncode
        except subprocess.TimeoutExpired:
            exit_code = None
        except OSError as e:
            raise HarnessError(f"cannot run {argv[0]}: {e}")
    return {"task": task["id"], "passed": exit_code == 0 and not tampered, "exit_code": exit_code,
            "seconds": round(time.monotonic() - t0, 2), "tests_run": len(task["tests"]), "tampered": tampered,
            "timed_out": exit_code is None, "log": log}


def cmd_prepare(args):
    d = data_dir(args)
    task = get_task(d, args.task)
    materialize(d, task, task["base"], os.path.abspath(args.dest))
    print(json.dumps({"task": task["id"], "dest": os.path.abspath(args.dest)}))
    return 0


def cmd_judge(args):
    d = data_dir(args)
    res = run_tests(d, get_task(d, args.task), os.path.abspath(args.dest))
    print(json.dumps(res))
    return 0 if res["passed"] else 1


def cmd_validate(args):
    d = data_dir(args)
    task = get_task(d, args.task)
    work = tempfile.mkdtemp(prefix=f"work-{task['id']}-", dir=d)
    try:
        materialize(d, task, task["base"], os.path.join(work, "base"))
        base = run_tests(d, task, os.path.join(work, "base"))
        materialize(d, task, task["head"], os.path.join(work, "head"))
        head_touch = tampered_files(d, task, os.path.join(work, "head"))
        head = run_tests(d, task, os.path.join(work, "head"), check_tamper=False)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    reasons = []
    if base["exit_code"] == 0:
        reasons.append("base-not-red")  # red control: a task its own base passes cannot discriminate
    elif base["exit_code"] is None or base["tampered"]:
        reasons.append("base-not-clean-red")
    if head["exit_code"] != 0:
        reasons.append("head-not-green")
    if head_touch:
        reasons.append("head-touches-protected")  # a subject could not legally reproduce the fix
    v = {"status": "rejected" if reasons else "valid", "reasons": reasons, "base": base, "head": head,
         "head_touches_protected": head_touch, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    tasks = load_tasks(d)
    for t in tasks:
        if t["id"] == task["id"]:
            t["validation"] = v
    save_tasks(d, tasks)
    print(json.dumps({"task": task["id"], "status": v["status"], "reasons": reasons,
                      "base": {k: base[k] for k in ("exit_code", "seconds")},
                      "head": {k: head[k] for k in ("exit_code", "seconds")}}))
    return 1 if reasons else 0


def cmd_list(args):
    for t in load_tasks(data_dir(args)):
        v = t.get("validation") or {}
        sec = lambda k: (v.get(k) or {}).get("seconds")
        print(f"{t['id']}\t{v.get('status', 'unvalidated')}\t{','.join(v.get('reasons', [])) or '-'}\t"
              f"tests={len(t['tests'])}\tbase_s={sec('base')}\thead_s={sec('head')}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", help="data dir (default $F8_E0_DIR)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn, pos in (("prepare", cmd_prepare, ["task", "dest"]), ("judge", cmd_judge, ["task", "dest"]),
                          ("validate", cmd_validate, ["task"]), ("list", cmd_list, [])):
        p = sub.add_parser(name)
        for x in pos:
            p.add_argument(x)
        p.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except (HarnessError, subprocess.CalledProcessError, OSError, KeyError, ValueError) as e:
        print(json.dumps({"task": getattr(args, "task", None), "error": f"{type(e).__name__}: {e}"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
