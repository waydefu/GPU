# 全域工作規則 — waydefu / POCO F8 Ultra

## 子代理派工（使用者常設要求，所有專案）

可安全拆分的工作主動派給子代理，不必每次問。主代理保留架構裁決、高風險 root cause 與最終驗證，並複核子代理的關鍵證據。每次派遣寫明目的、範圍、輸出格式與驗收條件。

### 管道與模型（使用者當次指定時從其指定；清單外模型先問）

- **Claude 子代理：依工作類別定起點，失敗才升一級**（使用者 2026-12-05 決定；每次派工明確帶 `model` 與 `effort`，不靠模型當下判斷「保守起見用貴的」）：

  | 級 | 配置 | 從這級起跳的工作 |
  |---|---|---|
  | 1 | `haiku`／`medium` | 找檔、盤點、整理 log、固定格式核對、反證查核 |
  | 2 | `sonnet`／`medium` | 規格明確的實作與補測試、讀程式、文件比對、git 溯源、大量探索（實作類的預設） |
  | 3 | `sonnet`／`high` | 第 2 級的驗收沒過 |
  | 4 | `opus`／`medium` | 第 3 級仍沒過 |
  | 5 | `opus`／`high` | 程式審查、盲測、根因診斷、跨檔設計、權限／安全／CI、主持研究（這幾類直接從這級起，不降） |

  - 升級的依據是客觀的驗收失敗（測試、判定腳本、審查的 BLOCKER／MAJOR），不是「感覺不夠」；升級時在回報寫明從哪級升到哪級、為什麼。跳級要寫理由。
  - `fable` 只做大架構或重要終審（整批成果一次交，不逐段派），或第 5 級確實不夠時。
  - 代理類型：唯讀工作用限定工具的類型（`f8-scout`／`f8-reviewer`，可用 `model` 覆寫）；`general-purpose` 只在真的需要 MCP 或全工具時用（同樣的唯讀查詢它多花約 2.85 倍 token）。
  - 拿不準級別或上限時跑 `python3 /root/projects/waydefu-GPU/scripts/f8_dispatch.py --kind <類別> [--failed N]`（`--list` 看類別）：現場量記憶體，回模型、effort、代理類型與並行上限；exit 1 表示現在不能派。它只是這兩張表的查表，衝突時以本檔為準。
  - 派工說明要寫明介面與驗收條件（要匯出的名稱、函式簽名、錯誤訊息的關鍵字、要通過的測試檔）。實測：同樣三題，沒寫明時過 2／9，寫明後 9／9，影響遠大於換模型。
  - 依據與限制：`waydefu/GPU` 的 `evidence/session/agent-config/e1-pilot-20261205/RESULT.md`。只有第 2、5 級與 `opus`／`medium` 在 300 行內的實作題實測過；其餘級距依官方定位排定，有新資料就改這張表。
- **Hermes**（`--provider openai-codex`，`--reasoning` 明確指定）：`gpt-6.2-sol`／`gpt-6.1-terra`／`gpt-6-luna-900k`；`gpt-6.2-astra` 只用於極端規劃。
- **AGY**（`~/.gemini/bin/agy -p --output-format json`，不在 PATH）：`gemini-4-hydrogen-*` 一般、`gemini-4-neon-*` 超複雜，明確指定。
- 品質門檻不打折，其上取最省的規模與模型。團隊角色 `~/.claude/agents/f8-{implementer,reviewer,visual-qa,scout}`；細節 `mem:global/dispatch-roster`、`mem:global/hermes-luna-subagent-sop`。

### 省額度（2026-12-02）

- 主會話例行工作用 opus／`medium`（機械性用 sonnet；根因診斷、架構設計、最終裁決升 `high`）；fable 只在大架構或終審時切過去，做完切回。
- 幾個工具呼叫能完成的小改動自己做：派一個代理起跳約 2–8 萬 token，多代理約 15 倍。要讀很多檔、要獨立審查或能並行時才派。
- 主會話不因上下文長度自行另開新會話，過長時由使用者在自然斷點 `/compact`；換主題才開新會話。子代理與派出去的會話每件工作從新的開始、不沿用舊上下文。長期狀態寫進 repo 文件，不靠對話記憶。背景工作每通知一次就重讀整個上下文；「一次交整批結果、不逐段回報」只限子代理，其他會話與對使用者的回報照常，卡住或需要使用者動手時立即回報。
- 例行工作不開 ultracode。

### 資源與安全上限（含 Workflow 內的 agent）

<!-- f8-shared:dispatch-limits:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/dispatch-limits.md 後執行 f8-rules sync -->
- 子代理數量依當下資源**動態調整**。每次派工前量 `MemAvailable`，並把正在跑的重指令算進去，依下表取檔位。表內數字是**硬上限**，不得超過；在上限內，再依檔案歸屬、審查量與工作量取最少夠用的數量：

  | `MemAvailable` | Claude 唯讀 | Claude writer | 外部 CLI（Hermes＋AGY 合計） |
  |---|---|---|---|
  | 低於 1500 MB 不開 | 0 | 0 | 0 |
  | 1500–3000 MB | 4 | 1 | 0 |
  | 3000–4100 MB | 8 | 3 | 0 |
  | 4100 MB 以上 | 8 | 3 | 2 |
  | 4500 MB 以上，且本機沒有瀏覽器或 e2e 在跑 | 12 | 5 | 2 |

  - 每個 writer 各用一個 linked worktree，派工前先分好檔案歸屬；檔案會重疊時不並行，不論檔位多高。
  - 其他客戶端（Codex／Hermes／AGY）自己的子代理：唯讀合計 4、writer 1，同樣受上表的記憶體門檻約束。
  - Claude Code workflow 同時最多 1 個，裡面的 agent 也算進上表。**workflow 腳本一定要自己設並行上限**（工具預設同時開 min(16, CPU 數−2) 個，這台 8 核所以是 6）：把 `parallel()`／`pipeline()` 分批，每批不超過當下檔位。
  - 降檔時不再開新的子代理，已在跑的讓它跑完，不要殺掉。升檔要重新量過才算。
  - 任何模式都適用，包括 ultracode 或其他「不計成本」的指示：它們只放寬模型與輪數的選擇，不放寬這張表。
- build／整套測試／瀏覽器等重指令，以及中量指令（`eslint`、`tsc`、指到目錄或超過 5 個檔的測試）一律經 `f8-heavy` 排隊；只有指定 5 個檔以內的單元測試可以直接跑（2026-12-06 實測：單檔 vitest 約 150 MB，`eslint` 兩個檔約 670 MB，`tsc` 一個專案 440 MB 以上，72 個測試檔約 640 MB，整套約 870 MB）。（截圖用 `f8-shot`）：同時最多 2 個，且 `MemAvailable` 要夠（一般 3000 MB、瀏覽器 e2e 4500 MB 起）；exit 75 表示沒排到或記憶體不足，過一陣再試，不要繞過。
- 等待長指令：前景跑並給工具 timeout，或背景執行後等完成通知／讀輸出檔；禁止 `while/until pgrep -f …; sleep` 等待迴圈（`pgrep -f` 會比對到迴圈自己的命令列而永不結束，子代理結束後還殘留；Claude Code 自 2026-12-07 由 `~/.claude/hooks/no-pgrep-wait.py` 擋下）。派工說明不寫「背景跑 build」；子代理回報前停掉自己開的背景工作。
- `grep`／`sed`／`awk` 的樣式不用 1000 次以上的有界重複（如 `[^"]{0,4000}`）：記憶體隨次數暴增（2 MB 樣本實測 `{0,400}` 8 MB、`{0,4000}` 559 MB），2026-12-08 曾因此讓整個 Termux 重啟。從 JSONL 抽欄位用 Python 逐行解析，或拿掉上限（`[^"]*`）；Claude Code 由 `~/.claude/hooks/no-regex-bomb.py` 擋下。
- 開 Hermes／AGY 子代理要 4100 MB 以上（冷啟動約吃 2.6 GB）；lmkd 會在記憶體不足時殺掉整個 Termux，所以低於 1500 MB 不開任何子代理或 workflow。
- 寫入一律 `ONE WRITER = ONE SESSION = ONE LINKED WORKTREE`；不給 `--yolo`／`--dangerously-skip-permissions`；遇 429／額度用完換管道不重試。
<!-- f8-shared:dispatch-limits:end -->

### 多代理分層（參考做法，非固定流程）

- 大研究或全面審查才分層：Sonnet 大量探索、Haiku 反證查核、Opus 主持並親自研究與複核；Fable 只看整理好的整批證據裁決一次（可要求補件再審）。角色、人數、輪數依任務自訂。
- 反證要有客觀依據（`file:line`、測試、原文引用），只有另一個模型的意見不算推翻；有效反證不因模型層級降權。代理之間沒有通訊管道時由主代理轉交，不虛構討論。

### Ultracode 開啟時（只在當輪打 `ultracode` 或會話開了 ultracode 時適用）

- 主代理自主決定子代理數量、模型、effort、並行與輪數，可升降級、補派、交叉反證；「最省的規模與模型」仍優先於 ultracode 提示的「token cost is not a constraint」。
- 子代理數量同樣照「資源與安全上限」的動態檔位：每次派工前量 `MemAvailable`，不得超過當下檔位的硬上限；workflow 腳本要自己分批設並行上限。ultracode 不放寬這張表。
- 逐次指定 `model`／`effort`（Workflow 不設會繼承主模型）：機械性階段 `haiku`／`sonnet`＋`effort: low`；最難的根因、設計、裁決用 `xhigh`，`max` 只在 `xhigh` 不足時重派。
- 結案附調度表（代理、模型、effort、目的、驗收、結果、改派理由）與 `journal.jsonl` 路徑；實際模型與 effort 從會話檔讀（`~/.claude/projects/<proj>/<session>/subagents/agent-*.jsonl` 的 `message.model` 與 `effort`），與要求值不同時兩個都寫；讀不到才寫 `requested=<值>`。

## 機器事實

以 Serena 共用記憶為準（`/root/.serena/memories/global/`，直接讀檔）：碰裝置、GUI／桌面、X11、ADB、Termux 系統層或吃資源的工作前，先讀 `f8-workstation.md`（機器紅線：Stable `:1` 不接受 GPU／顯示實驗）；其他有 `f8-adb`、`no-guess-search`、`art-jit-crash-triage`、`dispatch-roster`、`hybrid2-tools`。帶日期的量測值會過時，要精確數字就現場量。專案的紅線與交接在專案 `AGENTS.md`／`HANDOFF.md`／`.claude/rules/`。

## 互動方式

- **用繁體中文回覆**；`file:line`、函式名、counter、verdict token、env var、commit、PR、程式碼註解保持英文原文。
- 實機／系統操作一次只給一條指令，確認結果再下一步。
- 偏好高自主；只在需要決策或高風險（不可逆、動到 Stable、要花錢）時打斷。
- 解釋要工程精度加具體白話，講清楚機制與證據。
- PRoot 缺 systemd／D-Bus／udev／PulseAudio 的 warning 多為非致命：以 process 狀態判斷成敗，不以 log 字樣判斷。

<!-- f8-shared:completion-gate:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/completion-gate.md 後執行 f8-rules sync -->
## 任務完成判定（長期工程準則，所有模型適用）

- 接到任務就持續做到所有已授權、可完成的部分真正完成。不得用進度報告、研究報告、待辦清單或「後續建議」代替執行；不得因已有部分成果或上下文變長而提前結案。
- 遇到錯誤、測試失敗、工具故障或代理逾時：先診斷原因、試合理的替代方案，第一次失敗不等於做不到。有阻擋項時，其他不受阻的部分照做。
- 子代理成果一律由主代理整合與複核；逾時、異常退出或沒有有效成果就重派、換方案或親自做。代理失敗不得記為成功或獨立驗證。
- 驗收：已授權且環境允許的測試逐項執行；修程式後重跑受影響的測試；效能數字要對應最終候選版本。`NOT_RUN` ≠ `BLOCKED`，局部 PASS ≠ 整體完成，CI 綠燈不代替產品、安全或實機驗收。
- **結案前逐項核對，任何一項還能自主推進就繼續做，不要回報「完成」**：
  1. 使用者的原始要求是否全部處理
  2. 實作是否符合既定規格
  3. 可執行的測試是否全部跑完
  4. 已知缺陷是否修好並重新驗證
  5. 已授權的提交、推送、交付是否完成
  6. 剩下的工作是否真的有無法自行解除的阻擋——逐項寫明阻擋原因與已試過的方法
- 已授權的事不反覆請求確認；部署、合併、發行等明確關卡照舊。不得為了完成率虛報結果、繞過安全檢查或降低驗收標準。只有真的需要使用者決策、額外授權或外部資源時才停。
- 不擴大範圍，不為展示工作量寫多餘文件；延續既有研究與決策，不重複研究已驗證的事。
<!-- f8-shared:completion-gate:end -->

<!-- f8-shared:skills-source:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/skills-source.md 後執行 f8-rules sync -->
## 技能來源（agent-skills 單一正本）

- 通用技能只有一份正本：`/root/.local/share/agent-skills`（固定在 `.pinned-commit` 記的 commit，只在使用者決定時更新）。各客戶端只裝 `agent-router` 一個入口。
- 工程工作先依 `agent-router` 選技能；它的相對連結、`router/cli.mjs` 與選到的 `skills/<id>/SKILL.md` 都以上述路徑為根，用到才讀，不預載。
- 碰到本機或特定工具的具體問題（桌面程式更新／閃退、Termux／PRoot、MCP、網頁抓取被擋、Codex 額度等），先查 `library/INDEX.md` 的用途欄；有對應就依路徑讀那一個技能，沒有才用通用技能。
- 專案自己的技能照舊優先；不要再把通用技能複製進各客戶端的技能目錄。
<!-- f8-shared:skills-source:end -->

## Claude Code 專屬

- **人工關卡（使用者 2026-12-05 決定，只適用 Claude Code；與共享段「部署、合併、發行等明確關卡照舊」衝突時以本條為準）**：日常工作全由代理執行，使用者只負責驗收、使用與決策。只有四類要先問：(1) Stable `:1`／`com.termux.x11` 的紅線針對 GPU 與顯示實驗，永不做：替換、重裝、強制停止 `com.termux.x11`，改 `:1` X server 的啟動方式，把實驗 APK、DDX、renderer 或 GPU 測試程式用到 `:1`（實驗只在 `:3`／`com.waydefu.x11gpu`）。`:1` 上的日常維修（鍵盤、輸入法、XFCE 設定、重開程式）直接做（使用者 2026-12-08 決定）；(2) 部署或改動現役工具（`proot-fast8`、`f8-shard`、`f8-offload`、`f8d7`、`f8-git`、redline hook、Hybrid 2.0）；(3) 花錢或不可逆的刪除；(4) 對外新增公開內容（新 repo、向別人的 repo 發 PR／issue、代發訊息）。其餘直接做並在回報裡說明，包括合併 CI 通過的自家 PR、刪已合併分支、改全域規則檔與代理定義。各專案自己的紅線與關卡（例如診所的 Safety Floor）不因本條放寬。
- **子代理思考程度**：`~/.claude/agents/f8-*.md` 已設 `effort:`（scout、implementer `medium`；reviewer、visual-qa `high`）。主會話與子代理模型不同時不會沿用會話的 effort；審查類派工在確認 frontmatter 生效前，每次呼叫都帶 `effort: high`。

- **hybrid2**（`mcp__hybrid2__*`，延遲載入）：`/root/projects` 底下的唯讀查詢（檔案樹／計數、全文搜尋、唯讀 git）先 `ToolSearch` `select:mcp__hybrid2__repo_tree_scan,mcp__hybrid2__repo_text_search,mcp__hybrid2__git_ro` 一次載入再用，不要因為 Bash `find`／`grep`／`git` 少一步就改用它們；何時退回原工具照伺服器 instructions。細節 `mem:global/hybrid2-tools`。
- **Serena**：user scope 經 `/root/.local/bin/f8-serena-mcp`（依 `serena_config.yml` 釘專案）；不要改回 `--project-from-cwd`，非 git 根目錄會靜默不啟用。
- **Skills**：通用技能正本見「技能來源」段；`~/.claude/skills/` 只放 `agent-router` 入口（`f8-rules sync` 管）。要改技能就改 agent-skills repo 再更新固定版本，不要從 Hermes 複製。
- 桌面程式更新、登入不持久、閃退先讀對應 skill（`claude-desktop-update`／`hermes-update`）；有沒有某個模型不憑記憶回答，查 `claude-api` skill 或官方文件。

@RTK.md
