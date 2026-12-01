# S3 補件（Fable 裁決 §2.9、§7）：CA-1 daemon 記憶體安全證據

> 全部 `CLOUD-x86_64-VM`，不是手機實測。本目錄是**新增檔案**，不改本證據目錄既有的任何檔；既有的 `R01/f8d.c` 是修正前版本，保持原樣。

## `R01-blackbox-fuzz/`（R01，第三輪 R07 交叉回應時產生，2026-12-01 09:08–09:13 UTC）

| 檔 | 內容 |
|---|---|
| `f8d-fuzz.c` | **修正前**解析層＋`-DFUZZ`（只在 fork 前 `_exit`，不改解析）。紅色對照 |
| `f8d-parserfix.c` | 只修解析（`memchr` 保證 NUL 在長度內、`elen` 上限、配置數 `nt+na+ng+64`），**不含**身分閘，用來單獨 fuzz 解析器 |
| `f8d-fixed.c` | 解析修正＋身分閘：`SO_PEERCRED` 驗 uid，`/proc/<peer>/status` 的 `TracerPid` 必須等於訊息中的 T |
| `fuzz.py`、`dummy.c` | 黑箱突變 fuzzer（位元翻轉、截斷、插入、錯誤 `elen`、隨機 T、有無 fd）與假 tracer（environ 5 與 400 項） |
| `asan-pf-1.log`～`asan-pf-3.log` | `f8d-parserfix` 在 seed 1／2／3、各 2000 則下的 sanitizer 輸出：**0 位元組＝0 報告** |
| `asan-fixed.log` | `f8d-fixed` 的 sanitizer 輸出：0 位元組。閘門把多數訊息擋在解析前，所以它不能證明解析器乾淨（這就是另建 `parserfix` 的原因） |
| `red-control-asan-excerpt.md` | 修正前版本兩份日誌（1.7 MB、2.0 MB，超過收錄上限）的計數、原檔 sha256 與第一份報告原文 |

**計數口徑**：R01 報告的「seed1 899 筆、seed2 1074 筆」＝ASan 報告數＋UBSan `runtime error` 行數（504＋395、592＋482）。兩種 sanitizer 都在同一行（`f8d-fuzz.c:37`）報同一個寫入越界，所以這不是 899 個獨立缺陷；獨立缺陷是兩個（`handle` 的 heap 寫入越界、`split0` 的 stack 讀取越界）加一個設計缺陷（T 由 client 自報）。

**已知限制（保留原樣，不美化）**：
- 這是**黑箱突變** fuzz，不是覆蓋導向；「0 報告」不等於無缺陷。Fable 裁決 §3 閘門第 3 條要求覆蓋導向 fuzz，由 R07 補做，完成後另存於本目錄的新子目錄。
- 修正前日誌原檔沒有收錄，只收雜湊與摘錄；`asan.log`、`asan-o2.log` 各對應哪一個 seed，原始執行指令沒有留存（依時間戳推斷 `asan.log` 先跑），不作判決依據。
- 修正版沒有重跑功能測試與計時（R01 交叉回應 §1(b) 已註明 `未驗證`）。
