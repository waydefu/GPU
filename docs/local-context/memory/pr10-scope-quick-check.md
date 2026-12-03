---
name: pr10-scope-quick-check
description: "2026-09-21 對 PR #10 做過唯讀檔案清單核對的結果，含一個 Q8 灰區檔案"
metadata: 
  node_type: memory
  type: project
  originSessionId: 4cc2d482-2352-4105-bff5-67aee20e6104
  modified: 2026-09-21T05:33:49.953Z
---

2026-09-21 用 `gh api --paginate repos/waydefu/GPU/pulls/10/files` 對 PR #10 做過**唯讀**核對
（沒有 fetch / checkout / merge）：

```
state = OPEN（尚未 merge）   HEAD = 697e16f3...   121 檔  +25,312 / −53
副檔名 = 66 md / 46 txt / 7 json / 2 jsonl   —— 全文字，無 binary、APK、.so、憑證
117 added · 4 modified · 0 deleted   —— 96 檔集中在 evidence/session/gate-a-a1/
```

方向與 V2.2 的 `SCOPE_CLEAN_DOCS_EVIDENCE` 一致。
**這不是正式的 `V2-P001`**——正式版要產出 `changed-files.tsv` / `classification.json` /
`answers.json` / `verdict.txt` / `sha256sums.txt` 等結構化 artifact。

**唯一灰區（Q8）**：4 個 modified 檔中有一個落在 evidence 樹內——

```
modified  +26 −19  evidence/session/gate-a-a1/p2-r7-design/WAYDEFU-GPU-PR-MAP-20260916.md
```

§4.5 的 Q8 定義是「既有 frozen 路徑被修改或刪除」，觸發即 `SCOPE_EVIDENCE_OVERWRITE` → STOP。
有 19 行被刪。若認定 `p2-r7-design/` 屬 design 文件而非 attempt evidence 則無妨，
但這是唯一需要在 `answers.json` 明確表態的一項。另三個 modified 是
`AGENTS.md` / `HANDOFF.md` / `TEST-MATRIX.md`，屬 repo 根層文件。

**Why:** 省下重跑一次 GitHub API 盤點；也標出正式稽核唯一會卡住的地方。

**How to apply:** 要做正式 `V2-P001` 時直接從這裡接手，重點放在那一個 evidence 檔的 Q8 表態。
注意 **Q7（source mutation）在這個 repo 結構上不會成立**——產品原始碼不在 `waydefu/GPU`，
而在 fork `waydefu/termux-x11`（本機 `src/upstream` 及其 18 個 worktree）。
相關：[[master-plan-v22-supersedes-v21]]
