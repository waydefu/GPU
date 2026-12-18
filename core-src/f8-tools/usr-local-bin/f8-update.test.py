#!/usr/bin/env python3
"""Offline self-check for /usr/local/bin/f8-update (no network, no system writes).
Run: python3 -B /root/.serena/archive/f8-update/f8-update.test.py   (each red case must stay red)"""
import json
import os
import struct
import subprocess
import sys
import tempfile
from importlib.machinery import SourceFileLoader
from pathlib import Path

m = SourceFileLoader("f8update", os.environ.get("F8_UPDATE", "/usr/local/bin/f8-update")).load_module()
REAL_SH, REAL_RENAME, REAL_SAY = m.sh, os.rename, m.say
fails = 0


def ok(cond, name):
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += not cond


def fake_sh(rc, out):
    m.sh = lambda cmd, env=None, show=True: (rc, out)


# apt_gate: only the named package may move
fake_sh(0, "Inst chatgpt [1] (2 stable [arm64])\nConf chatgpt (2 stable [arm64])\n")
ok(m.apt_gate("chatgpt") is True, "apt_gate: only pkg -> True")
fake_sh(0, "Inst libfoo [1] (2)\nInst chatgpt [1] (2)\n")
ok(m.apt_gate("chatgpt") is None, "apt_gate RED: extra Inst -> blocked")
fake_sh(0, "Remv bar [1]\nInst chatgpt [1] (2)\n")
ok(m.apt_gate("chatgpt") is None, "apt_gate RED: Remv -> blocked")
fake_sh(0, "chatgpt is already the newest version (2).\n0 upgraded\n")
ok(m.apt_gate("chatgpt") is False, "apt_gate: nothing to do -> False")
fake_sh(100, "E: Could not get lock\n")
ok(m.apt_gate("chatgpt") is None, "apt_gate RED: apt error -> blocked")

# disk_ok: < 3 GiB free blocks
fake_sh(0, "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/x 499376108 452203600 47041436 91% /\n")
ok(m.disk_ok() is True, "disk_ok: 45 GiB free -> True")
fake_sh(0, "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/x 499376108 497000000 2376108 100% /\n")
ok(m.disk_ok() is False, "disk_ok RED: 2.3 GiB free -> False")
fake_sh(0, "garbage")
ok(m.disk_ok() is False, "disk_ok RED: unparsable df -> False")

# dpkg_audit_clean
fake_sh(0, "")
ok(m.dpkg_audit_clean() is True, "dpkg_audit: empty -> clean")
fake_sh(0, "The following packages are only half configured:\n foo\n")
ok(m.dpkg_audit_clean() is False, "dpkg_audit RED: output -> not clean")

# vkey ordering
ok(m.vkey("2.38.0") > m.vkey("2.35.1") and m.vkey("v0.23.6") > m.vkey("0.23.4"), "vkey orders versions")
ok(m.vkey("2.10.0") > m.vkey("2.9.9"), "vkey is numeric, not lexical")
ok(m.vkey("v0.23.4-3-gabc") is None, "vkey rejects describe suffix")

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    # asar_version on a synthetic archive
    body = json.dumps({"name": "x", "version": "9.8.7"}).encode()
    hdr = json.dumps({"files": {"package.json": {"size": len(body), "offset": "0"}}}).encode()
    pad = (4 - len(hdr) % 4) % 4
    pickle = struct.pack("<Ii", 4 + len(hdr) + pad, len(hdr)) + hdr + b"\0" * pad
    (d / "a.asar").write_bytes(struct.pack("<II", 4, len(pickle)) + pickle + body)
    ok(m.asar_version(d / "a.asar") == "9.8.7", "asar_version: synthetic archive")
    real = Path("/opt/antigravity-hub/resources/app.asar")
    if real.exists():
        v = m.asar_version(real)
        ok(m.vkey(v) is not None, f"asar_version: live Antigravity -> {v}")

    # fix_uv on copies: insert once, keep mode, back up, skip non-scripts
    w = d / "hermes"
    w.write_text('#!/bin/sh\nexec /usr/local/lib/hermes-agent/.hermes/bin/hermes "$@"\n')
    w.chmod(0o755)
    nb = d / "notscript"
    nb.write_text("plain\n")
    m.UV_TARGETS = [str(w), str(nb), str(d / "missing")]
    m.PROFILE_UV = d / "99-f8-uv.sh"
    ok(len(m.fix_uv(dry=True)) == 2 and "UV_LINK_MODE" not in w.read_text(), "fix_uv dry-run writes nothing")
    m.fix_uv()
    t = w.read_text()
    ok(t.startswith("#!/bin/sh\n" + m.UV_LINE + "\nexec "), "fix_uv inserts after shebang")
    ok(oct(w.stat().st_mode & 0o777) == "0o755", "fix_uv keeps mode 755")
    ok(Path(f"{w}.bak-{m.TODAY}").exists(), "fix_uv leaves a backup")
    ok(nb.read_text() == "plain\n", "fix_uv skips non-scripts")
    ok(oct(m.PROFILE_UV.stat().st_mode & 0o777) == "0o644", "fix_uv writes profile.d 644")
    ok(m.fix_uv() == [], "fix_uv is idempotent")
    out = subprocess.run(["sh", "-c", f'. {m.PROFILE_UV}; echo "$UV_LINK_MODE"'], capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin"}).stdout.strip()
    ok(out == "copy", "profile.d exports copy in a clean env")
    out = subprocess.run(["sh", "-c", f'UV_LINK_MODE=symlink; . {m.PROFILE_UV}; echo "$UV_LINK_MODE"'],
                         capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"}).stdout.strip()
    ok(out == "symlink", "profile.d keeps an explicit UV_LINK_MODE")
    ok(subprocess.run(["sh", "-n", str(w)]).returncode == 0, "patched wrapper passes sh -n")
    w2 = d / "owned"
    w2.write_text('#!/bin/sh\nexec /x "$@"\n')
    m.UV_TARGETS, m.HERMES_OWNED = [str(w2)], {str(w2)}
    m.fix_uv()
    ok("UV_LINK_MODE" in w2.read_text() and not Path(f"{w2}.bak-{m.TODAY}").exists(),
       "fix_uv: Hermes-owned wrapper patched without a backup")
    m.UV_TARGETS = []

    # fix_hermes_local on copies: f8hb PATH line after the shebang, YAML plug-in cache after the anchor
    hw = d / "hermes-cli"
    hw.write_text('#!/bin/sh\nexec /x "$@"\n')
    hw.chmod(0o755)
    yf = d / "hermes_yaml.py"
    yf.write_text("from ruamel.yaml import YAML\n" + m.YAML_ANCHOR + "\ndef _load(): pass\n")
    cf = d / "client.py"
    cf.write_text("def f():\n" + m.CLIENT_ANCHOR + "                    x = 1\n")
    ixf = d / "index_config.py"
    ixf.write_text("X = 1\n" + m.INDEX_ANCHOR + '    "UV_HTTP_RETRIES",\n})\n')
    m.HB_TARGETS, m.YAML_FILE, m.CLIENT_FILE, m.INDEX_FILE = [str(hw), str(d / "missing")], yf, cf, ixf
    ok(len(m.fix_hermes_local(dry=True)) == 4 and "f8hb" not in hw.read_text() and "_PLUG_INS" not in yf.read_text(),
       "fix_hermes_local dry-run writes nothing")
    ok("model_fields_set" not in cf.read_text(), "fix_hermes_local dry-run leaves client.py")
    m.fix_hermes_local()
    ok(hw.read_text().startswith("#!/bin/sh\n" + m.HB_LINE + "\nexec "), "fix_hermes_local inserts PATH line after shebang")
    ok(oct(hw.stat().st_mode & 0o777) == "0o755", "fix_hermes_local keeps mode 755")
    ok(subprocess.run(["sh", "-n", str(hw)]).returncode == 0, "f8hb wrapper passes sh -n")
    ok(m.YAML_ANCHOR + m.YAML_PATCH in yf.read_text() and yf.read_text().count("_PLUG_INS =") == 1,
       "fix_hermes_local inserts the YAML cache after the anchor")
    ok(cf.read_text().count("model_fields_set") == 1 and "x = 1" in cf.read_text(), "fix_hermes_local patches the MCP TTL check")
    ok(ixf.read_text().count('"UV_LINK_MODE"') == 1 and '"UV_HTTP_RETRIES"' in ixf.read_text(),
       "fix_hermes_local restores the UV_LINK_MODE line in FORWARDED_UV_SETTINGS")
    import ast as _ast
    _ast.parse(cf.read_text())
    _ast.parse(ixf.read_text())
    ok(m.fix_hermes_local() == [], "fix_hermes_local is idempotent")
    yf.write_text("from ruamel.yaml import YAML\n# anchor moved upstream\n")
    ok(m.fix_hermes_local() == [] and "_PLUG_INS" not in yf.read_text(),
       "fix_hermes_local RED: anchor gone -> warns, writes nothing")
    # Hermes 1.0.4 moved the list call to connection.py: the first file of CLIENT_FILES that exists is patched
    conn = d / "connection.py"
    conn.write_text("def f():\n" + m.CLIENT_ANCHOR + "                    x = 1\n")
    m.HB_TARGETS, m.CLIENT_FILE, m.CLIENT_FILES = [], None, (conn, d / "gone-client.py")
    m.fix_hermes_local()
    ok(conn.read_text().count("model_fields_set") == 1, "fix_hermes_local patches connection.py when client.py is gone")
    m.CLIENT_FILES = (d / "gone-connection.py", cf)
    ok(m.fix_hermes_local() == [] and cf.read_text().count("model_fields_set") == 1,
       "fix_hermes_local falls back to client.py (already patched: unchanged)")
    m.HB_TARGETS = []

    # Antigravity swap on a scratch tree: normal path, then Ctrl+C between the two renames (review P1-2)
    def make_tgz(ver, exe="antigravity"):
        src = d / f"src-{ver}-{exe}" / "Antigravity-arm64"
        (src / "resources").mkdir(parents=True)
        body = json.dumps({"version": ver}).encode()
        hdr = json.dumps({"files": {"package.json": {"size": len(body), "offset": "0"}}}).encode()
        pad = (4 - len(hdr) % 4) % 4
        pk = struct.pack("<Ii", 4 + len(hdr) + pad, len(hdr)) + hdr + b"\0" * pad
        (src / "resources/app.asar").write_bytes(struct.pack("<II", 4, len(pk)) + pk + body)
        if exe:
            (src / exe).write_text("#!/bin/sh\n")
        tgz = d / f"ag-{ver}-{exe}.tar.gz"
        subprocess.run(["tar", "-czf", str(tgz), "-C", str(src.parent), "Antigravity-arm64"], check=True)
        return tgz

    def ag_sh(tgz):
        def f(cmd, env=None, show=True):
            cmd = [str(c) for c in cmd]
            if cmd[0] == "curl" and "-o" in cmd:
                Path(cmd[cmd.index("-o") + 1]).write_bytes(tgz.read_bytes())
                return 0, ""
            if cmd[0] == "curl":
                return 0, f"HTTP/2 200\ncontent-length: {tgz.stat().st_size}\n"
            return REAL_SH(cmd, env, show)
        return f

    os.umask(0o077)  # this box's umask: makes the 755 check below meaningful
    opt = d / "opt"
    opt.mkdir()
    m.AG_DIR = opt / "antigravity-hub"
    m.AG_CONFIG = d / "nonexistent.json"
    (m.AG_DIR / "resources").mkdir(parents=True)
    (m.AG_DIR / "marker-old").write_text("1.0.0")
    (opt / "antigravity-hub.bak-0.9.0-20200101").mkdir()
    m.sh = ag_sh(make_tgz("1.1.0"))
    r = m.run_antigravity("antigravity", {"cur": "1.0.0", "new": "1.1.0", "eid": "1", "upd": True}, False, True)
    left = sorted(p.name for p in opt.iterdir())
    ok(r == "UPDATED" and m.asar_version(m.AG_DIR / "resources/app.asar") == "1.1.0", "antigravity swap: new version live")
    ok(left == ["antigravity-hub", f"antigravity-hub.bak-1.0.0-{m.TODAY}"], f"antigravity swap: one backup, no staging ({left})")

    m.sh = ag_sh(make_tgz("1.2.0"))
    calls = []

    def rename_then_interrupt(a, b):
        calls.append(str(a))
        if len(calls) == 2:
            raise KeyboardInterrupt
        return REAL_RENAME(a, b)
    m.os.rename = rename_then_interrupt
    try:
        m.run_antigravity("antigravity", {"cur": "1.1.0", "new": "1.2.0", "eid": "2", "upd": True}, False, True)
        raised = False
    except KeyboardInterrupt:
        raised = True
    finally:
        m.os.rename = REAL_RENAME
    ok(raised and m.AG_DIR.is_dir() and m.asar_version(m.AG_DIR / "resources/app.asar") == "1.1.0",
       "antigravity RED: Ctrl+C mid-swap rolls back, app dir never missing")
    ok(m.run_antigravity("antigravity", {"cur": "1.1.0-beta", "new": "1.2.0", "eid": "2", "upd": None}, True, True)
       == "FAILED", "antigravity RED: incomparable version -> FAILED, not UP_TO_DATE")
    # 2.42.0 layout: the executable is antigravity-app; the old name must keep working as a link to it
    m.sh = ag_sh(make_tgz("1.3.0", "antigravity-app"))
    r = m.run_antigravity("antigravity", {"cur": "1.1.0", "new": "1.3.0", "eid": "3", "upd": True}, False, True)
    exe = m.AG_DIR / "antigravity"
    ok(r == "UPDATED" and exe.is_symlink() and os.readlink(exe) == "antigravity-app" and os.access(exe, os.X_OK),
       f"antigravity 2.42 layout: antigravity -> antigravity-app, executable ({r})")
    m.sh = ag_sh(make_tgz("1.4.0", ""))
    r = m.run_antigravity("antigravity", {"cur": "1.3.0", "new": "1.4.0", "eid": "4", "upd": True}, False, True)
    ok(r == "FAILED" and m.asar_version(m.AG_DIR / "resources/app.asar") == "1.3.0",
       "antigravity RED: no executable under either name -> FAILED, old version stays")

    # Hermes: owed after the one retry must fail (review P1-1)
    hroot, hhome = d / "hermes-agent", d / "hermes-home"
    (hroot / "pm").mkdir(parents=True)
    (hroot / "pm/index_config.py").write_text('"UV_LINK_MODE",\n')
    (hhome / "logs").mkdir(parents=True)
    vbin = d / "hermes-bin"
    vbin.write_text('#!/bin/sh\necho "Hermes Agent v9.9.9 (test)"\n')
    vbin.chmod(0o755)
    m.HERMES, m.HERMES_HOME, m.HERMES_BIN, m.F8_HEAVY = hroot, hhome, str(vbin), "/bin/true"
    m.INDEX_FILE = hroot / "pm/index_config.py"

    def hermes_sh(owed_runs):
        runs = []

        def f(cmd, env=None, show=True):
            cmd = [str(c) for c in cmd]
            if "--yes" in cmd:
                runs.append(1)
                with open(hhome / "logs/update.log", "a") as lf:
                    lf.write("Desktop app build owed\n" if len(runs) <= owed_runs else "Desktop app is up to date\n")
            if cmd[:1] == ["git"]:
                return 0, " M pm/index_config.py\n"
            return 0, ""
        return f, runs

    m.sh, runs = hermes_sh(owed_runs=2)
    ok(m.run_hermes("hermes", {"upd": True}, False, True) == "FAILED" and len(runs) == 2,
       "hermes RED: owed after the retry -> FAILED")
    m.sh, runs = hermes_sh(owed_runs=1)
    ok(m.run_hermes("hermes", {"upd": True}, False, True) == "UPDATED" and len(runs) == 2,
       "hermes: owed once, retry clears it -> UPDATED")

    # Hermes 12-05 real run: stash restore conflict -> rc=1 and the UV patch gone; both must be reported
    said = []
    m.say = lambda msg="": said.append(msg)
    base_f, runs = hermes_sh(owed_runs=0)

    def conflict_sh(cmd, env=None, show=True):
        rc, out = base_f(cmd, env, show)
        if "--yes" in [str(c) for c in cmd]:
            (hroot / "pm/index_config.py").write_text('"UV_HTTP_RETRIES",\n')
            return 1, "restoring local changes hit conflicts"
        return rc, out
    m.sh = conflict_sh
    r = m.run_hermes("hermes", {"upd": True}, False, True)
    ok(r == "FAILED" and any("rc=1" in s for s in said) and any("UV_LINK_MODE 補丁不見了" in s for s in said),
       "hermes RED: rc=1 with lost UV patch -> FAILED and names the patch")

    # Hermes 12-16 real run: the stash conflict lost the UV line on the first run only; f8-update restores it and
    # runs the update once more, so the dependency sync gets UV_LINK_MODE=copy
    said.clear()
    m.INDEX_FILE.write_text(m.INDEX_PATCH + '    "UV_HTTP_RETRIES",\n})\n')  # the preflight needs the line
    base_f, runs = hermes_sh(owed_runs=0)

    line_before_retry = []

    def lose_once_sh(cmd, env=None, show=True):
        if "--yes" in [str(c) for c in cmd] and len(runs) == 1:  # the second run is about to start
            line_before_retry.append('"UV_LINK_MODE"' in m.INDEX_FILE.read_text())
        rc, out = base_f(cmd, env, show)
        if "--yes" in [str(c) for c in cmd] and len(runs) == 1:
            m.INDEX_FILE.write_text(m.INDEX_ANCHOR + '    "UV_HTTP_RETRIES",\n})\n')
            return 1, "restoring local changes hit conflicts"
        return rc, out
    m.sh = lose_once_sh
    r = m.run_hermes("hermes", {"upd": True}, False, True)
    ok(r == "UPDATED" and len(runs) == 2 and '"UV_LINK_MODE"' in m.INDEX_FILE.read_text()
       and any("補回後自動補跑 1 次" in s for s in said), "hermes: UV line lost on the first run -> restored, retried, UPDATED")
    ok(line_before_retry == [True], "hermes: the UV line is back before the second update run starts (its uv sync needs it)")

    # claude_code_pin: the mmap scan finds the manifest version, skipping a decoy
    m.say = REAL_SAY
    asar = d / "claude-app.asar"
    asar.write_bytes(b"x" * 100 + b'"version":"9","manifest"' + b"y" * 50 + b'{"version":"2.1.335","manifest":{}}')
    m.CLAUDE_ASAR = asar
    ok(m.claude_code_pin() == "2.1.335", "claude_code_pin reads the pinned version via mmap")
    ok(oct(m.AG_DIR.stat().st_mode & 0o777) == "0o755", "antigravity: new app dir is 755 despite umask")

print(f"\n{'ALL PASS' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
