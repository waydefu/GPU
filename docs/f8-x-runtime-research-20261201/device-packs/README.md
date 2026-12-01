# F8-X 實機任務包

> 這些任務包**尚未執行**。本研究在雲端完成，沒有碰手機。每個任務包須在使用者授權後，由手機上的代理依 [`AGENTS.md`](../../../AGENTS.md)、`HANDOFF.md` 與 `mem:global/f8-workstation` 執行；結果另存 append-only 的 `evidence/session/f8-x/<pack>-YYYYMMDD/`（含 `sha256sums.txt`，不含 raw logcat）。
> 共通紅線：不碰 Stable `com.termux.x11`／`:1`；不殺任何非本任務建立的程序；不改現役 `out8/`、`shard2/`、`f8desk*`、`f8-shard`、`f8-offload`、`f8-git`、Hybrid 2.0；MemAvailable < 1500 MB 即停；CPU > 85 °C 或電池 > 42 °C 即停；門檻先寫進 `FREEZE.md` 並雜湊後才跑。

各包的優先順序與裁決依 Fable 裁決後的 [`10-MVP-AND-EXPERIMENTS.md`](../10-MVP-AND-EXPERIMENTS.md)；尚待撰寫的任務包（P-CA1(a)／(b)、CA-3 link vs rename、git 設定來源核對、EXITKILL 回歸）見 [`11-ENGINEERING-TASKS.md`](../11-ENGINEERING-TASKS.md)；凍結門檻寫在各包的 FREEZE 範本。本頁只列操作。

## DP-00 能力探針（`f8x-probe.c`）

目的：一次回答「非 Root app 程序在這台手機上能用哪些核心機制」，取代散落的間接證據（事實表 A 節的「無證據」項）。

```sh
# Termux 原生
clang -O2 -Wall -o f8x-probe f8x-probe.c
./f8x-probe --red            # 應紅：必須出現 "killed"，否則整包 INVALID
F8X_CTX=termux-native ./f8x-probe > probe-native.jsonl
# PRoot guest 內（同一個執行檔，經 bind 可見）
F8X_CTX=proot-guest ./f8x-probe > probe-guest.jsonl
```

探針逐項在子程序執行（被 SIGSYS 殺也只記一列）：seccomp TRAP／ERRNO／USER_NOTIF、Syscall User Dispatch、io_uring、userfaultfd、inotify（含 `max_user_watches`）、fanotify、逐核 `sched_setaffinity`＋`sched_getcpu`、`perf_event_open`（軟體與硬體計數器、`perf_event_paranoid`）、memfd seal、RW→RX／RWX、`MAP_FIXED_NOREPLACE`、`pidfd_getfd`、`process_vm_readv`、clone3、Landlock ABI、rseq、faccessat2、openat2、cpufreq／cpuidle sysfs 可讀性、時鐘解析度、hypervisor 節點（`/dev/gunyah`、`/dev/kvm`、`/sys/hypervisor/type`、`/dev/vhost-vsock` 是否存在；供 H-O8 參考）。不改變程序樹以外的任何狀態。

注意：`/dev/gunyah` 不存在**不能**推翻 H-O8（primary VM 未必看得到管理節點）；H-O8 的決定性證據是 DP-01 的 `pipepp` 同核／跨核差。另以 ADB lane 5038 唯讀查 `getprop | grep -i -E 'hypervisor|gunyah|virt'`（與 R06 的 AVF 查詢合併；測完 `adb -P 5038 kill-server`）。

雲端試跑（`CLOUD-x86_64-VM`，僅證明探針本身可用）：原生全部 ok；PRoot 內 `seccomp_ret_trap_sigsys` 的 handler 不執行（與裝置 Step 1 觀察一致，根因見 Opus 報告 O4）。aarch64 交叉編譯通過（glibc 標頭；Bionic 需在手機上編）。

## DP-01 tracer／tracee 同核配置（`dp01-run.sh`）

目的：驗證 H-O1「PRoot 每 stop 成本主要是跨 CPU 喚醒；把 tracer 與 tracee 放在同一顆 CPU 可大幅降低」。這是零程式碼改動、可完全回退的槓桿；雲端已量到 `git status` 1.58–1.70×（R03，`-r /` 無 `-l`）與 1.9–2.12×（Opus O1 與 Haiku H2 重跑，`-r / -l -w`）——兩種配置分開列——以及單 stop 約 7.3×，但 VM 的跨 vCPU 喚醒比裸機貴，**手機上的幅度未知**。

準備（全部在一個新的 job 目錄，例如 `~/f8x-dp01-<日期>/`，路徑須在 guest 內同路徑可見）：

1. 複製凍結基準 `~/build/proot-fast/baselines/fast9-09c-20261127/out8/` 到 `<job>/out8/`，核對 `bin/proot-fast8` SHA256 = `4a6bc677…`（腳本會再驗一次）。**不使用現役 `out8/`。**
2. 複製 `evidence/session/proot/ptrace-step0-20261201/bench.py` 到 `<job>/bench.py`（沿用 Step 0 的工作負載與輸出雜湊比對）。
3. 複製本目錄的 `f8x-pin.py`、`f8x-mechbench.c`、`f8x-probe.c`、`dp01-run.sh`。
4. 在 PRoot guest 內執行 `python3 dp01-gen-runner.py <job>` 產生 `run-copy.sh`（只讀現役 tracer 的 cmdline／environ）。
5. 依 [`dp01-FREEZE.template.md`](dp01-FREEZE.template.md) 寫 `<job>/FREEZE.md`（腳本會檢查 4 個門檻 key 是否存在，缺一即停）。
6. 熱態：沿用 `scripts/stage76_thermal_settle.py` 的穩定條件後再開始。

執行（Termux 原生，非 PRoot 內）：`termux-bg-run bash <job>/dp01-run.sh <job>`。

配置矩陣：mechbench（含 `pipepp` 純喚醒對照）`tracer,tracee` ∈ {未綁, 2,2, 2,3, 2,6, 6,6}；工作負載 ∈ {U 未綁, S2 全在 cpu2, S6 全在 cpu6, C23 全在 cpu2–3, X26 tracer 在 2／tracee 在 6（應紅：預期不快於 U）}；ABAB 兩輪；另有「不應變」對照：原生 `git status` 綁核與否應在 ±10% 內。

回退：無部署；刪除 job 目錄即可。中止：MemAvailable < 1500 MB、CPU ≥ 85 °C 或電池 ≥ 42 °C（溫度讀不到時停止，除非操作者以 `F8X_ALLOW_NO_THERMAL=1` 明示改用其他方式監看）、探針紅色對照未紅、mechbench 自測失敗、雜湊不符。綁核被拒（`f8x-pin` 退出碼 64／65）或輸出缺檔的格子記為 INVALID（`cells.tsv`），不補跑。預設 4 輪 ABAB（mech 與工作負載都交錯）。原生對照改在 job 目錄內的 repo 複本上以 `GIT_OPTIONAL_LOCKS=0` 執行。`run-copy.sh` 含現役 tracer 的（已過濾）環境變數，**不得發布**。

修訂紀錄：2026-12-01 第二次修補（Haiku 第二輪）：FREEZE 雜湊須於 job 外預先記錄並以 `F8X_FREEZE_SHA256` 傳入（N1）；任一溫度感測器讀不到即停（N3）；原生對照 18 輪（N4）；陽性對照 `wl-pos-burn`（N5）；總時限 `F8X_MAX_SECONDS`（預設 3600）與停止檔 `<job>/STOP`；Stable `:1` 的 PID 為不同 app UID，本包無法自動檢查，仍為 FREEZE 範本中的人工步驟。第一次修補：依 Haiku 反證 H2-03、H3 F-6／F-7／F-8（溫度閘、FREEZE 檢查、INVALID 標記、mech 交錯、原生對照不寫真 index、環境變數白名單）。
