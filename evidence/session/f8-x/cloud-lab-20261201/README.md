# F8-X 雲端實驗室原始資料（2026-12-01）

> **全部是 `CLOUD-x86_64-VM`**：Firecracker VM（Intel Xeon 2.1 GHz、4 vCPU、16 GB、kernel 6.18、Ubuntu 24.04、glibc 2.39、git 2.43），**不是手機實測**。PRoot 為上游 `termux/proot` `c0b2d09` 的 x86_64 建置；git 2.55.0 由原始碼建置（O9）。計時實驗依研究規則持 `flock` 量測鎖；未持鎖者在原檔或報告中標 `NOISY`。研究文件與判讀見 [`docs/f8-x-runtime-research-20261201/`](../../../../docs/f8-x-runtime-research-20261201/README.md)。

## 收錄範圍（published subset）

研究工作區保留了更多檔案；這裡只收**判決依據那一份**：

- `OPUS/`：首席研究員的全部腳本與輸出（t1–t3、O1、O2、O9、O10、自送訊號測試、`f8x-mechbench` v1／v2 原始碼、證據篩選腳本 `select_evidence.py`）。
- `OPUS/lab/`：Opus 在第一輪前放在共用 lab 的 t1–t3 腳本與輸出（Haiku H1R2 指出原先未收錄）；`OPUS/o10c-*`：O10 每臂 n=5 重複；`OPUS/trace-*.json`：O9 的 `GIT_TRACE2_EVENT` 輸出。
- `HAIKU-H2/`：Haiku H2 第二輪持鎖重跑 O1 的 ABBA／BAAB 腳本與原始 JSON。
- `R01/`～`R07/`：各研究員報告（`rounds/`、`reports/`）中**以檔名引用**的結果檔與產生它們的腳本，由 `select_evidence.py` 的引用比對選出（同名檔在不同子目錄時全部收錄）。

**未收錄**：所有編譯產物與 ELF 二進位（治理規則禁止）、測試產生的 repo 複本與大量 fixture、超過 900 KB 的檔（例如 R01 的 ASan 長日誌、R06 的完整 strace），以及研究員工作區中未被報告引用的中間檔。這些只存在於研究會話的暫存工作區，會話結束後不保證保留。

## 敏感資訊檢查（收錄前）

- 以容器內所有名稱含 token／secret／key／auth／session／cred／pass 的環境變數的**實際值**比對每個候選檔：唯一命中的是 `CLAUDE_CODE_SESSION_ID`，它的值就是工作區路徑中的 UUID（非存取憑證，且已出現在已發布的研究文件路徑中）；任何存取權杖、雲端金鑰的值都沒有出現。
- 已排除含 `token=`、`secret=` 等樣式的檔；治理檢查（`scripts/check-governance.py freeze`）另掃描憑證與帶 port 的區網端點。

## 已知的工具錯誤（保留原樣）

- `OPUS/o2-mechbench-NOISY-unlocked.txt`：未持鎖的一組，不作判決依據。
- `OPUS/o10-exitkill-first-attempt-INVALID.txt`：第一版 O10 測試把標記當 `sleep` 參數、`pgrep -f` 比對到自己的指令列，結論作廢。
- 各研究員報告中的「工具出錯留痕」段落所指的錯誤版本檔（若被引用）亦原樣收錄。

## 裁決後補件（Fable 裁決 §7，新增子目錄，不改上列既有檔）

- [`S3/`](S3/README.md)：R01 修正後 daemon（`f8d-fixed.c`、`f8d-parserfix.c`）、黑箱 fuzz 腳本、修正版 0 報告的 sanitizer 輸出、修正前紅色對照日誌的計數與摘錄；R07 的覆蓋導向 fuzz 完成後另收於此。
- [`S4/`](S4/README.md)：R03 的 mechbench 跨核自旋臂、逐格頻率記錄腳本、DP-01 門檻統一範本與雲端輸出。
- [`S4b/`](S4b/README.md)：Haiku H2 對 S4 的複核全文與 R03 依此重寫的 DP-01 任務包（`device-packs/` 已改用此版）、離線測試。
- [`OPUS-POST/`](OPUS-POST/README.md)：裁決後 Opus 的補充：O9 更正（`git status` 會自動重啟 fsmonitor daemon）、Claude 的 git 設定層雲端觀察、共用守護函式庫自測、DP-CA3 任務包雲端乾跑。
- S1／S2（R01 的 v1.5 原型與 relay 模式）完成後另開子目錄。

補件檔的雜湊**附加**在 `sha256sums.txt` 末尾，既有行不改。

雜湊：[`sha256sums.txt`](sha256sums.txt)（不含本 README 與 sha256sums.txt 本身）。
