# 第一次 API 呼叫的輸入拆解（唯讀盤點，2026-12-05）
## 方法
- 第一筆 `api-request`：`shapeHash`→`api-request-shape`（system＋tools），`tail`→`api-request-blob`（messages）；實際 token＝同 `requestRef` 的第一筆 `assistant.usage`（input＋cache_creation＋cache_read）。
- 每類別只能量到字元（tools 用緊湊 JSON，其餘用文字；以標頭/標記切段）。token 為估算：在 7 個樣本上最小平方擬合 ascii≈2.74 字元/token、CJK≈0.59 字元/token（擬合與驗收用同一批資料，是估算不是量測）。
- 樣本主會話 M1 fea5(fable,本會話) M2 2a31(opus) M3 39bf(sonnet) M4 3a8a(opus)；M3/M4 mtime 相同，兩者都列。子代理 S1 general-purpose(sonnet,本代理) S2 f8-implementer(sonnet) S3 f8-reviewer(opus)。

## 主會話（估算 k token；實際值為量測）
| 類別 | M1 | M2 | M3 | M4 |
|---|---|---|---|---|
| 系統提示(內建，含其中 # Environment 之外) | 13.0 | 11.5 | 11.4 | 11.5 |
| 工具定義：內建 | 16.0 | 29.4 | 13.6 | 13.4 |
| 工具定義：MCP（已載入的） | 22.1 | 16.4 | 22.1 | 22.1 |
| 延遲工具「名稱清單」 | 4.7 | 8.2 | 6.9 | 6.9 |
| MCP 伺服器 instructions | 4.7 | 3.6 | 5.1 | 5.2 |
| 技能清單 | 7.6 | 10.3 | 8.3 | 8.1 |
| 子代理類型清單 | 2.3 | 2.3 | 2.3 | 2.3 |
| 全域 CLAUDE.md（含 RTK.md） | 5.6 | 4.2 | 5.2 | 5.2 |
| 專案 AGENTS.md／.claude/rules | 2.7／1.6 | 0／0 | 2.6／1.6 | 2.6／1.6 |
| 記憶 | 0 | 0 | 4.6 | 4.6 |
| hook 注入／輸出風格／環境 | 1.8／0.5／1.6 | 1.1／0.5／1.0 | 1.9／0.5／0.9 | 1.9／0.5／0.9 |
| 其他（wrapper、署名提醒、首則提示等） | 1.0 | 8.6 | 0.5 | 1.3 |
| 分類估算合計 | 85.3 | 97.1 | 87.5 | 88.1 |
| 實際輸入 token（量測） | 83.7 | 96.5 | 88.6 | 89.2 |
| 合計/實際 | 102% | 101% | 99% | 99% |
- M2 差異：內建工具多一個 Artifact 工具定義(36.9k 字元≈13k token)、首則使用者提示 17.2k 字元(計入「其他」)、無專案 AGENTS／rules（cwd 不同）。
- M1 已載入 MCP 工具 40 個(字元 60.6k)：Claude_Browser 20 個 23.0k、claude-artifacts 7 個 18.3k、context7 2 個 5.3k、visualize 2 個 4.1k、ccd_session 4 個 3.7k、ccd_turn 1 個 3.0k、Docs 連接器 3 個 1.9k、terminal 1 個 1.3k。延遲清單另有約 259 個 MCP 工具名＋內建延遲工具，只佔名稱(4.7k token)。
- MCP instructions（M1 字元）：claude-artifacts 3.4k、Figma 2.1k、Docs 1.9k、context7 1.8k、Drive 1.3k、claude-in-chrome 1.0k，其餘各 <0.5k（共 12 台）。技能清單 42 筆（M3 53 筆）。

## 子代理（同法；注意第一次呼叫）
| 類別 | S1 gp | S2 impl | S3 rev |
|---|---|---|---|
| 系統提示 | 1.2 | 1.4 | 1.3 |
| 工具定義：內建／MCP | 6.5／21.1 | 3.6／0 | 2.9／0 |
| 延遲工具名稱清單 | 4.8 | 0.1 | 0.1 |
| 技能清單 | 7.6 | 0 | 0 |
| 全域 CLAUDE.md／專案 AGENTS.md／rules | 5.6／2.7／1.6 | 5.6／2.7／1.6 | 5.6／2.6／1.6 |
| 記憶 | 0 | 0 | 4.9 |
| 環境／其他(任務提示、system-reminder、署名) | 1.2／3.6 | 1.3／3.5 | 0.6／2.8 |
| 估算合計／實際（量測） | 55.8／56.4 (99%) | 19.9／19.0 (105%) | 22.5／22.1 (102%) |
- 子代理系統提示只有約 1.2k token（主會話 11–13k）；沒有 hook、輸出風格、子代理清單、MCP instructions（這些之後以 delta attachment 在第 2 次呼叫補上，S1 的 mcp_instructions_delta 約 38.8k 字元，未量 token）。
- 與主會話重複：CLAUDE.md＋AGENTS＋rules（約 9.9k token，三個樣本一模一樣）、技能清單（general-purpose 全帶，約 7.6k）、延遲清單、全部已載入 MCP 工具定義（21k）。
- 子代理大小取決於 agent 型別的 tools 白名單：f8-implementer/reviewer 只有 6–8 個工具、不帶 MCP 與技能 → 19–22k；general-purpose（tools: *）→ 56k。你給的中位數 69.7k 與此一致方向，本取樣的 3 型別都低於它。

## 可調／不可調（只陳述事實；設定名稱出自 code.claude.com/docs 或本機 settings.json）
可調（依大小）：
1. 已載入的 MCP 工具定義 16–22k（主）／21k（gp 子代理）：Claude_Browser(桌面 app 內建瀏覽器)、claude-artifacts、context7、visualize 等；可從 app 連接器/MCP 開關或 `claude mcp remove`；`disableClaudeAiConnectors` 關 claude.ai 連接器（Calendar/Figma/Drive 等的 instructions＋延遲名稱清單）。
2. 技能清單 7.6–10.3k：本機 `skillOverrides` 已有 17 項標 name-only，但 M1 第一次呼叫的清單仍含這些技能的完整描述（如 docx 957 字元），該設定在此桌面 SDK 會話是否生效量不到原因；另有 `skillListingMaxDescChars`、`skillListingBudgetFraction`（官方設定索引）、`syncClaudeAiSkills:false`（不載入 claude.ai 帳號技能）。
3. 全域 CLAUDE.md＋專案 AGENTS＋rules＋記憶 9–14k，且每個子代理都再帶一份：全是使用者檔案，可縮檔。
4. 延遲工具名稱清單 4.7–8.2k、MCP instructions 3.6–5.2k：隨連接器/MCP 伺服器數量增減（M3/M4 比 M1 多 serena、easel 等）。
5. 子代理型別：自訂 agent 的 `tools` 白名單決定是否帶 MCP/技能；`enableArtifact:false` 可去掉 Artifact 工具（M2 約 13k）。
6. hook 注入（Ponytail 約 1.8k）、輸出風格 0.5k、`enabledPlugins`。
Claude Code 內建、動不了：系統提示約 11–13k 的主體、內建工具定義 13–16k（除 Artifact 外）、子代理類型清單 2.3k（內容隨自訂 agent 數量變）、環境/git 約 1–2k、system-reminder 包裝。

## 量不到／限制
- 各類別 token：量不到（紀錄只有每次呼叫的總 usage），只能用字元＋擬合估算；CJK 0.59 字元/token 偏低，可能含擬合吸收的誤差。合計/實際 99–105%，差距即未歸類＋估算誤差（5% 內）。
- 系統提示內「環境」段與內建段僅以標頭切分；Claude_Browser 等 MCP 伺服器名稱、MCP instructions 的 UUID 對應是依內容推斷。
- `*.prefix.json` 未使用（格式未確認）；skillOverrides 的值語意、是否於桌面 SDK 會話生效：官方頁只讀到索引，未驗證。
- 本取樣第一個子代理即本代理，M1 即派工會話；未涵蓋 resume 後的第一次呼叫。
