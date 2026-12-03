---
name: hybrid2-readonly-first
description: 在 /root/projects 做唯讀查詢時先用 hybrid2（repo_tree_scan／repo_text_search／git_ro），失敗才改用其他工具，不重試。
metadata:
  node_type: memory
  type: feedback
  originSessionId: 0a83c2d5-201e-4b75-a5ba-a8d0416c5c38
  modified: 2026-11-29T05:02:57.071Z
---

在 /root/projects 底下做唯讀查詢（列檔案、數檔案、搜尋文字、唯讀 git）時，優先使用 hybrid2 的 `repo_tree_scan`、`repo_text_search`、`git_ro`，並使用絕對路徑。

**Why:** 使用者明確要求，並在 CLAUDE.md 的 Hybrid 2.0 段落中定義了這個順序。

**How to apply:** 這三個工具是延遲載入，要先用 ToolSearch 的 `select:` 一次載入。若回傳 `Policy refused` 或 `admission refused`，或任務需要寫入，就改用 Bash 等一般工具，且不要重試 hybrid2。路徑不在 /root/projects 底下、需要讀單一檔案內容、需要套用 .gitignore 時，也直接用一般工具。
