#!/usr/bin/env python3
"""Static checks of the f8-route mod that CI can run without Claude Code (docs/F8-ROUTE-DESIGN-20261210.md, section 11, slice B).

    test_f8_route_mod_static.py            run the checks
    test_f8_route_mod_static.py --write    rebuild the agent variants and variants.json after a base agent file changed

The base agent files are the copies in docs/local-context/subagent/. Standard library only.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PLUGIN = os.path.join(HERE, "f8-route")
AGENTS = os.path.join(PLUGIN, "agents")
BASES = os.path.join(ROOT, "docs", "local-context", "subagent")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8", newline="") as f:
        return f.read()


PARAMS = json.loads(read(ROOT, "scripts", "f8_dispatch_params.json"))
VARIANTS = [(base, effort, typ.split(":", 1)[1]) for base, v in PARAMS["effort_variants"].items() if isinstance(v, dict)
            for effort, typ in v.items()]


def render(base, effort, name):
    """The base file with only `name` and `effort` of its front matter changed."""
    front, sep, body = read(BASES, f"agent-{base}.md").partition("\n---\n")
    front, n = re.subn(r"(?m)^name: .*$", f"name: {name}", front)
    front, m = re.subn(r"(?m)^effort: .*$", f"effort: {effort}", front)
    if not (sep and n == m == 1):
        raise ValueError(f"unexpected front matter in {base}")
    return front + sep + body


def recorded():
    out = {}
    for base in sorted({b for b, _, _ in VARIANTS}):
        out[base] = hashlib.sha256(read(BASES, f"agent-{base}.md").encode()).hexdigest()
    return {"bases": out}


def write():
    for base, effort, name in VARIANTS:
        with open(os.path.join(AGENTS, name + ".md"), "w", encoding="utf-8", newline="") as f:
            f.write(render(base, effort, name))
    with open(os.path.join(AGENTS, "variants.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(recorded(), indent=2) + "\n")


def hook_problems(src):
    """What the module may not do, found in its source."""
    out = []
    events = re.findall(r"\bon\(\s*['\"]([^'\"]+)['\"]", src)
    if sorted(events) != ["agent.offer", "agent.report", "agent.spawn", "prompt.compose", "session.start", "turn.complete"]:
        out.append(f"hooks {events}")
    if len(re.findall(r"\bon\(", src)) != len(events):
        out.append("a hook whose event is not a literal")
    if re.findall(r"^  \}\)(.*)$", src.partition("export const register")[2], re.M) != [".catch(($, e, next) => next(e))"] * len(events):
        out.append("a hook without a .catch that is next(e)")
    # `prompt:` may appear once in what goes to the host (the concatenation) and once in the request to the CLI.
    if sorted(re.findall(r"\bprompt: (?!string\b)([^\n]*)", src)) != ["e.prompt + '\\n\\n' + line }),", "head(e.prompt),"]:
        out.append("another expression that sets prompt")
    if re.search(r"\.prompt\s*(?:\+)?=[^=>]", src) or re.search(r"\[\s*['\"`]prompt", src):
        out.append("an assignment to prompt")
    return out


class Static(unittest.TestCase):
    src = read(PLUGIN, "hooks", "register.ts")

    def number(self, name):
        return int(re.search(rf"^const {name}(?:: number)? = ([0-9_]+)$", self.src, re.M).group(1).replace("_", ""))

    def test_manifests(self):
        plugin = json.loads(read(PLUGIN, ".claude-plugin", "plugin.json"))
        market = json.loads(read(ROOT, ".claude-plugin", "marketplace.json"))
        self.assertEqual(plugin["name"], "f8-route")
        self.assertNotIn("version", plugin, "a fixed version would hide the commit the plugin is installed from")
        entry = [p for p in market["plugins"] if p["name"] == "f8-route"]
        self.assertEqual(len(entry), 1)
        self.assertEqual(os.path.realpath(os.path.join(ROOT, entry[0]["source"])), PLUGIN)
        hooks = json.loads(read(PLUGIN, "hooks", "hooks.json"))
        self.assertEqual(hooks, {"modules": ["./register.ts"]})

    def test_hooks(self):
        self.assertEqual(hook_problems(self.src), [])

    def test_red_hooks(self):
        """The check above must see each thing it forbids."""
        for old, new in (("on('turn.complete'", "on('tool.call'"), ("on('turn.complete'", "on('turn.step'"), ("on('turn.complete'", "on(name"),
                         ("e.prompt + '\\n\\n' + line", "line + e.prompt"), ("pending.add(mine)", "e.prompt = line"),
                         (".catch(($, e, next) => next(e))", ".catch(() => ({ deny: 'x' }))")):
            self.assertIn(old, self.src)
            self.assertNotEqual(hook_problems(self.src.replace(old, new, 1)), [], new)

    def test_numbers_mirror_the_parameters(self):
        self.assertEqual(self.number("DECIDE_TIMEOUT_MS"), PARAMS["decide"]["timeout_ms"])
        tests = re.search(r"^const DECIDE_TIMEOUT_MS = ([0-9_]+)$", read(PLUGIN, "hooks", "register.test.ts"), re.M)
        self.assertEqual(int(tests.group(1).replace("_", "")), PARAMS["decide"]["timeout_ms"])  # the mod's tests follow it
        self.assertEqual(self.number("WORKFLOW_WAIT_S"), PARAMS["hold"]["workflow_wait_s"])

    def test_the_plugin_states_the_engine_it_needs(self):
        """f8-deploy refuses an older engine at deploy time; this range keeps the host from loading the mod on one."""
        manifest = json.loads(read(PLUGIN, ".claude-plugin", "plugin.json"))
        self.assertRegex(manifest["engines"]["claude-code"], r"^>=\d+\.\d+\.\d+$")
        release = os.path.join(ROOT, "core-src", "f8-tools", "release.json")
        if os.path.exists(release):  # the installer stages this file without f8-tools: the mirror is held in the repository
            self.assertEqual(manifest["engines"], {"claude-code": ">=" + json.loads(read(release))["min_engine"]})
        # A stated version would key the plugin cache; f8-deploy tells versions apart by commit.
        self.assertNotIn("version", manifest)

    def test_every_agent_run_is_bounded(self):
        names = [n for n in sorted(os.listdir(BASES)) if n.startswith("agent-f8-")]  # the copies the installer stages
        self.assertEqual(len(names), 5)
        for name in names:
            head = read(BASES, name).split("\n---\n", 1)[0]
            self.assertRegex(head, r"(?m)^maxTurns: [1-9][0-9]+$", name)

    def test_variants(self):
        self.assertEqual(sorted(os.listdir(AGENTS)), sorted([n + ".md" for _, _, n in VARIANTS] + ["variants.json"]))
        self.assertNotIn("f8-reviewer", {b for b, _, _ in VARIANTS})
        for base, effort, name in VARIANTS:
            self.assertEqual(read(AGENTS, name + ".md"), render(base, effort, name), f"{name}: run this file with --write")
        self.assertEqual(json.loads(read(AGENTS, "variants.json")), recorded())

    def test_the_cli_reads_variants_json(self):
        """status-line finds no stale base when the live files are the bases, and names the one that changed."""
        with tempfile.TemporaryDirectory() as d:
            live = os.path.join(d, "agents")
            os.mkdir(live)
            for base in recorded()["bases"]:
                with open(os.path.join(live, base + ".md"), "w", encoding="utf-8", newline="") as f:
                    f.write(read(BASES, f"agent-{base}.md"))

            def stale():
                r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "f8_route.py"), "status-line", "--json",
                                    "--variants", os.path.join(AGENTS, "variants.json")], capture_output=True, text=True, check=True,
                                   env={**os.environ, "F8_AGENTS_DIR": live, "F8_LEDGER_DIR": d, "F8_STATE_DIR": d, "HOME": d})
                return json.loads(r.stdout)["stale_bases"]
            self.assertEqual(stale(), [])
            with open(os.path.join(live, "f8-scout.md"), "a", encoding="utf-8") as f:
                f.write("x\n")
            self.assertEqual(stale(), ["f8-scout"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        write()
    else:
        unittest.main()
