- Codex／Hermes／AGY 派子代理前量 `MemAvailable`，並把正在跑的重指令算進去，依下表取檔位，表內數字是**硬上限**（由 `scripts/f8_dispatch_params.json` 產生，`f8-rules sync` 重寫；Claude Code 由 f8-route 在派出當下套用同一張表）；這三個客戶端自己的子代理另以唯讀合計 4、writer 1 為上限，同樣受表的記憶體門檻約束：

  | `MemAvailable` | Claude 唯讀 | Claude writer | 外部 CLI（Hermes＋AGY 合計） |
  |---|---|---|---|
  | 低於 1500 MB 不開 | 0 | 0 | 0 |
  | 1500–3000 MB | 4 | 1 | 0 |
  | 3000–4100 MB | 8 | 3 | 0 |
  | 4100 MB 以上 | 8 | 3 | 2 |
  | 4500 MB 以上，且本機沒有瀏覽器或 e2e 在跑 | 12 | 5 | 2 |
