# ET-04 第二次重跑凍結文件（f8d6 修正 TracerPid 解析之後；先於本批任何 fuzz 執行寫入，2026-12-02，Opus，`CLOUD-x86_64-VM`）

沿用 `../../cloud-lab-20261202-hardening/ET04-FUZZ/FREEZE.md`（及其沿用的 S3 凍結文件）的工具、語料、預算與記憶體錯誤判準，只改下面列出的部分。

## 為什麼重跑
PR #81 在手機上證實：`f8d6`（`2a288b9`）的 TracerPid 解析沒有錨定行首，peer 把 comm 設成 `TracerPid:<pid>` 就能騙過身分閘。PR #82 已修正。上一批 harness 的假 status 只有 `Name:\tx`，comm 不受 fuzz 控制，而且也沒有判斷「身分閘是否被繞過」的機制，所以抓不到這類問題。

## 受測版本
- 記憶體錯誤紅對照：`src/red_f8d-original.c`，與 S3 相同。
- 身分閘紅對照：`src/f8d6-unfixed-2a288b9.c`，即修正前的 `f8d6`。
- 受測：`src/f8d6-fixed-main.c`，即 main `0b67254` 的 `f8d6`。
- 後兩者都以 `-DF8D_TRACER_EXE='"/fz/proot"' -DFZ_IDENTITY_ORACLE` 編譯。

## Harness v4（`harness4.tmpl.c`）
v3 再加兩件事：
- (a) 假 `/proc/<peer>/status` 改為接近真實的多行格式（Name、Umask、State、Tgid、Ngid、Pid、PPid、TracerPid）。Name 取自 client 訊息第 2 欄（cwd）的前 15 位元組，遇 NUL 截止，換行與反斜線依核心規則跳脫，用來模擬 `prctl(PR_SET_NAME)`。
- (b) `FZ_IDENTITY_ORACLE`：解析走完時，若讀取的 T（`/proc/<T>/cmdline` 的 pid）不等於假 status 的真 TracerPid 1234，就 `abort()`，並印出 `FZ IDENTITY BYPASS`。紅對照 `red` 不開這個檢查，因為它本來就沒有身分閘。
- 字典：S3 的 `f8d.dict` 再加一個 `"TracerPid:"`。
- 開跑前的手工檢查（不屬於本批，也沒有放進語料）：手工冒充輸入讓 unfixed 觸發 `FZ IDENTITY BYPASS`，fixed 則沒有走到結尾；合法輸入兩者都走到結尾。

## 指令與預算
- 共通：`-seed=<S> -max_len=2048 -use_value_profile=1 -detect_leaks=0 -print_final_stats=1 -dict=f8d.dict`；語料是 S3 的乾淨語料 11 檔，每次執行先複製到獨立目錄。
- `redC`（`fz_red`）與 `unfixed`（`fz_unfixed`）：`-fork=1 -ignore_crashes=1`，種子 1／2／3，各 120 s。
- `fixed`（`fz_fixed`）：不加 fork，種子 1／2／3，各 120 s 跑滿。
- `fixed-wrongexe`（`readlink` 回 `/fz/other`）：種子 1，60 s。
- 平行度：同時最多 3 格。

## 判準（先凍結）
1. **記憶體 harness 有效**（同前）：`redC` 每個種子在 120 s 內，都要找到 ≥1 個 `split0` 讀取越界，且 ≥1 個 `handle` heap 寫入越界（逐一重放 crash 檔分類）。不滿足 → 整批 `INVALID`。
2. **身分檢查有效**：逐一重放 `unfixed` 的 crash 檔，分類出 `FZ IDENTITY BYPASS`。3 個種子都找到 → `MET`；1–2 個 → `PARTIAL`；0 個 → `NOT MET`。若 `NOT MET`，`fixed` 的「0 次繞過」不構成身分閘的證據，只剩記憶體錯誤的結論；身分閘改以 `test-f8d6-gate` 與端到端冒充測試為準。
3. **fixed 通過**：3 種子 × 120 s，ASan／UBSan 錯誤、crash（含 `FZ IDENTITY BYPASS`）、timeout、OOM 全部為 0，且每格 `reached_end ≥ 1000`。`reached_end` 為 0 → 該格 `INVALID`。
4. **允許清單會擋**：`fixed-wrongexe` 的 `reached_end` = 0。
5. 0 報告不等於沒有缺陷；範圍只到解析層，不含 `main`、記憶體閘、fork 之後的流程；沒用 MSan。
