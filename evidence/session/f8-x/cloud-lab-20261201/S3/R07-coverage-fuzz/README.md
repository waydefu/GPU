# S3／R07：CA-1 daemon 解析層的覆蓋導向 fuzz（裁決 §3 C 語言閘門第 3 條）

> `CLOUD-x86_64-VM`。R07 產出，2026-12-01。報告原文 `s3-report.md`；黑箱 fuzz 與修正版原始碼見上一層 [`../R01-blackbox-fuzz/`](../R01-blackbox-fuzz/)。

libFuzzer（clang 18.1.3，`-fsanitize=fuzzer,address,undefined`），每格 120 s × 種子 1／2／3。判準、語料與預算寫在 `FREEZE.md`。

| 版本 | 結果 |
|---|---|
| 紅色對照（修正前 `f8d`）redA／redB（凍結語料） | 6／6 在 7 個輸入內報 `split0` stack 讀取越界——因為凍結語料本身含觸發種子 |
| 紅色對照 redC（乾淨語料，**事後增補**，見 `FREEZE.md` 增補 A） | 3／3 在 120 s 內由 fuzzer 自行找到兩個缺陷：`handle` heap 寫入越界（每種子 193–235 個 crash 檔）與 `split0` 讀取越界（23–48 個）；另有 1–4 個 crash 檔無法單獨重放，原因未查 |
| 修正版 A（只修解析）fixedA（凍結語料）、fixedC（乾淨語料） | 6／6：ASan、UBSan、crash、timeout、OOM 皆 0；`reached_end` 68,656–206,249（凍結門檻 ≥1000） |
| 修正版 B（解析＋`SO_PEERCRED`／`TracerPid` 身分閘）gateB | 3／3：皆 0；`reached_end` 72,316–84,573（證明 fuzz 穿過身分閘） |
| Rust 版解析層（Haiku H1R2-7 要求補存） | 慣用寫法 0 panic；直譯 C 寫法 110–140 panic／2002 則（fuzzer 含 `os.urandom`，與第二輪數字不逐位元相同） |

**過程缺失（保留原樣，不美化）**：
- 第一批（`v1/`）的修正版 9 格全部在 11–24 s 因 **harness 自己的記憶體洩漏** OOM，判 `INVALID` 並保留；修正 harness 後 12 組全部以新批次重跑（`FREEZE.md` 增補 B）。
- 乾淨語料紅對照是看到首批結果之後才加的增補。
- 雲端 S3 的 `FREEZE.md` 沒有在 job 目錄外記雜湊（裝置任務包才有這個要求），增補也寫在同一檔內，所以「主體先於任何 fuzz 寫成」只能依 R07 的陳述。
- 界限：只覆蓋解析層；覆蓋率早期飽和（50／53 邊）；ASan 偵測不到棧陣列內的未初始化讀取，未用 MSan；身分閘的語意未驗，只驗其無記憶體錯誤。0 報告不等於無缺陷。

未收錄：fuzz 執行檔（ELF）與 crash 輸入、最終語料（二進位），以目錄彙總的 manifest 雜湊列在 `NOT-PUBLISHED.tsv`。
