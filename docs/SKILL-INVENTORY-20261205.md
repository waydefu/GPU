# 技能盤點與收斂依據 — 2026-12-05

> 唯讀盤點的結果，**不授權任何刪除、安裝或搬移**。目的：把「全本機四個桌面客戶端讀同一份 agent-skills、按需載入、省額度」所需的依據寫下來，讓之後逐項決定。
> 量測不是 qualification，也不是證據判決；工具與規則寫在文末「方法」。

## 結論先看

- 盤點 **137 個技能名稱**（本機 134 個，另有 3 個只在 agent-skills 上游新增）。
- 近 30 天有被用到：**43 個**。用最多的是機器專屬那批（`termux-native-runner`、`claude-desktop-update`、`hermes-update`、`termux-proot-performance`）與 agent-skills 的 `ponytail` 系。
- 四家都沒用到、仍裝在某一家：**80 個**（Hermes 獨有 69 個，其中 23 個已在 `.archive`；其餘 11 個分散在 Claude／AGY／Codex）。
- 20 個技能名稱有多份副本，其中 5 個已漂移（內容不同）：4 個 portable 技能（`no-guess-search` 三份相同）與 `termux-native-runner`。
- **不能刪、要抄進 agent-skills 的**：機器專屬且有人用的那 11 個（見表 B）。
- 前一輪盤點曾誤判「portable 5 個沒人用」，補強量測後已更正：`verification-integrity`、`safe-git-ci-discipline`、`evidence-first-*` 在 Claude、Codex、AGY 都有紀錄。

### 欄位說明

- **近 30 天會話數 C/X/H/A**：Claude／Codex／Hermes／AGY 各有幾個會話載入過該技能（讀 `SKILL.md`、`Skill` 工具、`skill_view`、`read_file`）。`0` 表示四家都沒有紀錄。
- **建議**：`來源`＝agent-skills 為單一來源；`抄入`＝先抄進 agent-skills 再移除舊副本；`以上游為準`＝內容有重複，改以 agent-skills 版本為準；`候選移除`＝30 天零使用，待你確認；`不動`；`待決定`。

## 表 A：agent-skills 上游技能（單一來源）

本機 agent-skills checkout 停在 `b75d10b`（23 個），上游 `origin/main` 已多 15 個 commit 與 3 個技能。

| 技能 | 具體用途 | 現在在哪 | 近 30 天會話數 C/X/H/A | 建議 |
|---|---|---|---|---|
| `agent-router` | 開工前依任務挑 mode、workflow 與要載入的技能，避免重複載入。入口技能。 | agent-skills | 1/0/0/0 | 來源 |
| `design-and-plan` | 有重大設計決策或非小改動時，先把決策釐清並寫成計畫再動手。 | agent-skills | 0 | 來源 |
| `execute-plan` | 照已核准的計畫執行，維護有上限的進度台帳，並依風險決定代理分配。 | agent-skills | 0 | 來源 |
| `variant-analysis` | 根因確認後找同類缺陷；文字相同不算證據。 | agent-skills | 0 | 來源 |
| `safe-migration` | 做相容性不破壞的契約、schema、資料遷移，保留共存與回退。 | agent-skills | 0 | 來源 |
| `review-work` | 統籌一次「規格＋品質」審查，並評估審查者的回饋是否成立。 | agent-skills | 1/0/0/0 | 來源 |
| `ponytail` | 依 router 選的簡化等級寫最小改動（lite／full／ultra）。 | agent-skills | 0/1/15/2 | 來源 |
| `ponytail-review` | 審查一個改動：邏輯、安全、負載、測試、效能、每行是否必要。 | agent-skills | 2/1/0/2 | 來源 |
| `ponytail-audit` | 對整個 repo 做品質稽核：缺陷、安全、負載、無測試風險、可刪除項；一次性報告不改檔。 | agent-skills | 0 | 來源 |
| `ponytail-debt` | 列出所有 `shortcut:` 註解，當作技術債台帳；一次性報告。 | agent-skills | 0/1/0/0 | 來源 |
| `ponytail-gain` | 顯示 ponytail 實測省下的程式、成本、速度；一次性顯示。 | agent-skills | 0 | 來源 |
| `ponytail-help` | 說明各模式、正規技能與宿主可用功能。 | agent-skills | 0 | 來源 |
| `ponytail-band` | 宿主有提供時，回報本次會話用量指標（需授權）。 | agent-skills | 0 | 來源 |
| `repository-governance-bootstrap` | 為單人公開 GitHub repo 建立或稽核治理：架構索引、規則、CI、issue、label、安全設定。 | agent-skills | 0/0/0/2 | 來源 |
| `repository-agent-collaboration` | 多代理跨 worktree 協作：任務歸屬、交接、證據與整合，不依賴共享聊天或廠商記憶。 | agent-skills | 0 | 來源 |
| `markdown-governance` | 維護 Markdown 權威性、分層規則、索引、生命週期與上下文預算，避免重複指令。 | agent-skills | 0/0/0/1 | 來源 |
| `diagnose-session` | 在已授權下，用範圍受限的私有證據調查代理會話失敗原因。 | agent-skills | 0 | 來源 |
| `evaluate-skill` | 技能升級前測它的行為價值與回歸風險（凍結行為評測）。 | agent-skills | 0 | 來源 |
| `evidence-first-debugging` | 先取得可重現的證據、分類成因，再改程式；防止猜測式修補。 | GPU repo、agent-skills、AGY(~/.agents) | 0/1/0/0 | 來源；GPU repo 與 `~/.agents/skills` 兩份改以上游為準（前四個技能目前各份內容不同） |
| `evidence-first-gate-test-design` | 設計「假綠與假紅都會被擋下」的驗收關卡與負向對照；本專案 gate 判定的核心方法（13K，最大）。 | GPU repo、agent-skills、AGY(~/.agents) | 2/0/0/0 | 來源；GPU repo 與 `~/.agents/skills` 兩份改以上游為準（前四個技能目前各份內容不同） |
| `verification-integrity` | 宣稱通過前先證明綠燈真的跑在預期輸入上（防假綠、測試沒跑到目標）。 | GPU repo、agent-skills、AGY(~/.agents)、Hermes | 1/2/0/1 | 來源；GPU repo 與 `~/.agents/skills` 兩份改以上游為準（前四個技能目前各份內容不同） |
| `safe-git-ci-discipline` | 改 Git／CI 時不弱化關卡；綁定 HEAD 與權威來源，避免繞過檢查。 | GPU repo、agent-skills、AGY(~/.agents) | 0/1/0/1 | 來源；GPU repo 與 `~/.agents/skills` 兩份改以上游為準（前四個技能目前各份內容不同） |
| `no-guess-search` | 卡住一次後改查官方文件，不再猜 API、編譯旗標或錯誤原因。 | GPU repo、agent-skills、AGY(~/.agents) | 0 | 來源；GPU repo 與 `~/.agents/skills` 兩份改以上游為準（前四個技能目前各份內容不同） |
| `fiction-prose-craft` | 中文小說文筆：診斷公式化語言、建立作者語氣檔、審稿（agent-skills 新增，本機 checkout 尚未有）。 | agent-skills（本機 checkout 尚無） | 0 | 來源（領域技能，不預設載入） |
| `web-design-engineering` | 網頁視覺識別、排版、響應式與無障礙的設計與評審（agent-skills 新增，本機 checkout 尚未有）。 | agent-skills（本機 checkout 尚無） | 0 | 來源（領域技能，不預設載入） |
| `repository-scout` | 快速評估陌生外部 repo、追核心實作、判斷採用價值（agent-skills 新增，本機 checkout 尚未有）。 | agent-skills（本機 checkout 尚無） | 0 | 來源（領域技能，不預設載入） |

## 表 B：機器專屬技能（Claude、AGY、Hermes 各一份）

三份內容相同（`termux-native-runner` 例外：已漂移成 2 種）。AGY 的 `~/.gemini/config/skills` 與 Claude 是同一批。

| 技能 | 具體用途 | 現在在哪 | 近 30 天會話數 C/X/H/A | 建議 |
|---|---|---|---|---|
| `termux-native-runner` | 在 F8 Ultra 上用 Termux 原生服務（不在 PRoot tracer 下）啟動指令，讓背景任務正確連接。 | AGY、Claude、Hermes | 4/0/2/13 | 抄入 agent-skills；先解決版本差異 |
| `claude-desktop-update` | Claude 桌面版：模型缺失、更新、閃退、登入不持久時的處理流程（版本固定、單套件升級、旗標、重啟與驗證）。 | AGY、Claude | 6/0/1/4 | 抄入 agent-skills |
| `hermes-update` | Hermes 更新中斷、卡住、uv hardlink EPERM、桌面版建置欠缺時的處理與版本確認。 | AGY、Claude、Hermes | 4/0/0/3 | 抄入 agent-skills |
| `termux-proot-performance` | Termux 桌面程式卡頓時的診斷（tracer、I/O、記憶體）與處置。 | AGY、Claude、Hermes | 4/0/2/0 | 抄入 agent-skills |
| `patch-tool-discipline` | 使用模糊比對的 patch 工具改檔時的紀律（避免誤匹配、改錯位置）。 | AGY、Claude、Hermes | 0/0/5/0 | 抄入 agent-skills |
| `mcp-server-setup` | 為任一客戶端安裝並接線 MCP 伺服器。 | AGY、Claude、Hermes | 0/0/1/1 | 抄入 agent-skills |
| `resume-triage` | 沒有上下文就接手工作時的快速分流：先讀哪些檔、確認什麼。 | AGY、Claude、Hermes | 0/0/2/0 | 抄入 agent-skills |
| `serena-projects` | 設定 Serena 專案、記憶與索引。 | AGY、Claude、Hermes | 0/0/1/0 | 抄入 agent-skills |
| `native-crash-triage` | 原生程式崩潰卻沒有 tombstone 時，從 log 反推原因。 | AGY、Claude、Hermes | 0/0/1/0 | 抄入 agent-skills |
| `desktop-state-forensics` | 桌面狀態被還原、或 AI 編碼程式不吃記憶／規則時，查權威儲存、快取、專案綁定與實際生效的上下文。 | AGY、Claude、Hermes | 0/0/0/1 | 抄入 agent-skills |
| `linux-desktop-setup` | 設定 Linux 桌面工具與 GUI 自動化。 | AGY、Claude、Hermes | 0/0/0/1 | 抄入 agent-skills |
| `android-device-status` | 查 Android 電量、充電與旁路狀態。 | AGY、Claude、Hermes | 0 | 候選移除（30 天零使用） |
| `upstream-control-builds` | 透過 fork CI 建出經驗證的對照組二進位。 | AGY、Claude、Hermes | 0 | 候選移除（30 天零使用） |
| `frontend-app-builder` | 從零做新前端應用、儀表板、遊戲、視覺導向網站。 | AGY、Claude、Codex、Hermes | 0 | 候選移除（30 天零使用） |
| `gemini-frontend-design` | 依需求設計並做出精緻網站（版面、色彩、排版）。 | AGY、Claude、Codex、Hermes | 0 | 候選移除（30 天零使用） |

## 表 C：專案技能（不動）

| 技能 | 具體用途 | 現在在哪 | 近 30 天會話數 C/X/H/A | 建議 |
|---|---|---|---|---|
| `gate-a-r6-design-review` | （歷史，R6 已關閉）審 Gate A R6 的所有權測試，避免誤判結論。 | GPU repo | 1/0/0/0 | 不動（專案技能） |
| `gate-a-r6-present-retirement-implementation` | （歷史，R6 已關閉）在凍結契約下實作 R6 Present 退場。 | GPU repo | 1/0/0/0 | 不動（專案技能） |
| `gate-a-r6-runtime-qualification` | （歷史，R6 已關閉）驗收 R6 CI 產物、僅實驗環境安裝與裝置 cell，不得誤判 PASS。 | GPU repo | 1/0/0/0 | 不動（專案技能） |

## 表 D：Codex（ChatGPT 桌面版）內建技能

這 6 個在 `~/.codex/skills/.system`，由桌面版更新時裝回，不是自訂的。

| 技能 | 具體用途 | 現在在哪 | 近 30 天會話數 C/X/H/A | 建議 |
|---|---|---|---|---|
| `imagegen` | （Codex 內建）產生或編輯點陣圖：照片、插圖、材質、模型圖。 | Codex | 0 | 不動（內建） |
| `openai-docs` | （Codex 內建）OpenAI API 新手與 Codex 問答的文件查詢。 | Codex | 0 | 不動（內建） |
| `review-agent` | （Codex 內建）對指定改動做唯讀、缺陷優先的審查，回報所有可行動問題。 | Codex | 0 | 不動（內建） |
| `skill-creator` | （Codex 內建）建立或更新 Codex 技能。 | Codex | 0 | 不動（內建） |
| `skill-installer` | （Codex 內建）從清單或 GitHub 安裝 Codex 技能。 | Codex | 0 | 不動（內建） |
| `create-statusline` | （Codex 內建）為 Codex CLI 建立並啟用自訂 MCP 狀態列。 | Codex | 0 | 不動（內建） |

## 表 E：Hermes 獨有且近 30 天有用到（18 個）

通用技能，其他三家沒有。是否抄進 agent-skills 還是留在 Hermes，**待你決定**。

| 技能 | 具體用途 | 現在在哪 | 近 30 天會話數 C/X/H/A | 建議 |
|---|---|---|---|---|
| `google-workspace` | 用 gws CLI 或 Python 操作 Gmail、Calendar、Drive、Docs、Sheets。 | Hermes | 5/0/2/0 | 待決定（留 Hermes 或抄入） |
| `github` | 用 gh CLI 處理 PR、issue、review、repo 與驗證。 | Hermes | 0/0/6/0 | 待決定（留 Hermes 或抄入） |
| `hermes-agent` | 使用、設定、換主題、擴充與編排 Hermes Agent。 | Hermes | 0/0/6/0 | 待決定（留 Hermes 或抄入） |
| `computer-use` | 以背景優先方式操作桌面，有訊號才升級。 | Hermes | 3/0/2/0 | 待決定（留 Hermes 或抄入） |
| `systematic-debugging` | 四階段根因除錯：先理解 bug 再修。 | Hermes | 0/0/5/0 | 待決定（留 Hermes 或抄入） |
| `grounded-citations` | 答案與文件都要有可驗證的引用來源。 | Hermes | 0/0/4/0 | 待決定（留 Hermes 或抄入） |
| `blocked-page-recovery` | 抓取失敗（403／429、付費牆、WAF、機器人牆）時的繞行與復原流程。 | Hermes | 0/0/3/0 | 待決定（留 Hermes 或抄入） |
| `codex` | 把寫程式工作委派給 OpenAI Codex CLI。 | Hermes | 0/0/3/0 | 待決定（留 Hermes 或抄入） |
| `claude-code` | 把寫程式工作委派給 Claude Code CLI（功能、PR）。 | Hermes | 0/0/2/0 | 待決定（留 Hermes 或抄入） |
| `codex-quota-hybrid2` | 不佔用 Hybrid 2.0 租約的情況下查 Codex 額度。 | Hermes | 0/0/2/0 | 待決定（留 Hermes 或抄入） |
| `hermes-agent-skill-authoring` | 撰寫 repo 內的 SKILL.md：frontmatter 與結構。 | Hermes | 0/0/2/0 | 待決定（留 Hermes 或抄入） |
| `plan` | 把計畫寫成 markdown 存進 .hermes/plans/，不執行。 | Hermes | 0/0/2/0 | 待決定（留 Hermes 或抄入） |
| `test-driven-development` | 強制 RED-GREEN-REFACTOR，先寫測試再寫程式。 | Hermes | 0/0/2/0 | 待決定（留 Hermes 或抄入） |
| `codebase-inspection` | 用 pygount 盤點程式碼：行數、語言、比例。 | Hermes | 0/0/1/0 | 待決定（留 Hermes 或抄入） |
| `inspecting-hermes-desktop-dom` | 用 CDP 讀 Hermes 桌面版即時 DOM／CSS。 | Hermes | 0/0/1/0 | 待決定（留 Hermes 或抄入） |
| `pinned-fork-research` | 稽核 fork 差異：釘住版本並比對原始碼。 | Hermes | 0/0/1/0 | 待決定（留 Hermes 或抄入） |
| `requesting-code-review` | 提交前審查：安全掃描、品質關卡、自動修正。 | Hermes | 0/0/1/0 | 待決定（留 Hermes 或抄入） |
| `xlsx` | 建立、讀取、編輯 Excel .xlsx 與 CSV。 | Hermes | 0/0/1/0 | 待決定（留 Hermes 或抄入） |

## 表 F：Hermes 獨有、30 天零使用（69 個）

Hermes 內建的通用技能。Hermes 更新可能把檔案裝回來，所以移除要用 Hermes 自己的停用設定，不能只刪檔。

| 技能 | 具體用途 | 現在在哪 | 近 30 天會話數 C/X/H/A | 建議 |
|---|---|---|---|---|
| `airtable` | 用 curl 操作 Airtable REST API：記錄增刪改查、篩選、upsert。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `apple-notes` | 用 memo CLI 管理 Apple 備忘錄（macOS）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `apple-reminders` | 用 remindctl 管理 Apple 提醒事項（macOS）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `architecture-diagram` | 產生深色主題的 SVG 架構／雲端／基礎設施圖（HTML）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `arxiv` | 依關鍵字、作者、分類或 ID 搜尋 arXiv 論文。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `ascii-video` | 把影音轉成彩色 ASCII 的 MP4／GIF。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `baoyu-infographic` | 產生資訊圖（21 種版型 × 21 種風格）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `box` | Box 雲端檔案、分享、搜尋與中繼資料。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `cbm-proot-recovery` | 在 PRoot ARM64 上讓 codebase-memory-mcp 復活。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `claude-design` | 設計一次性 HTML 成品（登陸頁、簡報、原型）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `competitor-news-monitor` | 監看指定公司的重大新聞並產出附引用的摘要。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `design-md` | 撰寫、驗證、匯出 Google DESIGN.md 設計 token 規格檔。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `document-to-action-items` | 從文件抽出附引用的義務、期限、任務。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `docx` | 建立、讀取、編輯、套版、審閱 Word .docx。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `dogfood` | 網頁應用的探索式 QA：找 bug、留證據、寫報告。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `email-inbox-triage` | 整理收件匣：排優先順序、安全地草擬回覆。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `findmy` | 用 FindMy.app 追蹤 Apple 裝置與 AirTag（macOS）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `gif-search` | 用 curl 與 jq 從 Tenor 搜尋、下載 GIF。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `himalaya` | 用 Himalaya CLI 在終端收發 IMAP／SMTP 郵件。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `humanizer` | 去除文字中的 AI 腔並加入真實語氣。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `imessage` | 用 imsg CLI 收發 iMessage／簡訊（macOS）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `llm-wiki` | 建立與查詢互相連結的 Markdown 知識庫（Karpathy LLM Wiki）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `manim-video` | 用 Manim CE 做 3Blue1Brown 風格的數學／演算法動畫。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `maps` | 用 OpenStreetMap／OSRM 做地理編碼、地點、路線、時區。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `meeting-action-items` | 把會議紀錄轉成附引用的決議、負責人、工單。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `merge-reconciler` | 由中立第三方解決代理造成的合併衝突。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `node-inspect-debugger` | 用 --inspect 加 Chrome DevTools Protocol CLI 除錯 Node.js。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `notion` | Notion API 與 ntn CLI：頁面、資料庫、Markdown、Workers。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `obsidian` | 讀、搜、建、改 Obsidian 筆記庫。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `opencode` | 把寫程式工作委派給 OpenCode CLI（本機未安裝）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `p5js` | p5.js 生成藝術、shader、互動、3D 草圖。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `pdf` | PDF 建立、讀取、合併、填表、OCR、改文字。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `popular-web-designs` | 54 套真實設計系統（Stripe、Linear、Vercel 等）的 HTML／CSS 範本。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `powerpoint` | 用 python-pptx 建立、讀取、編輯 .pptx 簡報。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `product-price-monitor` | 監看商品、機票、房源價格，達標提醒。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `python-debugpy` | 用 pdb REPL 與 debugpy（DAP）除錯 Python。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `sdlc-review` | 審 Kanban 交接並導引已驗證的成果。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `session-librarian` | 依提示詞整理會話：找、改名、封存、清除。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `simplify-code` | 四個代理並行清理近期改動的程式。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `songsee` | 用 CLI 產生音訊頻譜與特徵（mel、chroma、MFCC）。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `songwriting-and-ai-music` | 作詞技巧與 Suno AI 音樂提示詞。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `spike` | 拋棄式實驗：建置前先驗證想法。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `teams-meeting-pipeline` | Teams 會議摘要、作業重播、Graph 訂閱。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `weekly-review-planning` | 每週重整：承諾、停滯工作、下週計畫。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `xurl` | 用 xurl CLI 操作 X／Twitter：搜尋、發文、私訊、媒體。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `youtube-content` | 把 YouTube 逐字稿轉成摘要、串文、文章。 | Hermes | 0 | 候選移除（Hermes 側停用） |
| `advisory-review-lanes` | 由第二個代理 CLI 來審查（不由自己審）。 | Hermes | 0 | 已在 `.archive`，維持 |
| `android-device-qualification` | 在裝置上驗收已凍結的 Android APK。 | Hermes | 0 | 已在 `.archive`，維持 |
| `browser-automation` | 沒有系統 Chrome 時，用 CDP 驅動 Chromium。 | Hermes | 0 | 已在 `.archive`，維持 |
| `container-image-discipline` | 在官方基底映像上寫 Dockerfile 的紀律。 | Hermes | 0 | 已在 `.archive`，維持 |
| `cursor-agent` | 用 Cursor 終端代理做唯讀審查。 | Hermes | 0 | 已在 `.archive`，維持 |
| `financial-system-engineering` | 安全地稽核金融研究系統。 | Hermes | 0 | 已在 `.archive`，維持 |
| `financial-trading-engineering` | 稽核紙上交易系統並保護其語意。 | Hermes | 0 | 已在 `.archive`，維持 |
| `frontend-static-gates` | 不開瀏覽器，靜態檢查 HTML／CSS／JS 品質。 | Hermes | 0 | 已在 `.archive`，維持 |
| `gated-build-recovery` | 每個原生建置修補都要單獨核准時的復原流程。 | Hermes | 0 | 已在 `.archive`，維持 |
| `hermes-messaging-gateway` | 把 Hermes Agent 接到聊天平台機器人。 | Hermes | 0 | 已在 `.archive`，維持 |
| `hermes-messaging-setup` | 把 Hermes gateway 接到各訊息平台。 | Hermes | 0 | 已在 `.archive`，維持 |
| `hermes-self-config` | 設定 Hermes 本身，優先使用原生控制項。 | Hermes | 0 | 已在 `.archive`，維持 |
| `hermes-session-ownership` | Hermes 會話所有權失敗（第二介面被拒、找不到擁有者）時的處理。 | Hermes | 0 | 已在 `.archive`，維持 |
| `login-walled-retrieval` | 取得登入牆後的內容。 | Hermes | 0 | 已在 `.archive`，維持 |
| `luna-playbook-execution` | 在治理關卡下執行卡片式本機劇本。 | Hermes | 0 | 已在 `.archive`，維持 |
| `merge-gate-discipline` | 有必要 CI 檢查時合併 PR 的紀律。 | Hermes | 0 | 已在 `.archive`，維持 |
| `native-gpu-lifecycle-audit` | 稽核原生 GPU 物件生命週期，追所有權。 | Hermes | 0 | 已在 `.archive`，維持 |
| `research-driven-product-design` | 以研究驅動的產品 UI 設計。 | Hermes | 0 | 已在 `.archive`，維持 |
| `scout-dispatch` | 派發唯讀偵查（scout）任務。 | Hermes | 0 | 已在 `.archive`，維持 |
| `serena-project-setup` | 替專案建立自己的 Serena 設定與記憶。 | Hermes | 0 | 已在 `.archive`，維持 |
| `spec-grounded-review` | 依專案專屬規則審查，先讀規格。 | Hermes | 0 | 已在 `.archive`，維持 |
| `stage-gated-execution` | 使用者限定自主工作階段時，強制每個關卡。 | Hermes | 0 | 已在 `.archive`，維持 |
| `static-ui-gates` | 不開瀏覽器驗證前端宣稱。 | Hermes | 0 | 已在 `.archive`，維持 |

## 表 G：被用到、但不在任何技能目錄的名稱

來自插件、內建或其他 repo，不在移除範圍，只記錄以免誤判。

| 名稱 | 來源 | 近 30 天會話數 |
|---|---|---|
| `model` | Claude：Claude 斜線指令 | 10 |
| `workflow-authoring` | Claude：Claude 內建 | 6 |
| `compact` | Claude：Claude 斜線指令 | 6 |
| `chrome-browser` | Claude：anthropic-skills 插件 | 5 |
| `auto-mode-setup` | Claude：Claude 斜線指令 | 4 |
| `claude-api` | Claude：Claude 內建 | 3 |
| `built-in-browser` | Claude：anthropic-skills 插件 | 3 |
| `update-config` | Claude：Claude 內建 | 3 |
| `dataviz` | Claude：Claude 內建 | 2 |
| `autocompact` | Claude：Claude 斜線指令 | 2 |
| `verification-before-completion` | Claude：其他來源 | 1 |
| `ui-motion` | Claude：其他來源 | 1 |
| `google-sheets` | Codex：ChatGPT 桌面版 app 技能 | 1 |
| `f8-workstation` | Hermes：全域記憶（非技能） | 1 |
| `gdrive` | AGY：AGY 內建／插件 | 2 |
| `antigravity_guide` | AGY：AGY 內建 | 1 |
| `agy-customizations` | AGY：AGY 內建 | 1 |
| `stuntloc-device-verify` | AGY：其他專案技能 | 1 |

## 會增加的實際成本與省額度的來源

- 技能一註冊，名稱與描述就每個會話常駐在該客戶端；本文件只列數量，**沒有量 token**。
- 現況各家註冊數：Hermes 102、Claude 15、AGY 15＋5、Codex 2 自訂＋6 內建（另有 ChatGPT 桌面版自己的 app／plugin 技能清單）。
- 收斂方向：只註冊 `agent-router` 一個入口，其餘由它指出要讀哪些檔，按需讀取（見 agent-skills 的手動入口設計）。**這需要之後另行授權與實測**，本文件不主張省多少。

## 方法與限制

- 盤點時間 2026-12-05；全程唯讀，只讀各客戶端的技能目錄與會話紀錄。
- 用量訊號：Claude＝`Skill` 工具呼叫、`Launching skill`、技能內容注入、直接讀 `SKILL.md`、斜線指令；Hermes＝狀態資料庫的 `skill_view`；Codex＝rollout 的工具呼叫讀 `SKILL.md`；AGY＝對話資料庫的 `read_file` 步驟。
- 時間窗：取檔案修改時間在 30 天內。Claude 會話只留到 11-10（約 25 天）；Codex 近 30 天只有 12 個會話，樣本小，它的 0 不具說服力。
- 「載入過」不等於「有效使用」；沒涵蓋 Claude 一般對話、Cursor、Grok 的技能目錄。
- 不含：token 實測、各家實際載入行為、刪除後的回歸驗證，皆 `NOT_RUN`。
- 本機 agent-skills checkout 落後上游，3 個新技能的用途取自上游 `origin/main` 的描述。
