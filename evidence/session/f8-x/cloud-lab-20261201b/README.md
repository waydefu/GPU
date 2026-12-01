# F8-X 雲端實驗室（續）：PR #72 合併後的補件（2026-12-01，`CLOUD-x86_64-VM`）

> 前一個目錄 [`cloud-lab-20261201/`](../cloud-lab-20261201/README.md) 已隨 PR #72 發布，依治理規則不再修改；之後的原始資料收在這裡。全部是雲端 x86_64 VM，不是手機實測。研究文件見 [`docs/f8-x-runtime-research-20261201/`](../../../../docs/f8-x-runtime-research-20261201/README.md)。

| 子目錄 | 內容 |
|---|---|
| `S2b/` | R01 依 Haiku H3S2-1～13 修正 relay daemon（`f8d3.c`、`f8c3.c`）：fork 失敗回 125 並以守衛拒絕對 −1／0／1 送訊號、並行上限 32、常駐 TTL 3600 s、送 pid 前斷線不重跑、sun_path 長度檢查、子行程 SIGPIPE 重設、紅色對照改編譯期選項；故障注入、上限、常駐 RSS（約 4.2 MB／請求）、語意清單與 fuzz 輸出。`R01/NOT-PUBLISHED.tsv` 列出未收錄的執行檔（雜湊） |
| `OPUS/orphan-spin-evidence.txt` | 16 個失去 tracer、仍帶 seccomp 的孤兒 tracee 在空轉的證據（每個 pid 的指令列、啟動時間、CPU tick），以及結束它們的紀錄；這些是 Opus 測試的遺留，判讀見 `rounds/OPUS-POST-VERDICT.md` P5 |

敏感資訊：以環境變數實際值比對，唯一命中是工作區路徑中的 session UUID（不是憑證）。雜湊：[`sha256sums.txt`](sha256sums.txt)（不含本 README 與 sha256sums.txt）。
