#!/bin/bash
# Judge of the daytime trial (../README.md). Reads the worktree in F8_JUDGE_WORKTREE; exit 0 only when every line is PASS.
export LC_ALL=C
cd "${F8_JUDGE_WORKTREE:?set F8_JUDGE_WORKTREE to the worktree to judge}" || exit 2
bad=0
check() {  # check <what> <command...>
  local what=$1
  shift
  if "$@" >/dev/null 2>&1; then echo "PASS $what"; else echo "FAIL $what"; bad=1; fi
}
registered() {
  python3 -c '
import json
rel = json.load(open("core-src/f8-tools/release.json"))
tools = next(a for a in rel["artefacts"] if a["id"] == "live-tools")
for name in ("f8-night-gate", "f8-night-next"):
    assert tools["files"]["~/.local/bin/" + name] == "core-src/f8-night/" + name'
}
listed() { grep -q '^| `../f8-night/f8-night-gate`、`../f8-night/f8-night-next` |' core-src/f8-tools/README.md; }
only_two_files() {
  test "$(git diff --name-only origin/main...HEAD | sort | tr '\n' ' ')" = "core-src/f8-tools/README.md core-src/f8-tools/release.json "
}
one_commit_a_step() {
  test "$(git log --no-merges --reverse --format='%(trailers:key=Night-Step,valueonly)' origin/main..HEAD | grep . | sort -u | tr '\n' ' ')" = "1 2 "
}
check "release.json lists both tools under live-tools" registered
check "the f8-tools README lists both tools" listed
check "only the two files of the order changed" only_two_files
check "step 1 and step 2 each have a commit" one_commit_a_step
check "nothing is left uncommitted" test -z "$(git status --porcelain)"
check "f8-deploy accepts the release file" python3 -B core-src/f8-tools/test_f8_deploy.py Deploy.test_16_the_real_release_file
exit "$bad"
