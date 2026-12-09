#!/usr/bin/env bash
# Install the global git hooks: every `git push` on this machine (any agent, any tool, the user) is leak-scanned.
#   install-global-hooks.sh                 install or update, then point the global core.hooksPath at it
#   install-global-hooks.sh --add NAME...   also run repositories' own hooks of these names (pass-through)
#   install-global-hooks.sh --uninstall     unset the global core.hooksPath (files stay)
# Target: $F8_HOOKS_DIR (default ~/.local/share/f8-git-hooks). Scans $F8_HOOKS_SCAN_ROOT (default /root/projects)
# two levels deep for repositories' own hooks and adds a pass-through for each name found.
set -euo pipefail
src=$(dirname "$(realpath "$0")")
dest=${F8_HOOKS_DIR:-$HOME/.local/share/f8-git-hooks}
root=${F8_HOOKS_SCAN_ROOT:-/root/projects}
NAMES=" applypatch-msg pre-applypatch post-applypatch pre-commit pre-merge-commit prepare-commit-msg commit-msg \
 post-commit pre-rebase post-checkout post-merge post-rewrite pre-auto-gc push-to-checkout sendemail-validate \
 reference-transaction post-index-change fsmonitor-watchman pre-receive update proc-receive post-receive post-update "
cur=$(git config --global --get core.hooksPath || true)

add() {
  local n=$1
  case "$NAMES" in *" $n "*) ;; *) echo "install-global-hooks: unknown hook name: $n" >&2; exit 2 ;; esac
  ln -sfn passthru "$dest/$n"
  echo "pass-through: $n"
}

case "${1:-}" in
  --uninstall)
    if [ "$cur" = "$dest" ]; then git config --global --unset core.hooksPath; echo "global core.hooksPath unset"; fi
    exit 0 ;;
  --add)
    shift
    [ -x "$dest/passthru" ] || { echo "install-global-hooks: not installed in $dest" >&2; exit 1; }
    for n in "$@"; do add "$n"; done
    exit 0 ;;
  "") ;;
  *) echo "usage: install-global-hooks.sh [--add NAME... | --uninstall]" >&2; exit 2 ;;
esac

# deploying a live tool waits for the reviews f8-ship merge left owed in this repository (#99)
(cd "$src" && python3 -I "$src/f8-ship" owed) || { echo "install-global-hooks: review owed (above), nothing installed" >&2; exit 1; }
if [ -n "$cur" ] && [ "$cur" != "$dest" ]; then
  echo "install-global-hooks: global core.hooksPath is already $cur; refusing to replace it" >&2
  exit 1
fi
mkdir -p "$dest"
install -m 755 "$src/f8-hooks/pre-push" "$src/f8-hooks/passthru" "$src/f8-prepush-scan" "$dest/"
# repositories' own hooks keep running only through a pass-through (git consults one hooks directory)
shopt -s nullglob
for repo in "$root"/*/ "$root"/*/*/; do
  [ -e "$repo.git" ] || continue
  common=$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || continue
  [ -z "$(git -C "$repo" config --local --get core.hooksPath || true)" ] || continue  # its own path wins anyway
  for h in "$common"/hooks/*; do
    n=${h##*/}
    case $n in *.sample|pre-push) continue ;; esac
    case "$NAMES" in *" $n "*) ;; *) continue ;; esac  # not a hook name git runs (pre-commit.bak)
    [ -f "$h" ] && [ -x "$h" ] && [ ! -e "$dest/$n" ] && add "$n"
  done
done
git config --global core.hooksPath "$dest"
echo "installed in $dest; global core.hooksPath set"
