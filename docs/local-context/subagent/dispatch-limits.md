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
  - Claude Code workflow 同時最多 1 個，裡面的 agent 也算進上表。**workflow 腳本一定要自己設並行上限**（工具預設最多可同時開 16 個）：把 `parallel()`／`pipeline()` 分批，每批不超過當下檔位。
  - 降檔時不再開新的子代理，已在跑的讓它跑完，不要殺掉。升檔要重新量過才算。
  - 任何模式都適用，包括 ultracode 或其他「不計成本」的指示：它們只放寬模型與輪數的選擇，不放寬這張表。
- build／整套測試／瀏覽器等重指令一律經 `f8-heavy` 排隊（截圖用 `f8-shot`）：同時最多 2 個，且 `MemAvailable` 要夠（一般 3000 MB、瀏覽器 e2e 4500 MB 起）；exit 75 表示沒排到或記憶體不足，過一陣再試，不要繞過。
- 開 Hermes／AGY 子代理要 4100 MB 以上（冷啟動約吃 2.6 GB）；lmkd 會在記憶體不足時殺掉整個 Termux，所以低於 1500 MB 不開任何子代理或 workflow。
- 寫入一律 `ONE WRITER = ONE SESSION = ONE LINKED WORKTREE`；不給 `--yolo`／`--dangerously-skip-permissions`；遇 429／額度用完換管道不重試。
