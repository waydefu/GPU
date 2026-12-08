#!/usr/bin/env python3
"""Offline tests for hermes-bash. usage: test-hermes-bash.py <hermes-bash binary> [--live]

Each case starts the binary from this Python (so the parent check is met by setting F8HB_PARENT to this Python's
argv[0]) with a fake f8-offload that prints OFFLOAD:<script>; a command run in place prints its own output instead.
--live also runs one command through the real /root/.local/bin/f8-offload and checks it ran under another tracer.
Exit 0 only if every case passes.
"""
import os, subprocess, sys, tempfile

hb = os.path.abspath(sys.argv[1])
live = "--live" in sys.argv
tmp = tempfile.mkdtemp(prefix="hb-test-")
fake = os.path.join(tmp, "fake-offload")
with open(fake, "w") as f:
    f.write('#!/bin/sh\n[ $# -eq 1 ] || { echo "BADARGC:$#"; exit 99; }\nprintf "OFFLOAD:%s" "$1"\n')
os.chmod(fake, 0o755)
off = os.path.join(tmp, "off")
argv0 = open("/proc/self/cmdline", "rb").read().split(b"\0")[0].decode()   # what hermes-bash reads, not sys.executable
base = {**os.environ, "F8HB_PARENT": argv0, "F8HB_OFFLOAD": fake, "F8HB_OFF": off}
fails = 0


def run(name, argv, want_out, want_rc=0, env=None, pass_fds=()):
    global fails
    p = subprocess.run(argv, executable=hb, env={**base, **(env or {})}, stdin=subprocess.DEVNULL, pass_fds=pass_fds,
                       capture_output=True, text=True, timeout=30)
    ok = p.stdout == want_out and p.returncode == want_rc
    fails += not ok
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  got rc={p.returncode} out={p.stdout!r} err={p.stderr!r}"))


S = "echo INPLACE"
run("offload: bash -c <script> from the Hermes python, stdin /dev/null", ["bash", "-c", S], "OFFLOAD:" + S)
run("in place: another parent", ["bash", "-c", S], "INPLACE\n", env={"F8HB_PARENT": "/nonexistent/python-"})
run("in place: login -l -c", ["bash", "-l", "-c", S], "INPLACE\n")
run("in place: background -lic", ["bash", "-lic", S], "INPLACE\n")
run("in place: extra positional args", ["bash", "-c", "echo INPLACE $0", "zz"], "INPLACE zz\n")
p = subprocess.run(["bash", "-c", "cat; echo"], executable=hb, env=base, input="fed", capture_output=True, text=True)
ok = p.stdout == "fed\n"; fails += not ok; print(("PASS " if ok else "FAIL ") + "in place: stdin is a pipe (stdin_data)" + ("" if ok else f" got {p.stdout!r}"))
r, w = os.pipe()
snap = os.path.join(tmp, "snap.sh"); open(snap, "w").write("x")
f = os.open(snap, os.O_RDONLY)
p = subprocess.run(["bash", "-c", S], executable=hb, env=base, stdin=subprocess.DEVNULL, pass_fds=(r, w, f),
                   capture_output=True, text=True)
# the order follows /proc/self/fd (ascending); the mode follows each fd: read end <, write end >, read-only file <;
# the pid is hermes-bash's own (the child's), read back from the output
got = p.stdout
pid = got.split("/proc/")[1].split("/")[0] if "/proc/" in got else "?"
exp = "OFFLOAD:exec " + " ".join("%d%s/proc/%s/fd/%d" % (fd, "<" if fd in (r, f) else ">", pid, fd)
                                 for fd in sorted((r, w, f))) + " || exit 126; " + S
ok = got == exp
fails += not ok
print(("PASS " if ok else "FAIL ") + "offload: extra pipes and a read-only file are reopened by prefix" + ("" if ok else f" got {got!r} want {exp!r}"))
os.close(r); os.close(w); os.close(f)
wf = os.open(os.path.join(tmp, "w.txt"), os.O_WRONLY | os.O_CREAT)
run("in place: a writable regular file is open", ["bash", "-c", S], "INPLACE\n", pass_fds=(wf,))
os.close(wf)
import socket
s1, s2 = socket.socketpair()
run("in place: a socket is open", ["bash", "-c", S], "INPLACE\n", pass_fds=(s1.fileno(),))
s1.close(); s2.close()
open(off, "w").close()
run("in place: switch file exists", ["bash", "-c", S], "INPLACE\n")
os.unlink(off)
run("in place: offload cannot be exec'd", ["bash", "-c", S], "INPLACE\n", env={"F8HB_OFFLOAD": "/nonexistent"})
run("in place: exit status kept", ["bash", "-c", "exit 5"], "", want_rc=5, env={"F8HB_PARENT": "/nonexistent/"})
run("in place: script file", ["bash", "-c", "printf 'echo FILE' > %s/s.sh; bash %s/s.sh" % (tmp, tmp)], "FILE\n",
    env={"F8HB_PARENT": "/nonexistent/"})
run("in place: argv[0] '-bash' is a login shell", ["-bash", "-c", "shopt -q login_shell && echo LOGIN"], "LOGIN\n",
    env={"F8HB_PARENT": "/nonexistent/"})
run("offload: script with quotes and newlines passed as one argument", ["bash", "-c", "a 'b c'\nd \"$e\""],
    "OFFLOAD:a 'b c'\nd \"$e\"")

if live:
    env = {k: v for k, v in base.items() if k != "F8HB_OFFLOAD"}
    me = [l.split()[1] for l in open("/proc/self/status") if l.startswith("TracerPid:")][0]
    p = subprocess.run(["bash", "-c", "cd /tmp && awk '/TracerPid/{print $2}' /proc/self/status; echo $PWD; exit 3"],
                       executable=hb, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    lines = p.stdout.split()
    ok = p.returncode == 3 and len(lines) == 2 and lines[0] not in ("0", me) and lines[1] == "/tmp"
    fails += not ok
    print(("PASS " if ok else "FAIL ") + f"live: real f8-offload, other tracer ({me} -> {lines[:1]}), rc 3"
          + ("" if ok else f" got rc={p.returncode} out={p.stdout!r} err={p.stderr!r}"))

if live:
    # Hermes' hand-off: a secret pipe in, a dump pipe out, a snapshot file; the command reads/writes them by number.
    rin, win = os.pipe(); rout, wout = os.pipe()
    os.write(win, b"S3CRET\0"); os.close(win)
    snap = os.path.join(tmp, "snap2.sh"); open(snap, "w").write("export SNAPV=ok\n")
    f = os.open(snap, os.O_RDONLY)
    script = ("source /dev/fd/%d; IFS= read -r -d '' d <&%d; echo \"$d $SNAPV $(awk '/TracerPid/{print $2}' /proc/self/status)\";"
              " echo DUMP >&%d" % (f, rin, wout))
    p = subprocess.run(["bash", "-c", script], executable=hb, env=env, stdin=subprocess.DEVNULL,
                       pass_fds=(rin, wout, f), capture_output=True, text=True, timeout=60)
    os.close(wout); os.close(rin); os.close(f)
    back = os.read(rout, 100); os.close(rout)
    parts = p.stdout.split()
    ok = p.returncode == 0 and parts[:2] == ["S3CRET", "ok"] and parts[2] not in ("0", me) and back == b"DUMP\n"
    fails += not ok
    print(("PASS " if ok else "FAIL ") + "live: hand-off pipes and snapshot reach the command on the other tracer"
          + ("" if ok else f" got rc={p.returncode} out={p.stdout!r} back={back!r} err={p.stderr[-200:]!r}"))

print(f"{'ALL PASS' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
