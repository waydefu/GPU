# pnext 凍結文件（先於任何建置與量測寫入；2026-12-01）

授權範圍（使用者在對話中授權，由 Opus 轉達）：**僅限**在雲端隔離目錄建置與量測 `selkies-project/proot-next`；不部署、不碰手機、不改 `/home/user/GPU`、不做系統層安裝（cargo／rustup 用使用者目錄）。所有建置與計時持 `flock $F8X/lab/.bench.lock`（R01 先持鎖，我排在其後，刻意）。雲端 ≠ 手機；proot-next 在 Android app UID 下能否用 USER_NOTIF＝`null`（DP-00 才能回答）。

## 1. 要回答的問題
Fable 裁決 §6：「USER_NOTIF 全面取代 ptrace、proot-next 移植：**維持 NO-GO**；對已是單 stop 的現役無預期優勢，執行緒池只利於多 tracee」。

## 2. 會推翻（或修正）該裁決的條件（先凍結）
比較對象：proot-next（`PN`）對上游 PRoot `c0b2d09`（`UP`，`$F8X/lab/termux-proot/src/proot`）。比值＝`median(UP)/median(PN)`（>1 表示 PN 較快），以 ABBA 區塊配對。
- **E1（單 tracee）**：`git status`（lab repo、`GIT_OPTIONAL_LOCKS=0`、隔離全域設定）`ratio_git1 ≥ 1.5`，**且**配對區塊中 PN 較快者 ≥ 80%。
- **E2（多 tracee，單一 supervisor）**：一個 proot 內 4 個 tracee 同時 `git status`（`git4s`）`ratio ≥ 1.5`，且 PN 較快區塊 ≥ 80%。
- **E3（四個獨立 proot 並行）**：`git4p` 同判準（次要）。
- **E4（微基準）**：`stat` 迴圈（深度 6 路徑）單行程 `stat1`、4 行程 `stat4`：只報 ns／op 與倍率，不作推翻判準，作機制解釋。
判決規則：
1. **推翻 NO-GO（對上游）**：E1 成立。（單 tracee 都 ≥1.5×，則「對單 stop 無優勢」的前提被削弱，需對現役 fast9+09c 做補量。）
2. **NO-GO 維持，且與 Fable 一致**：E1 不成立（ratio_git1 <1.5）且 E2 成立 → 「利益只在多 tracee」被證實。
3. **NO-GO 加強**：E1、E2 皆 <1.15，或 PN 較慢。
4. **未決**：其餘（1.15–1.5 之間）一律標「部分／未決」，不得外推。
- 無效條件：任一臂輸出雜湊與原生不同（正確性失敗）→ 該案例 `INVALID`；區塊起點 `loadavg1 > 1.0` 且等待 120 s 仍未降 → 該區塊標 `FLAGGED`，**不計入判決集**（但保留在 CSV）。A–A 負對照（上游對上游副本）的中位數比值必須在 [0.95, 1.05]，否則整批量測 `INVALID`（雲端噪音過大）。

## 3. 已知偏差（寫在結果之前）
1. **現役 fast9+09c 有 stat-at-enter 等補丁，上游 `c0b2d09` 沒有**（FACT C：補丁 03/04/07/08/09；P1 fast path）。因此「對上游的倍率」**會高估**「對現役的倍率」；任何 `≥1.5×` 都不能直接寫成對現役的預期收益；未達 1.5× 則更強烈支持維持 NO-GO。
2. 雲端 x86_64 Firecracker VM：沒有 Android app seccomp／SELinux、沒有 Gunyah；USER_NOTIF 在此可用不代表 Android app UID 下可用。
3. proot-next 預設執行緒池大小與 spin 參數取預設（`PROOT_THREADS`、`PROOT_SPIN_US` 不調）；另做一格 `PROOT_THREADS=1` 作為「池大小」對照（次要，不入判決）。
4. 4 vCPU，量測時與 4 路並行負載共用 CPU；`git4s`／`git4p` 的並行度被 vCPU 數封頂（R06：M=4 時已 oversubscribed）。
5. proot-next 版本取 `b16628617cd9b5aa3f205ec55b18d13d5ce68844`（v0.3.9，2026-11-29）；rustc 1.97.0；單一版本單一機器。
6. 對照組 UP 是 x86_64 上游建置，與裝置 aarch64 補丁基底相同但不含現役補丁。

## 4. 量測設計
- 案例（`bench.py`）：`git1`、`git4s`（一個 proot 內 `sh -c` 並行 4 個 git）、`git4p`（4 個獨立 proot）、`stat1`、`stat4`（`statloop`，`-n 100000`，`-p 1|4`）。rootfs 皆 `-r /`（與先前研究員的上游用法一致）。
- ABBA：每區塊順序 A B B A（A＝UP、B＝PN）；**每案例 12 區塊＝每臂 24 次**（≥10）。區塊起點等待 `loadavg1 ≤ 1.0`（最長 120 s）。
- 逐次 CSV 欄位：case、arm、block、pos、wall_ms、cpu_user_ms、cpu_sys_ms、loadavg1_start、rc、out_sha、sup_hwm_kb（supervisor 峰值 VmHWM，取自該臂 proot 二進位的後代程序）、sup_threads、n_sup、note、stderr_head。
- 負對照：(a) A–A（UP 對自己的位元組相同副本）`git1` 8 區塊；(b) 輸出等價：原生、UP、PN 的 `git status` stdout 雜湊相同；(c) 紅對照：`proot-next -r /nonexistent… ls` 必須失敗（證明路徑翻譯真的在作用）。
- RSS：supervisor 峰值 VmHWM 與最大執行緒數（取樣間隔約 4 ms）。限制：取樣可能漏掉極短命程序的峰值。
- 功能冒煙（不計時、不硬修）：`ls`、`git status`、`python3 -c`、bash 管線、`-0`、`-b` bind；失敗就記錄。
- 凍結檔：`bench.py`、`statloop.c`、`hygiene.sh`、本檔；SHA-256 寫在 `FREEZE.sha256`，之後若修改任何一個必須在報告「工具錯誤留痕」記載，並重算（舊雜湊保留）。

## 5. 程序衛生（硬性）
- 每個我啟動的程序以**明確 pid**管理：`bench.py` 以 `Popen` 取得 pid，逾時只對該 pid 的 process group 送 SIGKILL；不使用 `pkill`／`killall`；不使用 `pkill -f`。
- 每個量測批次之前與之後執行 `hygiene.sh <R07 工作目錄>`：以 `mapfile -d '' -t A < /proc/<pid>/cmdline` 讀完整 argv，列出 cwd／cmdline 屬於 R07 工作目錄、或 `TracerPid=0 且 Seccomp=2` 的程序；屬於我的孤兒 tracee（失去 tracer、仍帶 seccomp、空轉）必須**以明確 pid** 結束，並把前後結果寫進報告。已知非我的合法程序（如 `sbx-telemetry-collector`，Seccomp=2、TracerPid=0）只列出不動。
- 結束前最終檢查必須顯示：屬於我的程序＝0。
