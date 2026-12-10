#!/usr/bin/env bash
# Install the f8-route mod into Claude Code, pinned to one commit (docs/F8-ROUTE-DESIGN-20261210.md, section 12, step 2).
#
#   core-src/claude-mods/install-claude.sh [--commit SHA]    install or update (default: HEAD of this checkout) and enable
#   core-src/claude-mods/install-claude.sh --off | --on      turn the mod off or on, in one step; nothing is removed
#   core-src/claude-mods/install-claude.sh --uninstall       remove the plugin and its marketplace entry
#
# The plugin is installed from waydefu/GPU at that full SHA, so the installed bytes are that commit, which must be on GitHub.
# Before anything is touched the same commit is exported from this checkout and tested; after it the installed files are
# compared with that export. A commit that is not in origin/main is refused. Any failure, or an interrupt, puts the previous state back. Uncommitted changes are refused.
# Deploying a live tool is the user's decision: run it only with approval. Tests run it against a temporary HOME.
set -euo pipefail

REPO=waydefu/GPU
MARKET=waydefu-gpu
PLUGIN=f8-route@$MARKET
SPARSE=".claude-plugin core-src/claude-mods"
CLAUDE_HOME=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
MARKET_DIR=$CLAUDE_HOME/plugins/marketplaces/$MARKET
here=$(cd "$(dirname "$(realpath "$0")")" && pwd)
top=$(cd "$here/../.." && pwd)
say() { printf '%s\n' "$*"; }
die() { printf 'install-claude: %s\n' "$*" >&2; exit 1; }

commit=HEAD mode=install
while [ $# -gt 0 ]; do
  case $1 in
    --commit) commit=${2:?--commit needs a value}; shift 2 ;;
    --off | --on | --uninstall) mode=${1#--}; shift ;;
    -h | --help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "install-claude: unknown option $1" >&2; exit 2 ;;
  esac
done
for tool in claude git python3; do command -v "$tool" >/dev/null || die "$tool not found"; done

# The installed version (its 12-character commit) and whether it is enabled: "<version> <0|1>", or nothing.
installed() {
  claude plugin list --json | python3 -I -c '
import json, sys
for p in json.load(sys.stdin):
    if p["id"] == sys.argv[1]:
        print(p["version"], int(p["enabled"]))' "$PLUGIN"
}

# The host keeps marketplaces by name. One of this name from elsewhere is not ours to replace or remove. Prints the other plugins
# installed from ours: removing the marketplace would silently uninstall them, so it is then kept.
check_market() {
  python3 -I - "$CLAUDE_HOME/plugins" "$MARKET" "$REPO" "$PLUGIN" <<'PY' || exit 1
import json, os, sys
plugins, market, repo, plugin = sys.argv[1:]
def load(name):
    try:
        with open(os.path.join(plugins, name), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
entry = load("known_marketplaces.json").get(market)
src = (entry or {}).get("source") or {}
if entry is not None and (src.get("source"), src.get("repo")) != ("github", repo):
    sys.exit(f"install-claude: a marketplace named {market} from another source is already there; nothing changed")
print(*sorted(p for p in load("installed_plugins.json").get("plugins", {}) if p.endswith("@" + market) and p != plugin))
PY
}

case $mode in
  off | on)
    was=$(installed)
    [ -n "$was" ] || die "$PLUGIN is not installed"
    if [ "$mode" = on ]; then want=1 verb=enable; else want=0 verb=disable; fi
    [ "${was#* }" = "$want" ] || claude plugin "$verb" "$PLUGIN" >/dev/null
    now=$(installed)
    [ "${now#* }" = "$want" ] || die "$PLUGIN did not change"
    say "$PLUGIN is $mode; sessions opened from now on follow it."
    exit 0 ;;
  uninstall)
    others=$(check_market)
    if [ -n "$(installed)" ]; then claude plugin uninstall "$PLUGIN" >/dev/null; fi
    if [ -n "$others" ]; then say "the marketplace stays: $others came from it"
    elif [ -d "$MARKET_DIR" ]; then claude plugin marketplace remove "$MARKET" >/dev/null; fi
    [ -z "$(installed)" ] || die "$PLUGIN is still installed"
    say "$PLUGIN is removed; sessions fall back to the f8-route command line."
    exit 0 ;;
esac

# 1. The source: clean, and one commit.
dirty=$(git -C "$top" status --porcelain -- .claude-plugin core-src/claude-mods) || die "git status failed in $top"
[ -z "$dirty" ] || die "uncommitted changes, nothing installed:"$'\n'"$dirty"
sha=$(git -C "$top" rev-parse -q --verify "$commit^{commit}") || die "no commit $commit in $top"
ver=${sha:0:12}
git -C "$top" merge-base --is-ancestor "$sha" refs/remotes/origin/main 2>/dev/null \
  || die "$ver is not in origin/main as last fetched; merge it (or run git fetch) first, nothing installed"
others=$(check_market)

tmp=$(mktemp -d)
is_touched= is_done=
# The entries of this plugin in Claude Code's three state files; other entries are never read back or written.
state() {
  python3 -I - "$1" "$tmp/state.json" "$CLAUDE_HOME" "$MARKET" "$PLUGIN" "${2:-}" <<'PY'
import json, os, sys
cmd, snap, home, market, plugin, ref = sys.argv[1:]
FILES = {"settings.json": (("extraKnownMarketplaces", market), ("enabledPlugins", plugin)),
         "plugins/known_marketplaces.json": ((None, market),), "plugins/installed_plugins.json": (("plugins", plugin),)}
saved = json.load(open(snap)) if cmd == "restore" else {}
for name, keys in FILES.items():
    path = os.path.realpath(os.path.join(home, name))
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = None
    if cmd == "save":
        for i, (top, key) in enumerate(keys):
            saved[f"{name}:{i}"] = ((data or {}).get(top) or {} if top else data or {}).get(key)
        continue
    if data is None or cmd == "pin" and name != "settings.json":
        continue
    before = json.dumps(data)
    for i, (top, key) in enumerate(keys):
        if cmd == "pin":
            if top == "extraKnownMarketplaces":
                data[top][key]["source"]["ref"] = ref
            continue
        old, at = saved[f"{name}:{i}"], (data.setdefault(top, {}) if top else data)
        if old is None:
            at.pop(key, None)
        else:
            at[key] = old
    if json.dumps(data) != before:
        with open(path + ".f8-route", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.chmod(path + ".f8-route", os.stat(path).st_mode & 0o777)
        os.replace(path + ".f8-route", path)
if cmd == "save":
    with open(snap, "w", encoding="utf-8") as f:
        json.dump(saved, f)
PY
}
finish() {
  rc=$?
  trap - EXIT
  trap '' INT TERM HUP        # the way back is not interrupted
  if [ -n "$is_touched" ] && [ -z "$is_done" ]; then
    if state restore && rm -rf "$MARKET_DIR" && { [ ! -d "$tmp/market" ] || cp -a "$tmp/market" "$MARKET_DIR"; }; then
      echo "install-claude: the previous state is back" >&2
    else
      echo "install-claude: RESTORE FAILED; the saved state is in $tmp" >&2
      exit 1
    fi
  fi
  rm -rf "$tmp"
  [ -z "$is_touched" ] || [ -n "$is_done" ] || [ "$rc" != 0 ] || rc=1
  exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

# 2. Export that commit and test it. Any failure stops here: nothing is installed.
mkdir "$tmp/stage"
git -C "$top" archive "$sha" .claude-plugin core-src/claude-mods docs/local-context/subagent scripts | tar -x -C "$tmp/stage" \
  || die "commit $ver does not hold the mod"
stage=$tmp/stage/core-src/claude-mods
heavy() { if command -v f8-heavy >/dev/null; then f8-heavy "$@"; else "$@"; fi; }
say "checking $ver ..."
check() { "$@" >"$tmp/log" 2>&1 || { tail -n 30 "$tmp/log" >&2; die "check failed, nothing installed: $*"; }; }
check python3 -B "$stage/test_f8_route_mod_static.py"
check claude plugin validate "$stage/f8-route"
check heavy claude plugin test "$stage/f8-route"

cache=$CLAUDE_HOME/plugins/cache/$MARKET/f8-route/$ver
same() { diff -rq --exclude=.in_use "$stage/f8-route" "$cache" >/dev/null 2>&1; }
was=$(installed)
# A first install replaces a marketplace directory that is there; an update moves its pin in place.
[ -n "$was" ] || [ ! -d "$MARKET_DIR" ] || [ -z "$others" ] \
  || die "$others came from $MARKET and would be removed with it; uninstall them first, nothing installed"
if [ "${was%% *}" = "$ver" ]; then
  same || die "$ver is installed but its files were changed on this machine ($cache); run --uninstall, then install again"
else
  # 3. Install. An installed plugin is updated in place, so that it is never missing: move the pin in the settings entry,
  # add the marketplace at that ref (the host refuses another ref while the old pin stands), then update.
  mkdir -p "$CLAUDE_HOME"
  state save
  if [ -d "$MARKET_DIR" ]; then cp -a "$MARKET_DIR" "$tmp/market"; fi
  is_touched=1
  # A copy of this version that an earlier run left in the cache and that is not this commit would be taken as it is.
  if [ -d "$cache" ] && ! same; then rm -rf "$cache"; fi
  if [ -n "$was" ]; then
    state pin "$sha"
  elif [ -d "$MARKET_DIR" ]; then
    claude plugin marketplace remove "$MARKET" >/dev/null
  fi
  # shellcheck disable=SC2086
  claude plugin marketplace add --sparse $SPARSE -- "$REPO#$sha" || die "cannot add $REPO at $ver (is the commit on GitHub?)"
  if [ -n "$was" ]; then claude plugin update "$PLUGIN" || die "plugin update failed"
  else claude plugin install "$PLUGIN" --scope user || die "plugin install failed"; fi
fi
now=$(installed)
if [ "${now#* }" = 0 ]; then claude plugin enable "$PLUGIN" >/dev/null || die "cannot enable $PLUGIN"; now=$(installed); fi

# 4. What is installed is that commit, byte for byte.
[ "$now" = "$ver 1" ] || die "installed state is '$now', expected '$ver 1'"
same || die "the installed files are not those of $ver"
is_done=1

say "installed $PLUGIN at $ver; sessions opened from now on load it."
[ -x "$HOME/.local/bin/f8-route" ] || say "warning: ~/.local/bin/f8-route is missing: the mod does nothing until core-src/f8-tools/install-f8-route.sh has run"
say "turn it off:  bash $here/install-claude.sh --off"
if [ -n "$was" ] && [ "${was%% *}" != "$ver" ]; then say "roll back:    bash $here/install-claude.sh --commit ${was%% *}"
else say "roll back:    bash $here/install-claude.sh --uninstall"; fi
