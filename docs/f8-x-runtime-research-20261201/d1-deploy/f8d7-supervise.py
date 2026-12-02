#!/usr/bin/env python3
"""f8d7-supervise.py — D1 health monitor (TERMUX NATIVE; DRAFT, 16-D1-DEPLOYMENT-DESIGN.md §13).

Started by f8d7-start.sh next to the daemon (one instance, flock). Every PROBE_S seconds:
  * daemon not alive (pidfile pid/comm/starttime, not a zombie) -> run the start script.
  * probe: connect to the socket, send a malformed request (no fds, no fields) and expect "rc 125" within
    PROBE_TIMEOUT_S. The daemon answers it from a forked handler *before* starting anything, so the probe exercises
    accept + fork + handler without running a command. A failed probe creates RUN/unhealthy (f8-offload then sends
    new commands to v1); a good probe removes it.
  * FAILS failed probes in a row = hang: record diagnostics, TERM (then KILL) the daemon's MAIN pid only, remove the
    socket and pidfile, run the start script. Handlers of running commands are separate processes and are NOT
    signalled, so long-running commands keep running; nothing here limits how long a command may take.
  * reconciliation (duplicate-execution detection): every daemon refusal is logged as a "reject" line in f8d7.log;
    every "rc 125" a client acts on is logged by f8-offload as "<epoch> 125" in fallback.log; every good probe is one
    refusal. Each such event must match a refusal from the last WINDOW cycles (see reconcile()). A client that handed
    a command back to v1 after an "rc 125" the daemon did not log is the one way a command could run twice, so an
    unmatched event -> SUSPECTED DUPLICATE: write RUN/anomaly and create the D1 "disabled" flag (fail safe). Best
    effort: a surplus refusal inside the window (e.g. a client killed before reading its 125) can mask one real case.
    Known false positive, in the safe direction: f8d7's accept loop answers "rc 125" WITHOUT a log line when fork()
    fails. f8d7.log is not rotated here (copy-truncate would race with the daemon); the start script rotates it.
Kills are construction: only the pid in our own pidfile, verified by comm and starttime, and logged.
"""
import fcntl, json, os, signal, socket, subprocess, sys, time

RUN = os.environ.get("F8D7_RUN", "/data/data/com.termux/files/usr/var/run/f8d7")
START = os.environ.get("F8D7_START", "/data/data/com.termux/files/home/build/f8d7/f8d7-start.sh")
CONF = os.environ.get("F8D7_CONF_NATIVE",
                      "/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs/root/.config/f8d7")
PROBE_S = float(os.environ.get("F8D7_PROBE_S", "15"))
PROBE_TIMEOUT_S = float(os.environ.get("F8D7_PROBE_TIMEOUT_S", "3"))
FAILS = int(os.environ.get("F8D7_FAILS", "3"))
LOG_MAX = 1 << 20
ONCE = os.environ.get("F8D7_SUPERVISE_ONCE")  # tests: one cycle per invocation


def log(msg):
    p = os.path.join(RUN, "health.log")
    try:
        if os.path.getsize(p) > LOG_MAX:
            os.replace(p, p + ".1")              # we are the only writer of health.log
    except OSError:
        pass
    with open(p, "a") as f:
        f.write(time.strftime("%F %T ") + msg + "\n")


def daemon():
    """(pid, starttime) of the live daemon from the pidfile, or None."""
    try:
        pid, st = open(os.path.join(RUN, "f8d7.pid")).read().split()[:2]
        f = open(f"/proc/{pid}/stat").read()
    except (OSError, ValueError):
        return None
    comm = f[f.index("(") + 1:f.rindex(")")]
    rest = f[f.rindex(")") + 2:].split()
    if comm != "f8d7" or rest[0] == "Z" or rest[19] != st:   # rest[19] = field 22 (starttime)
        return None
    return int(pid), st


def probe():
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(PROBE_TIMEOUT_S)
    try:
        s.connect(os.path.join(RUN, "f8d7.sock"))
        try:
            s.sendall(b"0\0")                   # malformed on purpose: refused before anything starts
        except OSError:
            pass                                 # the refusal may already be waiting (EPIPE after it closed)
        got = b""
        while b"\n" not in got:
            k = s.recv(64)
            if not k:
                break
            got += k
        return got.startswith(b"rc 125")
    except OSError:
        return False
    finally:
        s.close()


def start(st):
    """Run the start script, backing off (15 s doubling to 15 min) while it keeps failing."""
    now = time.time()
    if now < st.get("start_next", 0):
        return
    try:
        r = subprocess.run(["bash", START], timeout=30, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    except subprocess.TimeoutExpired:
        r = "timeout"
    st["start_fails"] = 0 if r == 0 else st.get("start_fails", 0) + 1
    st["start_next"] = now + min(900, PROBE_S * 2 ** st["start_fails"]) if st["start_fails"] else 0
    log(f"start script rc={r}" + (f"; next try in {int(st['start_next'] - now)} s" if st["start_fails"] else ""))


def diag(pid):
    out = []
    for f in ("stat", "wchan", "status"):
        try:
            t = open(f"/proc/{pid}/{f}").read()
            out.append(f"{f}: " + (" ".join(l for l in t.splitlines() if l.split(":")[0] in ("State", "Threads", "SigBlk"))
                                   if f == "status" else t.strip()))
        except OSError as e:
            out.append(f"{f}: {e}")
    return " | ".join(out)


def recover(d, st):
    pid, stt = d
    log(f"HANG: {FAILS} failed probes; diag {diag(pid)}")
    os.kill(pid, signal.SIGTERM)
    log(f"construction: TERM main pid={pid} starttime={stt} (handlers of running commands untouched)")
    for _ in range(20):
        time.sleep(0.1)
        if daemon() != d:
            break
    else:
        os.kill(pid, signal.SIGKILL)
        log(f"construction: KILL main pid={pid}")
        for _ in range(20):                      # KILL is asynchronous: the start script must not see it alive
            time.sleep(0.1)
            if daemon() != d:
                break
        else:
            log(f"pid={pid} still alive 2 s after KILL; start deferred to the next cycle")
            return
    start(st)   # the start script removes the stale socket/pidfile itself, under its lock


def tail_count(path, off, pred):
    """Count new lines matching pred from byte offset off; returns (count, new_off). A shrunk file restarts at 0."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return 0, 0
    if size < off:
        off = 0
    n = 0
    with open(path, "rb") as f:
        f.seek(off)
        data = f.read()
    end = data.rfind(b"\n") + 1                    # only complete lines
    for line in data[:end].splitlines():
        if pred(line):
            n += 1
    return n, off + end


WINDOW = int(os.environ.get("F8D7_RECON_WINDOW", "3"))   # cycles a refusal stays available for matching


def reconcile(st):
    """Match every client "125" hand-back and every good probe to a daemon refusal logged within the last WINDOW
    cycles. Order matters: the probe ran earlier in this cycle, fallback.log is read BEFORE f8d7.log, and the daemon
    logs a refusal before it answers, so any "125" already read has its refusal in the log by the time f8d7.log is
    read (reading f8d7.log first left a window where the 125 was seen but its refusal not yet: fable review M1).
    Older unmatched refusals (a client that died before reading its "rc 125", a probe answered after its timeout)
    expire instead of piling up as credit that would hide a later anomaly. An event with no refusal to match is the
    signature of a command that may have run twice."""
    st["cycle"] += 1
    c, st["fb_off"] = tail_count(os.path.join(CONF, "fallback.log"), st["fb_off"],
                                 lambda l: l.split()[1:2] == [b"125"])
    st["client_125"] += c
    n, st["log_off"] = tail_count(os.path.join(RUN, "f8d7.log"), st["log_off"], lambda l: b"f8d7: reject" in l)
    st["daemon_rejects"] += n
    pool = [e for e in st["pool"] if e[0] > st["cycle"] - WINDOW] + ([[st["cycle"], n]] if n else [])
    need = c + st.pop("probes_ok_cycle", 0)
    for e in pool:                                     # oldest first
        take = min(e[1], need)
        e[1] -= take
        need -= take
    st["pool"] = [e for e in pool if e[1] > 0]
    st["unmatched"] += need
    if need and not os.path.exists(os.path.join(RUN, "anomaly")):   # the file, not saved state: clearing it re-arms
        msg = (f"SUSPECTED DUPLICATE: {need} client 125 / probe answer(s) with no daemon refusal in the last {WINDOW} "
               f"cycles (totals: client_125={st['client_125']} probes_ok={st['probes_ok']} "
               f"daemon_rejects={st['daemon_rejects']}); D1 disabled")
        log(msg)
        open(os.path.join(RUN, "anomaly"), "a").write(time.strftime("%F %T ") + msg + "\n")
        try:
            os.makedirs(CONF, exist_ok=True)
            open(os.path.join(CONF, "disabled"), "a").close()
        except OSError as e:
            log(f"could not create {CONF}/disabled: {e}")


def main():
    os.makedirs(RUN, mode=0o700, exist_ok=True)
    lk = open(os.path.join(RUN, "supervise.lock"), "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0
    open(os.path.join(RUN, "supervise.pid"), "w").write(f"{os.getpid()}\n")
    sp = os.path.join(RUN, "health.json")
    try:
        st = json.load(open(sp))
    except (OSError, ValueError):
        st = {}
    for k in ("probes_ok", "probes_fail", "recoveries", "daemon_rejects", "client_125", "log_off", "fb_off",
              "fails", "cycle", "unmatched"):
        st.setdefault(k, 0)
    st.setdefault("pool", [])
    if not os.path.exists(sp):                   # fresh state: old log lines are history, not events to match
        for key, path in (("log_off", os.path.join(RUN, "f8d7.log")), ("fb_off", os.path.join(CONF, "fallback.log"))):
            try:
                st[key] = os.path.getsize(path)
            except OSError:
                pass
    unhealthy = os.path.join(RUN, "unhealthy")
    while True:
        try:
            cycle(st, unhealthy)
            json.dump(st, open(sp + ".tmp", "w"))
            os.replace(sp + ".tmp", sp)
        except Exception as e:                   # a monitor that dies silently is worse than one that logs and goes on
            try:
                log(f"supervisor error (continuing): {type(e).__name__}: {e}")
            except Exception:
                pass
        if ONCE:
            return 0
        time.sleep(PROBE_S)


def cycle(st, unhealthy):
    d = daemon()
    if d is None:
        if os.path.exists(os.path.join(CONF, "disabled")) or not os.path.exists(os.path.join(CONF, "enabled")):
            pass                                    # D1 off: do not start anything
        else:
            log("daemon not alive: starting")
            start(st)
    elif probe():
        st["probes_ok"] += 1
        st["probes_ok_cycle"] = st.get("probes_ok_cycle", 0) + 1
        st["fails"] = 0
        if os.path.exists(unhealthy):
            os.unlink(unhealthy)
            log("probe ok again: unhealthy cleared")
    else:
        st["probes_fail"] += 1
        st["fails"] += 1
        open(unhealthy, "a").close()
        log(f"probe failed ({st['fails']}/{FAILS})")
        if st["fails"] >= FAILS:
            recover(d, st)
            st["recoveries"] += 1
            st["fails"] = 0
    reconcile(st)


if __name__ == "__main__":
    sys.exit(main())
