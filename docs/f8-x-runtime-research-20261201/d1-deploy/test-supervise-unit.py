#!/usr/bin/env python3
"""test-supervise-unit.py — unit checks of f8d7-supervise.py logic that the stand-in test cannot time (fable review
M1, M2, M4, m1). No daemon, no sockets: the module is imported with RUN/CONF pointed at a temp dir and parts are
patched. Run: python3 test-supervise-unit.py"""
import importlib.util, json, os, sys, tempfile

H = os.path.dirname(os.path.abspath(__file__))
t = tempfile.mkdtemp()
os.environ.update(F8D7_RUN=t + "/run", F8D7_CONF_NATIVE=t + "/conf", F8D7_START="/nonexistent",
                  F8D7_SUPERVISE_ONCE="1")
os.makedirs(t + "/run"); os.makedirs(t + "/conf")
spec = importlib.util.spec_from_file_location("sup", H + "/f8d7-supervise.py")
sup = importlib.util.module_from_spec(spec); spec.loader.exec_module(sup)
FB, LG, AN, DIS = t + "/conf/fallback.log", t + "/run/f8d7.log", t + "/run/anomaly", t + "/conf/disabled"
passed = failed = 0


def chk(want, got, name):
    global passed, failed
    if want == got:
        passed += 1; print("ok  ", name)
    else:
        failed += 1; print(f"FAIL {name}: want {want!r} got {got!r}")


def app(path, line):
    open(path, "a").write(line + "\n")


def fresh():
    for p in (FB, LG, AN, DIS, t + "/run/health.json", t + "/run/health.log"):
        try: os.unlink(p)
        except OSError: pass
    st = {k: 0 for k in ("probes_ok", "probes_fail", "recoveries", "daemon_rejects", "client_125", "log_off",
                         "fb_off", "fails", "cycle", "unmatched")}
    st["pool"] = []
    return st


# M1: a refusal and its 125 both land between the two reads of one cycle -> must NOT be an anomaly.
st = fresh(); real = sup.tail_count; calls = []
def racing(path, off, pred):
    r = real(path, off, pred); calls.append(path)
    if len(calls) == 1:                      # right after the FIRST read of the cycle, the event happens
        app(LG, "f8d7: reject (cap) live=32 max=32"); app(FB, "1 125")
    return r
sup.tail_count = racing; sup.reconcile(st); sup.tail_count = real; sup.reconcile(st)
chk(False, os.path.exists(AN), "M1: refusal+125 between the two reads -> no anomaly (fallback.log read first)")

# M2: after the user clears anomaly+disabled, a new unmatched 125 must raise it again.
st = fresh(); app(FB, "1 125"); sup.reconcile(st)
chk(True, os.path.exists(AN) and os.path.exists(DIS), "unmatched 125 -> anomaly + disabled")
os.unlink(AN); os.unlink(DIS); app(FB, "2 125"); sup.reconcile(st)
chk(True, os.path.exists(AN) and os.path.exists(DIS), "M2: cleared by the user, next unmatched 125 re-arms")

# m1: fresh state (no health.json) with OLD 125 lines in fallback.log -> they are history, not events.
fresh(); app(FB, "1 125"); app(FB, "2 125")
open(t + "/conf/enabled", "w").close()
sup.daemon = lambda: None; sup.start = lambda st: None
sup.main()
chk(False, os.path.exists(AN), "m1: fresh state starts at the end of existing logs")

# M4: an exception inside a cycle is logged and the supervisor carries on (ONCE returns normally).
fresh()
def boom(): raise RuntimeError("injected")
sup.daemon = boom
rc = sup.main()
chk(0, rc, "M4: main() survives an exception in the cycle")
chk(True, "supervisor error (continuing): RuntimeError: injected" in open(t + "/run/health.log").read(),
    "M4: the exception is logged")

# start backoff: failing start script -> next attempt pushed back, doubling.
spec2 = importlib.util.spec_from_file_location("sup2", H + "/f8d7-supervise.py")
s2 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(s2)
st = {}; s2.start(st); n1 = st["start_next"]; st["start_next"] = 0; s2.start(st); n2 = st["start_next"]
chk(True, st["start_fails"] == 2 and n2 - n1 > s2.PROBE_S, "start keeps failing -> backoff grows")
before = st["start_next"]; s2.start(st)
chk(before, st["start_next"], "within the backoff no new attempt")

print(f"summary: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
