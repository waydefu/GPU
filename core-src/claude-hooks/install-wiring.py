#!/usr/bin/env python3
"""Install Claude Code's hook wiring from this repository (S2 of waydefu/GPU#153).

  install-wiring.py [--dry-run]

What it does, in order (any failure stops before settings.json is touched):
  1. copies the hook scripts this repo owns into ~/.claude/hooks (and the client wrapper into ~/.claude/hooks/bin),
     and rtk-pipeline.toml to ~/.config/rtk/pipeline.toml (rtk condenses output after a command has run and never
     changes a tool input; a different pipeline.toml already there is kept as pipeline.toml.pre-wiring-<time>);
  2. copies claude-settings-hooks.json to ~/.claude/hooks/settings-hooks.json (the deployed manifest f8-rules checks);
  3. writes ~/.claude/hooks/DEPLOYED.sha256 for those files;
  4. backs up ~/.claude/settings.json to settings.json.pre-wiring-<YYYYMMDD-HHMMSS>, replaces only its "hooks"
     key with the manifest and sets the one "env" key CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS to the largest read-only plus
     writer cap of the memory tiers in scripts/f8_dispatch_params.json, a static backstop under f8-route
     (docs/F8-ROUTE-DESIGN-20261210.md, section 1, item 7, and section 6); an "env" that is not an object is refused; atomic rename, every other key, every other env entry and their order kept.
Binaries (f8-redline, f8-lang-guard) are installed by their own installers; this script only checks that the files
the manifest runs exist.

Rollback: copy the printed settings.json backup back over ~/.claude/settings.json, and delete
~/.config/rtk/pipeline.toml (or put its pipeline.toml.pre-wiring-<time> copy back): with the old wiring that file
leaves rtk doing nothing.
Hooks take effect in sessions started after the install; running sessions keep the old wiring. rtk reads its
pipeline on every call, so in running sessions it stops rewriting commands at once.
F8_WIRING_ROOT prefixes every path (tests only).
"""
import hashlib
import json
import os
import shlex
import shutil
import sys
import time

ROOT = os.environ.get("F8_WIRING_ROOT", "")
SRC = os.path.dirname(os.path.abspath(__file__))
HOOKS = "/root/.claude/hooks"
SETTINGS = "/root/.claude/settings.json"
MANIFEST = f"{HOOKS}/settings-hooks.json"
DEPLOYED = f"{HOOKS}/DEPLOYED.sha256"
RTK_PIPELINE = "/root/.config/rtk/pipeline.toml"
# repo file -> deployed path, mode
PARAMS = os.path.join(os.path.dirname(os.path.dirname(SRC)), "scripts", "f8_dispatch_params.json")
ENV_KEY = "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"
FILES = [("f8-resource-sample.sh", f"{HOOKS}/f8-resource-sample.sh", 0o700),
         ("f8-notify.py", f"{HOOKS}/f8-notify.py", 0o700),
         ("f8-handoff-check.py", f"{HOOKS}/f8-handoff-check.py", 0o700),
         ("f8-review-record.py", f"{HOOKS}/f8-review-record.py", 0o700),
         ("f8-redline-client", f"{HOOKS}/bin/f8-redline-client", 0o755),
         ("rtk-pipeline.toml", RTK_PIPELINE, 0o600),
         ("claude-settings-hooks.json", MANIFEST, 0o600)]


def p(path):
    return ROOT + path


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def hook_files(hooks):
    """Absolute paths a command hook runs: every /root/... word of each command."""
    out = set()
    for groups in hooks.values():
        for g in groups:
            for h in g.get("hooks", []):
                if h.get("type") == "command":
                    try:
                        words = shlex.split(h.get("command", ""))
                    except ValueError:
                        words = h.get("command", "").split()
                    out.update(w.rstrip(";") for w in words if w.startswith("/root/"))
    return sorted(out)


def env_value():
    """CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS: the largest read-only plus writer cap of any memory tier, as a string. Not the
    largest single cap: the host refuses a spawn past it, and the mod counts that as a failed start (design 6)."""
    with open(PARAMS, encoding="utf-8") as fh:
        tiers = json.load(fh)["mem_tiers"]
    return str(max(t["readonly"] + t["writer"] for t in tiers))


def main():
    dry = "--dry-run" in sys.argv[1:]
    with open(os.path.join(SRC, "claude-settings-hooks.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    with open(p(SETTINGS), encoding="utf-8") as fh:
        settings = json.load(fh)
    # files the manifest runs that this script does not install must already be there
    own = {dst for _, dst, _ in FILES}
    missing = [f for f in hook_files(manifest) if f not in own and not os.path.exists(p(f))]
    # the inline redline command falls back to the .py when the binary is missing; both missing is an error
    if missing:
        sys.exit(f"install-wiring: the manifest runs files that are not installed: {missing}")
    try:
        env = env_value()
    except (OSError, ValueError, KeyError, TypeError) as e:
        sys.exit(f"install-wiring: cannot read the memory tiers of {PARAMS} ({e.__class__.__name__})")
    if not isinstance(settings, dict) or not isinstance(settings.get("env", {}), dict):
        sys.exit(f"install-wiring: {SETTINGS} has an \"env\" that is not an object; repair it by hand first")
    old, old_env = settings.get("hooks"), settings.get("env", {}).get(ENV_KEY)
    if dry:
        print("install-wiring: dry run; hooks would change:" if old != manifest else "install-wiring: hooks already match")
        for ev in sorted(set(manifest) | set(old or {})):
            if (old or {}).get(ev) != manifest.get(ev):
                print(f"  {ev}: {len((old or {}).get(ev, []))} -> {len(manifest.get(ev, []))} matcher group(s)")
        print(f"install-wiring: env {ENV_KEY} " + (f"would change: {old_env!r} -> {env!r}" if old_env != env else "already matches"))
        same = os.path.exists(p(RTK_PIPELINE)) and sha(p(RTK_PIPELINE)) == sha(os.path.join(SRC, "rtk-pipeline.toml"))
        print(f"install-wiring: {RTK_PIPELINE} " + ("already matches" if same else "would be written" +
              (" (the one there is kept as a .pre-wiring copy)" if os.path.exists(p(RTK_PIPELINE)) else "")))
        return
    os.makedirs(p(f"{HOOKS}/bin"), exist_ok=True)
    os.makedirs(os.path.dirname(p(RTK_PIPELINE)), mode=0o700, exist_ok=True)
    if os.path.exists(p(RTK_PIPELINE)) and sha(p(RTK_PIPELINE)) != sha(os.path.join(SRC, "rtk-pipeline.toml")):
        keep, n = p(RTK_PIPELINE) + time.strftime(".pre-wiring-%Y%m%d-%H%M%S"), 1
        while os.path.exists(keep):  # never over an earlier copy
            keep, n = keep.rsplit("~", 1)[0] + f"~{n}" if n > 1 else keep + f"~{n}", n + 1
        shutil.copy2(p(RTK_PIPELINE), keep)
    lines = []
    for name, dst, mode in FILES:
        tmp = p(dst) + ".new"
        shutil.copyfile(os.path.join(SRC, name), tmp)
        os.chmod(tmp, mode)
        os.replace(tmp, p(dst))
        lines.append(f"{sha(p(dst))}  {dst}")
    with open(p(DEPLOYED) + ".new", "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(p(DEPLOYED) + ".new", p(DEPLOYED))
    backup, n = p(SETTINGS) + time.strftime(".pre-wiring-%Y%m%d-%H%M%S"), 1
    while os.path.exists(backup):  # two runs in one second must not overwrite the first (original) backup
        backup, n = backup.rsplit("~", 1)[0] + f"~{n}" if n > 1 else backup + f"~{n}", n + 1
    shutil.copy2(p(SETTINGS), backup)
    settings["hooks"] = manifest  # same key position when it existed
    settings.setdefault("env", {})[ENV_KEY] = env
    with os.fdopen(os.open(p(SETTINGS) + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        json.dump(settings, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.chmod(p(SETTINGS) + ".new", os.stat(p(SETTINGS)).st_mode & 0o777)
    os.replace(p(SETTINGS) + ".new", p(SETTINGS))
    print(f"install-wiring: OK. settings.json backup: {backup}")
    print("install-wiring: new sessions use the new hooks; check with: f8-rules check")


if __name__ == "__main__":
    main()
