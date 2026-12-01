# F8-X 雲端實驗室：v2 daemon 加固（ET-03）與 fuzz 重跑（ET-04）（2026-12-02，Opus，`CLOUD-x86_64-VM`）

> 全部在雲端 x86_64 進行，**不是手機實測**。手機上還沒有建置或執行過 `f8d6`。使用者授權範圍是「雲端先做加固」，不含部署。

## 背景
手機第二輪 DP-CA1B 判 `GO` 的是 `f8d4`。照部署提案，部署前要先補完 ET-03 的剩餘硬化，並依 ET-04 在硬化後重跑覆蓋導向 fuzz。加固版是 `docs/f8-x-runtime-research-20261201/device-packs/ca1/f8d6.c`，與 `f8d4` 的差異見 `HARDENING/f8d4-to-f8d6.diff`。

## `HARDENING/`：建置檢查與功能測試
| 項目 | 結果 |
|---|---|
| 發行建置（`build-f8d6.sh`，gcc 13.3 與 clang 18.1） | 兩種編譯器都 0 警告；`readelf` 6 項全 PASS：PIE、RELRO、BIND_NOW、stack protector、FORTIFY（`__snprintf_chk` 等）、不可執行堆疊（`build-check.txt`、`f8d6-*.hardening.txt`） |
| 應紅對照：去掉所有硬化旗標（`cc-nohard.sh`） | 6 項全 FAIL，腳本 rc=5（`red-hardening-check.txt`） |
| 語意清單（`ca1b-semantic.sh`，arm v2，22 個 G 類項目） | `f8d4` 與 `f8d6` 都是 22／22 PASS，兩張表逐列相同（`sem-*.tsv`）。caller tracer 是由現役同源（標籤 `v5.1.107.92`＋01–09c）建置的 x86 `proot-fast8` |
| 應紅對照：允許清單不含 caller 的 tracer | daemon 回 `rc 125`，client 改在原地執行（guest 的 TracerPid 等於 caller 的）（`functional.txt`） |
| 記憶體閘（以假 meminfo 編譯） | MemAvailable 9 GB → 經 daemon 執行；1 GB → 拒絕、原地執行；檔案不存在 → 拒絕、原地執行（fail closed）；daemon 有記錄拒絕原因 |
| 未測 | 讀完後再驗 TracerPid（防 pid 重用）：需要在兩次讀取之間讓 tracer 結束並重用 pid，這次沒有構造 |

測試用的執行檔沒有發布，雜湊見 `binaries-not-published.sha256`。`drive.sh` 是測試驅動腳本。

## `ET04-FUZZ/`：fuzz 重跑
`FREEZE.md` 先於任何 fuzz 寫入，並在本機 git 提交（`fbc3246`，2026-12-01 16:48:15 UTC）後才開跑（16:48:24 UTC）；它的 sha256 `3dfb0749…3a39` 也記在 job 目錄之外。

| 判準 | 結果 |
|---|---|
| 1．harness 有效（紅對照 redC，乾淨語料） | **MET**：3 個種子都在 120 s 內自行找到兩個已知缺陷：`split0` 讀取越界（42–74 個 crash 檔）與 `handle` heap 寫入越界（219–422 個） |
| 2、3．`f8d4`（3 種子 × 120 s） | **PASS**：0 錯誤、0 crash／timeout／OOM；`reached_end` 157,934–171,239 |
| 2、3．`f8d6`（3 種子 × 120 s） | **PASS**：0 錯誤、0 crash／timeout／OOM；`reached_end` 100,660–199,124 |
| 4．允許清單閘會擋（`f8d6-wrongexe`，60 s） | **MET**：437 萬次輸入，`reached_end` = 0 |

這是 `f8d4` 第一次被 fuzz（S3 測的是更早的 `f8d-fixed`）。界限同 S3：只涵蓋解析層，0 報告不等於沒有缺陷，ASan 測不到棧內未初始化讀取，也沒有用 MSan。`f8d4` 漏掉的 `buf[n]=0` 就屬於這一類，是人工檢查找到的（見 `docs/.../12-REJECTED-AND-FAILURES.md`）。未發布的執行檔與語料見 `NOT-PUBLISHED.tsv`。

## 還沒做（部署前）
- 手機上用 `build-f8d6.sh` 建置並通過 6 項檢查（Termux clang／Bionic；FORTIFY 的符號名稱可能不同，需實際確認）。
- 允許清單要填手機上實際的 tracer 路徑，也就是 `readlink /proc/<TracerPid>/exe` 的結果。
- `readlink /proc/<T>/exe` 在 Android 上的權限檢查與 `/proc/<T>/environ` 相同。`f8d4` 讀 environ 在手機上可行，所以預期可行，但仍需實測。
- 部署設計尚未撰寫：`f8-offload` 如何改走 `f8c3`、daemon 由誰啟動與重啟、如何回退。
