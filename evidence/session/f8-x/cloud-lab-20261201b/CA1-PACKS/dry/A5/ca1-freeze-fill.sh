#!/bin/bash
# ca1-freeze-fill.sh <job dir> <template> — 把範本的 `INPUT_SHA256=<填入>  file` 以 job 內該檔的 sha256 取代，寫成 <job>/FREEZE.md。
# 其餘數值需由人先在範本確認。算完請把 FREEZE.md 的 sha256 記在 job 目錄之外。
J=$1; T=$2; cd "$J" || exit 2
python3 - "$T" <<'PY'
import hashlib, re, sys
t = open(sys.argv[1]).read()
def h(m):
    f = m.group(1); return "INPUT_SHA256=" + hashlib.sha256(open(f, "rb").read()).hexdigest() + "  " + f
t = re.sub(r"^INPUT_SHA256=<填入>  (\S+)$", h, t, flags=re.M)
open("FREEZE.md", "w").write(t)
PY
sha256sum FREEZE.md
