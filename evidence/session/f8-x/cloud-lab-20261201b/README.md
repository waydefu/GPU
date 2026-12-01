# F8-X 雲端實驗室（續）：PR #72 合併後的補件（2026-12-01，`CLOUD-x86_64-VM`）

> 前一個目錄 [`cloud-lab-20261201/`](../cloud-lab-20261201/README.md) 已隨 PR #72 發布，依治理規則不再修改；之後的原始資料收在這裡。全部是雲端 x86_64 VM，不是手機實測。研究文件見 [`docs/f8-x-runtime-research-20261201/`](../../../../docs/f8-x-runtime-research-20261201/README.md)。

| 子目錄 | 內容 |
|---|---|
| `S2b/` | R01 依 Haiku H3S2-1～13 修正 relay daemon（`f8d3.c`、`f8c3.c`）：fork 失敗回 125 並以守衛拒絕對 −1／0／1 送訊號、並行上限 32、常駐 TTL 3600 s、送 pid 前斷線不重跑、sun_path 長度檢查、子行程 SIGPIPE 重設、紅色對照改編譯期選項；故障注入、上限、常駐 RSS（約 4.2 MB／請求）、語意清單與 fuzz 輸出。`R01/NOT-PUBLISHED.tsv` 列出未收錄的執行檔（雜湊） |
| `S1Q/` | R01 在孤兒清掉後的安靜時段重跑（持量測鎖、loadavg1 < 1.5 閘門，90 筆樣本 loadavg1 皆 1.42–1.47）：v1／v1.5／v2r p50 141.7／106.0／17.4 ms（各 n=30），逐次 CSV |
| `CA1-PACKS/` | R01 的 P-CA1 任務包報告（`packs-report.md`）、雲端乾跑腳本、`f8d3→f8d4` 差異、乾跑 job（`dry/A1`–`A6` 為 `dp-ca1a`、`B1`–`B7` 為 `dp-ca1b`、`rss32/` 為 32 個常駐全滿的 RSS：約 129 MiB，PSS 約 37 MiB）。裝置包本體在 `docs/.../device-packs/ca1/`。`NOT-PUBLISHED-dry.tsv` 列出未收錄的執行檔、大型原始輸出與含 tracer 環境的 `run-copy*` |
| `R07-pnext/` | 使用者授權後的 proot-next 雲端建置與量測（commit `b166286`、rustc 1.97.0）：單 tracee `git status` 1.40×（凍結門檻 1.5×，未達，NO-GO 維持）、4 tracee 同一 supervisor 1.96–1.99×、四個獨立 proot 1.41–1.46×；關掉 git 平行 lstat 後 0.92×。原始碼樹與執行檔不收錄（`NOT-PUBLISHED.tsv`） |
| `OPUS/orphan-spin-evidence.txt` | 16 個失去 tracer、仍帶 seccomp 的孤兒 tracee 在空轉的證據（每個 pid 的指令列、啟動時間、CPU tick），以及結束它們的紀錄；這些是 Opus 測試的遺留，判讀見 `rounds/OPUS-POST-VERDICT.md` P5 |

敏感資訊：以環境變數實際值比對，唯一命中是工作區路徑中的 session UUID（不是憑證）。雜湊：[`sha256sums.txt`](sha256sums.txt)（不含本 README 與 sha256sums.txt）。
