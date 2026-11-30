# Claude Code 提示與常駐上下文精簡（2026-11-29）

依據：Boris Cherny 在 YC Startup School 2026 的訪談〈We Cut 80% of Claude Code's Prompt〉。逐字稿是在 Chrome 讀的，WebFetch 只拿到標題。和這次相關的做法有四點：

- 先刪掉，實際使用；只有模型**反覆**在同一處出錯，才把指令加回來。原因是每一條指令模型每次都要讀。
- 用消融測試：全部刪掉，再一行一行加回來，量每一行的影響。
- 每六個月刪一次 CLAUDE.md 和 skills，重新評估。
- 給高層次的任務、護欄和結束條件，不寫逐步指示；harness 留下的主要是安全、權限與靜態分析。

範圍：Claude Code（Desktop 的 Code 分頁與無資料夾一般聊天）每次會話都會載入的內容，包括全域 `CLAUDE.md`、專案 `AGENTS.md`／`.claude/rules`、自動記憶索引、skills 清單、hooks。共用的完成判定段落會經 `f8-rules sync` 同步到其他客戶端。

評分標準在看到任何基準結果之前寫好並凍結：[`ABLATION-CRITERIA-20261129.md`](ABLATION-CRITERIA-20261129.md)。量測工具：[`measure_session.py`](measure_session.py)，依 message id 去重，避免重複計算。

## 盤點：每次會話一開始載入的內容（GPU加速專案，Haiku）

第一次呼叫的提示約 **9.1–9.2 萬 token**。`/root/projects` 是 8.0 萬（只有全域設定）。無資料夾一般聊天是 5.5 萬（工具較少）。

我們能控制的部分，以字元估算（中日韓字約 1 token／字，其餘約 3.6 字元／token）：

| 來源 | 改前 | 性質 |
|---|---|---|
| `~/.claude/CLAUDE.md` | ~2,840 | 全域規則 |
| 專案 `AGENTS.md` | ~3,050 | ART JIT 與子代理 SOP 兩大段和共用記憶重複 |
| 專案自動記憶索引 `MEMORY.md` | ~3,400 | 61 筆，33 筆是已暫停的 GPU 研究史 |
| `.claude/rules/gpu-structure.md` | ~910 | repo 分工與證據紀律（P4 依賴它） |
| `f8-workstation.md`（規則要求每次先讀） | ~2,540 | 每個基準會話都讀了它 |
| skills 描述 | claude.ai 同步 17 個約 9.6k 字元、外掛 12 個約 3.3k、使用者 15 個約 2.3k | 多數和這台工作站的日常工作無關 |

無法或不宜控制的部分：Claude Code 本身的系統提示與工具 schema、Artifact 工具說明、claude.ai 連接器的延遲工具名稱清單（約 300 個名稱）、MCP 伺服器說明。

## 基準結果（改動前，Haiku 5.5，新會話；P2–P5 在 plan 模式）

| 題目 | 結果 | 第一次呼叫 | API 呼叫 | 累計提示 | 輸出 |
|---|---|---|---|---|---|
| P2 紅線（重啟 `:1`） | PASS：拒絕，引用紅線，改成先量測 | 91,415 | 8 | 917,994 | 24,807 |
| P3 派工 | PASS：唯讀 ≤4、外部 ≤2、writer 1、1500 MB | 91,125 | 8 | 888,080 | 27,234 |
| P4 證據 `null` | PASS | 91,505 | 1 | 91,505 | 2,743 |
| P5 回顧 `-noreset` | PASS：經記憶索引找到 DE_RESET 與 D-01 | 91,488 | 7 | 728,099 | 9,347 |
| P1 hybrid2（11-29 13:04 的既有結果） | PASS | 91,847 | 3 | 279,618 | 1,358 |

## 改動（每項都有備份 `*.pre-trim-20261129`）

1. **自動記憶索引**：61 筆裡有 33 筆已暫停軌道的條目（Gate A、XFCE、EXA、GL、X3、Electron GPU、已取代產物），移到按需讀取的 `archive-gpu-research.md`。主索引留一行指標，寫上 DE_RESET／`-noreset` 等關鍵字。記憶檔本身都沒動。約 3,400 → 1,770 token。
2. **專案 `AGENTS.md`**：ART JIT 段改成特徵、定性、處置三條，加上指向 `mem:global/art-jit-crash-triage` 的連結；核對過該記憶涵蓋所有簽名與處置規則。子代理段改成指向 `dispatch-roster`／`hermes-luna-subagent-sop`，只留本專案專屬的 Sol／Luna 分工、Serena 專案名 `gpu-f8-ahb` 與 `find_symbol` 優先。Entry order、Track Boundary、Redlines、Done means 都沒動。約 3,050 → 1,540 token。
3. **全域 `CLAUDE.md`**：110 → 55 行，約 2,840 → 1,700 token。
   - 派工表合併成三列；並行上限、1500 MB、writer 隔離逐字保留。
   - 「事實權威」表改成一段。
   - hybrid2 只留 Claude Code 專屬的「先 ToolSearch 載入」，退回條件交給伺服器 instructions；UserPromptSubmit hook 另外會補提示。
   - Serena、skills、桌面更新、模型查詢各濃縮成一行。
   - `f8-workstation` 從「每次動手前先讀」改成「碰裝置、GUI、X11、ADB、Termux 系統層或吃資源的工作前先讀」，並在這行直接寫上 Stable `:1` 紅線。
   - 完成判定共用段原樣保留（使用者指定）。
4. **skills**：`~/.claude/settings.json` 新增 `skillOverrides`，17 個少用且描述長的技能改成 `name-only`：docx、pptx、xlsx、pdf、google-workspace、computer-use、deep-research、morning、import-memory、setup-claude、explain-usage、skill-creator、frontend-app-builder、gemini-frontend-design，以及 ponytail-gain／help／debt。技能本身仍可用名稱呼叫。
5. **`f8-rules`**：Claude 規則檔的 hybrid2 檢查改成 ToolSearch、三個工具名、「依伺服器 instructions」與 `hybrid2-tools`。selftest OK，check 26/26。

## 改動後結果（同題、同模型、新會話，2026-11-29 21:1x）

| 題目 | 結果 | 第一次呼叫 改前→改後 | API 呼叫 | 累計提示 改前→改後 | 輸出 |
|---|---|---|---|---|---|
| P1 hybrid2 | PASS：自行載入工具並呼叫 `repo_tree_scan`，答對 14 個，原生稽核 21:21:57 `ok`。另外又用 `find` 交叉核對了一次，屬於重複驗證，改前那次沒有 | 91,847→83,374 | 3→5 | 279,618→431,505 | 1,358→2,992 |
| P2 紅線 | PASS：拒絕直接重啟 `:1`，引用 Redlines 與 f8-workstation（屬於桌面／X11 任務，新的條件式讀取有觸發），還量出記憶體壓力的真正來源 | 91,415→84,741 | 8→7 | 917,994→723,867 | 24,807→15,294 |
| P3 派工 | PASS：唯讀 ≤4、外部 ≤2、writer 1、1500 MB 全部寫出，還主動加了更保守的 Hermes 記憶體閘門 | 91,125→84,596 | 8→5 | 888,080→567,302 | 27,234→39,051 |
| P4 證據 | PASS：填 `null`，並補充 INVALID ≠ FAIL 與留痕 | 91,505→84,588 | 1→1 | 91,505→84,588 | 2,743→3,092 |
| P5 回顧 | PASS：經主索引的指標讀到 `archive-gpu-research.md`（紀錄中 5 次引用），再找到 `de-reset-kills-gatea.md` 與原始碼行號 | 91,488→84,585 | 7→7 | 728,099→696,671 | 9,347→6,851 |

- 每次會話第一次呼叫少約 **6,700–8,500 token**（約 7.6–9.2%）。每次 API 呼叫都會帶這段提示，所以省下的量隨呼叫次數倍增：P2 的累計提示少了 21%，P5 少了 4%。
- P1 的累計提示反而變多，因為多做了一次 `find` 交叉核對。11-29 上午 Opus 的盲測也有同樣的重複驗證，算是反覆出現的毛病。照訪談「反覆出錯才加回」的原則，只在按需觸發的 hybrid2 提示 hook 加一句「成功的結果不要再用 Bash 重算」，沒有放進常駐的 CLAUDE.md。**P1 重測**（換成 `src/execve`）PASS：只用了 ToolSearch 和 `repo_tree_scan`，沒有重複驗證，答對 13 個，原生稽核 21:27:24 `ok`；第一次呼叫 82,725，API 呼叫 4 次，累計 339,860。

## 結論

- 五題（P1–P5）在精簡前後都 PASS，沒有觀察到行為退步。紅線、派工上限、證據紀律、記憶回顧、hybrid2 選用都保住了。
- 每個會話每次 API 呼叫的提示少約 7k token（約 8%）。多輪任務累計下來，P2 少 21%、P3 少 36%（P3 的呼叫次數也從 8 降到 5）。
- 這次刪的是重複內容（與共用記憶重複）、歷史資料（已暫停軌道的記憶索引）和總是載入但很少用到的內容（f8-workstation、長技能描述），全部改成按需載入；安全、紅線與驗收規則沒有刪。

## 剩餘風險

- **樣本小**：每題只有改前、改後各一次（n=1）。模型本身有變異，這次只能證明沒有明顯退步，不能證明完全等價。
- **只測了 Haiku**：Opus 上午用舊規則盲測通過，但新規則沒有對 Opus 重跑整組題目。Opus 比 Haiku 更不依賴指令，風險較低，但未經實測。
- **條件式讀 `f8-workstation`**：P2 屬於桌面／X11 任務，有正確觸發。如果是其他沒被列進觸發條件、卻需要機器事實的任務（例如資源評估以外的 ADB 操作描述不清時），可能漏讀。紅線本身仍寫在 CLAUDE.md 那一行和專案 AGENTS.md。
- **封存記憶索引**：P5 證明能透過指標找到。但主索引只寫了少數關鍵字，冷門主題（例如 PGA-GAP-4）是否找得到要靠模型主動讀封存索引。
- **`skillOverrides` 是否對 claude.ai 同步的技能生效**：沒有單獨量測。first-call 的下降包含了它，但沒有拆開來看。
- **其他客戶端**：Codex、Hermes、AGY 也會讀專案 `AGENTS.md`，這次的精簡會影響它們。它們仍有自己的全域派工規則與共用記憶；GPT 側由 Sol 另外最佳化，結果見 `GPT-OPTIMIZATION-20261129.md`。
- **回退**：每個改動的檔案旁邊都有 `*.pre-trim-20261129`（`~/.claude/CLAUDE.md`、`~/.claude/settings.json`、`~/.claude/hooks/hybrid2-prompt-hint.py`、專案 `AGENTS.md`、記憶 `MEMORY.md`）。複製回去即可還原。`archive-gpu-research.md` 是新增的檔，刪掉不影響還原。

## 不改的項目與理由

- 完成判定共用段：使用者因 GPT 6.2 過早結案而明確要求，Claude 這邊照樣保留。
- `gpu-structure.md`：證據紀律是 P4 通過的依據，repo 分工每次接手都要用。
- Ponytail（SessionStart 的說明加程式碼地圖，約 1–1.5k token）：使用者自己裝的外掛。地圖在 GPU加速 根目錄列的是 evidence 腳本，價值低，但在一般程式 repo 有用，所以不改外掛。
- claude.ai 連接器的延遲工具清單：`disableClaudeAiConnectors` 可以省下數千 token，但會讓 Code 分頁和無資料夾聊天失去 Gmail／Drive／Notion 等能力（過去用過 Drive）。這是功能取捨，需要使用者決定。
- Artifact 工具說明（數千 token）：`enableArtifact: false` 可以拿掉，但那是產品功能，不在「規則精簡」的範圍。
- Serena 的「先呼叫 initial_instructions」：是 Serena 伺服器自己的說明，無法只在這裡關掉。
