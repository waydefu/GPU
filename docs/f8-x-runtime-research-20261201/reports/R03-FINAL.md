# R03 最終報告（第三輪）｜ARM 微架構與記憶體／CA-4 條件式同核配置

標記：雲端數字一律 `CLOUD-x86_64-VM`，計時持 `flock $F8X/lab/.bench.lock`。`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`。原始檔都在 `$F8X/work/R03/`（E1–E12）。手機值一律 `null`。

## 1. 摘要（最終立場）
1. **CA-4（同核配置）機制在雲端成立，但它是次要、條件式的優化，不是架構層。** 單 stop 同核 4.1 µs vs 跨核 29.5 µs；真 PRoot `git status` 綁 1 核 1.58–1.70×；每 shard 各綁不同核仍 1.46×。但：綁到忙核慢 1.38×、全綁同核慢 2×、P1 之後邊際約 2.5–19%（推導）、對 CA-1 的 200 ms 派送幾乎無作用（見 §2.9）。
2. **手機值取決於一件事：跨核喚醒 W 到底是「便宜的裸機 IPI」還是「虛擬化 IPI」。** 本輪新增雲端證據（E12）：純 IPI 往返（`membarrier` 目標核正在執行，無 idle 退出、無 task 喚醒）在 VM 是 **13.7–15.5 µs**，無需 IPI 時只有 0.11–0.17 µs。→ 雲端的 W 就是 IPI 本身。我給出能在手機上分辨兩者的凍結判準（§3）。
3. **我對 Opus H-O8（Android 是 Gunyah 下的 VM，IPI 經 EL2）的立場：未被推翻也未被支持，但先驗不高於 50%。** 手機 `PTRACE_CONT` 8.2 µs 與雲端 8.7 µs 量級相同是弱證據；反證是手機「自旋完全無效」與雲端「自旋省一半」矛盾（雲端 W 是 IPI，自旋理應省一次）——若手機也是虛擬化 IPI，自旋應該有效。所以 H-O8 與手機自己的自旋數據有張力。判定成本很低，所以必須先量。
4. **最終建議**：CA-4 排在 CA-1、CA-2 之後；先跑 DP-IPI（零風險、約 5 分鐘）。若手機 IPI 便宜，CA-4 淘汰；若貴，CA-4 才進工程。

## 2. CA-4 完整規格（章程十項）

### 2.1 盲點與問題定義
ptrace lockstep 把每個攔截變成「兩次跨核喚醒」，既有工作（含自旋實驗）沒有把「核位置」當自變量；前人 CPU-時間分解不閉合（75 µs CPU > 62.8 µs wall）。

### 2.2 根本原因
`S_stop = S_sw + n_rw·W`。tracer 與 tracee 為了並行被排程器放到不同核，但 lockstep 沒有可並行的工作。雲端：W≈IPI 往返≈13–15 µs（E12，非 idle 退出：E8 的忙迴圈目標核不降低 C1）。手機 W 未知。

### 2.3 可反駁假說（凍結）
- **H4-A**：手機上 tracer＋tracee 綁同一顆閒 M 核，單 stop p50 ≤ 0.6×未綁，≥ 8/10 ABBA 配對成立。反駁：比值 > 0.85。
- **H4-B**：每 shard 綁不同閒核，4 路並行批次牆鐘 ≤ 0.85×未綁。反駁：> 1.0。
- **H4-C（H-O8 的分辨）**：見 §3 的 DP-IPI 判準。
- 整體淘汰：H4-A 反駁，或 H4-A 成立但 P1 後端到端（f8-offload 呼叫）改善 < 5%。

### 2.4 技術性質標記
`sched_setaffinity`/`taskset`：**既有技術**；對 ptrace lockstep 的套用：**未驗證假說**（未做網路查證，不宣稱首創）；「忙核迴避選核器」：**原創組合（未查證）**；`membarrier` IPI 探針用於分辨虛擬化 IPI：**原創實作／方法（未查證）**。

### 2.5 理論上限與成本模型
- 單 stop：`S_cross = S_same + n_rw·(W−W_same)`，雲端樣本外預測吻合（預測 30/17 µs，實測 29.5/17.4）。
- 端到端：`T' = T·(1−f+f/k)`，f=stop 占比、k=單 stop 加速。雲端 E6：f≈0.4、k≈1.6→1.58×。P1 後 f 縮小：f=0.5,k=1.6→−19%；f=0.2→−7%；f=0.1→−4%。
- 並行：`N` 路 shard 需 `N` 顆閒核；可用閒 M 核數 `m`（cpu2–5＝4 顆，避開 cpu0/prime，皆**未驗證**）。N>m 時多的 shard 不綁。
- 手機上限：k_phone ≤ S_phone_cross/S_phone_same，兩者都 `null`。

### 2.6 最小原型
(1) 無改動版：`taskset -c <閒核> <啟動實驗副本>`（只作用於**實驗前綴副本**）。(2) 選核器（Python/shell 約 30 行）：讀 `/proc/stat` 兩次，間隔 100 ms，選 idle% 最高且不在黑名單（cpu0、cpu6–7、GUI 行程當前所在核）的 M 核；`f8-offload` 啟動時一次呼叫，**需另行授權才能掛進 f8-offload**。(3) 範圍限定：只套用於 f8-offload（Bash 指令類，stop 密集、單執行緒為主）；**不套用 autoshard 的 Electron／終端機（GUI 樹）**：被綁一核的 Electron 會失去並行，並可能卡互動（R04 相關；affinity 會被所有子行程繼承）。

### 2.7 正向／負向（應紅）／差異測試
- 正向：同閒核。負向（必須變差，否則測試無效）：綁忙核（E10 已示範 1.38×慢）、全 shard 綁同一核（2×慢）、tracer/tracee 跨 cluster。差異：同 cluster 異核、未綁、`ptdecomp s=1`。
- 對 GUI：任何綁核前後以 `rAF`／點擊 RTT（R04 的既有量測）量互動延遲 p95，退步 > 5% 即停用。

### 2.8 相容性與失敗條件
cpuset 不含目標核（EINVAL）；`taskset` 不存在；affinity 繼承造成多執行緒樹擠一核；選核資訊過時；背景/省電狀態下 cpuset 縮窄；綁核後熱集中於單核（D4）。失敗條件見 §2.3。

### 2.9 與 CA-1 的關係（協作）
派送路徑的 ≈200 ms：R01 雲端量到純編舞 p50 101.5 ms 且 `tail -f -s 0.05` 輪詢約 25 ms，單次喚醒雲端只 13–20 µs。**200 ms 中喚醒成本不到 1%**（200 ms / 0.02 ms = 10⁴ 倍差）。所以 CA-4 對 CA-1 的固定派送成本**幾乎沒有貢獻**；我撤回第二輪 C1 的「同核縮短 200 ms」期待，改為：CA-1 先做事件驅動化（去輪詢）；CA-4 僅在 shard 內命令本身 stop 密集時才有價值。我同意 R01：CA-1 優先。我對 CA-1 的建議：常駐 shard 池的 shard 不應預綁核（命令類型未知），選核在「接到命令」時才做，成本是一次 `sched_setaffinity` ≈ 數 µs。
- 附帶 E11：單次 `proot true` 同核無差（6.1 vs 5.9 ms）；spawn 連鎖 50× 141.9→86.7 ms（1.64×）。

### 2.10 回退與淘汰
關掉選核呼叫即回退，無持久狀態。淘汰條件：H4-A 反駁；或 DP-IPI 顯示便宜 IPI（k 小）；或 P1 後端到端 < 5%。

## 3. 實機任務包（手機判準先凍結）
共通：只用實驗前綴副本；不碰 Stable `:1`；不用 broad pkill（燒核程序以記錄的 pid 結束）；平衡模式；螢幕亮；電量 >50%；起始溫度記錄；`sched_getcpu` 驗證落點，落點命中 <95% 記 `INVALID`。授權：**唯讀探測（DP-00）不需新授權；DP-IPI／DP-PP／DP-PT 為使用者 app 層短時 CPU 測試，需「實機實驗授權」（無安裝、無 kill 現役、無改設定）；任何掛入 f8-offload 需「現役變更授權」**。

### DP-00（H-O8 唯讀證據）
`ls -l /dev/gunyah /sys/hypervisor`、`getprop | grep -i -E 'hypervisor|gunyah|virt'`、`cat /proc/cpuinfo | head`、`cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq`。注意：沒有 `/dev/gunyah` 不證明沒有 Gunyah（primary VM 的節點可能不暴露）；有也不證明 IPI 被 trap。→ 此項只作旁證，**判決靠 DP-IPI**。

### DP-IPI（核心判準，區分「便宜 IPI」與「虛擬化 IPI」）
- 工具：`ipi.c`（`membarrier(PRIVATE_EXPEDITED)`：目標核上正在執行本行程的 spinner 執行緒，呼叫者等待 IPI 確認；無 task 喚醒、無 idle 退出）。重編 arm64。指令：`./ipi 2 -1 50000`（無需 IPI 對照）、`./ipi 2 3 50000`（同 cluster）、`./ipi 2 6 50000`（跨 cluster，spinner 在 prime，**單次 ≤ 10 s**）、`./ipi 2 2 50000`（同核，無 IPI 對照）。ABBA ×10，取 p50 的中位數。
- 凍結判準（用 p50）：
  - `cross(2,3)` ≤ 4 µs 且 `cross − no-IPI` ≤ 4 µs → **便宜裸機式 IPI**（H-O8 的 IPI 部分被反駁；CA-4 淘汰或降為無關）。
  - `cross(2,3)` ≥ 10 µs → **虛擬化／昂貴 IPI**（H-O8 支持；CA-4 進 DP-PT）。
  - 4–10 µs → 不確定；以 DP-PP＋DP-PT 補判。
  - 紅色對照：no-IPI（spinner 不存在）必須 <0.5 µs，否則測試無效（`INVALID`）。
  - **若 `membarrier` 回 SIGSYS／ENOSYS**：記為「被擋」，改走 DP-PP。
- 為何此判準：x86 VM E12 的值為 13.7–15.5 µs，無 IPI 對照 0.11–0.17 µs；裸機 ARM GIC SGI 往返預期為數 µs 量級（**我的預期，未驗證，不作為判準來源**；判準閾值 4／10 µs 是在看資料前凍結的）。

### DP-PP（pipe 喚醒＋燒核對照，R06 要求）
- 用 Opus 的 `device-packs/f8x-mechbench.c` `pipepp`（雲端同核 1.18 µs／跨核 12.4 µs）與 `r03probe pp`。矩陣：(2,2)、(2,3)、(2,6)、未綁 ×「目標核與呼叫核各放一個 nice 19 燒核程序（記 pid，測完 `kill <pid>`，每次 ≤ 10 s，不放在 prime）」vs「無燒核」。
- 判準（凍結）：
  - Opus H-O8 (a)：`pp 跨核 − 同核` < 3 µs → 反駁虛擬化。
  - 燒核後 `W_burn ≤ 0.5·W_idle` → W 主要是 idle 退出（cpuidle），**與 IPI 虛擬化無關**，CA-4 的收益來自縮短睡眠而非避免 IPI。
  - 燒核後 `W_burn ≥ 0.8·W_idle` 且 `DP-IPI` ≥ 10 µs → IPI 本身昂貴（與 VM 同型）。
  - 燒核後 `W_burn ≥ 0.8·W_idle` 且 `DP-IPI` ≤ 4 µs → 剩餘成本是排程器軟體路徑（WALT 選核／Android hook），不是 IPI、不是 idle。

### DP-PT（ptrace 端到端分解，同第二輪 D1'）
`ptdecomp A B s 20000`、`ptreq A B s 20000`，(A,B)∈{(2,2),(2,3),(2,6),(−1,−1)}，s∈{0,1}。凍結判準：H4-A 同上；X1–X6 對照表同 `round2.md` §6.2（X3：跨核第 1 − 第 2 請求差 ≥ 5 µs 或 p99.9 ≥ 1 ms 才算 `wait_task_inactive` 有份量）。

### DP-E2E（只有 DP-PT 通過才做）
實驗副本 `proot-fast8` 對唯讀 repo `git status`、`git grep`，四種：未綁／綁閒核／綁忙核（燒核）／4 路並行各綁。判準：H4-A、H4-B；GUI 互動延遲退步 >5% → 停用；5 分鐘持續（D4）單核溫度 >85 °C 或頻率被砍 >20% → 否決。

### 決策表（總結）
| DP-IPI | DP-PP 燒核 | DP-PT | 結論 |
|---|---|---|---|
| ≤4 µs | — | 同核比 >0.85 | CA-4 永久淘汰；H-O8 否決 |
| ≥10 µs | W 不降 | 同核比 ≤0.6 | CA-4 進 DP-E2E；H-O8 成立 |
| ≤4 µs | W 不降 | 同核比 ≤0.6 | 成本在排程器軟體路徑，CA-4 可行但原因不同；查 WALT |
| ≥10 µs | W 降一半以上 | — | 矛盾，視為量測錯誤，重做 |

## 4. 對 H-O8 的挑戰（具體）
1. 張力：H-O8 預測手機自旋應有效（雲端：自旋省一次 W）；`PROOT-FAST4-SPIN-01` 實測無效。要同時為真，需要「自旋的 PRoot v4 實作有缺陷」（X4）。
2. 即使 IPI 經 EL2，「Gunyah primary VM 的 HLOS 是否 trap SGI 寫入」是**實作細節（未驗證）**；Qualcomm 方案不一定 trap CPU interface 的系統暫存器。
3. 8.2 µs 數字巧合不是證據：x86 8.7 µs 是 x2APIC ICR 寫入的 vmexit，ARM 是 `ICC_SGI1R_EL1`；兩者機制不同。
4. H-O8 的另一弱點：若 HLOS 跑在 VM 下，timer、cntvct 有 offset，`CLOCK_MONOTONIC` 仍連續，對 `ptdecomp` 無影響；但這不是證據。
5. 我同意它「便宜可判」，並且是 CA-4 的前置閘門，已排入 DP-IPI。

## 5. 對其他候選的評分（見 `matrix.json`）
分數說明：`perf_ceiling` 在 P1 之後的整體貢獻；`evidence` 為目前證據強度；`compat_risk/impl_cost/maint_cost` 越大越差。
| 候選 | 摘要與理由 |
|---|---|
| CA-1 | 事件驅動派送：固定 200 ms 占 P1 後每次呼叫約 80%，雲端已量到純編舞 101.5 ms 與輪詢 ≈25 ms；風險低、可回退；裝置上分解仍 `null`，需 DP。 |
| CA-2 | NCL v2：天花板最高（22×），但 index 寫入與 racy-git／唯讀承諾衝突；正確性風險中高。 |
| CA-3 | 源頭消除 `.l2s`：減少 PRoot 特殊路徑與 F13 複雜度；需遷移既有 repo。 |
| CA-4 | 自評：天花板小、條件多，且依賴 H-O8 判定。 |
| CA-5 | 覆蓋演進：對現役 P1（只 git）影響小；對 P2/P3 是必要條件；維護最重。 |
| CA-6 | 逃生口：選項價值高、證據幾乎為零、實作成本最大；不應排在近期。 |
| CA-7 | MIT-SHM：若修復，客戶端 CPU 2.25× 但顯示只占 5–7%（Amdahl）；證據未完整。 |
| CA-8 | Agent 治理：低風險，天花板小，證據弱。 |
**總排序（價值／風險比）**：CA-1 > CA-2 > CA-3 > CA-7 > CA-5 > CA-4 > CA-8 > CA-6。
**我最不同意的一點**：把 CA-4 放在與其他候選同層。它的收益取決於一個 10 分鐘可判定的前置問題（DP-IPI），應當作「閘門實驗」而非「架構層」。次要分歧：O1 把 W 當手機主導項的敘述在證據上仍然是假說。

## 6. 三輪中被推翻或撤回的主張
| 輪 | 主張 | 狀態 |
|---|---|---|
| R1 | 同核配對為強候選，手機預期 ≤0.6× | 降級為條件式（E8、E10、P1 邊際） |
| R1 | 「手機的 18 µs 可能含深層 C-state 退出」 | 雲端無支持（E8、E12 顯示 W 是 IPI）；手機待 DP-PP 燒核對照 |
| R1 | find 同核比較 | 作廢（兩組指令不同，E6c） |
| R2 | `wait_task_inactive` 是 8 µs 來源（Opus 假說，我驗證） | 推翻為次要項（≤1.3 µs、無 jiffy 峰） |
| R2 | R06 `resolve()` 估 6 µs | 修正為 2.4–2.7 µs；<0.3 µs 不可能 |
| R3 | C1「同核縮短 200 ms」 | **撤回**（喚醒占 <1%） |
| R3 | `PTRACE_CONT` 8 µs 即 H-O8 證據 | 撤回為弱證據 |

## 7. 誠實界限
- 全為 x86 KVM；無 arm64、WALT、cpuidle 深層狀態、big/prime、SELinux、Android seccomp。
- E12 的 `membarrier` 往返含「IPI 發送＋對方執行 handler＋ack」，不是單程；在手機上與 VM 比較須一致（皆往返）。
- `membarrier` 是否在 Android 被 seccomp 允許：**未知**（ART 使用 membarrier 讓我預期可用，但未驗證）。
- E12 燒核組的 pp 數字（19–21 µs）比無燒核（16–26 µs）噪訊大，樣本只 3 組，只用「燒核不降」的方向。
- 選核閾值（cpu0 避開、cpu2–5 為 M 核）未驗證。
- 我沒有量 Android 的 cpuset／cgroup 約束（DP-00 補）。
- `ptdecomp`、`ptreq`、`ipi` 都是臨時工具，只在 VM 自測。
