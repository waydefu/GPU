#!/usr/bin/env python3
"""Behaviour test of termux-bg-run through the real TermuxService (run on the F8, inside PRoot).

Only starts short scripts of its own; touches no desktop or X server. An optional argument names another copy
to test: the copy before the 2026-12-19 fix must fail (timeout tail, unwritable log, empty env value).
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BG_RUN = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "scripts/termux-bg-run"
TERMUX_TMP = Path("/data/data/com.termux/files/usr/tmp")
BASH = "#!/data/data/com.termux/files/usr/bin/bash\n"


def run(d, name, body, *opts, env=None):
    script = d / f"{name}.sh"
    script.write_text(BASH + body)
    script.chmod(0o700)
    r = subprocess.run([sys.executable, str(BG_RUN), *opts, str(script)], capture_output=True, text=True,
                       timeout=60, env=dict(os.environ, **(env or {})))
    return r.returncode, r.stdout, r.stderr


def test_exit_code(d):
    rc, out, _ = run(d, "rc", "echo hello; exit 3\n", "--timeout", "20")
    assert rc == 3 and out.endswith("hello\n"), (rc, out)


def test_timeout_tail(d):
    body = "for i in $(seq 300); do echo line $i; done; echo FATAL last line >&2; sleep 30\n"
    rc, out, _ = run(d, "tail", body, "--timeout", "3", "--tail", "2")
    assert rc == 124 and out.endswith("line 300\nFATAL last line\n"), (rc, out)


def test_cap(d):
    log = d / "cap.log"
    rc, out, _ = run(d, "cap", "head -c 3000000 /dev/zero | tr '\\0' x; exit 0\n",
                     "--timeout", "20", "--max-log-mb", "1", "--log-file", str(log), "--tail", "1")
    data = log.read_bytes()
    marker = b"\n[TERMUX_BG_RUN_LOG_TRUNCATED max_mb=1]\n"
    assert rc == 0 and data == b"x" * 1048576 + marker, (rc, len(data), data[-60:])


def test_no_cap(d):
    log = d / "nocap.log"
    rc, _, _ = run(d, "nocap", "head -c 3000000 /dev/zero | tr '\\0' x; exit 0\n",
                   "--timeout", "20", "--max-log-mb", "0", "--log-file", str(log), "--tail", "0")
    assert rc == 0 and log.stat().st_size == 3000000, (rc, log.stat().st_size)


def test_reaps_sigterm_ignorer(d):
    pid = d / "pid"
    body = f'(trap "" TERM; echo $BASHPID > {pid}; while :; do sleep 1; done) &\nwait\n'
    rc, _, _ = run(d, "reap", body, "--timeout", "2")
    proc = Path("/proc") / pid.read_text().strip()
    for _ in range(80):
        if not proc.exists():
            break
        time.sleep(0.1)
    assert rc == 124 and not proc.exists(), (rc, f"{proc} survived")


def test_unwritable_log(d):
    ran = d / "ran"
    rc, _, _ = run(d, "nolog", f"touch {ran}; exit 0\n", "--timeout", "10", "--log-file", str(d / "missing/x.log"))
    assert rc == 1 and not ran.exists(), (rc, ran.exists())


def test_empty_cap_env(d):
    rc, _, err = run(d, "env", "exit 0\n", "--timeout", "10", env={"TERMUX_BG_RUN_MAX_LOG_MB": ""})
    assert rc == 0, (rc, err[-200:])


def main():
    if not TERMUX_TMP.is_dir():
        print("SKIP: not on the Termux host")
        return 0
    failed = 0
    with tempfile.TemporaryDirectory(dir=TERMUX_TMP, prefix="bgrun-test.") as tmp:
        for name, fn in list(globals().items()):
            if not name.startswith("test_"):
                continue
            try:
                fn(Path(tmp))
                print("PASS", name)
            except AssertionError as e:
                failed += 1
                print("FAIL", name, str(e)[:300])
    print("TERMUX_BG_RUN_" + ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
