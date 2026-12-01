# F8-X 理論效能成本模型（Opus 草稿 v1，2026-12-01）

> 標記：`D` = 裝置既有實測（引用原檔）；`C` = 本研究雲端實測（`CLOUD-x86_64-VM`，持鎖）；`推導` = 由前兩者計算；`假說` = 未驗證。雲端數字只用來辨認「哪一項是主導項」，不得直接套到手機。

## 1. 單一工作負載在 PRoot 下的時間分解

```
T_proot = T_native + N_stop · (c_rdv + c_hdl) + N_extra · c_io + T_queue
```

| 符號 | 意義 | 決定它的架構元件 |
|---|---|---|
| `N_stop` | tracer 必須介入的 stop 數（每個被攔 syscall 1–2 次） | seccomp filter 範圍、enter-time 自答（03/04）、fast path（10–14）、工作負載本身的 syscall 形狀 |
| `c_rdv` | 一次 stop 的**會合成本**：tracee 停下 → tracer 醒來 → 處理後 tracer 讓 tracee 繼續 → tracee 醒來 | **CPU 配置**（同核 vs 跨核）、cpuidle、排程器 |
| `c_hdl` | tracer 的處理工作：GETREGSET、`process_vm_readv/writev`、路徑正規化（逐段 lstat／readlink）、`.l2s` 解析 | PRoot 程式碼、路徑深度、link2symlink |
| `N_extra · c_io` | 翻譯本身額外引發的 I/O（冷 dentry 時 tracer 自己等快閃記憶體） | 冷快取、tracer 單執行緒 |
| `T_queue` | 多個 tracee 共用一條 tracer 時的排隊 | 分流（`f8-shard`／`f8-offload`） |

### 1.1 用裝置數字反推（`D`＋推導）

- `git status`（8.7k 檔）：PRoot 489.8–513.9 ms、原生 25.1–26.8 ms、stop 11,043–11,049（Step 0、Step 1）→ 每 stop ≈ (500 − 26) / 11,046 ≈ **43 µs**。
- 單 fstat 拆解（`PROOT-STAT-COST-01`）：62.8 µs 牆鐘；tracer 只有 11.0 µs user；`waitpid` 牆鐘 18 µs×4。換言之 **tracer 真正在算的時間不到四分之一**，其餘是核心內的停止／喚醒與排程。
- 自旋無效（`PROOT-FAST4-SPIN-01`）：tracer 在 `waitpid` 前自旋只消掉「tracer 端」的喚醒；若成本主要在「tracee 端」被喚醒（tracee 原本那顆 CPU 已進入閒置），自旋不會有效——這與觀測一致，但**尚未直接證明**。

### 1.2 雲端把 `c_rdv` 拆出來（`C`）

f8x-mechbench（newfstatat、深度 6 的快取路徑、40,000 次、持鎖，中位數 µs）：

| 機制 | 未綁核 | 同一 CPU (0,0) | 跨 CPU (0,1) | 同核/跨核 |
|---|---|---|---|---|
| 原生 | 0.73 | 1.24 | 0.74 | — |
| SIGSYS in-process（RET_TRAP＋IP 放行） | 1.92 | 2.92 | 1.91 | — |
| USER_NOTIF＋CONTINUE | 31.4 | 5.2 | 28.7 | 0.18× |
| ptrace＋seccomp 單 stop | 27.9 | 3.7 | 27.4 | 0.14× |
| ptrace＋seccomp 進出兩 stop | 53.6 | 6.3 | 53.1 | 0.12× |
| 模擬 PRoot 翻譯（兩 stop＋讀寫路徑＋逐段 lstat） | 83.8 | 18.3 | 81.8 | 0.22× |

讀法：在這台 VM 上，`c_rdv(跨核) ≈ 24 µs`、`c_rdv(同核) ≈ 2–3 µs`、`c_hdl`（深度 6）≈ 12–15 µs。**會合成本主導，處理成本次之**；同核時兩者量級對調。

真實上游 PRoot（`c0b2d09`，x86_64 建置）的 `git status`（8.7k 檔，中位數附近的平均 ms，n=12）：

| 配置 | 牆鐘 | user+sys CPU |
|---|---|---|
| 原生 | 20.6 | 26.8 |
| 未綁核 | 643.0 | 713.8 |
| tracer 與 git 全在 cpu0 | 303.5 | 296.9 |
| tracer cpu0、git cpu1（固定跨核） | 617.2 | 672.2 |
| tracer cpu0、git 可用 {0,1} | 605.1 | 658.2 |
| 全在 cpu0、`core.preloadIndex=false` | 293.4 | 290.1 |
| 未綁核、`core.preloadIndex=false` | 943.6 | 795.4 |

兩個結論：
1. **同核把牆鐘減半、CPU 減到 0.42×**；只要 tracer 與 tracee 能分到不同 CPU，收益就消失（{0,1} 與固定跨核一樣慢）。
2. **單一 tracer 下 tracee 的平行是假的**：未綁核時 git 的 preload 執行緒讓 943.6→643.0 ms，原因不是平行 lstat，而是 tracer 一醒來就能連續處理多個已停下的 tracee、攤薄喚醒（推導）；同核時這個效應消失（293.4 vs 303.5 ms）。

### 1.3 第一性原理

ptrace 是**同步會合**：同一個 syscall 上，tracee 與 tracer 永遠不會同時在跑。把兩者放在不同 CPU，對單一 tracee 不會帶來任何平行，卻在每個 stop 付兩次跨 CPU 喚醒（IPI、閒置退出、快取遷移）。只有「多個 tracee 同時有不需攔截的計算」時，跨 CPU 才有價值。因此最佳配置取決於工作負載的 **攔截密度** ρ = 被攔 syscall 時間 / 總時間：

```
同核較佳  ⇔  N_stop · (c_rdv_cross − c_rdv_same)  >  T_compute_parallelizable · (1 − 1/k)
```

k 為 tracee 可用的平行度。工具類短命令（git／rg／find／python 腳本）ρ 高、k 小 → 同核；Electron、node 建置、編譯器 ρ 低、k 大 → 不綁。

## 2. 三條互相正交的成本軸

| 軸 | 消除的項 | 現況 | 本研究新增 |
|---|---|---|---|
| 減少 stop（`N_stop`） | fast path、enter-time 自答、BPF 白名單 | 03/04/07/08/09 已部署；10–14 原型 | NCL 變更日誌（R05）、`core.createObject=rename`（O3）消除 `.l2s` |
| 降低每 stop 成本（`c_rdv`） | — | **空白**（前輪把同核差異當量測干擾） | H-O1 同核配置 |
| 去除排隊（`T_queue`） | 分流 | `f8-shard`、`f8-offload`、autoshard 已部署 | — |

三者相乘而非相加：fast path 把 git status 的被攔呼叫大幅降低（**更正**：STEP1 以 `-v 5` 計 stop 為 11,049 → 1,682（第一刀），STEP1C 以「trapped calls」計為 474 → 283（第三刀）；兩者口徑與階段不同，不能寫成單一的 11,043 → 283——Haiku H1-1），此時同核可省的量只剩數百個 stop × 單 stop 差（推導約 8.5 ms 量級，口徑不一致，只作量級參考）；但對**沒有 fast path 涵蓋**的程式（Bionic 程式在 PRoot 內、靜態檔、Go、node 剩 2,018 stop、Electron）以及**現役 fast9+09c 本身**，同核是唯一不用改程式碼的槓桿。

## 3. Amdahl 與 agent 回合

```
S_turn = 1 / ((1 − f) + f / S_tool)
```

`f` = 工具執行佔整個 agent 回合的比例；裝置上 `f` 從未量過（`null`，R05 盲點 3）。對話式 agent 的回合多數時間在等 LLM，所以：**工具層的倍率只在 f 夠大時才轉成使用者可感的時間**；但工具爆發會造成介面 tracer 排隊與卡頓（`T_queue`），那是尾延遲問題，不受 Amdahl 稀釋。量測優先序因此是：(1) 互動尾延遲（介面 p99／event-loop stall），(2) 每回合 CPU 與能耗，(3) 工具牆鐘。

## 4. 本模型的可反駁點（交給實機）

1. 若手機上 `c_rdv(同核) / c_rdv(跨核)` > 0.6，H-O1 在手機上不值得做（DP-01）。
2. 若手機 `git status` 全綁同核相對未綁 < 1.25×，淘汰同核作為獨立槓桿。
3. 若綁核後 Electron／node 類工作的牆鐘惡化 > 10%，同核只能用在工具分流 shard，不得全域套用。
4. 若裝置 `waitpid` 牆鐘分解（DP-01 mechbench `ptrace-secc` 同核值）顯示同核仍 ≥ 20 µs，則主導項不是跨核喚醒，本模型 1.2 節對手機不成立。

## 5. 第三輪後的修正（2026-12-01）

1. **加入第四項 `T_dispatch`**：P1 上線後 Claude 簿記 git 的端到端約 250 ms 中，約 200 ms 是 f8-offload／f8-shard 派送（雲端模擬 151 ms，其中 f8-offload 編舞約 96–101 ms、`tail -s 0.05` 輪詢約 25 ms；R01）。`T_call ≈ T_dispatch + T_git`。CA-1 把雲端 `T_dispatch` 降到 16.8 ms。
2. **派送中的喚醒成本**：R03 原寫「喚醒占派送不到 1%」；Haiku H2-01 指出單位錯誤——R01 量到 f8-offload 包裝器有 539 個 sysenter stop，每 stop 至少兩次跨核喚醒，以雲端 W≈13–20 µs 計約 14–22 ms，占雲端 p50 101.5 ms 的 14–22%（推導）。因此 CA-4 與 CA-1 的交互**未被否定**，列為待測；但在 CA-1 v2（client 單次 exec、約 5–10 個 stop）下這一項自然縮小。
3. **O9（git 2.55 內建 fsmonitor daemon，雲端）**：原生側 daemon＋PRoot 內 git 2.55（bind 到不同 guest 路徑）經 `.git` 內 IPC socket 使用 daemon：PRoot `git status` 282.4 → 21.3 ms（中位數，n=15，持鎖），輸出與完整掃描一致，trace2 確認 PRoot 側為 fsmonitor client。`N_stop` 軸的實作因此可以不需要自製程式。
