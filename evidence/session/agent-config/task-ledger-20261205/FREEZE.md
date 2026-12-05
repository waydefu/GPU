# 任務帳本 v1：定義與驗收門檻（2026-12-05 凍結）

- 依據：[`VISION.md`](../../../../VISION.md) 原則 1、5、6；盤點見 [`../ledger-inventory-20261205/INVENTORY.md`](../ledger-inventory-20261205/INVENTORY.md)。使用者 2026-12-05 核准定義，範圍只含 Claude Code。
- 本檔在抽樣、人工標記與擷取程式實跑**之前**提交。之後不改；要改就另開新版並重跑，舊結果保留。
- 寫本檔時只看過彙總計數（回合數、標記覆蓋率），沒看過任何切段結果。

## 定義

**回合**：`turnOrigin == "human"` 的使用者訊息，到下一則這種訊息之前。其他來源（背景通知、子代理回報、自動續跑）併入前一個人類回合。子代理的用量依 `meta.json` 的 `toolUseId` 歸到派出它的回合。

**交付事件**（看 Bash 指令的每個片段開頭，先去掉 heredoc 內文；指令的工具結果出錯就不算；`--dry-run`／`-n` 不算）：

| 事件 | 判定 |
|---|---|
| `commit` | `git commit` |
| `push` | `git push` |
| `pr_opened` | `gh pr create` |
| `merged` | `gh pr merge` |
| `deployed` | Edit／Write 的路徑，或 `cp`／`mv`／`install`／`ln` 的最後一個參數，落在現役路徑 |

現役路徑：`/root/.claude/hooks/`、`/root/.claude/agents/`、`/root/.claude/skills/`、`/root/.claude/settings.json`、`/root/.claude/CLAUDE.md`、`/root/.local/bin/`、`/usr/local/bin/`、`/data/data/com.termux/files/usr/bin/`（`~/` 與 `$HOME/` 視為 `/root/`）。

**任務**：連續的回合。下列任一成立時，任務在**該回合結束後**關閉：
1. 回合內有 `merged` 或 `deployed`；
2. 會話結束；
3. 下一個回合的 `update_plan` 帶 `scope: "new_task"`。

與核准草案的差異：草案寫「沒有 PR 時以最後一次 commit 結束」。「最後一次」無法在不看後文的情況下判定，所以只有 commit 或 push 的任務改為在會話結束時關閉。這會把同一會話裡連續幾件只 commit 的工作併成一件，列為已知限制。

**任務類型**：`deliver`（有 push／pr_opened／merged／deployed）、`change`（有 Edit／Write／NotebookEdit 或 commit）、`investigate`（有工具呼叫）、`qa`（沒有工具呼叫）；取符合的第一個。

**結果欄位**：

| 欄位 | 定義 |
|---|---|
| `delivered` | 任務內最高的事件：`none` < `commit` < `push` < `pr_opened` < `merged` < `deployed` |
| `interventions` | 任務內的人類回合數 |
| `approval_only` | 其中「去掉空白後少於 20 字，且上一個回合最後一段助理文字以 `？` 或 `?` 結尾」的回合數 |
| `interrupted` | 含 `[Request interrupted by user` 的使用者訊息數 |
| `blocked` | `permissionDecision.decision == "reject"` 的數量 |
| `tool_errors` | `tool_result.is_error` 為真的數量 |
| `ended` | 最後一個回合：最後一則助理訊息 `stop_reason == "end_turn"` 為 `normal`；有中斷為 `interrupted`；其餘 `unfinished` |
| `ci_first_pass`、`reworked` | v1 不查 GitHub，一律 `null` |
| `one_shot` | 需要上面兩欄；任一為 `null` 時也是 `null` |

用量欄位：API 呼叫數、輸入／快取寫入／快取讀取／輸出 token、思考 token、工具呼叫數、子代理數、各模型與思考程度的呼叫數、起訖時間。同一 `message.id` 只算一次。量不到寫 `null`，不寫 0。

硬體資源與事前風險不在 v1。

## 驗收（門檻先定）

1. **單元測試**（合成會話檔）：每個事件、每條關閉規則、去重、子代理歸屬、`approval_only` 各至少一例。
2. **應紅對照**：
   - 兩件任務中間有 `merged`，程式必須切成兩件；把該規則拿掉後測試必須失敗。
   - heredoc 內文或 `echo` 裡出現 `gh pr merge` 字樣，不得算成交付。
   - 重複的 `message.id` 不得重複計量；拿掉去重後測試必須失敗。
3. **邊界對人工標記**：
   - 樣本：全部主會話（不含本會話 `fea5bfe8`）中人類回合數 ≥ 4 的，依會話 id 的 SHA-256 由小到大取，直到累計人類回合數 ≥ 150。
   - 標記：只看每個人類回合的時間與前 160 字，對第 2 個回合起逐一標「這裡開始另一件工作：是／否」。標記者是 Claude，在擷取程式對樣本實跑之前完成並提交。
   - 指標：以「是」為正類，程式的邊界對人工標記的 precision 與 recall。
   - **門檻：兩者都 ≥ 0.80 為 PASS**；任一低於為 FAIL。樣本裡人工標「是」少於 10 個則判 `INVALID`（資訊不足），不算 PASS 也不算 FAIL。
   - FAIL 時不調門檻、不改標記；照實記錄，另提 v2 定義。
4. 帳本內容含會話 id 與專案路徑，只留在手機本機；repo 只放程式、測試、標記（會話 id 前 8 碼＋回合序號＋是否）與彙總數字。
