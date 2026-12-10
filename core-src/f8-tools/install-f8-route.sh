#!/usr/bin/env bash
# Install the f8-route CLI into a release directory (docs/F8-ROUTE-DESIGN-20261210.md sections 12 and 14.4).
#   install-f8-route.sh [--src DIR] [--commit SHA]
# Copies f8_route.py, f8_dispatch.py and f8_dispatch_params.json from DIR (default: scripts/ of this repository) into
#   $HOME/.local/share/f8-route/releases/<commit>/            (SHA256SUMS records the hashes)
# repoints $HOME/.local/share/f8-route/current at it with one rename, and links $HOME/.local/bin/f8-route to
# current/f8_route.py. The previous release directory stays, so rollback is `ln -sfn releases/<old> current` (or rename it
# over `current`); on a first install remove ~/.local/share/f8-route and the link: nothing was replaced.
# Deploying a live tool is the user's decision: run it only with approval. Tests run it against a temporary HOME.
set -euo pipefail
here=$(cd "$(dirname "$(realpath "$0")")" && pwd)
src=$here/../../scripts
commit=
while [ $# -gt 0 ]; do
  case "$1" in
    --src) src=$2; shift 2 ;;
    --commit) commit=$2; shift 2 ;;
    *) echo "install-f8-route: unknown argument $1" >&2; exit 2 ;;
  esac
done
src=$(cd "$src" && pwd)
[ -n "$commit" ] || commit=$(git -C "$src" rev-parse --short=12 HEAD 2>/dev/null) || { echo "install-f8-route: no --commit and no git" >&2; exit 2; }
case "$commit" in *[!0-9a-zA-Z._-]* | "") echo "install-f8-route: bad commit name" >&2; exit 2 ;; esac
files="f8_route.py f8_dispatch.py f8_dispatch_params.json"
for f in $files; do [ -f "$src/$f" ] || { echo "install-f8-route: missing $src/$f" >&2; exit 2; }; done
root=$HOME/.local/share/f8-route
rel=$root/releases/$commit
bin=$HOME/.local/bin/f8-route
if [ -e "$bin" ] && [ ! -L "$bin" ]; then echo "install-f8-route: $bin exists and is not a link; nothing replaced" >&2; exit 1; fi
if [ -e "$root/current" ] && [ ! -L "$root/current" ]; then echo "install-f8-route: $root/current is not a link; nothing replaced" >&2; exit 1; fi
mkdir -p "$root/releases" "$(dirname "$bin")"
tmp=$(mktemp -d "$root/releases/.stage.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
for f in $files; do install -m 0644 "$src/$f" "$tmp/$f"; done
chmod 0755 "$tmp/f8_route.py"
(cd "$tmp" && sha256sum $files >SHA256SUMS)
python3 -I "$tmp/f8_route.py" --list >/dev/null   # the staged copy must at least run
rm -rf "$rel.old"
[ ! -e "$rel" ] || mv "$rel" "$rel.old"
mv "$tmp" "$rel"
trap - EXIT
rm -rf "$rel.old"
ln -sfn "releases/$commit" "$root/current.new"
mv -T "$root/current.new" "$root/current"            # the one rename that switches releases
ln -sfn "$root/current/f8_route.py" "$bin"
echo "f8-route $commit installed: $root/current -> releases/$commit, $bin"
