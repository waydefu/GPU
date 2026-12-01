# S3 凍結文件（先於任何 fuzz 執行寫入；2026-12-01）

## 目標
對 R01 的 CA-1 daemon `f8d` 解析層做**覆蓋導向** fuzz（libFuzzer，clang 18.1.3，`-fsanitize=fuzzer,address,undefined -fno-sanitize-recover=undefined`），含紅色對照。

## 受測版本（原始檔已複製到 `src/`，SHA-256 見 `src.sha256`）
- 紅對照：`src/red_f8d-original.c`＝R01 `f8d-fuzz.c`（＝`v2/f8d.c` 加一行 `#ifdef FUZZ _exit(0)` 的解析後出口；R01 已 diff 驗證解析邏輯相同。我另存未修改原版 `src/orig_f8d-v2-unmodified.c` 供比對）。
- 修正版 A（解析修補，不含身分閘）：`src/fixed_f8d-parserfix.c`＝R01 `f8d-parserfix.c`。
- 修正版 B（解析修補＋`SO_PEERCRED`＋`TracerPid` 身分閘）：`src/gate_f8d-fixed.c`＝R01 `f8d-fixed.c`。harness 以假的 `getsockopt` 回 `uid=getuid()`、`pid=77`，假 `/proc/77/status` 回 `TracerPid: 1234`，因此 fuzz 必須「猜中 T=1234」才能通過閘進入解析（以 `-use_value_profile=1` 引導）。

## Harness（`harness.tmpl.c`，由 `gen.py` 產生 `h_{red,fixed,gate}.c`）
- 不改解析邏輯。只替換：`recvmsg`→由 fuzz 資料供應（上限同原版 `sizeof buf-1`）；`slurp(/proc/<T>/{cmdline,environ,status})`→合成 blob（malloc 配置同原版 `1<<16` 以上，使 ASan 能偵測越界）；`_exit`→`longjmp` 回測試入口；`dprintf`→空操作；`FUZZ` 出口前插入計數器 `fz_reached_end`（證明 fuzz 確實走完整個解析與 argv 組裝）。
- 輸入格式：第 0 位元組低 2 位元選 tracer 環境變數數量 {5, 70, 400, 4000}（原版缺陷 ① 需 >約 60 個）；其餘位元組為 client 訊息。
- 環境變數 `FZ_ONLY_SMALL=1` 把 tracer 環境固定為 5 個（用於隔離缺陷 ②，讀取溢位）。
- 已知侷限：棧上 `buf[1<<17]` 內部「讀過 n 之後的未初始化資料」ASan 不報（只有越過整個陣列才報）；MSan 未用。

## 凍結的語料與預算
- 起始語料：`corpus/` 13 個檔（`sha256 corpus.sha256`）；字典 `f8d.dict`。
- 指令（所有受測版本相同）：`./fz_<v> -seed=<S> -max_len=2048 -max_total_time=<T> -use_value_profile=1 -detect_leaks=0 -print_final_stats=1 -artifact_prefix=<dir>/ <corpus_copy_dir>`（語料先複製到每次執行的獨立目錄，避免互相污染）。
- 種子：S ∈ {1, 2, 3}。
- 時間預算：紅對照每階段 **T=120 s**（遇首個錯誤即停，記錄 time-to-first-crash）；修正版每次 **T=120 s 跑滿**（不得提前停）。
- 紅對照階段 A：`FZ_ONLY_SMALL` 未設（完整選擇器）；階段 B：`FZ_ONLY_SMALL=1`（隔離缺陷 ②）。

## 判準（先凍結）
1. **紅對照有效**：紅對照每個種子在階段 A 於 120 s 內報出 ≥1 個 ASan／UBSan 錯誤；且階段 B 每個種子於 120 s 內報出 ≥1 個讀取類錯誤（`stack-buffer-overflow`／`heap-buffer-overflow` READ／`global-buffer-overflow`）。**任一種子未報＝harness INVALID（不是 PASS）**，修正版結果作廢。
2. **修正版通過**：修正版 A 與 B 各 3 種子×120 s：ASan／UBSan 錯誤 0、crash 0、timeout 0、OOM 0。
3. **有效性**：修正版 A 每次 `reached_end ≥ 1000`（證明 fuzz 實際走到組 argv 之後）；修正版 B 若 `reached_end = 0`（猜不中 T=1234）→ 該格標 `INVALID（閘未被穿過）`，不計為 PASS；B 的結論僅限「閘本身無錯誤」。
4. 輸出（stdout／stderr、`-print_final_stats`、`cov:`／`ft:`／`corp:` 行、crash 輸入檔）全部存檔於 `logs/` 與 `artifacts/`；覆蓋率另以 `-print_coverage=1` 對修正版 A 的最終語料重放一次輸出（`logs/coverage-*.txt`）。
5. 0 報告≠無缺陷；結論限於「120 s×3 種子×本 harness」的覆蓋範圍。

## 不在範圍
`fork`／`execv`／`ppoll` 迴圈與 `main`（FUZZ 出口之後）；`recvmsg` 的 cmsghdr 解析（harness 以 `msg_controllen=0` 略過）；aarch64／Bionic ABI。

---
## 增補 A（2026-12-01，在看到首批紅對照結果之後、執行增補實驗之前寫入；誠實標記為「事後增補」）
**原因**：首批紅對照 6 次（redA／redB×3 種子）都在 7 個輸入內報錯（`stack-buffer-overflow` in `split0`），因為凍結語料中的 `elen_big`／`elen_max` 兩個種子**本身就含觸發缺陷 ② 的輸入**；這證明 harness 能報錯，但**不能證明覆蓋導向 fuzz 自己找得到**，也沒有展示缺陷 ①（tracer environ >60 個造成 argv 堆積寫入溢位）。判準 1 在字面上已滿足，但我不接受它作為「覆蓋導向有效」的證據，故增補：
- **紅對照 C（乾淨語料）**：從語料移除 `elen_big`、`elen_max`（其餘 11 個種子不變，存於 `corpus_clean/`，hash 見 `corpus_clean.sha256`），對 `fz_red` 以 `-fork=1 -ignore_crashes=1` 跑 3 種子×120 s，完整選擇器；所有 `crash-*` 輸入逐一重放，依 ASan 首個 `#0`／`#1` 框架分類。**判準 1C**：每個種子在 120 s 內找到 ≥1 個缺陷 ②（split0／讀取類）**且** ≥1 個缺陷 ①（`handle` 內 `av[k++]` 的 heap-buffer-overflow WRITE）；任一缺則標「覆蓋導向未能自行重現該缺陷」。
- **修正版對乾淨語料的重複（修正版 A）**：以 `corpus_clean/` 重跑 3 種子×120 s（`fixedC`），避免「修正版只是因語料偏」的疑慮。判準同判準 2。

---
## 增補 B（2026-12-01；v1 修正版 12 次全部 OOM 之後）— 工具錯誤留痕
**事實**：v1 的修正版（fixedA、fixedC、gateB 共 9 次）全部在 11–24 秒時以 `rc=71`（libFuzzer `out-of-memory`，RSS 逾 2048 MB）終止，**沒有任何一次跑滿 120 s**。原因是**我的 harness 缺陷**：原版 `handle()` 在每次呼叫配置 `slurp` 緩衝（64 KB＋128 KB）與 `calloc` 陣列且從不釋放（真 daemon 每連線 fork 後 `_exit`，所以不是缺陷），harness 在同一行程內重複呼叫 `handle()`，記憶體累積。依本檔判準 2（OOM 0）這 9 次一律 **INVALID**，不得當成「修正版通過」或「修正版失敗」。紅對照 v1（redA／redB／redC）在報出錯誤前沒有碰到此問題，結果保留但為一致性全部以 v2 重跑。
**修法（harness v2，不改受測原始碼）**：包裝 `malloc/calloc/realloc/free`，記錄每次輸入內的配置並在輸入結束（含 `longjmp` 提前離開）時釋放；仍使用 ASan 的配置器，故越界偵測不受影響。v1 全部輸出移至 `v1/`。
**其餘凍結項（語料、種子、預算、判準、增補 A）不變**；v2 重跑全部 12 組（redA／redB／redC／fixedA／fixedC／gateB 各 3 種子）。
