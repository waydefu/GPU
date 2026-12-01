# ET-04 重跑凍結文件（ET-03 硬化後；先於任何 fuzz 執行寫入，2026-12-02，Opus，`CLOUD-x86_64-VM`）

沿用 S3（`../../cloud-lab-20261201/S3/R07-coverage-fuzz/FREEZE.md`，含增補 A、B）的工具、語料、預算與判準，只改下面列出的部分。

## 受測版本
- 紅對照：`src/red_f8d-original.c`（與 S3 相同的修正前 `f8d`）。
- `f8d4`：`docs/.../device-packs/ca1/f8d4.c`，即手機 DP-CA1B 判 GO 的版本；**它從未被 fuzz 過**（S3 測的是更早的 `f8d-fixed`）。
- `f8d6`：`docs/.../device-packs/ca1/f8d6.c`，即 ET-03 硬化版，以 `-DF8D_TRACER_EXE='"/fz/proot"'` 編譯。

## Harness v3（`harness3.tmpl.c`）
R07 harness v2 加一件事：`readlink("/proc/<n>/exe")` 回傳 `FZ_EXE`（預設 `/fz/proot`）。其餘替換不變。`gen` 規則同 S3：`#ifdef FUZZ _exit(0)` 改為計數後 `_exit`，原 `slurp` 改名停用。編譯旗標同 S3：`-g -O1 -fno-omit-frame-pointer -fsanitize=fuzzer,address,undefined -fno-sanitize-recover=undefined`（clang 18.1.3）。雜湊見 `src.sha256`、`bins.sha256`。

## 語料、預算、指令
- 語料：S3 的乾淨語料 `corpus_clean/` 11 檔（雜湊與 S3 發布的 `corpus_clean.sha256` 逐列相同），每次執行先複製到獨立目錄。字典 `f8d.dict` 同 S3。
- 種子 S ∈ {1,2,3}；每格 `-max_total_time=120`。
- 共通參數：`-seed=<S> -max_len=2048 -use_value_profile=1 -detect_leaks=0 -print_final_stats=1 -dict=f8d.dict`。
- 紅對照加 `-fork=1 -ignore_crashes=1`（同 S3 redC）；`f8d4`、`f8d6` 不加，必須跑滿 120 s。
- 允許清單應紅對照 `f8d6-wrongexe`：harness 的 `readlink` 回 `/fz/other`（不在清單）；種子 1，`-max_total_time=60`。
- 平行度：同時最多 3 格（4 核）。

## 判準（先凍結）
1. **harness 有效**（同 S3 判準 1C）：紅對照每個種子在 120 s 內，都要找到 ≥1 個 `split0` 讀取類錯誤，且 ≥1 個 `handle` 內的 heap-buffer-overflow WRITE（逐一重放 crash 檔，依 ASan 首框架分類）。任一種子不滿足 → 整批 `INVALID`，`f8d4`／`f8d6` 的結果不得當作 PASS。
2. **通過**：`f8d4`、`f8d6` 各 3 種子 × 120 s，ASan／UBSan 錯誤、crash、timeout、OOM 全部為 0。
3. **穿過閘**：`f8d4`、`f8d6` 每格 `reached_end ≥ 1000`；為 0 → 該格 `INVALID（閘未被穿過）`，不計為 PASS。
4. **允許清單閘會擋**：`f8d6-wrongexe` 的 `reached_end` 必須為 0（為 >0 → 允許清單在 harness 中沒有作用，判準 3 對 `f8d6` 的「穿過閘」不含允許清單，整批標註）。
5. 0 報告不等於沒有缺陷；結論只限「120 s × 3 種子 × 本 harness」的覆蓋範圍。棧陣列內的未初始化讀取 ASan 偵測不到（例如 `f8d4` 漏掉的 `buf[n]=0` 這類問題不在可偵測範圍），也沒有用 MSan。

## 不在範圍
與 S3 相同：`fork`／`execv`／`ppoll` 迴圈與 `main`（含記憶體閘 `mem_ok`），以及 cmsghdr 解析；也不含 aarch64／Bionic。
