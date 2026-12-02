# F8-X 實機任務包

> 首輪（2026-12-01）與第二輪（2026-12-01～02）已由手機本機會話執行，結果見 `evidence/session/f8-x/DEVICE-RUN-20261201.md` 與 `DEVICE-RUN-R2-20261202.md`。任務包本身在雲端撰寫與乾跑。每個任務包須在使用者授權後，由手機上的代理依 [`AGENTS.md`](../../../AGENTS.md)、`HANDOFF.md` 與 `mem:global/f8-workstation` 執行；結果另存 append-only 的 `evidence/session/f8-x/<pack>-YYYYMMDD/`（含 `sha256sums.txt`，不含 raw logcat）。
> 共通紅線：不碰 Stable `com.termux.x11`／`:1`；不殺任何非本任務建立的程序；不改現役 `out8/`、`shard2/`、`f8desk*`、`f8-shard`、`f8-offload`、`f8-git`、Hybrid 2.0；MemAvailable < 1500 MB 即停；CPU > 85 °C 或電池 > 42 °C 即停（計時包開跑前先確認手機「效能模式」已關閉，並用本目錄的 [`burst-probe.py`](burst-probe.py) 預檢，見手冊 §1 第 3 項；它與 `evidence/session/f8-x/dp-ca1b-r2-20261201/burst-probe.py` 逐位元相同，不屬於任何包的判決）；門檻先寫進 `FREEZE.md` 並雜湊後才跑。

各包的優先順序與裁決依 Fable 裁決後的 [`10-MVP-AND-EXPERIMENTS.md`](../10-MVP-AND-EXPERIMENTS.md)；尚待撰寫的任務包（P-CA1(a)／(b)、CA-3 link vs rename、git 設定來源核對、EXITKILL 回歸）見 [`11-ENGINEERING-TASKS.md`](../11-ENGINEERING-TASKS.md)；凍結門檻寫在各包的 FREEZE 範本。本頁只列操作。

## 修訂紀錄：v2（2026-12-01，手機首輪實驗後）

手機首輪（`evidence/session/f8-x/DEVICE-RUN-20261201.md`）找到 5 個任務包工具缺陷，雲端乾跑沒有抓到。當時手機端以寫入各 FREEZE §E 的暫時解法繞過，凍結檔沒有修改。v2 修正如下（新 attempt 才適用；已凍結的 attempt 不重判）：

1. `f8x-guard.sh`：CPU 溫度略過 `*trip*` zone（`cpu-hw-trip-*` 恆為 95000 的跳脫門檻，不是溫度）。
2. `f8x-guard.sh`：電池節點 `power_supply/battery/temp` 讀不到時，改讀 type 為 `battery` 的 thermal zone（m°C ÷ 100）；42 °C 門檻不變。讀不到檔案時不再往 stderr 噴錯。
3. `dp-exitkill-run.sh`：`fast9_regress` 改在 guest 內用 `gcc` 編譯（透過剛建好的基準版 PRoot），不再用 Termux clang（後者產出 Bionic 執行檔，guest 無法執行）。
4. `dp-gitcfg-probe.py`：改以環境中是否有 `CLAUDECODE`（只記有無）判定是否為 Claude 衍生的呼叫。`f8-offload` 之後祖先鏈看不到 claude，但環境變數會被轉送。selftest 加了應紅對照。
5. `termux-bg-run` 只接受一個腳本路徑，所以改用 [`launch.template.sh`](launch.template.sh) 包一層。

**v3 補充（2026-12-02）**：
- `ca1/dp-ca1b-run.sh` v3：FREEZE 的 `V2_DAEMON=f8d7` 讓 v2 臂改用 Rust daemon `f8d7`（B2），client 改用 `f8c4`。
- 新增 DP-FCNG。
- 交接見 [`../15-HANDOFF-PHONE-20261202.md`](../15-HANDOFF-PHONE-20261202.md)。

**v2 補充（PR #77 手機審閱後）**：
- `launch.template.sh` 升為 v3。`termux-bg-run` 啟動的程序會**阻擋** SIGPIPE（還有 SIGINT、SIGQUIT、SIGUSR1），而且會一路繼承給 runner 與 guest。這和日常 Claude Bash 不同，也是首輪 DP-CA1B 兩項語意差異的真正來源。
- v3 啟動器先清空訊號遮罩、把 SIGPIPE 設回預設，再啟動 runner；兩種狀態都寫進 `launch.out`。若 SIGPIPE 仍被阻擋或忽略，就拒絕開跑。**所有包都用它。**
- 曾短暫加入的 `f8d5` 與補丁 16 已撤回（[`rounds/OPUS-POST-VERDICT.md`](../rounds/OPUS-POST-VERDICT.md) P10–P11）。
- 讀 `SigIgn`／`SigBlk` 請用 `sed`：在 Bash 工具裡 `grep` 會被改寫成 `rtk grep`，而 `rtk` 與 gawk 會讓自己忽略 SIGPIPE。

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

## DP-01 tracer／tracee 同核配置（`dp01-run.sh`＋`dp01-judge.py`）

目的：以**工具層牆鐘**（實驗副本 fast9+09c 的 `git status`，非回合端到端）判定「同核(S2) 對 未綁(U)」是否值得進 DP-E2E。判決只由此量決定；mech、`pipepp`、自旋臂、頻率、cpuidle 皆為診斷。雲端 `git status` 1.58–2.12×、單 stop 約 7.3× 只證明機制；VM 的跨 vCPU 喚醒比裸機貴，手機幅度未知。

準備（新 job 目錄，例如 `~/f8x-dp01-<日期>-A1/`；guest 內同路徑可見）：
1. 複製凍結基準 `~/build/proot-fast/baselines/fast9-09c-20261127/out8/` 到 `<job>/out8/`，`bin/proot-fast8` SHA256 = `4a6bc677…`。**不使用現役 `out8/`。**
2. 複製 `evidence/session/proot/ptrace-step0-20261201/bench.py`、本目錄的 `f8x-pin.py`、`f8x-mechbench.c`（含自旋臂版）、`f8x-probe.c`、`f8x-guard.sh`、`dp01-freq.sh`、`dp01-run.sh` 到 `<job>/`；`dp01-judge.py` 與 `test-*.{py,sh}` 留在離線電腦。
3. 在 PRoot guest 內 `python3 dp01-gen-runner.py <job>` 產生 `run-copy.sh`（含過濾後的環境，**不得發布**）。
4. 依 `dp01-FREEZE.template.md` 寫 `<job>/FREEZE.md`：填 §A 執行參數（ROUNDS／REPS／NATIVE_RUNS 等；環境變數不得覆寫）、§0 的 `INPUT_SHA256=<hash>  <file>`（runner、輔助檔、`bench.py`、`run-copy.sh`、`out8/bin/proot-fast8` 都要）、§B–§G 門檻。算出 FREEZE.md 的 sha256，**記錄在 job 目錄之外**。
5. 熱態穩定（沿用 `scripts/stage76_thermal_settle.py`）；設 `F8X_HOUSEKEEPING_CPU` 不需手動（由 FREEZE 的 `HOUSEKEEPING_CPU` 讀取，不得為 2、3、6、7）。

**兩段式：先導 → 凍結 ROUNDS → 正式。**（σ 未知時，預設 ROUNDS=4 幾乎必為 INCONCLUSIVE；所以先量噪音，再決定輪數。）
1. **先導 attempt（`PILOT=1`）**：FREEZE 設 `PILOT=1`、`ROUNDS`≥6、`ROUNDS_CAP`（建議 12）。runner **只跑 U、U0、U2 與原生對照**，完全不跑 S2、S6、C23、X23、X23B、X23F、POSB、X26 與任何 mech／`pipepp` 格（先導看不到判決量）。離線 `python3 -I dp01-judge.py --pilot <job>` → `pilot.json`：σ_AA、σ_NAT、取大者 σ、`n_needed=ceil((1.96σ/h)²)`、建議 `ROUNDS=max(4, n_needed)`。若 `n_needed > ROUNDS_CAP`：輸出「DP-01 統計力不足：D3 維持預設關閉，除非使用者另行授權更長的量測」，**不開正式 attempt**。先導本身**不產生 D3 判決**（`d3_verdict: null`）；`--pilot` 會拒絕含任何 S2／mech 檔或格名的 job（rc=2）。
2. **凍結正式 FREEZE**：`PILOT=0`；`ROUNDS`≥建議值；填 `PILOT_JOB=<先導 job 編號>`、`PILOT_SHA256=<sha256sum <先導 job>/sha256sums.txt>`、`PILOT_ROUNDS_REC=<建議值>`；其餘照 `dp01-FREEZE.template.md`。runner 的 `pilot_check` 缺任一項、或 `ROUNDS<PILOT_ROUNDS_REC`、或建議值超過 `ROUNDS_CAP` 即 `die 3`。
3. **正式 attempt（`PILOT=0`）**：執行與離線判讀如下。

執行（Termux 原生，非 PRoot 內）：把 [`launch.template.sh`](launch.template.sh) 複製成 `<job>/launch.sh`、填入 job、`dp01-run.sh` 與 FREEZE 雜湊後執行 `termux-bg-run <job>/launch.sh`（`termux-bg-run` 只接受一個腳本路徑、不帶參數）（先導與正式相同指令，差別只在 FREEZE 的 `PILOT`）。正式判讀（離線）：`python3 -I dp01-judge.py <job>` → `verdict.json`；先導判讀：`python3 -I dp01-judge.py --pilot <job>`（對 `PILOT=1` 的 job 不加 `--pilot` 會被拒絕）。

格與順序：原生對照先跑（取得 σ_NAT）；每輪（ABAB，偶數輪反序）：mech（未綁、2,2、2,3、2,6、6,6；含 `ptrace-*-spin` 自旋臂，同核／未綁自動 UNAVAILABLE＝null）、`pipepp`(2,3) 無燒核／測試核燒核／freq-only 燒核、工作負載 U、U2（A/A）、S2、S6、C23、X23、X23B（X23＋雙核 nice-19 燒核）、POSB（S2＋cpu2 燒核，陽性對照）、X26（應紅）、X23F（freq-only 燒核；cpu2／cpu3 不同 cpufreq policy 或無非測試核則 NOT_RUN）。每格記 `scaling_cur_freq`（每 50 ms，取樣器以 bash 內建、綁 housekeeping 核）、cpuidle `usage/time` pre/post、`related_cpus`／`scaling_governor`。

守護：`f8x-guard.sh`（執行期每 2 s 監看 CPU ≥85 °C、電池 ≥42 °C、MemAvailable <1500 MB、STOP 檔、總時限；EXIT trap；每格 `run_cell` 逾時先送 SIGQUIT；只訊號自己登記且啟動時間相符的 pid）。**本包沒有 GUI 延遲量測與 5 分鐘持續熱測：該兩項否決條件為 NOT_MEASURED，留給 DP-E2E。**

判決：GO（≥3 輪 R=U/S2 ≥1.25 且 σ 允許）→ 進 DP-E2E；INCONCLUSIVE（含 1.10–1.25 灰區、σ 過大、原生對照受綁核影響）→ D3 預設關閉但不永久關閉，只能以新 attempt（新授權、依 FREEZE §C 的 n_needed）再量；NO（≥3 輪 <1.10 且 σ 允許）→ D3 永久關閉；INVALID（陽性對照看不到、應紅格未紅、感測器／原生對照失效）→ 不重判，只有基礎設施 INVALID 才可另開新 attempt，原判決保留。

回退：無部署；刪除 job 目錄即可。綁核被拒（`f8x-pin` 64／65）、輸出缺檔或逾時的格記 INVALID，不補跑。`run-copy.sh` 與 `native-repo/` 不得發布。Stable `:1` 的 PID 為不同 app UID，本包無法自動檢查，仍是 FREEZE 的人工步驟。

修訂紀錄：S4c（2026-12-01）加入先導 attempt（`PILOT`、`ROUNDS_CAP`、`PILOT_JOB`／`PILOT_SHA256`／`PILOT_ROUNDS_REC`、`--pilot`）。S4b（2026-12-01）依 Haiku H2S4-1～18 重寫：共用 `f8x-guard.sh`、灰區三態、燒核與 X23 交錯並升頻檢查、cpuidle／freq-only／`pipepp` 燒核對照、取樣器去 fork、判決量改名工具層牆鐘、離線判讀器與測試。

舊版（S4 之前、S4、S4b）：雲端原始檔與差異保存在 `evidence/session/f8-x/cloud-lab-20261201/S4/`、`S4b/`、`S4c/`。

## 共用守護函式庫（`f8x-guard.sh`）

所有新任務包都 `source` 它（DP-01、DP-CA3，之後的 P-CA1）：執行期每 2 s 監看溫度、記憶體、STOP 檔與總時限；EXIT trap；每格 `run_cell` 逾時先送 SIGQUIT（PRoot 會清自己的 tracee，Opus O10）再 KILL；只訊號自己登記且啟動時間相符的 pid（防 pid 重用）；門檻一律由 `freeze_num` 從 FREEZE 讀取；`guard_init` 要求 FREEZE 以 `INPUT_SHA256=<hash>  <file>` 釘住 runner 與所有輔助檔。雲端離線自測見 `evidence/session/f8-x/cloud-lab-20261201/OPUS-POST/guard-selftest/`。

## DP-CA3 link vs rename（`dp-ca3-run.sh`；ADR D2、V5）

目的：裝置上 `core.createObject=rename` 是否值得採用（git add＋commit 快 ≥1.2×、不再產生 `.l2s`、`git fsck` 乾淨）。

準備（新 job 目錄，guest 內同路徑可見）：
1. 同 DP-01 第 1、3 步：`<job>/out8/`（雜湊核對）與 `run-copy.sh`（`dp01-gen-runner.py` 產生，**不得發布**）。
2. 由 `run-copy.sh` 複製出 `run-copy-l2s.sh`，只把 `PROOT_L2S_DIR=…` 改成 `PROOT_L2S_DIR=<job>/l2s`（job 私有、同一 f2fs 卷）；runner 會檢查恰好一處且等於 `<job>/l2s`，並確認有 `--link2symlink`。**不在現役 L2S 目錄寫入任何東西。**
3. 複製 `ca3-guest.sh`、`ca3-summary.py`、`f8x-guard.sh`、`dp-ca3-run.sh` 到 `<job>/`。
4. 依 [`dp-ca3-FREEZE.template.md`](dp-ca3-FREEZE.template.md) 寫 `FREEZE.md`（含六個 `INPUT_SHA256`），雜湊記在 job 外。

執行（Termux 原生）：把 [`launch.template.sh`](launch.template.sh) 複製成 `<job>/launch.sh`、填入 job、`dp-ca3-run.sh` 與 FREEZE 雜湊後執行 `termux-bg-run <job>/launch.sh`（`termux-bg-run` 只接受一個腳本路徑、不帶參數） → `ca3.tsv`、`ca3-summary.txt`。

設計要點：`.l2s` 以 **job 私有 L2S 目錄的前後差值** 計（雲端腳本在 repo 內計，搬到裝置會兩臂都是 0，見 [`rounds/OPUS-POST-VERDICT.md`](../rounds/OPUS-POST-VERDICT.md) P3）；**陽性對照**：任何 link 次沒有產生 `.l2s` → 整包 INVALID。判決量是 guest 內 add＋commit 的毫秒；判讀四態 PASS／INCONCLUSIVE／ELIMINATED／INVALID，規則寫死在 FREEZE 範本與 `ca3-summary.py`。拋棄式 repo 都在 job 內；不碰真 repo、不做 `.l2s` 遷移、不動 F13–F15。回退：刪除 job 目錄。

雲端乾跑（上游 PRoot 代替 fast9，n=2，只證明流程）與四個應紅對照：`evidence/session/f8-x/cloud-lab-20261201/OPUS-POST/ca3-dryrun/`。

## DP-GITCFG Claude 的 git 讀哪些設定層（`dp-gitcfg-probe.py`；ET-11）

目的：D2 的設定能否放在 guest `/etc/gitconfig`（不寫任何 `.git`）。若 Claude 寫物件的 git 呼叫帶 `GIT_CONFIG_NOSYSTEM=1`，system 層就到不了。

執行（**PRoot guest 內**、唯讀；使用者照常使用 Claude Code 期間）：

```sh
python3 dp-gitcfg-probe.py --selftest                       # 應 PASS：同時看到帶與不帶 NOSYSTEM 的呼叫
python3 dp-gitcfg-probe.py --seconds 300 --out gitcfg.jsonl
```

只記錄 git 子命令、祖先行程名稱、白名單 `GIT_*` 變數（`GIT_CONFIG_NOSYSTEM`、`GIT_OPTIONAL_LOCKS` 等的值，其餘只記 `set`），以及 `claude` 執行檔內的 `GIT_CONFIG_*` 字串與 system 層設定的**鍵名**；不記其他環境變數值、路徑或引數。判讀（先寫死）：Claude 衍生、且會建立物件的子命令（`add`、`commit`、`hash-object`、`write-tree`、`commit-tree`、`merge`、`rebase`、`cherry-pick`、`stash`）中有任何一筆帶 `GIT_CONFIG_NOSYSTEM=1` → system 層不可靠，D2 改為逐 repo 設定並需使用者逐一同意；觀察期間沒有任何建立物件的呼叫 → `null`，延長觀察，不得推論。雲端試跑見 `OPUS-POST/gitcfg-cloud.jsonl`。

## DP-EXITKILL v4：補丁 15（EXITKILL）回歸（`dp-exitkill-run.sh`；ADR D4、V6）

目的：由**現役部署所用的同一份** `proot-5.1.107.92.zip` 建兩版：base（01–09c）與 ek（+[`15-f8x-exitkill.patch`](15-f8x-exitkill.patch)）。兩版都跑原 `fast9_regress`，各做 `EK_TRIALS` 次「SIGKILL 自己的 tracer → 數存活 tracee」。

版本沿革：
- v1／v2：由 git 標籤 `v5.1.107.92` 重建。手機已確認標籤的 `event.c` 與 zip 相同，其餘檔案沒有比對。
- v3：多建了一版「+16」。這版撤回：zip 本來就有上游 `6c8b9ad`，`patch --batch` 會把 16 反向套用（[`rounds/OPUS-POST-VERDICT.md`](../rounds/OPUS-POST-VERDICT.md) P10）。
- v4：每個補丁都加 `--forward`，已套用過的補丁會直接失敗。來源是否已含 SIGPIPE 重設只記錄在 `source-sigpipe-reset.tsv`，不參與判決。

準備（Termux 原生，新 job 目錄）：
1. `<job>/proot-5.1.107.92.zip`：複製 `deploy-proot-candidate.sh` 的 `BASE_ZIP`（預設 `${PROOT_ROOT}/proot-5.1.107.92.zip`）。
2. `<job>/patches/`：`core-src/f8-proot-fast/patches/` 的 01–09c 共 11 個，加本目錄的 15。
3. `<job>/fast9_regress.c`：`core-src/f8-proot-fast/tests/` 的原檔。runner 會用基準版 PRoot 在 proot-distro `ubuntu` rootfs 內以 `gcc` 編譯，所以該 rootfs 要有 `gcc`。
4. `f8x-guard.sh`、`dp-exitkill-run.sh`，以及由 [`launch.template.sh`](launch.template.sh) 填好的 `launch.sh`。
5. 依 [`dp-exitkill-FREEZE.template.md`](dp-exitkill-FREEZE.template.md) 寫 `FREEZE.md`（16 個 `INPUT_SHA256`，含 zip），雜湊記在 job 外。

執行：`termux-bg-run <job>/launch.sh`。判讀寫死在 FREEZE 範本與 runner：`D4` 為 PASS／ELIMINATED／INVALID。PASS 只代表實驗副本可行；套用到現役是部署提案 A（[`14-DEPLOYMENT-PROPOSAL.md`](../14-DEPLOYMENT-PROPOSAL.md)），需另行授權。

**替代做法**：比對 zip 與 git 標籤 `v5.1.107.92` 的整棵原始碼樹。若完全相同，首輪的 `D4 PASS` 就直接適用，本包可以不跑。

紅線與回退：
- 不碰現役 `out8/`。
- 所有 kill 都是 construction：目標是本任務剛啟動的 tracer，以及以唯一標記辨識的整棵試驗程序樹；pid 與指令列寫入 log。
- 結束時若本 job 留下 seccomp 孤兒，整包判 INVALID。
- 回退：刪除 job 目錄。

證據：
- 雲端乾跑：`evidence/session/f8-x/cloud-lab-20261201c/PR77-VERIFY/EXITKILL-V4/`。base 3×5 存活、ek 0×5，經啟動器 v3 在模擬遮罩下執行。
- v3 乾跑（已撤回）：`cloud-lab-20261201c/EXITKILL-V3/`。
- 手機首輪（v2，標籤來源）：`evidence/session/f8-x/dp-exitkill-20261201/`。

## DP-FCNG：fake-chroot-ng（`chroot-ng`）對 proot-fast8 複本（`dp-fcng-run.sh`；研究用，2026-12-02 新增）

目的：比較不用 ptrace 的 chroot-ng（`sylirre/fake-chroot-ng`）與現役 `proot-fast8`（fast9+09c 複本）。兩者在**同一個 job 專用 rootfs** 上跑：
- 相容性檢查：uname、id、管線、symlink、rename、硬連結，以及 apt／git／python3／node／gcc／go（有才測）；
- 五個計時工作負載：W1 啟動、W2 exec 迴圈、W3 `find /usr`、W4 讀檔、W5 git（有 git 才跑）。

每輪 ABBA，判決寫死在 [`dp-fcng-judge.py`](dp-fcng-judge.py) 與 [`dp-fcng-FREEZE.template.md`](dp-fcng-FREEZE.template.md)：INVALID／NO-GO-COMPAT／PROMISING／NOT-PROMISING／INCONCLUSIVE。**任何判決都只是研究結果，不授權以 chroot-ng 取代 PRoot。**

**與 D1 的關係（使用者 2026-12-02 更正）：兩者互補，不互相取代。**
- **D1** 處理「每個指令從 Claude 送到 PRoot guest」的派送成本：`f8-offload` 的 shell 編排與輪詢，手機實測約 200 ms。
- **chroot-ng** 處理 Linux 執行環境的底層成本：PRoot 對每個系統呼叫都要 ptrace 停兩次。
- 兩者可以並行研究，也可以同時採用。
- **要注意的耦合**：`f8d7` 的身分閘與啟動方式是以 ptrace tracer 為前提設計的：用 `TracerPid` 認定呼叫者，讀 `/proc/<T>/exe` 比對允許清單，複製 T 的 cmdline 選項與 `PROOT_L2S_DIR`。在 chroot-ng 底下沒有 tracer，`TracerPid` 是 0，`f8c4` 會直接在原地執行。所以若日後改用 chroot-ng，D1 的身分與啟動介面要另外設計（例如改以 chroot-ng 執行檔加上別的身分依據），派送本身的設計不受影響。

**上游已知事實**（使用者讀過；Opus 2026-12-02 依上游 `docs/STATUS.md`、`docs/DESIGN.md` 核對）：
- 已在 Android 15、kernel 5.15、rootless、SELinux、沒有 user namespace 的實機上驗證：Alpine aarch64 rootfs 的 `apk`（含 `-l` 硬連結）、git HTTPS clone、gcc、Go 與 cgo。
- 已實作的元件：ELF 載入器、System V IPC、程序內 syscall 攔截（seccomp `RET_TRAP`→`SIGSYS`）、AArch64 `svc` 改寫（`-R`）、guest ptrace 模擬。
- 已考慮 Android 自己的 seccomp（被擋的呼叫直接模擬、啟動時探測封鎖清單）與 SELinux 的 `execmem` 前提。

**App Installer 的參考價值**（`yanghoeg/App-Installer` 的 `domain/installers/chroot_ng.sh`）：
- 固定 commit `a41aa92e…`，並核對拉下來的版本；
- 以 `make CC=clang` 建置；
- 安裝前驗收：`--probe` 判 `LIKELY VIABLE`，並能在 rootfs 跑 `/usr/bin/true`；
- 只有在 `PRUN_RUNTIME=chroot-ng` 時才生效，移除時會改回 proot。

本包的準備流程沿用前三點，但驗收是在 **job 專用 rootfs** 上做（App Installer 是在日常的 proot-distro rootfs 上做），並且另外檢查 seccomp 那一行。

準備（Termux 原生，新 job 目錄；開跑前先向使用者確認，需要網路）：
1. **建置 chroot-ng**：照 App Installer 的做法，以固定 commit 取得原始碼（預設 `a41aa92e183adbb7806f269369393f229ccdba52`，即 App Installer 的固定版；要改測上游較新版本就另開 attempt），核對 `rev-parse HEAD`，再 `make CC=clang`。FREEZE 的 `FCNG_BIN=` 填 `fcng/build/chroot-ng`。
2. **上游測試套件**（記錄用，不參與判決）：在 Termux 原生跑 `make test`，保存摘要與失敗項目。雲端 qemu 跑出的失敗項目，可以在這裡對照是不是 qemu 造成的。
3. **rootfs**：`<job>/rootfs/` 是新解壓的副本，**不能**用日常的 proot-distro rootfs。
   - 建議先用 Alpine aarch64 minirootfs，因為上游實機驗證的就是 Alpine。
   - 也可以用 proot-distro 下載快取的 ubuntu tarball，以 job 內的 proot 複本 `-0 --link2symlink` 解壓。
   - `PROOT_L2S_DIR` 要放在 rootfs **裡面**（`<job>/rootfs/.l2s`，與 proot-distro 相同）。放在外面，guest 會看不到硬連結的目標（雲端乾跑實際踩到）。
   - 要不要裝 git、gcc 由使用者決定，裝的話記錄版本。
4. **安裝前驗收**（任一不過 → NO-GO-COMPAT，不開跑計時）：
   - `chroot-ng --probe` 同時有 `LIKELY VIABLE` 與 `filter RET_ERRNO WORKS`。`LIKELY VIABLE` 只看核心與 execmem，seccomp 要另外看。
   - `chroot-ng <job>/rootfs /bin/true` rc=0。
5. **`run-A.sh`／`run-B.sh`**：兩者的 rootfs、bind、cwd（`/work`）、環境（`env -i` 加相同 PATH／HOME／LC_ALL）、假 root 都要等價。
   - B 的寫法類似：`chroot-ng -u -l -b <job>/work:/work -w /work <job>/rootfs …`。chroot-ng 預設會模擬 `/proc` 並傳遞 `/dev`；確切選項以 `chroot-ng --help` 為準。
   - 是否使用 `-R` 寫在 FREEZE §0。
6. **其餘檔案**：`out8/bin/proot-fast8`（雜湊 `4a6bc677…`）、`dp-fcng-*`、`f8x-guard.sh`、由 [`launch.template.sh`](launch.template.sh) v3 填好的 `launch.sh`。
7. **FREEZE**（雜湊記在 job 外）。開跑前關閉效能模式，並用 [`burst-probe.py`](burst-probe.py) 預檢。

執行：`termux-bg-run <job>/launch.sh`。

**紅線**：
- 只寫 job 目錄，不安裝到 `$PREFIX/bin`，不改 `PRUN_RUNTIME`。
- chroot-ng 若因 SELinux 不允許 `execmem`、seccomp 過濾器被拒等原因起不來，判 NO-GO-COMPAT。**不得繞過**：不改 SELinux，不用 root。
- guest 只跑固定腳本，不跑不可信程式碼（chroot-ng 自述不是沙箱）。

雲端驗證：
- **判讀**：用替身乾跑（`evidence/session/f8-x/cloud-lab-20261202d-packs-dryrun/`），並以 `python3 dp-fcng-judge-selftest.py` 離線自測。
- **chroot-ng 本身**：以 ARM64 交叉編譯加 qemu-aarch64 做部分功能驗證（`evidence/session/f8-x/cloud-lab-20261202e-chroot-ng-qemu/`）。驗到載入器、路徑翻譯、`-R`，以及本包 guest 腳本的 W3、W4 內容正確。qemu-user 不執行 seccomp 過濾器，所以 seccomp 行為與效能只能在手機量。

## DP-CA1A／DP-CA1B 派送分解與 v1／v1.5／v2 同場比較（`ca1/`；ADR D1、V2、V3）

R01 撰寫，完整說明見 [`ca1/README-ca1-packs.md`](ca1/README-ca1-packs.md)。`dp-ca1a` 在副本的 `f8-offload`／`f8-shard`／`shard-run` 加五段時間戳，量裝置上約 200 ms 的組成與介面 tracer stop 數；`dp-ca1b` 讓 v1、v1（A/A）、v1.5、v2（`f8d4` relay＋`f8c3`，只裝在 job 內；第二輪仍用 `f8d4`，改由啟動器 v3 消除測試環境的 SIGPIPE 阻擋）與語意應紅對照 `v2x` 同場 ABBA，依 `10-MVP-AND-EXPERIMENTS.md` V3 判 GO／條件式／淘汰。兩包都用 `f8x-guard.sh`；常駐時限 `RESIDENT_TTL_S=0`（使用者 2026-12-01 裁決：不限時間），`nohup server &` 在 rc 後存活為必過項。`dp-ca1b` 含原生 C daemon，殘餘記憶體安全風險的接受屬使用者（ADR D1）。雲端乾跑與判讀自測：`evidence/session/f8-x/cloud-lab-20261201b/CA1-PACKS/`。

