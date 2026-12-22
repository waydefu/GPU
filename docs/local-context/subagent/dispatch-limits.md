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
