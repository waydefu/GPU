#!/usr/bin/env python3
"""Offline checks for local-bin/f8-mcp-lazy (with a fake stdio MCP server) and for the cache key local-bin/f8-serena-mcp
hands it. Own HOME, so the real ~/.cache/f8-mcp-lazy is never touched. R cases are controls that must differ.
F8_MCP_LAZY_BIN / F8_SERENA_MCP_BIN point the same checks at another copy (the installed one, or an older one)."""
import json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
LAZY = os.environ.get("F8_MCP_LAZY_BIN") or os.path.join(HERE, "local-bin", "f8-mcp-lazy")
WRAPPER = os.environ.get("F8_SERENA_MCP_BIN") or os.path.join(HERE, "local-bin", "f8-serena-mcp")
W = tempfile.mkdtemp(prefix="t-mcplazy-")
FAKE = os.path.join(W, "fake.py")
open(FAKE, "w").write(r'''
import json, sys, os
log = open(sys.argv[1], "a"); log.write("START\n"); log.flush()
for line in sys.stdin:
    m = json.loads(line); log.write(json.dumps(m) + "\n"); log.flush()
    if "id" not in m: continue
    meth, i = m.get("method"), m["id"]
    if meth == "initialize": r = {"protocolVersion": m["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}, "instructions": "hi"}
    elif meth == "tools/list" and (m.get("params") or {}).get("cursor"): r = {"tools": [{"name": "page2tool", "inputSchema": {"type": "object"}}]}
    elif meth == "tools/list": r = {"tools": [{"name": "echo", "inputSchema": {"type": "object"}}]}
    elif meth == "prompts/list": r = {"prompts": [{"name": "p1"}]}
    elif meth == "resources/list": r = {"resources": [{"uri": "r://1", "name": "r1"}]}
    elif meth == "tools/call": r = {"content": [{"type": "text", "text": "echo:" + json.dumps(m["params"]["arguments"])}]}
    elif meth == "crash": sys.exit(3)
    else: r = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": i, "result": r}) + "\n"); sys.stdout.flush()
''')
fails = 0; n = 0
def check(name, cond, info=""):
    global fails, n
    n += 1
    if cond: print("PASS", name)
    else: fails += 1; print("FAIL", name, info)

INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}
INITD = {"jsonrpc": "2.0", "method": "notifications/initialized"}
LIST = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
CALL = {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "echo", "arguments": {"x": "中文 \"q\""}}}

def session(key, msgs, env=None):
    log = os.path.join(W, f"server-{time.time_ns()}.log")
    p = subprocess.Popen([LAZY, "--key", key, "--", sys.executable, FAKE, log], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, env={**os.environ, "HOME": W, **(env or {})})
    out = []
    for m in msgs:      # each answer is awaited, so there is nothing to sleep for: a server is started before its answer
        p.stdin.write((json.dumps(m) + "\n").encode()); p.stdin.flush()
        if "id" in m: out.append(p.stdout.readline())
    started = os.path.exists(log) and open(log).read().count("START")
    p.stdin.close(); out += p.stdout.readlines(); p.wait(10)      # what came unasked shows up as extra ids
    seen = [json.loads(l) for l in open(log).read().splitlines()[1:]] if started else []
    return [json.loads(l) for l in out if l.strip()], started, seen

key = f"test-{time.time_ns()}"
# 1 no cache: the server starts at once and answers; the cache gets written
o, started, _ = session(key, [INIT, INITD, LIST])
check("T1.eager_starts_server", started == 1, started)
check("T1.answers", [m.get("id") for m in o] == [1, 2] and o[1]["result"]["tools"][0]["name"] == "echo", o)
# 2 cache: initialize + tools/list answered without any server
o, started, _ = session(key, [INIT, INITD, LIST])
check("T2.lazy_no_server", started == 0, started)
check("T2.same_answers", [m.get("id") for m in o] == [1, 2] and o[0]["result"]["instructions"] == "hi", o)
# 3 cache + tools/call: server starts once, gets initialize replayed first, the client sees only its own ids
o, started, seen = session(key, [INIT, INITD, LIST, CALL])
check("T3.spawn_once", started == 1, started)
check("T3.replayed_init_first", [m.get("method") for m in seen][:3] == ["initialize", "notifications/initialized", "tools/call"], seen)
check("T3.client_ids_only", [m.get("id") for m in o] == [1, 2, 3], o)
check("T3.call_result_exact", o[-1]["result"]["content"][0]["text"] == "echo:" + json.dumps(CALL["params"]["arguments"]), o[-1])
# R4 control: F8_MCP_EAGER=1 must start the server even with a cache
o, started, _ = session(key, [INIT, INITD, LIST], env={"F8_MCP_EAGER": "1"})
check("R4.eager_env_starts_server", started == 1, started)
# 7 ping answered locally while lazy
o, started, _ = session(key, [INIT, {"jsonrpc": "2.0", "id": 7, "method": "ping"}])
check("T7.ping_lazy", started == 0 and o[-1] == {"jsonrpc": "2.0", "id": 7, "result": {}}, (started, o))
# 5 a client on another protocol version: the server answers (no stale cache)
init2 = json.loads(json.dumps(INIT)); init2["params"]["protocolVersion"] = "2099-01-01"
o, started, _ = session(key, [init2, INITD, LIST])
check("T5.protocol_mismatch_eager", started == 1 and o[0]["result"]["protocolVersion"] == "2099-01-01", (started, o[:1]))
# 6 the server dying ends the proxy (the client sees the disconnect)
p = subprocess.Popen([LAZY, "--key", key + "-crash", "--", sys.executable, FAKE, os.path.join(W, "c.log")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={**os.environ, "HOME": W})
p.stdin.write((json.dumps(INIT) + "\n" + json.dumps({"jsonrpc": "2.0", "id": 9, "method": "crash"}) + "\n").encode()); p.stdin.flush()
try: rc = p.wait(10)
except subprocess.TimeoutExpired: rc = "hang"; p.kill()
check("T6.server_exit_ends_proxy", rc != "hang", rc)
# 8 every list answered in the first (eager) session is cached, not only the first one to arrive
PL = {"jsonrpc": "2.0", "id": 4, "method": "prompts/list"}
RL = {"jsonrpc": "2.0", "id": 6, "method": "resources/list"}
k8 = key + "-multi"
session(k8, [INIT, INITD, LIST, PL])
o, started, _ = session(k8, [INIT, INITD, LIST, PL])
check("T8.second_list_cached_no_spawn", started == 0 and o[-1].get("result", {}).get("prompts", [{}])[0].get("name") == "p1", (started, o[-1:]))
# 9 a lazy session that spawns for a list the cache lacks learns it: the next session answers it without a server
o, started, _ = session(k8, [INIT, INITD, RL])
check("T9a.missing_list_spawns", started == 1 and o[-1]["result"]["resources"][0]["name"] == "r1", (started, o[-1:]))
o, started, _ = session(k8, [INIT, INITD, LIST, PL, RL])
check("T9b.learned_list_no_spawn", started == 0 and [m.get("id") for m in o] == [1, 2, 4, 6], (started, o))
# 10 a later page (request with a cursor) never replaces the cached full list
k10 = key + "-page"
session(k10, [INIT, INITD, LIST, {"jsonrpc": "2.0", "id": 5, "method": "tools/list", "params": {"cursor": "c2"}}])
o, started, _ = session(k10, [INIT, INITD, LIST])
check("T10.cursor_page_not_cached", started == 0 and o[-1]["result"]["tools"][0]["name"] == "echo", (started, o[-1:]))
def alive(pid):
    try: return open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError: return False

class Live:
    """A session that stays open, to look at the server process while the client is still connected."""
    def __init__(self, key, env=None):
        self.log = os.path.join(W, f"live-{time.time_ns()}.log")
        self.p = subprocess.Popen([LAZY, "--key", key, "--", sys.executable, FAKE, self.log], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, env={**os.environ, "HOME": W, "F8_MCP_REST_S": "0.4", **(env or {})})
    def ask(self, m):
        self.p.stdin.write((json.dumps(m) + "\n").encode()); self.p.stdin.flush()
        return json.loads(self.p.stdout.readline()) if "id" in m and "method" in m else None
    def starts(self):
        return open(self.log).read().count("START") if os.path.exists(self.log) else 0
    def servers(self):
        kids = subprocess.run(["ps", "-o", "pid=", "--ppid", str(self.p.pid)], capture_output=True, text=True).stdout.split()
        return sum(alive(k) for k in kids)
    def rested(self):
        end = time.time() + 15
        while self.servers() and time.time() < end: time.sleep(0.05)
        return self.servers() == 0 and self.p.poll() is None
    def stays(self, wait=1.2):      # three rest periods
        time.sleep(wait)
        return self.servers() == 1
    def close(self):
        self.p.stdin.close(); self.p.wait(10)

# 11 without a cache the server runs only to learn the answers, then stops while the client stays connected
s = Live(key + "-rest"); s.ask(INIT); s.ask(INITD); s.ask(LIST)
check("T11a.learning_server_runs", s.starts() == 1, s.starts())
check("T11b.server_rests_after_learning", s.rested(), (s.servers(), s.p.poll()))
check("T11c.lists_answered_while_resting", s.ask({**LIST, "id": 20})["result"]["tools"][0]["name"] == "echo" and s.starts() == 1, s.starts())
s.ask({"jsonrpc": "2.0", "id": "srv-1", "result": {}})      # an answer to a server request: nobody is waiting for it
s.ask({"jsonrpc": "2.0", "id": 23, "method": "ping"})       # handled in order, so the line before it is done
check("T11d.stray_answer_wakes_nobody", s.starts() == 1, s.starts())
check("T11d2.second_initialize_while_resting", s.ask({**INIT, "id": 22}).get("id") == 22 and s.starts() == 1, s.starts())
r = s.ask({**CALL, "id": 21})
check("T11e.call_wakes_it_again", s.starts() == 2 and r["id"] == 21 and r["result"]["content"][0]["text"].startswith("echo:"), (s.starts(), r))
check("R11f.used_server_stays", s.stays(), s.servers())
s.close()
# 12 controls: a tool call during the learning run, a list without an answer yet, and eager mode keep the server
s = Live(key + "-used", {"F8_MCP_REST_S": "3"}); s.ask(INIT); s.ask(INITD); s.ask(LIST); s.ask(CALL)      # 3 s: a slow runner may pause here
check("R12a.call_before_rest_keeps_server", s.stays(4) and s.starts() == 1, (s.servers(), s.starts())); s.close()
s = Live(key + "-nolist"); s.ask(INIT); s.ask(INITD)
check("R12b.nothing_learned_keeps_server", s.stays(), s.servers()); s.close()
s = Live(key + "-eager", {"F8_MCP_EAGER": "1"}); s.ask(INIT); s.ask(INITD); s.ask(LIST)
check("R12c.eager_mode_never_rests", s.stays(), s.servers()); s.close()
s = Live(key + "-asked"); s.ask(INIT); s.ask(INITD); s.ask(LIST); s.ask({"jsonrpc": "2.0", "id": "srv-2", "result": {}})
check("T12d.answering_the_server_is_not_use", s.rested(), s.servers()); s.close()
s = Live(key + "-stay", {"F8_MCP_STAY": "1"}); s.ask(INIT); s.ask(INITD); s.ask(LIST)
check("T12e.stay_keeps_the_learning_server", s.stays(), s.servers()); s.close()
# the client leaves while a server that ignores SIGTERM is being stopped: the proxy still has to end it
DEAF = os.path.join(W, "deaf.py")
open(DEAF, "w").write("import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN)\n" + open(FAKE).read() + "\ntime.sleep(60)\n")
deaf = {}
for how in ("eof", "sigterm"):
    p = subprocess.Popen([LAZY, "--key", key + "-deaf-" + how, "--", sys.executable, DEAF, os.path.join(W, how)], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, env={**os.environ, "HOME": W, "F8_MCP_REST_S": "0.2"})
    for m in (INIT, LIST): p.stdin.write((json.dumps(m) + "\n").encode()); p.stdin.flush(); p.stdout.readline()
    kids = subprocess.run(["ps", "-o", "pid=", "--ppid", str(p.pid)], capture_output=True, text=True).stdout.split()
    deaf[how] = p, kids
time.sleep(1.5)                                         # now inside the 5 s a server gets to stop
deaf["eof"][0].stdin.close(); deaf["sigterm"][0].terminate()
for how, (p, kids) in deaf.items():
    p.wait(20)
    check(f"T12f.deaf_server_is_ended_on_{how}", len(kids) == 1 and not alive(kids[0]), kids)
# 13 another protocol version: the old answers must not count as learned
s = Live(key + "-rest"); s.ask(init2); s.ask(INITD)
check("R13.old_protocol_lists_do_not_count", s.stays(), s.servers()); s.close()

# 14 the cache key of f8-serena-mcp: one key per answer, not per folder or per config timestamp
STUB = os.path.join(W, "stub"); open(STUB, "w").write('#!/bin/sh\nprintf "%s\\n" "$2" "${F8_MCP_STAY:-}" "$*"\n'); os.chmod(STUB, 0o755)
CFG = os.path.join(W, "serena_config.yml"); CENTRAL = os.path.join(W, "central")
def folder(name, git=False):
    d = os.path.join(W, "work", name); os.makedirs(os.path.join(d, ".git") if git else d, exist_ok=True); return d
A, B, C, D, P1, P2 = folder("a"), folder("b"), folder("c", True), folder("d", True), folder("p1"), folder("p2")
def config(projects, **more):
    with open(CFG, "w") as f: json.dump({"excluded_tools": [], "project_serena_folder_location": CENTRAL + "/$projectFolderName", "projects": projects, **more}, f)
def project(name, **conf):
    os.makedirs(os.path.join(CENTRAL, name), exist_ok=True)
    with open(os.path.join(CENTRAL, name, "project.yml"), "w") as f: json.dump(conf, f)
def run(cwd, *args):      # what the wrapper hands to the proxy: key, stay flag, whole command line
    env = {**os.environ, "SERENA_CONFIG": CFG, "SERENA_BIN": "/nonexistent/serena", "F8_MCP_LAZY_BIN": STUB, "HOME": W}
    for name in ("F8_MCP_EAGER", "F8_MCP_STAY", "SERENA_CONTEXT"): env.pop(name, None)
    r = subprocess.run(["bash", WRAPPER, *args], cwd=cwd, env=env, capture_output=True, text=True)
    return r.stdout.splitlines() if r.stdout else [f"rc={r.returncode} {r.stderr[-300:]} {time.time_ns()}", "", ""]
def k(cwd, *args): return run(cwd, *args)[0]
def command(cwd): return run(cwd)[2].split(" --enable-web")[0].split("claude-code ")[-1]
config([P1, P2]); base, none, pinned = k(C), k(A), k(P1)
check("T14.wrapper_hands_over_a_key", all(x.startswith("serena|claude-code|") for x in (base, none, pinned)), (base, none, pinned))
check("T14a.folders_share_a_key", k(D) == base and k(B) == none and k(P2) == pinned, (base, k(D)))
check("R14b.kinds_differ", len({base, none, pinned}) == 3, (base, none, pinned))
check("T14i.project_choice", [command(x) for x in (P1, C, A)] == [f"--project {P1}", "--project-from-cwd", "--project-from-cwd"], [command(x) for x in (P1, C, A)])
check("T14j.unregistered_project_stays", [run(x)[1] for x in (P1, C, A)] == ["1", "1", ""], [run(x)[1] for x in (P1, C, A)])
config([P1, P2, A + "-new"]); os.utime(CFG, (time.time() + 60,) * 2)      # a newer file, as a registration leaves it
check("T14c.registering_a_project_keeps_the_key", (k(C), k(A), k(P1)) == (base, none, pinned), k(C))
project("p1", project_name="p1", language_servers=["python"], excluded_tools=[], read_only=False, encoding="utf-8")
check("T14d.generated_project_file_keeps_the_key", k(P1) == pinned, k(P1))
check("R14j2.known_project_may_rest", run(P1)[1] == "", run(P1))
project("p1", project_name="p1", excluded_tools=["find_symbol"])
check("R14e.project_tools_change_the_key", k(P1) != pinned and k(P2) == pinned, k(P1))
with open(os.path.join(CENTRAL, "p1", "project.local.yml"), "w") as f: json.dump({"excluded_tools": []}, f)
check("T14e2.local_file_overrides_with_an_empty_value", k(P1) == pinned, k(P1))
os.remove(os.path.join(CENTRAL, "p1", "project.local.yml"))
open(os.path.join(CENTRAL, "p1", "project.yml"), "w").write("excluded_tools: [unclosed")
check("T14k.broken_project_file_keeps_the_project", command(P1) == f"--project {P1}" and k(P1) != pinned, (command(P1), k(P1)))
config([P1, P2], base_modes=["planning"])
check("R14f.config_content_changes_the_key", k(C) != base and k(P2) != pinned, k(C))
config([P1, P2])
project("p2", default_modes=[])
check("R14l.empty_default_modes_override_the_global_ones", k(P2) != pinned, k(P2))
project("p2", default_modes=None)
check("T14l2.unset_default_modes_do_not", k(P2) == pinned, k(P2))
text = open(CFG).read()
open(CFG, "w").write(text[:-1] + ', "ls_specific_settings": {1: a, b: c}}')
check("T14m.settings_with_mixed_keys_are_read", command(P1) == f"--project {P1}" and k(P1) != pinned and "unread" not in k(P1), (command(P1), k(P1)))
mixed = k(P1)
open(CFG, "w").write('{"ls_specific_settings": {b: c, 1: a}, ' + text[1:])
check("T14n.order_of_the_settings_does_not_matter", k(P1) == mixed, (k(P1), mixed))
config([P1, P2])
check("R14g.context_and_arguments_change_the_key", len({k(C), k(C, "--context", "codex"), k(C, "--mode", "x")}) == 3)
open(CFG, "w").write("projects: [unclosed")
check("T14h2.unreadable_config_keeps_the_server", run(C)[1] == "1", run(C))
bad = k(C); check("T14h.unreadable_config_still_starts", bad.startswith("serena|") and bad != base, bad)
shutil.rmtree(W, ignore_errors=True)
print(f"RESULT {n - fails}/{n}"); print("F8_MCP_LAZY_TESTS_PASS" if not fails else "F8_MCP_LAZY_TESTS_FAIL")
sys.exit(1 if fails else 0)
