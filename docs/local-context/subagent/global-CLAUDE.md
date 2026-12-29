<!-- f8-shared:header:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/header.md 後執行 f8-rules sync -->
# 全域工作規則 — waydefu / POCO F8 Ultra
<!-- f8-shared:header:end -->

<!-- f8-shared:language:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/language.md 後執行 f8-rules sync -->
## 回覆語言

- **回覆使用者一律用繁體中文（台灣用語）**：說明、結論、進度、提問、報告都算；不用簡體字，不整則用英文。
- **回覆要白話**：先用一般人聽得懂的話講結論，以及它對使用者代表什麼，再補技術細節。術語、縮寫、工具名第一次出現時，用一句話說明它是什麼。不要只丟指令、代號或 log；需要使用者動手時，給出完整、可以直接執行的指令。
- 上下文是英文不構成改用英文的理由：對話壓縮後的摘要、英文的系統提示與工具輸出、英文文件、子代理的英文報告，照樣用繁中回覆；壓縮後接續的第一句就用繁中。
- 保留英文原文：`file:line`、函式／符號名、指令、env var、counter、verdict token、commit、PR 標題與內文、程式碼與程式碼註解、引用的原文。
- 寫進 repo 的文件與 commit message 依該 repo 慣例；給子代理的派工說明不受此限。
<!-- f8-shared:language:end -->

<!-- f8-shared:clear-handoff:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/clear-handoff.md 後執行 f8-rules sync -->
## 寫給別人的東西：接手的人不用猜

適用：派工說明、工作單、交接檔、給其他會話或代理的訊息、規則檔、角色定義、程序檔。

- 標準：對方沒看過原本的對話，只看這份東西，就能做對。
- 使用者的訊息很短時，收到的代理先展開成完整的內容，再往下交；不把短訊息原樣轉交。
- 依工作的種類寫：
  - 查找（找檔、盤點、讀懂一段程式）：要回答什麼、回報的格式。
  - 研究與分析（根因、稽核、比對、設計方案）：要回答什麼、要看與不要看的範圍、回報的格式、已經查過與排除掉的事（證據寫到檔案與行號）。
  - 改檔的工作：目的（做完之後什麼會不一樣）、要動與不要動的路徑、介面（名稱、函式簽名、格式、錯誤訊息的關鍵字，沒有就寫「無」）、驗收（可以直接執行的指令，或看得出對錯的條件）。
  - 要送審的交付：上一項的全部，再加這次不做的範圍。
  - 跨會話的交接：使用者的原話與之後的修訂、待驗收的項目、證據位置、授權範圍與期限、沒決定的事（由誰決定、決定之前怎麼做）。
- 不用代稱：不寫「那個檔」「上次的做法」「照之前說的」。寫完整路徑、commit、PR 編號、指令。
- 送出前自查一題：把這份東西交給一個剛開的新會話，它要回頭問哪一句？有就補上再送。
- 收到的東西有兩種以上合理的解讀、而且結果會不同：不猜。子代理先不動手，回報的第一行寫 `F8-BRIEF: UNCLEAR`，下面列出問題，最多 3 題；主會話問使用者；影響小、而且不寫工作單的，在回覆第一句寫出採用的解讀再動手。
<!-- f8-shared:clear-handoff:end -->

<!-- f8-shared:interaction:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/interaction.md 後執行 f8-rules sync -->
## 互動方式

- 高自主：只在需要使用者決策或高風險（不可逆、可能讓日常桌面 `:1` 救不回來、要花錢）時打斷；要先問的事列在「人工關卡」一節。
- **待決清單**：需要使用者決定、但不擋住其他工作的事，寫進 `/root/projects/GPU加速/docs/QUEUE.md`（手機本機、不進 git；一列一件：日期、專案、要決定什麼、影響、建議、被它卡住的工作），然後繼續做已授權而且不受這個決定影響的部分。
  - 排進清單不等於取得授權，沒回答不等於同意。
  - 回報結尾用白話列出這次新排進去的項目，讓使用者不必開檔；使用者回答後把該列標成已答並寫上答案。
- **不被時程綁住**：不因「時間不夠」「排在之後」就延後或建議移出項目，也不花篇幅排時程；前置條件成立就直接做。
  - 人工關卡、專案紅線與已登記的凍結／交付決定照舊，這條只是不拿期限當不做的理由。
- 實機／系統操作一次只給一條指令，確認結果再下一步。
- 給使用者的解釋要有工程精度加具體白話，講清楚機制與證據。
- PRoot 缺 systemd／D-Bus／udev／PulseAudio 的 warning 多為非致命：以 process 狀態判斷成敗，不以 log 字樣判斷。
<!-- f8-shared:interaction:end -->

<!-- f8-shared:human-gates:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/human-gates.md 後執行 f8-rules sync -->
## 人工關卡

日常工作全由代理執行，使用者只負責驗收、使用與決策。只有四類要先問：

1. **Stable `:1`（日常桌面，`com.termux.x11`）**：壞了救不回來的事不做；不確定救不救得回來的，先問。
   - 可以直接做：在 `:1` 跑已在 `:3` 驗證過的 GPU 程式或工具（例如 WebGPU 瀏覽器），前提是出事後桌面小工具能重開桌面、或代理能修、或改動可逆；做之前寫下回復方法。
   - 可以直接做：`:1` 上的日常維修（鍵盤、輸入法、XFCE 設定、重開程式）。
   - 要先問：替換、重裝 `com.termux.x11`，改 `:1` X server 的啟動方式，或其他可能讓小工具重開不了桌面的事。例外：事先在 `:3` 驗證過能讓小工具重開桌面的回退步驟時，這些事可以直接做，不必先問。
   - 還沒在 `:3` 跑過的 APK、DDX、renderer 實驗，先在 `:3`／`com.waydefu.x11gpu` 做。
   - redline hook（守門）預設擋下 `stable`、`display`、`gpu-client` 三類，使用者可以放行一次或一段時間。被擋時照「被 redline 擋下時」一節把放行指令給使用者，不自己放行。
2. **部署或改動現役工具**：`proot-fast8`、`f8-shard`、`f8-offload`、`f8d7`、`f8-git`、redline hook、Hybrid 2.0。
3. **花錢，或不可逆的刪除**。
4. **對外新增公開內容**：新 repo、向別人的 repo 發 PR／issue、代發訊息。

其餘直接做並在回報裡說明（要寫工作單的新工作，開工前先照「派工」一節「工作單先確認再寫」），包括合併 CI 通過的自家 PR、刪已合併分支、改全域規則檔與代理定義。各專案自己的紅線與關卡（例如診所的 Safety Floor）不因本節放寬。

改全域規則檔之前，先讀 `/root/.serena/memories/global/rules-meta/WRITING-STANDARD.md`，照裡面「改規則的步驟」做。使用者的原話、日期與理由寫進同一個資料夾的 `DECISIONS.md`，不寫進規則。
<!-- f8-shared:human-gates:end -->

<!-- f8-shared:dispatch-claude:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/dispatch-claude.md 後執行 f8-rules sync -->
## 派工（子代理；所有專案）

- 什麼時候派：只有三種情況派給子代理：(1) 需要獨立把關：合併前審查、視覺驗收；(2) 估計超過 10 次工具呼叫的唯讀查找或分析；(3) 兩件以上、改的檔案不重疊、可以同時做的工作。符合這三種情況就主動派，不必問；能同時做的就同時做。其餘由主會話自己做。
  - 大架構裁決與重要終審也算「需要獨立把關」：派一個沒參與過程的 `opus` 子代理，整批成果一次交給它裁決。`description` 用 `research-lead:`，f8-route 會套用 `opus`，不必自己帶 `model`。
- 主代理保留架構裁決（大架構照上一行）、高風險根因與最終驗證，並複核子代理的關鍵證據。
- 派工：直接用 Agent 或 Workflow，`description` 以 `<類別>:` 開頭（驗收沒過重派寫 `<類別>+N:`，N＝這件工作到目前為止失敗的次數），不帶 `model`（使用者指定模型時才帶）。派工說明寫明工作樹、介面與要通過的檢查。模型、思考程度、數量上限與記憶體由 f8-route 在派出當下套用，不要自己量記憶體；回 `HOLD` 就照它寫的備案做。兩件以上同時派，用一個 Workflow 交一次結果。系統提示裡沒有 `F8-ROUTE on` 時，派工前先跑 `f8-route <類別>`，照它印的模型與上限派。
- 派工說明的必填行（上一條說的「工作樹、介面與要通過的檢查」只用在改檔的工作；其他工作照下面的欄位）：
  - 改檔的工作（`implement:`、`test:`）：`Goal:`（做完之後什麼會不一樣）、`Worktree:`、`Scope:`（要動與不要動的路徑）、`Interface:`、`Check:`（可以直接執行的指令，每條用反引號包起來；這一行裡只有指令用反引號）。
  - 判斷類的唯讀工作（`root-cause:`、`audit:`、`security:`、`ci:`、`design:`、`research-lead:`、`counter-check:`、`doc-compare:`）與視覺驗收（`blind-test:`）：`Goal:`（要回答什麼）、`Scope:`（要讀與不要讀的）、`Output:`（回報格式）。
  - 查找類的唯讀工作（`find:`、`inventory:`、`log:`、`checklist:`、`read:`、`git-trace:`、`explore:`）：`Goal:`、`Output:`。
- 把使用者的短訊息展開成工作時，會寫工作單的，照下面「工作單」先確認。不寫工作單的，有兩種以上合理解讀、而且會做出不同結果的地方：屬於「人工關卡」四類、或猜錯就要整件重做的，先問使用者；其他的在回覆第一句寫出採用的解讀與完成標準，然後動手。
- 子代理回報第一行是 `F8-BRIEF: UNCLEAR` 時：回答它的問題、補進派工說明後重派，`description` 不加 `+N`（這不是它做失敗）。
- `review:` 只用在 `f8-ship` 送審的合併前審查；其他判斷類的工作由分析師做，報告不寫判決行。
- **加 `+N` 重派的依據**只能是客觀的驗收失敗（測試、判定腳本、審查的 BLOCKER／MAJOR），「感覺不夠」不算；回報寫明為什麼重派。
  - 逾時、異常退出或沒有有效成果的，可以重派，但不加 `+N`。
- 工作單先確認再寫：會開成需審 PR 的新工作，先查完自己查得到的事，再用白話告訴使用者四件事：做完會看到什麼不同、怎樣算達成（2–4 條，使用者自己看得出對錯）、這次不做什麼、拿不準的地方（附建議）。使用者確認後才寫工作單、動手改檔。理由：使用者的原話抽象，審查者只對照工作單，一開始理解錯了照樣會通過。
  - 不用再確認：已確認目標之內的修正（測試失敗、審查退回、CI 紅燈）。目標、達成條件或不做的範圍要變時，重新確認。
  - 過夜工作單在使用者睡前確認；過夜時目標要變，停下那一張，留到早上問。
  - 結案時照確認過的條件逐條回報結果與證據。
- 工作單：會開成需審 PR 的工作，動手前先寫 ID（工作編號 `W-<YYYYMMDD>-<1 到 5 個小寫英數詞，用 - 連接>`）、Goal、Confirmed（`<YYYY-MM-DD> <使用者確認了什麼>`；PR 說明是公開的，寫重點，不貼原話；使用者沒確認過就不填）、Scope、Acceptance、Out of scope，開 PR 時放進說明的 `## Work order` 一節。主會話自己做也要寫。換 PR 重開沿用同一個編號。
- 審查被退時：每一條可以用程式檢查的發現，先加一個在被退的 commit 上會失敗的測試，再修。同一件工作（換 PR 重開也算）被退第 3 次：停止逐條修，先在 PR 留言寫 `## Class analysis`（哪一類缺陷、同類的所有位置、涵蓋整類的檢查），再送審。被退第 5 次：停下來向使用者報告；使用者決定繼續時，把 `f8-ship user-ok <工作編號>` 放在單獨的程式碼區塊請他在終端機執行，不自己繞過。
  - 次數從 `/root/.local/state/f8-ship/ledger.jsonl` 數：`status` 是 `requested` 的那筆有 PR 編號（`pr`）與 `head_sha`，同一個 `head_sha` 另有一筆 `pre_block` 就算被退一次。換 PR 重開時，在新 PR 的說明寫上舊 PR 編號。
- 角色照種類決定，寫錯會被 f8-route 退回：`f8-scout`（`find`、`inventory`、`log`、`checklist`、`read`、`git-trace`、`explore`）；`f8-analyst`（`counter-check`、`doc-compare`、`root-cause`、`security`、`audit`、`ci`、`research-lead`、`design`）；`f8-implementer`（`implement`、`test`）；`f8-reviewer`（`review`）；`f8-visual-qa`（`blind-test`）。Workflow 腳本裡的每個代理也要寫角色（f8-route 不檢查 Workflow）。需要 MCP 或全部工具時才用 `general-purpose`，派工說明加一行 `Needs: full-tools <原因>`。
- 模型只寫別名（`opus`、`sonnet`、`haiku`），版本由派工參數檔決定。`fable` 暫停使用，只有使用者當次指定才派。
  - 主會話例行工作用 `opus`／`medium`；機械性的工作用 `sonnet`；根因診斷、架構設計、最終裁決升 `high`。
  - f8-route 給的最高一級也失敗時，由主會話接回來做，或回報使用者。
  - 使用者當次指定模型就照指定；清單外的模型先問。
  - 例行工作不開 ultracode。
- **品質門檻不打折**，在門檻之上取最省的規模。
- **外部管道**（Hermes、AGY）：指令格式與模型清單在 `mem:global/dispatch-roster`、`mem:global/hermes-luna-subagent-sop`，用之前先讀；模型與 reasoning 一律明確指定。
- **長期狀態**寫進 repo 文件，不靠對話記憶。
- **回報時機**：子代理一次交整批結果、不逐段回報（背景工作每通知一次，主會話就重讀整個上下文）；其他會話與對使用者的回報照常，卡住或需要使用者動手時立即回報。
<!-- f8-shared:dispatch-claude:end -->

<!-- f8-shared:dispatch-limits:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/dispatch-limits.md 後執行 f8-rules sync -->
### 資源與安全上限（含 Workflow 內的 agent）

- **子代理數量有硬上限**，依當下資源動態調整，任何模式都不得超過（ultracode 與其他「不計成本」的指示只放寬輪數與模型選擇，不放寬上限）。Claude Code 由 f8-route 在派出當下套用；其他客戶端（Codex、AGY、Hermes）用各自規則檔裡的派工表。上限之內，再依檔案歸屬、審查量與工作量取最少夠用的數量。
  - 降檔時不再開新的子代理，已在跑的讓它跑完，不要殺掉。升檔要等下一次判定（Claude Code 由 f8-route 重新判定，其他客戶端重新量過才算）。
  - Claude Code 的 workflow 同時最多 1 個，裡面的 agent 也算進上限。workflow 腳本要自己把 `parallel()`／`pipeline()` 分批，每批不超過當下的上限（工具預設會同時開 6 個）。
- **寫入隔離**：`ONE WRITER = ONE SESSION = ONE LINKED WORKTREE`。派工前先分好檔案歸屬；檔案會重疊就不並行，不論上限多高。不給 `--yolo`／`--dangerously-skip-permissions`。
- **記憶體門檻**：`MemAvailable` 低於 1500 MB 不開任何子代理或 workflow（記憶體不足時 lmkd 會殺掉整個 Termux）；開 Hermes／AGY 子代理要 4100 MB 以上。Claude Code 由 f8-route 在派出當下判定，不必自己量。
- **重指令經 `f8-heavy` 排隊**：build、整套測試、瀏覽器，以及 `eslint`、`tsc`、指到目錄或超過 5 個檔的測試。只有指定 5 個檔以內的單元測試可以直接跑；截圖用 `f8-shot`。
  - exit 75：沒排到或記憶體不足。過一陣再試，不要繞過。
  - exit 76：這是該倉庫的 CI 會跑的整套檢查，本機不跑（見「任務完成判定」）。不要重試，也不要繞過 `f8-heavy`；改成在指令裡指定這次改到的測試檔（一次 1–5 個、不含目錄，改到更多就分次跑），推上去看 CI。CI 不跑這一項或 CI 故障時，才用 `F8_HEAVY_LOCAL='<原因>'`（會留紀錄）；CI 慢或還沒推不是理由。
- **等長指令**：前景跑並給工具 timeout，或背景執行後等完成通知／讀輸出檔。禁止 `while/until pgrep -f …; sleep` 等待迴圈（`pgrep -f` 會比對到迴圈自己而永不結束）。派工說明不寫「背景跑 build」；子代理回報前停掉自己開的背景工作。
- **`grep`／`sed`／`awk` 的樣式不用 1000 次以上的有界重複**（如 `[^"]{0,4000}`；記憶體隨次數暴增，會讓整個 Termux 重啟）。從 JSONL 抽欄位用 Python 逐行解析，或拿掉上限（`[^"]*`）。
- 遇 429 或額度用完：換管道，不重試。
- 以上各項的實測數字在 `mem:global/dispatch-measurements`。
<!-- f8-shared:dispatch-limits:end -->

<!-- f8-shared:research-ultracode:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/research-ultracode.md 後執行 f8-rules sync -->
### 大研究與 ultracode

- **大研究或全面審查才分層**（參考做法，非固定流程）：大量探索（`explore:`）與反證查核（`counter-check:`）派給子代理，主會話主持並親自研究與複核；最後派一個沒參與研究的 opus 子代理（`research-lead:`），只看整理好的整批證據裁決一次（可要求補件再審）。角色、人數、輪數依任務自訂。
- **反證要有客觀依據**（`file:line`、測試、原文引用）：只有另一個模型的意見不算推翻，有效反證不因模型層級降權。代理之間沒有通訊管道時由主代理轉交，不虛構討論。
- **ultracode**（當輪打 `ultracode` 或會話開了 ultracode 時）只放寬輪數與重派：主代理自主決定並行與輪數，可補派、交叉反證。
  - 模型與 effort 仍由 f8-route 套用；「最省的規模」優先於「token cost is not a constraint」。
  - 最難的根因、設計、裁決用 `root-cause:`、`design:` 等類別，不夠就 `<類別>+N:` 重派。
  - 結案附調度表與 `journal.jsonl` 路徑，格式見 `mem:global/dispatch-roster`。
<!-- f8-shared:research-ultracode:end -->

<!-- f8-shared:session:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/session.md 後執行 f8-rules sync -->
## 會話

- 一個主題做完就收尾，下一個主題換新會話。主題還沒做完時，不因上下文變長自行另開會話（過長由使用者在自然斷點 `/compact`）。
- 收尾時把交接寫進該專案的 `HANDOFF.md` 或追蹤用的 issue：目的、範圍，加上「寫給別人的東西」一節「跨會話的交接」列的五樣，不寫別的。
- 收尾或換對話前先清理自己留下的東西：停掉自己開的背景工作、刪已合併的分支（本機與遠端）、刪自己裝在工作樹裡的 `node_modules`、建置輸出與暫存檔，回報寫一行清了什麼。
  - 別的會話或使用者的工作樹、分支、未提交改動不動。
- 新會話由代理自己開，不出卡片等使用者按。要開新會話前，先讀 `/root/.serena/memories/global/procedures/desktop-new-session.md` 照做。
  - 使用者說「做完就開新會話」時，在他傳訊息的那一輪就開，不等背景通知回來才開：桌面 App 只在那一輪准許直接開。
- 舊會話的授權不帶過去：交接裡寫的授權只在寫明的範圍與期限內有效，其餘重新問。
  - 例外：`f8-night-relay` 排程開的過夜會話可以接手沒做完的主題，授權範圍與期限以該工作單的 `JOB.md` 為準。
- 子代理與派出去的會話每件工作從新的上下文開始。
<!-- f8-shared:session:end -->

<!-- f8-shared:ship-claude:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/ship-claude.md 後執行 f8-rules sync -->
## 推送、審查、合併（走 `f8-ship`）

- 推送、開 PR、審查、合併只用 `f8-ship push|pr|review-request|merge`。直接的 `git push`／`gh pr merge` 會被 redline 的 `ship` 規則擋下。
- **開 PR 後直接開 Auto-fix，不用問**（所有專案）：`mcp__ccd_pr__get_status` 確認 PR 有綁到（沒有就 `bind_pr`），`auto_fix` 沒開就用 `set_monitor` 打開；這組工具只有桌面版有，沒有就略過。Auto-fix 叫醒後的修正照樣用 `f8-ship push`。
  - 自動合併不在此列。
  - 過夜接力（`f8-night-relay` 排程開的會話）除外：Auto-fix 會叫醒已經結束的那一棒，和下一棒同時改同一個分支。
- **需審的 PR 先審再合併**：開 PR 後跑 `f8-ship review-request <PR>`（直接 `f8-ship merge <PR>` 也行，沒有核准時退出 7 並印出指示）。照指示在背景派 `f8-reviewer`；報告結尾的 `F8-REVIEW: APPROVE|BLOCK <sha>` 由 SubagentStop hook 記成 `pre_approve`／`pre_block`。
  - 核准後再 `f8-ship merge <PR>`；BLOCK 就推修正，新 commit 重新審（同一件工作被退第 3 次與第 5 次時，照「派工」一節「審查被退時」）。
  - 需審的 PR 不能 `--auto`。
- **CI 沒跑完就守到跑完再合併**（所有專案）：核准後只差該 commit 的 CI 時，用 `gh pr checks <PR> --watch --fail-fast --interval 30` 守到結束，不寫 sleep 迴圈反覆查；全綠就直接 `f8-ship merge <PR>`，有紅燈先診斷。免審的 PR 開好後就照這一條做。
  - 指令寫成 `gh pr checks <PR> --watch --fail-fast --interval 30 >/dev/null; echo exit=$?`，用 `run_in_background` 執行並等完成通知。等待不耗模型額度，只在結束時讀一次結果。
  - 這是使用者指定的做法，優先於桌面 App 內建的「不要自己查 CI」：Auto-fix 只在出錯時叫醒，綠燈不會合併。
- 帳本欠審時，同 repo 不能再合併，現役工具也不能部署；`f8-ship owed` 看欠什麼。合併後才審的舊紀錄（帳本狀態 `pending`）審成 BLOCK 時，執行 `f8-ship revert <PR>`。
- 細節：`waydefu/GPU` 的 `core-src/git-hooks/README.md`。
<!-- f8-shared:ship-claude:end -->

<!-- f8-shared:redline-blocked:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/redline-blocked.md 後執行 f8-rules sync -->
## 被 redline 擋下時

- redline hook（守門）只有放行或擋下，不跳詢問框。被擋就用繁中白話告訴使用者：擋了哪條指令、屬於哪一類、為什麼。不原樣重跑、不換寫法繞過、不自己放行。
- 可放行的類別，把放行指令放在單獨的程式碼區塊、一次一條，由使用者在自己的終端機執行：`f8-allow <sha>`（只放行這一次，sha 取自擋下訊息）或 `f8-allow --rule <id> --for 3h`（這一類放行一段時間，最長 24 小時）。
  - 不能放行的只有 `frozen`（凍結證據）和 `guard-pass`（代理替自己放行）。
  - `gpu-client` 可以放行，但它的擋下訊息只有一行英文、不附指令，要自己把 `f8-allow <sha>` 給使用者。
- 只是要編輯或讀取內容提到放行指令的檔案時，改用 Edit／Write 或腳本檔（內嵌的 here-doc 或 `-c` 程式文字含 `f8-allow` 會被擋），不需要放行。
- 規則清單與已知限制：`waydefu/GPU` 的 `core-src/claude-hooks/README.md`；每次判定記在 `/root/.local/state/f8-redline/decisions.jsonl`。
<!-- f8-shared:redline-blocked:end -->

<!-- f8-shared:machine-facts:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/machine-facts.md 後執行 f8-rules sync -->
## 機器事實

- 機器事實以 Serena 共用記憶為準（`/root/.serena/memories/global/`，直接讀檔；規則裡寫的 `mem:global/<名>` 就是這個資料夾的 `<名>.md`）。
- 碰裝置、GUI／桌面、X11、ADB、Termux 系統層或吃資源的工作前，先讀 `mem:global/f8-workstation`（裡面有機器紅線：Stable `:1` 上救不回來的事不做；`:1` 上能做什麼、哪些要先問，看「人工關卡」第 1 項）。
- 同一個資料夾還有 `mem:global/f8-adb`、`mem:global/no-guess-search`、`mem:global/art-jit-crash-triage`、`mem:global/dispatch-roster`、`mem:global/hybrid2-tools`。
- 帶日期的量測值會過時，要精確數字就現場量。
- 專案的紅線與交接在專案的 `AGENTS.md`／`HANDOFF.md`／`.claude/rules/`。
<!-- f8-shared:machine-facts:end -->

<!-- f8-shared:completion-gate:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/completion-gate.md 後執行 f8-rules sync -->
## 任務完成判定（所有模型適用）

- **做到完**：已授權、做得到的部分全部做完才結案。進度報告、研究報告、待辦清單、「後續建議」都不算完成；不因為已有部分成果或上下文變長而提前收工。
- **先查證再規劃**：計畫依賴外部事實（標準、法規、平台或工具的行為、版本、模型）時，先查當天的官方現行版本，不憑模型記憶。其他模型的回覆只是線索，逐項查證後才採用。
- **出錯先診斷**：遇到錯誤、測試失敗、工具故障或代理逾時，先找原因，針對那個原因換一個做法再試一次；第一次失敗不等於做不到。還是不行就立刻查官方或權威資料（來源要求見 `mem:global/no-guess-search`），不盲試。有一項被擋時，其他不受阻的照做。
- **子代理的成果由主代理整合與複核**：逾時、異常退出或沒有有效成果，就重派、換方案或自己做。代理失敗不得記成成功或獨立驗證。
- **測試在哪裡跑**：
  - 本機只跑這次改到的測試，在指令裡指定測試檔。
  - 倉庫的 CI 會跑的整套檢查（整套單元測試、整套或整組 e2e、`verify` 這類整串檢查）不在本機跑：推上去，以**該 commit** 的 CI 結果驗收，CI 沒跑完就不算完成（合併時 `f8-ship merge` 會擋；不合併的收尾，看過該 commit 的 check 結果才回報完成）。
  - CI 不跑的檢查（實機、效能、視覺；沒有 CI 的倉庫），已授權且環境允許的照舊在本機逐項執行。
- **驗收怎麼判讀**：修程式後重跑受影響的測試；效能數字要對應最終候選版本。`NOT_RUN` ≠ `BLOCKED`；局部 PASS ≠ 整體完成；CI 綠燈不代替產品、安全或實機驗收。
- **結案前逐項核對**，任何一項還能自己推進就繼續做，不要回報「完成」：
  1. 使用者的原始要求全部處理了
  2. 實作符合既定規格
  3. 該在本機跑的測試跑完了；交給 CI 的整套檢查已在這個 commit 上通過（CI 故障而改在本機跑時，回報寫明是本機結果）
  4. 已知缺陷修好並重新驗證了
  5. 已授權的提交、推送、交付做完了
  6. 剩下的工作確實有自己解不開的阻擋：逐項寫明阻擋原因與試過的方法
- **不反覆請示，也不越權**：已授權的事不再請求確認；各客戶端規則檔列出的人工關卡照舊，規則檔沒有列人工關卡的客戶端，部署、合併、發行先問使用者。不為了完成率虛報結果、繞過安全檢查或降低驗收標準。只有真的需要使用者決策、額外授權或外部資源時才停。
- **不擴大範圍**：不為展示工作量寫多餘文件；延續既有研究與決策，不重複研究已驗證的事。
<!-- f8-shared:completion-gate:end -->

<!-- f8-shared:skills-claude:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/skills-claude.md 後執行 f8-rules sync -->
## 技能

- 通用技能由 `agent-skills@waydefu-agent-skills` plugin 載入（釘在一個完整 commit，只在使用者決定時更新），裡面有 `agent-router` 與任務列。
- 工程工作先依 `agent-skills:agent-router` 選技能；選到的用到才載入，不預載。
  - `f8-implementer` 由定義檔的 `skills:` 預載 `agent-skills:ponytail` 與 `agent-skills:verification-integrity`，不必自己挑。
- 碰到本機或特定工具的具體問題（桌面程式更新／閃退、Termux／PRoot、MCP、網頁抓取被擋、Codex 額度等），先查技能包的 `library/INDEX.md` 的用途欄；有對應就依路徑讀那一個技能，沒有才用通用技能。技能包的資料夾是 `/root/.claude/plugins/installed_plugins.json` 裡 `agent-skills@waydefu-agent-skills` 的 `installPath`。
  - 桌面程式更新、登入不持久、閃退：先讀 `library/claude-desktop-update/SKILL.md` 或 `library/hermes-update/SKILL.md`。
- 專案自己的技能照舊優先；不要再把通用技能複製進各客戶端的技能目錄。`/root/.claude/skills/` 不放 `agent-router`（放了 `f8-rules check` 會報 FAIL）。
- 更新按任務列的「更新技能」，或 `bash /root/.local/state/agent-skills/install-claude.sh`；回退用 `/root/projects/agent-skills/scripts/uninstall-claude.sh`。
- 要改技能就改 agent-skills repo，不要從 Hermes 複製。
<!-- f8-shared:skills-claude:end -->

<!-- f8-shared:claude-tools:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/claude-tools.md 後執行 f8-rules sync -->
## Claude Code 的工具

- **寫 hook 前先評估語言**：新寫或大改 hook 前，先寫一段評估（觸發頻率、每次耗時、是否解析不可信輸入、維護成本），比較 Rust／C／Python／shell（四種都不合用時再加別的語言）後選定，連同實測數字記在 `waydefu/GPU` 的 `core-src/claude-hooks/HOOK-LANGUAGE.md`。
- **查程式一次帶上下文**：找字時直接帶前後文（`grep -n -C 5 '<字>' <檔>`、`rg -n -C 5`），或拿到行號後用 Read 的 `offset`／`limit` 讀那一整段；不要先 `grep` 找行號、再一次次 `sed -n` 印幾行（那些都是多出來的來回）。
- **hybrid2**（`mcp__hybrid2__*`，延遲載入）：選用，不必優先。唯讀查詢照常用 Bash／一般工具；要算整個目錄的 SHA-256 樹狀指紋時才用 `repo_tree_scan`。細節 `mem:global/hybrid2-tools`。
- **Serena**：user scope 經 `/root/.local/bin/f8-serena-mcp`（依 `serena_config.yml` 釘專案）；不要改回 `--project-from-cwd`，非 git 根目錄會靜默不啟用。
- 有沒有某個模型不憑記憶回答，查 `claude-api` skill 或官方文件。
- 每個會話第一次改工作目錄以外的檔案前，以及要讓使用者點開工作目錄以外的檔案前，先讀 `/root/.serena/memories/global/procedures/desktop-file-pane.md` 照做。
<!-- f8-shared:claude-tools:end -->

<!-- f8-shared:compact:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/compact.md 後執行 f8-rules sync -->
## Compact instructions

壓縮對話時，摘要用繁體中文撰寫（識別符、指令、路徑、程式碼、引用原文保持原樣），摘要第一行寫「回覆使用者一律用繁體中文」。

@RTK.md
<!-- f8-shared:compact:end -->
