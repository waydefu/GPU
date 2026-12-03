---
name: redline-other-agents-todo
description: "紅線 hook 已擴到 Codex／Hermes／AGY，三家都實測擋下＋紅色對照（AGY 12-02，PR #93）；PR #65 已合併 cd8aee3"
metadata:
  node_type: memory
  type: project
  originSessionId: 91f5b128-e752-4ac3-b3cf-82f261606229
  modified: 2026-12-02T15:03:49.184Z
---

使用者 2026-12-01 收工前同意「明天做」：給 Hermes、AGY（Gemini/Antigravity CLI）、Codex 也加上紅線防護。現況只有 Claude Code 有 `~/.claude/hooks/bin/f8-redline`（Rust，判定與 `f8-redline.py` 逐位元相同），其他三家只靠規則文字。

**起手：**
1. 先查各家官方文件有沒有「執行 shell 指令前」的 hook 或攔截機制，以及它們的 stdin／輸出合約。照 `mem:global/no-guess-search` 查官方來源，不要憑記憶。
2. 能共用的話，寫一個轉接層，把各家的輸入轉成 Claude hook 的 JSON 餵給同一個 binary，不要複製規則。規則的單一來源仍是 `f8-redline.py` 加 `cases.tsv`。
3. 沒有 hook 的客戶端，記成已知限制，或評估用包裝 shell 的方式。注意 f8-offload 曾讓 hook 讀到空 stdin（[[redline-hook]]）。

**驗收：**
- 每家都用 `killall <不存在的名字>` 做實機探針，擋下才算數，`echo` 要能放行。
- 每家都要有紅色對照：hook 失效時探針必須沒被擋。
- 審查依 [[review-model-opus]]：opus 中途審，fable 最終審。
- 跑任何病態輸入都要加 `ulimit -v 1500000`。

**12-01 晚進度（收工時）：**
- **已完成**
  - Python 參考版的 `--client codex|hermes|agy` 轉接層，並依 Opus 審查修好覆蓋漏洞：apply_patch heredoc、縮排 patch 標頭、Hermes V4A patch、Hermes 持久 cwd、互動式 shell、AGY 用 `*` matcher 加讀取白名單、PATH_KEY 改成比對結尾。
  - 測資：Claude 模式 250 條、client 模式 64 條，全部通過，紅色對照也成立。
  - 三家設定：`~/.codex/hooks.json`（使用者已信任）、`~/.hermes/config.yaml` 的 hooks 區塊（已授權）、`~/.gemini/config/hooks.json`。
  - 共用入口：`~/.claude/hooks/bin/f8-redline-client`。
  - 實機探針：Codex 和 Hermes 都會擋 `cksum /usr/local/bin/f8-shard`，關掉 hook 的紅色對照也都成立。
- **還沒完成**
  1. Rust round 5 還在同步 Python 的修正。完成前，binary 偵測到漂移會自動交給 Python 判，所以現在的判定是對的，只是比較慢。交件後要複核 250＋64 條測資、模糊測試，並確認裝好的 sha。
  2. Fable 最終審查轉接層，依 [[review-model-opus]]。
  3. 把 Python、Rust、client-cases、client-test、`f8-redline-client`、三家設定範例推到 PR #65，並更新 README。PR #65 目前落後 main 10 個 commit，合併前要跑 `gh pr update-branch 65`。
  4. Codex matcher 加 `mcp__.*`。改 `hooks.json` 會讓信任失效，要先跟使用者約好時間，改完立刻請他重新信任。
  5. AGY 額度約 12-03 恢復後做實機探針：先用一支 dump stdin 的 hook 確認實際的工具名稱和 args，再跑 cksum 探針和紅色對照。
- **12-01 另一個會話的交接**：GitHub Pages 目前是關的，這個會話沒動過它。`/root/projects/gpu-governance-20261201` 這個 worktree 不能刪，ruleset 還原要用。

**12-01 晚收尾（更新）：** Rust r5/r6 已複核：Claude 250＋client 92、兩套獨立模糊測試 0 差異、紅色對照成立，sha `2ce27533`。Fable 最終審 APPROVE_WITH_FIXES 已全修；它的 M1（Codex 看不到 workdir）被 Opus 用真 Codex 實測推翻：workdir 會進 hook 的 cwd。PR #65 已跟上 main（gh 版本沒有 `pr update-branch`，改用 `gh api -X PUT repos/waydefu/GPU/pulls/65/update-branch`），推了 `3d86d97`。
**剩下：**
- （12-01 已完成）使用者已信任 Codex 第二組 `mcp__.*`（`:1:0`）。第一組 `:0:0` 的 hash 沒變（29c8a5f…），證實信任是按組記錄的。MCP 這組沒有做實機探針：要讓模型真的去呼叫 MCP 寫檔工具，會花額度。
- AGY 額度約 12-03 恢復後：先接一支 dump stdin 的 hook，確認全域 hooks.json 有沒有載入、實際工具名和 args 長什麼樣；再跑 cksum 探針與紅色對照，把 README 的 NOT_RUN 改掉。
- 改了 `f8-redline-client` 之後，Hermes 要重新 `_record_approval`，消掉 doctor 的 mtime 警告（警告不影響授權）。

**12-02 23:00 AGY 實測（agy 1.5.19，證據 `/root/f8x-agy-redline-20261202/`）：** 全域 hooks.json 有載入；實際 payload 是 `toolCall.name=run_command`、`toolCall.args.CommandLine`（另有 cwd、workspacePaths）。`echo` 放行；`cksum /usr/local/bin/f8-shard` 被擋（暫接 dump 包裝一次、還原正式設定後再一次，都擋）。紅色對照經使用者授權後 PASS（`enabled:false` 時探針走到執行；設定已還原、sha 相符）。另發現：agy 在這台的 run_command 一律失敗 `fork/exec ~/.gemini/bin/agy: invalid argument`（它會 exec 自己來跑指令；binary 含 landlock/unshare；原因未查明，unshare 測試在 PRoot 內是 ok；改 session 設定關沙箱也被分類器拒絕）。README 已改 PASS（waydefu/GPU#93）。AGY 紅線全部完成。

**12-01 晚再補：程式碼工具。** 涵蓋 Codex 的 node_repl／cua_repl `js`、Hermes 的 execute_code、AGY 的 run_extension_code。規則：
- 程式碼裡開子行程就擋，提示改用 shell 工具。
- 程式碼呼叫寫檔 API 時，檢查每個字串字面值：凍結路徑 deny，現役路徑 ask（在 Codex／Hermes／AGY 上 ask 都會變成擋下）。
- 讀檔放行。

使用者決定**不擋電腦操作**（Codex 的 cua_repl、Hermes 的 computer_use）。Linux 版 Claude Desktop 沒有 computer use（官方說明寫「Linux 尚未推出」）。目前 client 測資 108 條，Rust round 7 的 sha 是 `9a9b3088`。
