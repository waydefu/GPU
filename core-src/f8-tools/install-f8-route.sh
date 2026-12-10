#!/usr/bin/env bash
# Install the f8-route CLI into a release directory (docs/F8-ROUTE-DESIGN-20261210.md sections 12 and 14.4).
#   install-f8-route.sh [--src DIR] [--commit SHA] [--allow-dirty]
# Copies f8_route.py, f8_dispatch.py and f8_dispatch_params.json from DIR (default: scripts/ of this repository) into
#   $HOME/.local/share/f8-route/releases/<commit>/            (SHA256SUMS records the hashes)
# repoints $HOME/.local/share/f8-route/current at it with one rename, and links $HOME/.local/bin/f8-route to
# current/f8_route.py. The previous release directory stays, so rollback is `ln -sfn releases/<old> current` (or rename it
# over `current`); on a first install remove ~/.local/share/f8-route and the link: nothing was replaced.
# An installed release directory is never moved or changed, so `current` cannot dangle: the same files under the same name are
# kept, other files under that name go to <commit>-r2 (-r3, ...). Uncommitted changes to the three files are refused, because
# the release would carry the name of a commit it does not match; --allow-dirty installs them as <commit>-dirty.
# Deploying a live tool is the user's decision: run it only with approval. Tests run it against a temporary HOME.
set -euo pipefail
here=$(cd "$(dirname "$(realpath "$0")")" && pwd)
src=$here/../../scripts
commit=
allow_dirty=
while [ $# -gt 0 ]; do
  case "$1" in
    --src) src=$2; shift 2 ;;
    --commit) commit=$2; shift 2 ;;
    --allow-dirty) allow_dirty=1; shift ;;
    *) echo "install-f8-route: unknown argument $1" >&2; exit 2 ;;
  esac
done
src=$(cd "$src" && pwd)
[ -n "$commit" ] || commit=$(git -C "$src" rev-parse --short=12 HEAD 2>/dev/null) || { echo "install-f8-route: no --commit and no git" >&2; exit 2; }
case "$commit" in *[!0-9a-zA-Z._-]* | "") echo "install-f8-route: bad commit name" >&2; exit 2 ;; esac
files="f8_route.py f8_dispatch.py f8_dispatch_params.json"
for f in $files; do [ -f "$src/$f" ] || { echo "install-f8-route: missing $src/$f" >&2; exit 2; }; done
if git -C "$src" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  dirty=$(cd "$src" && git status --porcelain --ignored -- $files) || { echo "install-f8-route: git status failed in $src" >&2; exit 1; }
  if [ -n "$dirty" ]; then
    [ -n "$allow_dirty" ] || { printf 'install-f8-route: uncommitted changes, nothing installed (--allow-dirty to install anyway):\n%s\n' "$dirty" >&2; exit 1; }
    commit=$commit-dirty
  fi
fi
root=$HOME/.local/share/f8-route
bin=$HOME/.local/bin/f8-route
target=$root/current/f8_route.py
if [ -L "$bin" ]; then [ "$(readlink "$bin")" = "$target" ] || { echo "install-f8-route: $bin links to $(readlink "$bin"), not to this tool; nothing replaced" >&2; exit 1; }
elif [ -e "$bin" ]; then echo "install-f8-route: $bin exists and is not a link; nothing replaced" >&2; exit 1; fi
if [ -L "$root/current" ]; then case "$(readlink "$root/current")" in releases/*) ;; *) echo "install-f8-route: $root/current links outside releases/; nothing replaced" >&2; exit 1 ;; esac
elif [ -e "$root/current" ]; then echo "install-f8-route: $root/current is not a link; nothing replaced" >&2; exit 1; fi
mkdir -p "$root/releases" "$(dirname "$bin")"
tmp=$(mktemp -d "$root/releases/.stage.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
for f in $files; do install -m 0644 "$src/$f" "$tmp/$f"; done
chmod 0755 "$tmp/f8_route.py"
(cd "$tmp" && sha256sum $files >SHA256SUMS)
python3 -I -B "$tmp/f8_route.py" --list >/dev/null   # the staged copy must at least run
chmod 0755 "$tmp"
same() { local f; for f in $files SHA256SUMS; do cmp -s "$tmp/$f" "$1/$f" || return 1; done; [ -x "$1/f8_route.py" ]; }
name=$commit
n=1
while [ -e "$root/releases/$name" ] && ! same "$root/releases/$name"; do n=$((n + 1)); name=$commit-r$n; done
[ -e "$root/releases/$name" ] || mv -T "$tmp" "$root/releases/$name"
ln -sfn "releases/$name" "$root/current.new"
mv -T "$root/current.new" "$root/current"            # the one rename that switches releases
[ -L "$bin" ] || ln -s "$target" "$bin"
echo "f8-route $name installed: $root/current -> releases/$name, $bin"
