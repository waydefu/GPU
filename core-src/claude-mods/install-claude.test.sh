#!/usr/bin/env bash
# Tests of install-claude.sh with the real `claude plugin` commands, in a temporary HOME and without the network: git is told to
# read waydefu/GPU from a local bare repository. Run on the device (CI has no Claude Code). Tests the committed HEAD.
set -euo pipefail
here=$(cd "$(dirname "$(realpath "$0")")" && pwd)
real=$(command -v claude) || { echo "SKIP: no claude"; exit 0; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME=$tmp/home CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 GIT_TERMINAL_PROMPT=0
unset CLAUDE_CONFIG_DIR XDG_CONFIG_HOME XDG_STATE_HOME XDG_CACHE_HOME GIT_DIR GIT_WORK_TREE
mkdir -p "$HOME/.claude" "$tmp/bin"
src=$(cd "$here/../.." && pwd)
git clone -q --no-hardlinks "$src" "$tmp/src"
git -C "$tmp/src" remote remove origin
git clone -q --bare "$tmp/src" "$tmp/GPU.git"
git config --global user.name t
git config --global user.email t@example.invalid
git config --global protocol.file.allow always
for url in https://github.com/waydefu/GPU.git git@github.com:waydefu/GPU.git ssh://git@github.com/waydefu/GPU.git; do
  git config --global --add "url.file://$tmp/GPU.git.insteadOf" "$url"
done
# `claude` fails or kills its caller at the step named in $BREAK ("update", "install", "add"); every other call is the real one.
cat >"$tmp/bin/claude" <<EOF
#!/usr/bin/env bash
step=\$2; [ "\$step" != marketplace ] || step=\$3
if [ "\${BREAK:-}" = "\$step" ]; then
  if [ -n "\${BREAK_KILL:-}" ]; then "$real" "\$@"; kill -TERM \$PPID; exit 0; fi
  exit 1
fi
exec "$real" "\$@"
EOF
chmod +x "$tmp/bin/claude"
export PATH=$tmp/bin:$PATH

n=0
ok() { n=$((n + 1)); echo "ok $n - $1"; }
no() { echo "FAIL - $1"; sed 's/^/  | /' "$tmp/out"; exit 1; }
run() { bash "$tmp/src/core-src/claude-mods/install-claude.sh" "$@" >"$tmp/out" 2>&1; }
commit() { git -C "$tmp/src" add -A && git -C "$tmp/src" commit -q --allow-empty -m "$1" && git -C "$tmp/src" rev-parse --short=12 HEAD; }
push() { git -C "$tmp/src" push -q "$tmp/GPU.git" HEAD:refs/heads/test; merged; }
merged() { git -C "$tmp/src" update-ref refs/remotes/origin/main HEAD; }
listed() { claude plugin list --json | python3 -c 'import json,sys;print(*[(p["version"], p["enabled"]) for p in json.load(sys.stdin) if p["id"]=="f8-route@waydefu-gpu"])'; }
state() {
  python3 - "$HOME/.claude" <<'PY'
import json, os, subprocess, sys
for f in ("settings.json", "plugins/known_marketplaces.json", "plugins/installed_plugins.json"):
    p = os.path.join(sys.argv[1], f)
    d = json.load(open(p)) if os.path.exists(p) else {}
    print(f, json.dumps({k: v for k, v in d.items() if v not in ({}, [])}, sort_keys=True))
m = os.path.join(sys.argv[1], "plugins/marketplaces/waydefu-gpu")
print(subprocess.run(["git", "-C", m, "rev-parse", "HEAD"], capture_output=True, text=True).stdout if os.path.isdir(m) else "no marketplace")
PY
}
unchanged() { [ "$(state)" = "$before" ] || { state >>"$tmp/out"; no "$1: the state changed"; }; ok "$1"; }

merged
printf '{"theme": "dark", "enabledPlugins": {"other@x": true}}\n' >"$HOME/.claude/settings.json"
before=$(state)

git -C "$tmp/src" commit -q --allow-empty -m unmerged
! run || no "RED an unmerged commit"
grep -q 'not in origin/main' "$tmp/out" || no "RED an unmerged commit: reason"
unchanged "RED an unmerged commit is refused"
git -C "$tmp/src" reset -q --hard HEAD~1

echo x >"$tmp/src/core-src/claude-mods/f8-route/stray.txt"
! run || no "RED a dirty source is refused"
grep -q 'uncommitted changes' "$tmp/out" || no "RED a dirty source is refused: reason"
rm "$tmp/src/core-src/claude-mods/f8-route/stray.txt"
unchanged "RED a dirty source is refused, nothing installed"

BREAK=install run && no "RED a first install that fails"
grep -q 'previous state is back' "$tmp/out" || no "RED a first install that fails: no restore"
unchanged "RED a first install that fails leaves nothing"

run || no "install"
first=$(git -C "$tmp/src" rev-parse --short=12 HEAD)
[ "$(listed)" = "('$first', True)" ] || no "install: $(listed)"
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));assert d["theme"]=="dark" and d["enabledPlugins"]["other@x"] is True' "$HOME/.claude/settings.json" || no "other settings"
ok "install at $first, enabled, other settings kept"

before=$(state)
run || no "install again"
unchanged "installing the same commit again changes nothing"

run --off || no "--off"
[ "$(listed)" = "('$first', False)" ] || no "--off: $(listed)"
run --off || no "--off twice"
run || no "install after --off"
[ "$(listed)" = "('$first', True)" ] || no "install after --off enables"
ok "--off, --off again, and install enables"

before=$(state)
echo >>"$tmp/src/core-src/claude-mods/f8-route/README.md"
second=$(commit second)
! run || no "RED a commit that is not on GitHub"
unchanged "RED a commit that is not on GitHub: the installed version stays"
push
BREAK=update run && no "RED an update that fails"
unchanged "RED an update that fails: the installed version stays"
if BREAK=update BREAK_KILL=1 run; then no "RED an update that is killed"; fi
unchanged "RED an update that is killed after the host did it: the previous version is back"

run || no "update"
[ "$(listed)" = "('$second', True)" ] || no "update: $(listed)"
ok "update to $second"
run --commit "$first" || no "roll back"
[ "$(listed)" = "('$first', True)" ] || no "roll back: $(listed)"
ok "roll back to $first"

before=$(state)
sed -i 's/^effort: .*/effort: low/' "$tmp/src/core-src/claude-mods/f8-route/agents/f8-scout-high.md"
commit broken >/dev/null
push
! run || no "RED a commit whose checks fail"
grep -q 'check failed, nothing installed' "$tmp/out" || no "RED a commit whose checks fail: reason"
unchanged "RED a commit whose checks fail is not installed"

cache=$HOME/.claude/plugins/cache/waydefu-gpu/f8-route/$first
echo '// edited' >>"$cache/hooks/register.ts"
! run --commit "$first" || no "RED a local edit"
grep -q 'changed on this machine' "$tmp/out" || no "RED a local edit: reason"
ok "RED an installed file edited by hand is reported"

known=$HOME/.claude/plugins/known_marketplaces.json
cp "$known" "$tmp/known"
python3 - "$known" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["waydefu-gpu"]["source"] = {"source": "directory", "path": "/elsewhere"}; json.dump(d, open(sys.argv[1], "w"))
PY
before=$(state)
for a in "--commit $first" --uninstall; do
  # shellcheck disable=SC2086
  ! run $a || no "RED a marketplace of that name from elsewhere ($a)"
  grep -q 'from another source' "$tmp/out" || no "RED a marketplace of that name from elsewhere ($a): reason"
done
unchanged "RED a marketplace of that name from elsewhere is left alone"
cp "$tmp/known" "$known"
inst=$HOME/.claude/plugins/installed_plugins.json
cp "$inst" "$tmp/inst"
python3 - "$inst" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["plugins"]["second@waydefu-gpu"] = d["plugins"]["f8-route@waydefu-gpu"]; json.dump(d, open(sys.argv[1], "w"))
PY
run --uninstall || no "uninstall beside another plugin"
grep -q 'the marketplace stays: second@waydefu-gpu' "$tmp/out" || no "uninstall beside another plugin: reason"
[ -z "$(listed)" ] && [ -d "$HOME/.claude/plugins/marketplaces/waydefu-gpu" ] || no "uninstall beside another plugin: state"
! run --commit "$first" || no "RED a first install over a marketplace another plugin uses"
grep -q 'would be removed with it' "$tmp/out" || no "RED a first install over a marketplace another plugin uses: reason"
python3 - "$inst" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); del d["plugins"]["second@waydefu-gpu"]; json.dump(d, open(sys.argv[1], "w"))
PY
ok "RED another plugin of the marketplace is not removed with it"

run --uninstall || no "uninstall"
[ -z "$(listed)" ] || no "uninstall: $(listed)"
run --uninstall || no "uninstall twice"
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));assert d["theme"]=="dark" and d["enabledPlugins"]=={"other@x":True} and not d.get("extraKnownMarketplaces")' "$HOME/.claude/settings.json" || no "uninstall: settings"
ok "uninstall, twice, other settings kept"
run --commit "$first" || no "install over an edited copy in the cache"
grep -q edited "$cache/hooks/register.ts" && no "the edited copy came back"
ok "a stale copy in the cache is not reused"
echo "all $n passed"
