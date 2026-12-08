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
