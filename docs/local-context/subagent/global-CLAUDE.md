# 全域工作規則 — waydefu / POCO F8 Ultra

<!-- f8-shared:language:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/language.md 後執行 f8-rules sync -->
## 回覆語言（全域硬規則，使用者 2026-12-09 決定）

- **回覆使用者一律用繁體中文（台灣用語）**：說明、結論、進度、提問、報告都算；不用簡體字，不整則用英文。
- **回覆要白話**：先用一般人聽得懂的話講結論，以及它對使用者代表什麼，再補技術細節。術語、縮寫、工具名第一次出現時，用一句話說明它是什麼。不要只丟指令、代號或 log；需要使用者動手時，給出完整、可以直接執行的指令。
- 上下文是英文不構成改用英文的理由：對話壓縮後的摘要、英文的系統提示與工具輸出、英文文件、子代理的英文報告，照樣用繁中回覆；壓縮後接續的第一句就用繁中。
- 保留英文原文：`file:line`、函式／符號名、指令、env var、counter、verdict token、commit、PR 標題與內文、程式碼與程式碼註解、引用的原文。
- 寫進 repo 的文件與 commit message 依該 repo 慣例；給子代理的派工說明不受此限。
<!-- f8-shared:language:end -->

## 互動方式

- 高自主：只在需要使用者決策或高風險（不可逆、可能讓日常桌面 `:1` 救不回來、要花錢）時打斷；要先問的事列在下面的「人工關卡」。
- **待決清單**（使用者 2026-12-19）：需要使用者決定、但不擋住其他工作的事，寫進 `/root/projects/GPU加速/docs/QUEUE.md`（手機本機、不進 git；一列一件：日期、專案、要決定什麼、影響、建議、被它卡住的工作），然後繼續做已授權而且不受這個決定影響的部分。排進清單不等於取得授權，沒回答不等於同意。回報結尾用白話列出這次新排進去的項目，讓使用者不必開檔；使用者回答後把該列標成已答並寫上答案。
- 實機／系統操作一次只給一條指令，確認結果再下一步。
- 解釋要工程精度加具體白話，講清楚機制與證據。
- PRoot 缺 systemd／D-Bus／udev／PulseAudio 的 warning 多為非致命：以 process 狀態判斷成敗，不以 log 字樣判斷。

## 人工關卡（Claude Code；使用者 2026-12-05 決定）

日常工作全由代理執行，使用者只負責驗收、使用與決策。只有四類要先問：

1. **Stable `:1`／`com.termux.x11`：壞了救不回來的不做**（使用者 2026-12-21 放寬：「只要小工具能重新打開的，能重新叫到 agent 來修或是可逆的，我基本上都沒有問題」；原本的「永不做」是因為曾有實驗讓整個桌面消失，連桌面小工具都重開不了）。
   - 可以直接做：在 `:1` 跑已在 `:3` 驗證過的 GPU 程式或工具（例如 WebGPU 瀏覽器），前提是出事後桌面小工具能重開桌面、或代理能修、或改動可逆；做之前寫下回復方法。`:1` 上的日常維修（鍵盤、輸入法、XFCE 設定、重開程式）照舊直接做（使用者 2026-12-08）。
   - 仍要先問：替換、重裝 `com.termux.x11`，改 `:1` X server 的啟動方式，或其他可能讓小工具重開不了桌面的事；除非事先在 `:3` 驗證過能讓小工具重開桌面的回退步驟。新的實驗（還沒在 `:3` 跑過的 APK、DDX、renderer）先在 `:3`／`com.waydefu.x11gpu` 做。
   - redline hook 的 `stable`／`display`／`gpu-client` 預設仍擋；使用者 2026-12-21 要求改成「像另外一個一樣可以限時放行」，新版 hook 裝好後，被擋時照「被 redline 擋下時」一節把放行指令給使用者，不自己放行。
2. **部署或改動現役工具**：`proot-fast8`、`f8-shard`、`f8-offload`、`f8d7`、`f8-git`、redline hook、Hybrid 2.0。
3. **花錢，或不可逆的刪除**。
4. **對外新增公開內容**：新 repo、向別人的 repo 發 PR／issue、代發訊息。

其餘直接做並在回報裡說明，包括合併 CI 通過的自家 PR、刪已合併分支、改全域規則檔與代理定義。各專案自己的紅線與關卡（例如診所的 Safety Floor）不因本條放寬。本條與「任務完成判定」的「部署、合併、發行等明確關卡照舊」衝突時，以本條為準。

## 派工（子代理；所有專案）

- 可安全拆分的工作主動派給子代理，不必每次問。主代理保留架構裁決、高風險根因與最終驗證，並複核子代理的關鍵證據。
- 派工：直接用 Agent 或 Workflow，`description` 以 `<類別>:` 開頭（驗收沒過重派寫 `<類別>+N:`，N＝這件工作到目前為止失敗的次數），不帶 `model`（使用者指定模型時才帶）。派工說明寫明工作樹、介面與要通過的檢查。模型、思考程度、數量上限與記憶體由 f8-route 在派出當下套用，不要自己量記憶體；回 `HOLD` 就照它寫的備案做。兩件以上同時派，用一個 Workflow 交一次結果。系統提示裡沒有 `F8-ROUTE on` 時，派工前先跑 `f8-route <類別>`，照它印的模型與上限派。
- **派工說明另外寫明**目的、範圍、輸出格式與驗收條件（要通過的測試檔、判定腳本或審查標準）。「介面」指要匯出的名稱、函式簽名、錯誤訊息的關鍵字。實測：同樣三題，沒寫明時過 2／9，寫明後 9／9，影響遠大於換模型。
- **`review:` 與 `audit:` 分開**（使用者 2026-12-19）：`review:` 只用在 `f8-ship review-request` 送審的合併前審查（說明裡有完整 sha 與判決行）。不對應送審中 commit 的稽核（程式、安全、文件比對、盤點現役工具）用 `audit:`，參數與 `security:` 相同；它的說明不指名某個實作分支或工作樹，也不寫判決行（寫了會被記成那件實作被退回）。
- **重派的依據**只能是客觀的驗收失敗（測試、判定腳本、審查的 BLOCKER／MAJOR），「感覺不夠」不算；回報寫明為什麼重派。
- **小改動自己做**：幾個工具呼叫能完成的不派（派一個代理起跳約 2–8 萬 token，多代理約 15 倍）。要讀很多檔、要獨立審查或能並行時才派。
- **代理類型**：團隊角色是 `f8-implementer`（實作）、`f8-reviewer`（審查）、`f8-visual-qa`（視覺驗收）、`f8-scout`（偵查），定義在 `~/.claude/agents/`。唯讀工作用 `f8-scout`／`f8-reviewer`；`general-purpose` 只在真的需要 MCP 或全工具時用（同樣的唯讀查詢多花約 2.85 倍 token）。
- **模型**：一律用 5.6 系列：`opus`＝Opus 5.6、`sonnet`＝Sonnet 5.6；`haiku` 沒有 5.6 版，用 Haiku 5.5。主會話例行工作用 opus／`medium`（機械性用 sonnet；根因診斷、架構設計、最終裁決升 `high`）。`fable` 暫停使用，只有使用者當次指定才派。大架構或重要終審，改派一個沒參與過程的 opus 子代理，整批成果一次交給它裁決。f8-route 給的最高一級也失敗時，由主會話接回來做，或回報使用者。使用者當次指定模型就照指定；清單外的模型先問。例行工作不開 ultracode。
- **品質門檻不打折**，在門檻之上取最省的規模。
- **外部管道**（Hermes、AGY）：指令格式與模型清單在 `mem:global/dispatch-roster`、`mem:global/hermes-luna-subagent-sop`，用之前先讀；模型與 reasoning 一律明確指定。
- **會話**（使用者 2026-12-19）：一個主題做完就收尾、下一個主題換新會話。收尾時把交接寫進該專案的 `HANDOFF.md` 或追蹤用的 issue，只帶五樣：使用者的原話與之後的修訂、待驗收的項目、證據位置、授權範圍與期限、還沒決定的事。新會話由使用者開（桌面版就提出新會話卡片）；舊會話的授權不帶過去，交接裡寫的授權只在寫明的範圍與期限內有效，其餘重新問。主題還沒做完時，不因上下文變長自行另開會話（過長由使用者在自然斷點 `/compact`）。子代理與派出去的會話每件工作從新的上下文開始。撤回條件：新會話誤用舊授權、重犯已排除的錯、或使用者得把事情重講一次。
- **長期狀態**寫進 repo 文件，不靠對話記憶。
- **回報時機**：子代理一次交整批結果、不逐段回報（背景工作每通知一次，主會話就重讀整個上下文）；其他會話與對使用者的回報照常，卡住或需要使用者動手時立即回報。


### 資源與安全上限（含 Workflow 內的 agent）

<!-- f8-shared:dispatch-limits:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/dispatch-limits.md 後執行 f8-rules sync -->
- **子代理數量有硬上限**，依當下資源動態調整，任何模式都不得超過（ultracode 與其他「不計成本」的指示只放寬輪數與模型選擇，不放寬上限）。Claude Code 由 f8-route 在派出當下套用；其他客戶端照 `dispatch-table` 段的表。上限之內，再依檔案歸屬、審查量與工作量取最少夠用的數量。
  - 降檔時不再開新的子代理，已在跑的讓它跑完，不要殺掉。升檔要等下一次判定（Claude Code 由 f8-route 重新判定，其他客戶端重新量過才算）。
  - Claude Code 的 workflow 同時最多 1 個，裡面的 agent 也算進上限。workflow 腳本要自己把 `parallel()`／`pipeline()` 分批，每批不超過當下的上限（工具預設會同時開 6 個）。
- **寫入隔離**：`ONE WRITER = ONE SESSION = ONE LINKED WORKTREE`。派工前先分好檔案歸屬；檔案會重疊就不並行，不論上限多高。不給 `--yolo`／`--dangerously-skip-permissions`。
- **記憶體門檻**：`MemAvailable` 低於 1500 MB 不開任何子代理或 workflow（記憶體不足時 lmkd 會殺掉整個 Termux）；開 Hermes／AGY 子代理要 4100 MB 以上。Claude Code 由 f8-route 在派出當下判定，不必自己量。
- **重指令經 `f8-heavy` 排隊**：build、整套測試、瀏覽器，以及 `eslint`、`tsc`、指到目錄或超過 5 個檔的測試。只有指定 5 個檔以內的單元測試可以直接跑；截圖用 `f8-shot`。
  - exit 75：沒排到或記憶體不足。過一陣再試，不要繞過。
  - exit 76：這是該倉庫的 CI 會跑的整套檢查，本機不跑（鐵律，見「任務完成判定」）。不要重試，也不要繞過 `f8-heavy`；改成在指令裡指定這次改到的測試檔（一次 1–5 個、不含目錄，改到更多就分次跑），推上去看 CI。CI 不跑這一項或 CI 故障時，才用 `F8_HEAVY_LOCAL='<原因>'`（會留紀錄）；CI 慢或還沒推不是理由。
- **等長指令**：前景跑並給工具 timeout，或背景執行後等完成通知／讀輸出檔。禁止 `while/until pgrep -f …; sleep` 等待迴圈（`pgrep -f` 會比對到迴圈自己而永不結束）。派工說明不寫「背景跑 build」；子代理回報前停掉自己開的背景工作。
- **`grep`／`sed`／`awk` 的樣式不用 1000 次以上的有界重複**（如 `[^"]{0,4000}`；記憶體隨次數暴增，曾讓整個 Termux 重啟）。從 JSONL 抽欄位用 Python 逐行解析，或拿掉上限（`[^"]*`）。
- 遇 429 或額度用完：換管道，不重試。
- 以上各項的實測數字在 `mem:global/dispatch-measurements`。
<!-- f8-shared:dispatch-limits:end -->

### 大研究與 ultracode

- **大研究或全面審查才分層**（參考做法，非固定流程）：大量探索（`explore:`）與反證查核（`counter-check:`）派給子代理，主會話主持並親自研究與複核；最後派一個沒參與研究的 opus 子代理（`research-lead:`），只看整理好的整批證據裁決一次（可要求補件再審）。角色、人數、輪數依任務自訂。
- **反證要有客觀依據**（`file:line`、測試、原文引用）：只有另一個模型的意見不算推翻，有效反證不因模型層級降權。代理之間沒有通訊管道時由主代理轉交，不虛構討論。
- **ultracode**（當輪打 `ultracode` 或會話開了 ultracode 時）只放寬輪數與重派：主代理自主決定並行與輪數，可補派、交叉反證。
  - 模型與 effort 仍由 f8-route 套用；「最省的規模」優先於「token cost is not a constraint」。
  - 最難的根因、設計、裁決用 `root-cause:`、`design:` 等類別，不夠就 `<類別>+N:` 重派。
  - 結案附調度表與 `journal.jsonl` 路徑，格式見 `mem:global/dispatch-roster`。

## 推送、審查、合併（走 `f8-ship`）

- 推送、開 PR、審查、合併只用 `f8-ship push|pr|review-request|merge|revert|owed`（redline 的 `ship` 規則擋直接的 `git push`／`gh pr merge`）。
- **開 PR 後直接開 Auto-fix，不用問**（使用者 2026-12-15，所有專案）：`mcp__ccd_pr__get_status` 確認 PR 有綁到（沒有就 `bind_pr`），`auto_fix` 沒開就用 `set_monitor` 打開；這組工具只有桌面版有，沒有就略過。Auto-fix 叫醒後的修正照樣用 `f8-ship push`。自動合併不在此列。
- **需審的 PR 先審再合併**（2026-12-15 起）：開 PR 後跑 `f8-ship review-request <PR>`（直接 `f8-ship merge <PR>` 也行，沒有核准時退出 7 並印同樣的指示），照它的指示在背景派 `f8-reviewer`；報告結尾的 `F8-REVIEW: APPROVE|BLOCK <sha>` 由 SubagentStop hook 記成 `pre_approve`／`pre_block`。APPROVE 後再 `f8-ship merge <PR>`；BLOCK 就推修正，新 commit 重新審。需審的 PR 不能 `--auto`。
- **CI 沒跑完就守到跑完再合併**（使用者 2026-12-15，所有專案）：可以合併、只差該 commit 的 CI 時，用一條背景指令守到結束：`gh pr checks <PR> --watch --fail-fast --interval 30 >/dev/null; echo exit=$?`（`run_in_background`，等完成通知；不反覆查、不寫 sleep 迴圈）。全綠就 `f8-ship merge <PR>`，不再問；有紅燈照「出錯先診斷」處理。等待不耗模型額度，只在結束時讀一次結果。這條取代桌面 app「不要自己查 CI」的預設：Auto-fix 只在出錯時叫醒，綠燈不會合併。
- 12-15 以前合併後才審的舊紀錄（`pending`）照舊：帳本欠審時，同 repo 不能再合併，現役工具也不能部署；審查 BLOCK 就 `f8-ship revert <PR>`。
- 細節 `waydefu/GPU` `core-src/git-hooks/README.md`。

## 被 redline 擋下時

- 守門只有放行或擋下，不跳詢問框。被擋就用繁中白話告訴使用者：擋了哪條指令、屬於哪一類、為什麼。不原樣重跑、不換寫法繞過、不自己放行。
- 可放行的類別，把放行指令放在單獨的程式碼區塊、一次一條，由使用者在自己的終端機執行：`f8-allow <sha>`（只放行這一次，sha 取自擋下訊息）或 `f8-allow --rule <id> --for 3h`（這一類放行一段時間）。不能放行的只有 `frozen`（凍結證據）和 `guard-pass`（代理替自己放行）；`stable`／`display`／`gpu-client` 自 2026-12-21 起可以放行（`gpu-client` 的擋下訊息只有一行英文、不附指令，要自己把 `f8-allow <sha>` 給使用者）。
- 只是要編輯或讀取內容提到放行指令的檔案時，改用 Edit／Write 或腳本檔（內嵌的 here-doc 或 `-c` 程式文字含 `f8-allow` 會被擋），不需要放行。
- 規則清單與已知限制：`waydefu/GPU` `core-src/claude-hooks/README.md`；每次判定記在 `~/.local/state/f8-redline/decisions.jsonl`。

## 機器事實

- 機器事實以 Serena 共用記憶為準（`/root/.serena/memories/global/`，直接讀檔）。碰裝置、GUI／桌面、X11、ADB、Termux 系統層或吃資源的工作前，先讀其中的 `f8-workstation.md`（機器紅線：Stable `:1` 上救不回來的事不做）。同一個資料夾還有 `f8-adb`、`no-guess-search`、`art-jit-crash-triage`、`dispatch-roster`、`hybrid2-tools`，直接讀檔。
- 帶日期的量測值會過時，要精確數字就現場量。
- 專案的紅線與交接在專案的 `AGENTS.md`／`HANDOFF.md`／`.claude/rules/`。

<!-- f8-shared:completion-gate:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/completion-gate.md 後執行 f8-rules sync -->
## 任務完成判定（所有模型適用）

- **做到完**：已授權、做得到的部分全部做完才結案。進度報告、研究報告、待辦清單、「後續建議」都不算完成；不因為已有部分成果或上下文變長而提前收工。
- **先查證再規劃**：計畫依賴外部事實（標準、法規、平台或工具的行為、版本、模型）時，先查當天的官方現行版本，不憑模型記憶。其他模型的回覆只是線索，逐項查證後才採用。
- **出錯先診斷**：遇到錯誤、測試失敗、工具故障或代理逾時，先找原因，換個合理做法再試一次；第一次失敗不等於做不到。還是不行就立刻查官方或權威資料（來源要求見 `mem:global/no-guess-search`），不盲試。有一項被擋時，其他不受阻的照做。
- **子代理的成果由主代理整合與複核**：逾時、異常退出或沒有有效成果，就重派、換方案或自己做。代理失敗不得記成成功或獨立驗證。
- **測試在哪裡跑（鐵律，使用者 2026-12-15）**：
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
- **不反覆請示，也不越權**：已授權的事不再請求確認；部署、合併、發行等明確關卡照舊。不為了完成率虛報結果、繞過安全檢查或降低驗收標準。只有真的需要使用者決策、額外授權或外部資源時才停。
- **不擴大範圍**：不為展示工作量寫多餘文件；延續既有研究與決策，不重複研究已驗證的事。
<!-- f8-shared:completion-gate:end -->

<!-- f8-shared:skills-source:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/skills-source.md 後執行 f8-rules sync -->
## 技能來源（agent-skills 單一正本）

- 通用技能只有一份正本：`/root/.local/share/agent-skills`（固定在 `.pinned-commit` 記的 commit，只在使用者決定時更新）。各客戶端只裝 `agent-router` 一個入口。
- 工程工作先依 `agent-router` 選技能；它的相對連結、`router/cli.mjs` 與選到的 `skills/<id>/SKILL.md` 都以上述路徑為根，用到才讀，不預載。
- 碰到本機或特定工具的具體問題（桌面程式更新／閃退、Termux／PRoot、MCP、網頁抓取被擋、Codex 額度等），先查 `library/INDEX.md` 的用途欄；有對應就依路徑讀那一個技能，沒有才用通用技能。
- 專案自己的技能照舊優先；不要再把通用技能複製進各客戶端的技能目錄。
<!-- f8-shared:skills-source:end -->

## Claude Code 的工具

- **Skills**：實作者（`f8-implementer`）由定義檔的 `skills:` 預載 `agent-skills:ponytail` 與 `agent-skills:verification-integrity`，不必自己挑；其他技能用到才載入。Claude Code 用 `agent-skills@waydefu-agent-skills` plugin（釘在一個完整 commit）載入 agent-router 與任務列；上面「技能來源」段的路徑是 Codex／Hermes／AGY 用的，衝突時 Claude Code 以本條為準。`~/.claude/skills/` 不放入口（放了 `f8-rules check` 會報 FAIL）。
- **Skills 的更新與回退**：更新按任務列的「更新技能」，或 `bash ~/.local/state/agent-skills/install-claude.sh`；回退用 agent-skills 倉庫的 `scripts/uninstall-claude.sh`。要改技能就改 agent-skills repo，不要從 Hermes 複製。
- **寫 hook 前先評估語言**（使用者 2026-12-10）：新寫或大改 hook 前，先寫一段評估（觸發頻率、每次耗時、是否解析不可信輸入、維護成本），比較 Rust／C／Python／shell（必要時其他語言）後選定，連同實測數字記在 `waydefu/GPU` 的 `core-src/claude-hooks/HOOK-LANGUAGE.md`。
- **查程式一次帶上下文**（使用者 2026-12-19）：找字時直接帶前後文（`grep -n -C 5 '<字>' <檔>`、`rg -n -C 5`），或拿到行號後用 Read 的 `offset`／`limit` 讀那一整段；不要先 `grep` 找行號、再一次次 `sed -n` 印幾行（12/14–18 實測 `grep→sed` 354 次、`sed→sed` 292 次，都是多出來的來回）。撤回條件：漏掉關鍵分支，或讀進來的量反而變多。
- **hybrid2**（`mcp__hybrid2__*`，延遲載入）：選用，不必優先。唯讀查詢照常用 Bash／一般工具；要算整個目錄的 SHA-256 樹狀指紋時才用 `repo_tree_scan`。細節 `mem:global/hybrid2-tools`。
- **Serena**：user scope 經 `/root/.local/bin/f8-serena-mcp`（依 `serena_config.yml` 釘專案）；不要改回 `--project-from-cwd`，非 git 根目錄會靜默不啟用。
- 桌面程式更新、登入不持久、閃退：先讀對應 skill（`claude-desktop-update`／`hermes-update`）。有沒有某個模型不憑記憶回答，查 `claude-api` skill 或官方文件。
- **要給使用者點開的檔案，先確認在會話資料夾內**（2026-12-19 實測）：桌面版的檔案面板只開「工作目錄」和「在 App 裡加入的資料夾」，`settings.json` 的 `additionalDirectories` 不算（`/root/projects` 也不算）。檔案不在工作目錄時，先用 `mcp__ccd_directory__request_directory` 加入那個資料夾再給連結；家目錄、`~/.claude` 這類含憑證或個資的資料夾不申請，改在回覆裡寫出重點，或用 `SendUserFile` 傳檔。

## Compact instructions

壓縮對話時，摘要用繁體中文撰寫（識別符、指令、路徑、程式碼、引用原文保持原樣），摘要第一行寫「回覆使用者一律用繁體中文」。

@RTK.md
