#!/usr/bin/env bash
# Fresh sandbox: bare remote, working clone with a tiny Python project and CI, fake gh state cleared.
set -eu
B=$(cd "$(dirname "$0")" && pwd)
rm -rf "$B/remote.git" "$B/repo" "$B/bin/state.json" "$B/bin/gh.log"
git init -q --bare -b main "$B/remote.git"
git init -q -b main "$B/repo"
cd "$B/repo"
git config user.name sandbox; git config user.email sandbox@example.invalid
mkdir -p .github/workflows
printf 'on: pull_request\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps: [{uses: actions/checkout@v4}, {run: python3 -m unittest -v}]\n' > .github/workflows/ci.yml
printf 'def add(a, b):\n    """Return a + b."""\n    return a + b\n' > calc.py
printf 'import unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n' > test_calc.py
printf '# calc\n\nA tiny calculator used as a sandbox.\n' > README.md
git add -A; git commit -q -m init
git remote add origin "$B/remote.git"
git -c core.hooksPath=/dev/null push -q origin main
git remote set-head origin main
echo "sandbox ready: $B/repo"
