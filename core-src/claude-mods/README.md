# Claude Code mods

Plugins made of function hooks, installed from this repository (marketplace file:
[`.claude-plugin/marketplace.json`](../../.claude-plugin/marketplace.json)). One so far:

| Plugin | What it does |
|---|---|
| [`f8-route`](f8-route/README.md) | Applies `f8-route decide` (model, effort, skills line, caps) to every agent at the moment it is spawned |

Design: [`docs/F8-ROUTE-DESIGN-20261210.md`](../../docs/F8-ROUTE-DESIGN-20261210.md). The decisions are made by the CLI
(`scripts/f8_route.py`, installed by `core-src/f8-tools/install-f8-route.sh`); the mod only applies them.

## Install, update, roll back, turn off

Deploying is the user's decision. Install the CLI first. The commit must be merged into `main`, and the checkout clean.
The installer refuses, and changes nothing, when a marketplace named `waydefu-gpu` from another source is there. While
another plugin from this marketplace is installed, `--uninstall` removes only f8-route and keeps the marketplace.

```bash
bash core-src/claude-mods/install-claude.sh                  # install or update to HEAD, and enable
bash core-src/claude-mods/install-claude.sh --commit <sha>   # roll back (the installer prints the previous commit)
bash core-src/claude-mods/install-claude.sh --off            # turn it off in one step; --on turns it on again
bash core-src/claude-mods/install-claude.sh --uninstall
```

All of them act on sessions opened afterwards. In a terminal session `/reload-plugins` applies them at once; whether an open
desktop session picks them up is not known (probe P8). With the mod off, the line `F8-ROUTE on` is missing from the system
prompt and the model asks the CLI itself (`f8-route <kind>`).

The installer exports the commit, runs the static test, `claude plugin validate` and `claude plugin test` on the export,
installs the plugin from `waydefu/GPU` at that full SHA, and compares the installed files with the export. A failure or an
interrupt at any point puts the previous state back.

## Tests

| Command | Where | What |
|---|---|---|
| `python3 -B core-src/claude-mods/test_f8_route_mod_static.py` | CI and device | manifests, forbidden hooks, one expression that changes `prompt`, numbers equal the parameters, variants equal their bases |
| `f8-heavy claude plugin test core-src/claude-mods/f8-route` | device | the frozen tests of slice B |
| `claude plugin validate core-src/claude-mods/f8-route` | device | what the engine would refuse |
| `bash core-src/claude-mods/install-claude.test.sh` | device | the installer, in a temporary HOME and without the network; not inside `f8-heavy`, it queues its own steps |

When a base agent file in `docs/local-context/subagent/` changes, rebuild the variants:
`python3 core-src/claude-mods/test_f8_route_mod_static.py --write`.
