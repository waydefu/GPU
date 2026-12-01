# R03｜ARM 微架構與記憶體研究員　第一輪報告

所有雲端數字標 `CLOUD-x86_64-VM`（Firecracker/KVM、4 vCPU、Xeon 2.1 GHz）。**不是手機實測**。計時皆持 `flock $F8X/lab/.bench.lock`，除非另述。原始檔都在 `$F8X/work/R03/`。

---
## 1. 研究範圍與技術模型

### 1.1 範圍
X01（ns 級解剖）、X07（排程／異質資源）。核心問題：「微秒到奈秒級操作，哪些額外成本可量測、可消除？」本輪集中在「一次被攔截的 syscall（PRoot lockstep）到底花在哪」，以及「app 可用的非 root 調度手段能否當架構槓桿」。

### 1.2 成本模型：一個 ptrace stop 的物理項
把一個 stop（tracee 陷入 → tracer 醒來 → tracer 處理 → tracer 放行 → tracee 醒來）拆為：

```
S_stop = S_sw  +  n_rw · W
S_sw : 與「對方在哪顆核」無關的軟體固定成本
       = ptrace_stop 路徑 + 2 次 context switch + tracer 端 syscall 工作（GETREGSET、process_vm_*、l2s 查找…）+ tracer user 態邏輯
W    : 一次「跨核喚醒」的邊際成本（IPI 發送 + 目標核 idle 退出 + 排程器選核 + 快取線遷移）
n_rw : 每個 stop 的遠端喚醒次數。標準 lockstep（tracer 阻塞在 waitpid）= 2（喚醒 tracer、喚醒 tracee）；tracer 自旋 = 1
```
PRoot 一次 `fstat` = 2 個 stop（enter + exit），故 `T_fstat ≈ 2·S_stop + Σ(PRoot 自己的 l2s/路徑工作)`。

### 1.3 雲端擬合（`CLOUD-x86_64-VM`，5 次中位數；原始：`E1-raw.txt`、`E2-raw.txt`）
| 量 | 同核 | 跨核 | 備註 |
|---|---|---|---|
| pipe ping-pong 單程（≈ 一次喚醒＋切換） | 1.3–1.8 µs | **13.5–16.5 µs** | 差值 ≈ W ≈ 13 µs |
| 共享記憶體旗標 ping-pong（無核心） | — | 0.15–0.24 µs | 快取線往返下限；W 的絕大部分是核心/喚醒，不是快取 |
| ptrace lockstep（getppid，2 stops） | 6.4–9.1 µs／呼叫（≈ 4.1 µs/stop） | 56–62 µs／呼叫（≈ 29.5 µs/stop） | 未綁核≈跨核 |
| 同上、tracer 自旋 waitpid(WNOHANG) | — | 30–40 µs／呼叫（≈ 17 µs/stop） | 只去掉一次喚醒 |

模型檢驗：預測跨核 `S = 4.1 + 2×13 ≈ 30` µs（實測 29.5）；預測自旋 `S = 4.1 + 1×13 ≈ 17` µs（實測 ≈ 17.4）。後者是以前者參數做的**樣本外**預測，吻合（但只是 VM 上單一機制的吻合，不代表手機）。

`ptdecomp`（本人撰寫的、非 root、只靠共享單調時基的分解工具，`ptdecomp.c`、`E2-raw.txt`）直接量到各段：

| 段（p50，ns） | 同核 | 跨核 | 跨核＋tracer 自旋 |
|---|---|---|---|
| L1 tracee 陷入 → tracer 醒來 | 1,397 | 14,429 | **1,502** |
| C1 tracer 的 `PTRACE_SYSCALL()` 呼叫本身 | 712 | **8,666** | **9,902** |
| G 放行 → 看到 exit stop | 2,837 | 28,672 | 16,233 |
| R 最後放行 → tracee 回到用戶態 | 1,757 | 14,193 | 15,052 |
| tracer 自己的處理（dwell） | 34–39 | 113 | 120 |

重點：**tracer 端那一個 `ptrace(CONT/SYSCALL)` 呼叫在跨核時要 8.7–9.9 µs，同核只要 0.7 µs**。這個呼叫的成本 ≈ 同步執行「遠端喚醒」本身。手機上 `PROOT-STAT-COST-01` 用 LD_PRELOAD 量到 `PTRACE_CONT 8.2 µs`、`PTRACE_SYSCALL 8.2 µs`，與雲端 VM 的 8.7 µs 在量級上相同；而一般 tracer 端工作（GETREGSET 0.48–0.53 µs、`process_vm_readv` 0.33–0.39 µs、PEEKUSER 0.26–0.32 µs，`E3-raw.txt`）都不到 1 µs。→ 在雲端模型裡，**stop 成本的主體是「喚醒」，不是「複製或判斷」**。

seccomp 稅：以 0／50／200／600 個線性比較指令的全 ALLOW filter，`getppid` 每次 94–138 ns，與無 filter（95–120 ns）無可分辨差異（`E3-raw.txt`；核心的 seccomp action bitmap 把純 ALLOW 的 syscall 快取了）。→ 手機上 Android app filter＋PRoot filter 對「純放行 syscall」的稅在此模型下可忽略；但 PRoot 的 `RET_TRACE` 類 syscall 不能被快取，這部分此實驗**沒有**覆蓋（寫 `null`）。

### 1.4 與手機證據的矛盾（誠實）
模型預測「tracer 自旋應該省約一次喚醒」。手機 `PROOT-FAST4-SPIN-01` 的結果是**自旋完全無效、CPU +40–50%**，與 VM 不同（VM 自旋把每 stop 從 29.5 降到 17）。所以：手機的 30–38 µs/stop **不能**直接套用「兩次遠端喚醒」模型；至少 tracer 端喚醒不是主因，或自旋實作（PRoot v4 的忙等區間、含 shadow pipes 例外）與我的純 `waitpid(WNOHANG)` 迴圈不等價。這是本報告最大的不確定點，也是實機任務包要先回答的問題。

---
## 2. 盲點清單

| # | 盲點／證據／為何既有工作沒看到 |
|---|---|
| B1 | **前人分解不閉合，且漏掉「通知延遲與喚醒延遲」兩個時間段。** `PROOT-STAT-COST-01` 的表只列了 tracer 自己發出的呼叫耗時，並用 tick 型 CPU 時間（tracee sys 26.1＋tracer 11.0＋38.2 = 75.3 µs）對 wall 62.8 µs。CPU 總和 > wall：不一定是計時誤差，更可能是 **tracer 在 `PTRACE_CONT` 返回的尾端與 tracee 已在跑的部分重疊**（我的 `ptdecomp` 在 VM 看到 `C1`≈9 µs 與 tracee 起跑重疊）。另外「waitpid 18 µs × 4 = 72 µs > wall 62.8」同樣不可能全是串行等待——被當作加總項會重複計算。既有工作沒看到，因為只有 tracer 端單邊的 LD_PRELOAD 視角，沒有兩側共用時基的時間線。證據：`PROOT-STAT-COST-01.md:4-16`。 |
| B2 | **「同核／跨核」這個控制變因在 PRoot 本身從未被在裝置上受控。** 證據：倉庫內 grep `taskset|setaffinity|綁核|同核` 只有 `F8-WORKSTATION-ARCHITECTURE-REVIEW` 引用外部專案「同核與未綁核排序不同」，並下結論不要綁核；沒有在本機對 ptrace PRoot 做過綁核對照。但雲端顯示這個變因對 PRoot 式 lockstep 的影響達 3.5×–7×（見 §4）。既有工作把「綁核微測不代表日用」當成不要碰，而不是當成要量測的自變量。 |
| B3 | **自旋無效被解讀為「喚醒延遲不是主因」，但沒有區分兩次喚醒。** 自旋只消掉 tracer 側喚醒；tracee 側喚醒（發生在 `PTRACE_CONT` 呼叫內，8 µs）仍在。我的 VM 數據顯示兩者各占一半左右；手機若自旋「完全無效」，代表手機上兩者不對稱或模型完全不同——這個不對稱本身就是未解資訊。證據：`PROOT-FAST4-SPIN-01.md`＋本報告 E2。 |
| B4 | **timer slack 是從沒被列入的 ns–µs 級成本項。** Linux 預設 `timerslack_ns = 50,000`；雲端量測 `nanosleep(10µs)` 實際 p50 73 µs，把 slack 設 1 ns 後 p50 23 µs（`E5-raw.txt`）。任何 `epoll_wait/poll/nanosleep` 短逾時（X server 幀節拍、node/libuv 計時器、PRoot 自己的逾時路徑）都吃到這 50 µs。Android 對背景群組是否設更大 slack：**未驗證**（我記得 task profile 有 `TimerSlackBackground`，但沒在此環境查證）。既有工作把這類延遲歸類為「排程抖動」或「I/O 等待」，沒有逐項扣。 |
| B5 | **tracer 的 user 態 11 µs/fstat 與 l2s 的 4 次額外 syscall（8.2 µs）是 S_sw 中最大的、與喚醒無關的可消項。** 在上述 62.8 µs 中占約 ≈ 19 µs（30%）。同核時它們的比例會上升到主導（因為 W 被拿掉）。這意味著：若手機同核後 stop 掉到 ~10–15 µs，剩下的就是 l2s＋路徑走訪，屆時 R01/R02 的方向（快取、enter-time 自答）才是下一個瓶頸。（推導，非實測）|
| B6 | **CPU 計時基礎。** 手機證據全部以 tick 型 user/sys 或 `/proc` 累計；對 µs 級事件（8 µs 的 CONT）tick 取樣誤差很大。應該用 arch timer（`CLOCK_MONOTONIC`，arm64 為全核同步計時器）做事件級時間線，如 `ptdecomp`。 |

---
## 3. 候選假說

### H1｜「同核配對」：把 tracer 與其 tracee 放在同一顆核上，讓 lockstep 變成單核協程
1. **盲點／問題**：每個 stop 付兩次跨核喚醒（§1.2）。
2. **根因**：ptrace 的放行／通知是「喚醒另一個 task」；排程器（手機為 WALT 的 EAS 式選核）預設把被喚醒者放到另一顆閒置核，以「並行」為目標，但 lockstep 工作沒有並行可言——兩邊永遠有一邊在睡。
3. **可反駁假說**：*H1：在手機上，把 PRoot tracer 與 tracee 綁在同一顆 M 核（cpu2–5 之一）時，單 stop 中位成本 ≤ 0.6 × 未綁核，且 `git status`（單執行緒佔多數）牆鐘 ≤ 0.8 ×。* 推翻條件：(a) 手機同核/未綁核差 < 15%（代表手機 W 小，雲端模型不適用）；(b) 同核導致 tracee 並行負載（git grep 的多執行緒 preload、node worker）退步 > 10% 且無法用「分類綁定」避免；(c) 熱／電流增加使 90 s 以上持續測試的牆鐘反轉。
4. **標記**：技術本身（`sched_setaffinity`/`taskset`）**既有技術**；用在 PRoot/ptrace lockstep 上的組合：**未驗證假說**（先前技術：僅知道倉庫引用的外部專案提過同核排序不同；網路查證**未查證**）。不宣稱首創。
5. **理論上限與成本模型**：`S_same ≈ S_sw`。VM 上 `4.1 µs/stop vs 29.5`；手機若 `W` 與 VM 相同量級，PRoot 的 fstat 62.8 µs 可降到 `62.8 − 4·W_phone`。以手機的 `PTRACE_CONT 8.2 µs` 當 W 上界的一部分：降到 ~30 µs 左右（約 2×）是**推導的樂觀值**，不是預測。Amdahl：只對 stop 占主導的負載有效；node（390–500 ms 在 pnpm 連結、.l2s 開檔）的上限更低。
6. **最小原型**：雲端已有——`taskset -c 2 proot -r / git status`（無需改 PRoot）。手機版：`taskset`（若 Termux 有 util-linux）或 `f8x-pin.py` 已有的 pin 機制包裝，**只作用在實驗前綴下的副本二進位**。
7. **正向／負向／差異測試**：正向 = 同核（預期變快）；負向（應紅）= 把 tracer 與 tracee 故意放在**不同 cluster**（預期比未綁核更慢或相當；若沒變慢，模型錯）；差異 = 同核、同 cluster 異核、跨 cluster、未綁核。紅色對照另加：多執行緒 tracee（git grep）同核→應退步（雲端已見，§4 `git grep` 只 1.40×，單執行緒 `git status` 1.58×）。
8. **相容性／失敗條件**：cpuset 不允許綁到指定核（EINVAL）；`taskset` 在 Termux 不存在；tracee 的 clone 後繼承 affinity（非預期的 node worker 全擠一核）；`f8-shard` 多 tracer 全綁同一核會把並行吞吐壓成 1 核。
9. **可重現實驗**：見 §4（雲端）與 §5（手機）。
10. **回退／淘汰**：關掉 pin 即回到現狀；若手機同核增益 < 15% 或有並行退步，淘汰；不需修改任何現役部署。

### H2｜「跟著 tracee 走的 tracer」：以 shard 為單位的動態同核策略（H1 的產品化）
- **想法**：H1 的瓶頸是多執行緒 tracee 被擠一核。折衷：每個 shard 的 tracer 啟動時 `sched_setaffinity` 到「第一個被追蹤的 tracee 目前所在核」，若 shard 的活躍 tracee 數 ≥ 2 或 tracee CPU 利用率 > 70% 則解除綁定（以 `/proc/<pid>/stat` 的 processor 欄與 `schedstat` 低頻輪詢）。
- **可反駁**：輪詢成本＋遷移成本 > 節省；或手機排程器自己就會把 tracer 與 tracee 拉到同核（H1 的未綁核對照若已接近同核，H2 無意義）。
- **標記**：**未驗證假說**／原創組合（**未查證**）。不是第一輪重點，只在 H1 手機通過後才值得做。
- 理論上限：≤ H1；原型留待 R2。

### H3｜「微秒睡眠不再免費加 50 µs」：對延遲敏感的守護行程設定小 timer slack
1. 問題：預設 slack 50 µs 使 10 µs 睡眠變 73 µs、1 ms epoll 逾時變 1.12 ms（雲端，`E5-raw.txt`）。
2. 根因：Linux hrtimer 為合併喚醒而加 slack；Android 對不同 cgroup 可能設不同值（未驗證）。
3. **可反駁**：*H3：手機上 `prctl(PR_SET_TIMERSLACK, 1)` 後，10 µs `nanosleep` 的 p50 降低 ≥ 40 µs，且 15 min 靜置功耗（`battery current_now` 平均）增加 < 3%*。推翻：手機被 Android 的 timer slack 設定覆寫、或 slack 不影響（使用 `timerfd` + `TFD_TIMER_ABSTIME`… 仍受 slack）、或功耗增加顯著。
4. 標記：**既有技術**（`PR_SET_TIMERSLACK` 是 Linux 長期 API）；對 Agent 工作站的套用：**未驗證假說**。
5. 上限：每次短逾時節省 ≤ slack（50 µs）；對 stop 成本無作用（futex／ptrace wake 不經 hrtimer）。對 X11 frame pacing（16.7 ms 幀）影響 < 0.3%，所以**不是**吞吐槓桿，只是尾延遲／互動延遲的小項。誠實：期望收益小。
6. 原型：10 行 C。7. 正向 = slack=1；紅色 = slack=1 ms（雲端已見：overshoot 1.06 ms，證明效應由 slack 驅動，`E5-raw.txt`）。8. 失敗：喚醒合併減少 → 閒置功耗上升。9. 見 §5-D5。10. 回退：不設即可。

### H4｜把 stop 次數而非 stop 單價當第一變數（成本階梯與目標）
- 雲端 `f8x-mechbench`（`E4-raw.txt`，p50，µs，n=20,000，持鎖）：

| 機制 | 同核 0,0 | 跨核 0,1 | 未綁 |
|---|---|---|---|
| native | 0.84 | 0.53 | 0.53 |
| sigsys（行程內） | 2.46 | 1.70 | 2.38 |
| unotify-cont | 4.36 | 30.3 | 28.0 |
| unotify-emul | 5.76 | 29.3 | 30.1 |
| ptrace-secc（1 stop） | 5.10 | 30.8 | 27.7 |
| ptrace-sys（2 stops） | 8.56 | 55.9 | 52.8 |
| ptrace-xlat（PRoot 式） | 19.4 | 63.0 | 71.0 |

- 觀察 (1)：**行程內攔截（sigsys）不受核位置影響（1.7–2.5 µs），所有核外機制受影響達 4–7×**。在跨核情形，sigsys 比 unotify 快 17×；在同核情形只快 1.8–2.3×。(2) 同核時 `ptrace-secc`（5.1）≈ `unotify`（4.4–5.8）：「USER_NOTIF 全面取代 ptrace」的排序問題在**同核**下 unotify 與 ptrace 幾乎等價——這與前輪審查「排序不同」互相印證，但提示它們比的是喚醒成本而非機制本身。(3) 同一機制下，stop 數減半（secc vs sys）省的幅度與 W 成正比。
- 推論：fast path（行程內）的價值在 W 大時最大；若 H1 令 W→0，fast path 的相對優勢縮小到 ~2×（sigsys vs secc）。因此 **H1 的結果決定 SIGSYS 模擬器（數週工程）的值回票價比**——這是對現有路線圖的直接影響，也是為何 H1 手機實驗優先。
- 標記：機制排序 **既有技術**＋雲端實測；手機值 `null`。

### H5（思想實驗，未做）｜快取與頁表層級
tracee↔tracer 交替造成 L1/L2 與 TLB 工作集交錯（兩個位址空間，ASID 切換）。VM 的共享旗標往返只 0.15–0.24 µs（§1.3），顯示「資料遷移」不是 W 的主體，所以我**不**把快取遷移列為主要可消項，直到手機 ptdecomp 顯示相反。Oryon 的快取與 ASID 規格我未查證（寫 `null`）。

---
## 4. 雲端實驗紀錄（全部 `CLOUD-x86_64-VM`）

| ID | 指令（工作目錄 `$F8X/work/R03`） | 樣本數 | 持鎖 | 原始檔 | 紅色對照／結果 |
|---|---|---|---|---|---|
| E1 | `run1.sh`：`r03probe pp/ppspin/pt` 於 (0,0)(0,1)(−1,−1)、spin 0/1 | 各 5 輪×(1e5 pp／3e4 pt) | 是（約 89 s） | `E1-raw.txt` | 對照：同核 vs 跨核應有大差距（有，≈10×）；`ppspin` 為下限。其中一筆 pt 未綁核 20.6 µs 是離群（其餘 56–61），保留不剔除，可能是一次排程器恰好同核。 |
| E2 | `run2.sh`：`ptdecomp` 4 組態 | 各 20,000 | 是 | `E2-raw.txt` | 紅色對照：自旋應消除 L1（14.4→1.5 µs，有）而 C1 不變（8.7→9.9，有）；若自旋連 C1 也消除，則模型錯。 |
| E3 | `run3.sh`：`r03probe sec N`（N=−1 無 filter,0,50,200,600）×3、`tr` ×2 | 3e5／1e5 | 是 | `E3-raw.txt` | 無 filter 為對照；filter 稅與噪訊不可分。 |
| E4 | `run4.sh`：`f8x-mechbench -n 20000 -c {0,0|0,1|-1,-1} all`＋`selftest` | 2e4 | 是（62 s） | `E4-raw.txt` | `selftest` 全 PASS（各模式攔截計數與結果比對）。注意：unotify 模式輸出 `NOTIF_RECV: No such file or directory`，三種 `-c` 都有，測試仍 PASS；我判為收尾（tracee 結束後 supervisor 的最後一次 RECV），但**未獨立驗證**。 |
| E5 | `run5.sh`：`slack <slack_ns> <req_us> <n>` | 2000／1000 ×2 輪 | 是 | `E5-raw.txt` | slack=1 ms 為紅色對照（應變很差；是：overshoot 1.06 ms）。 |
| E6 | `hyperfine -w2 -r12`：`git status --short`，真 PRoot（`termux-proot` `c0b2d09` x86_64、`-r /`），8.7k 檔合成 repo 的**副本**（`work/R03/repo`） | 12×2 輪 | 是 | `E6-raw.txt`、`E6b-raw.txt`、`E6-hyperfine.json`、`E6b-hyperfine.json` | 對照＝native、native 同核（紅：原生不該因綁核變快，實際 21.6→29.6 ms 變慢，符合預期） |
| E6c | 同上 `git grep`／`find` | 10 | 是 | `E6c-raw.txt` | **find 兩組指令不相同（`-exec true` vs `-newer`），比較無效，作廢留痕。** git grep 有效。 |

### E6 結果（`CLOUD-x86_64-VM`，真 PRoot，平均±σ，ms）
| 組態 | `git status`（第 1 輪） | `git status`（第 2 輪，反序） | 總 CPU（user+sys） |
|---|---|---|---|
| native | 21.6±4.2 | — | 28.6 |
| native，綁 1 核 | 29.6±4.5 | — | 29.1 |
| PRoot 未綁 | 371.9±42.3 | 405.6±48.9 | 405 |
| **PRoot 綁 1 核** | **235.4±38.0** | **238.2±41.8** | 232 |
| PRoot 綁 2 核 | 376.4±45.6 | — | 410 |
| PRoot 綁 4 核（0–3） | 429.2±57.6 | 393.2±45.9 | 462 |

- 單核綁定：**1.58×（第 1 輪）／1.70×（第 2 輪）更快、CPU 時間 −43%**。綁 2 核無益（排程器仍把兩者分到不同核），綁 4 核略差。
- `git grep`（多執行緒）：綁 1 核 404±59 ms vs 未綁 564±45 ms，**1.40×**（雖然少了並行，仍然贏）。native git grep 34 ms（PRoot 仍 12–17× 慢）。
- 誠實：這是 x86 VM、`W≈13 µs` 的環境，W 被 vmexit 放大；手機上增益可能小得多，也可能更大。**E6 只證明機制成立（該變因真實影響 PRoot 端到端），不證明手機值。** 這 `git status` 在雲端 PRoot 371 ms 與手機 fast9 的數十到數百 ms 級不可直接對比。

---
## 5. 實機任務包草稿（本研究不執行；僅供 Opus 彙整）

**共通前提與紅線**：只在 `com.waydefu.x11gpu`／實驗前綴下的**二進位副本**（例如 `$PREFIX/home/f8x-lab/`）執行；不碰 Stable `:1`；不動 `out8/`、`shard2/`、`f8-shard`、`f8-offload`、`f8-git`；ADB 端點用 `f8-adb-port` 重探；不使用廣泛 `pkill`；開始前記錄螢幕狀態、電量 > 50%、起始溫度、`cpufreq` 當前頻率；平衡模式；ABBA 交錯、n ≥ 10。

**D0 環境盤點（0 風險，唯讀）**：目的＝知道能不能綁核、被允許哪些核。指令：`cat /proc/self/cgroup; grep Cpus_allowed_list /proc/self/status; cat /sys/devices/system/cpu/cpu*/topology/{cluster_id,core_siblings_list} ; cat /proc/<pid>/timerslack_ns`（Termux 殼與 PRoot 內各一次，`foreground`／`top-app` 狀態各一次）。預期：Termux 在 `/foreground` cpuset、CPU 0–7（`PTRACE-HOTPATH-STEP0` 已有此事實）。失敗條件：可用核不含 M 核（→ H1 在該狀態不可行，記 `null`）。

**D1 mechanism 對照（H1 核心）**：用 `device-packs/f8x-mechbench.c`（Opus 已準備）與 `r03probe pp`、`ptdecomp`，核心配對矩陣 = {同一 M 核 (2,2)、同 cluster 異核 (2,3)、跨 cluster (2,6)、未綁}×`ptdecomp spin∈{0,1}`。避開 cpu0（常見 IRQ 落點，**未驗證**）；M 核測試避免 prime 以免觸發過熱。指令範例：`./ptdecomp 2 2 0 20000`、`./ptdecomp 2 3 0 20000`、`./ptdecomp 2 6 0 20000`、`./ptdecomp -1 -1 0 20000`，以及 `./r03probe pp 2 2 100000`（取 W）。每組 ABBA ×10 取 p50 的中位數。
- 預期（H1）：`同核 stop ≤ 0.6×未綁`；C1 段同核 ≪ 跨核（若手機 C1 同核仍 ~8 µs，則手機的 8 µs 不是遠端喚醒，是 ptrace 路徑本身的 Android 核心特有成本——此時 H1 被推翻、成本集中在核心路徑，唯一槓桿是減少 stop 數）。
- **frozen 判準（先寫後看）**：H1 支持 iff 同核 `p50(stop)` ≤ 0.6 × 未綁，且在 ≥ 8/10 配對成立；反駁 iff 比值 > 0.85。0.6–0.85 為「弱，不足以作架構動作」。
- 紅色對照：tracer 與 tracee 跨 cluster，若不比未綁更慢（>1.0×）則懷疑測試未真正綁定（用 `sched_getcpu` 記錄實際落點，寫入輸出）。

**D2 自旋矛盾實驗**：`ptdecomp … spin=1` 對 `spin=0`，同樣核配對。解答「為何手機自旋無效」：若 L1 段在自旋時降到 µs 級而總 stop 不降 → 瓶頸在 C1/R（tracee 側喚醒或核心路徑）；若 L1 本身在手機上就小 → tracer 側喚醒沒問題。

**D3 端到端**：`git status`（實驗副本 `proot-fast8` 同 binary，從副本執行）與 `git grep`，在 {未綁、同核、同 cluster 異核} 下 ABBA×10，記牆鐘、tracer CPU、`/proc/<pid>/stat` 的 voluntary ctx switches。判準同 D1；加「多執行緒 tracee（git grep、node）退步 > 10% 即停用同核策略」。
- 風險／回退：只改 affinity，結束即恢復；不改任何設定檔。

**D4 熱／能耗／持續**：同核 vs 未綁，各連跑 5 min 的 `git status` 迴圈；每 30 s 取 `/sys/class/thermal/thermal_zone*/temp`（有權限者）、`cpu0/cpu2 scaling_cur_freq`、`/sys/class/power_supply/battery/current_now`（若可讀，不可讀寫 `null`）。判準：若同核使單核 > 85 °C 或頻率被砍 > 20% 則否決持續使用。注意前人事實：效能模式 90–180 s 過 85 °C；本測試維持平衡模式。

**D5 timer slack（H3）**：`./slack 0 10 2000`、`./slack 1 10 2000`、`./slack 0 1000 1000`（需重編譯 arm64），在 Termux 殼與 PRoot 內、螢幕亮／滅各量。預期：亮屏前台 slack 50 µs；滅屏／背景可能更大。**任何 `/proc/<pid>/timerslack_ns` 寫入只限自己的行程。**
- 判準：10 µs sleep 的 p50 降低 ≥ 40 µs 才算有效。

**D6（可選）排程器可用手段的邊界探測**：自己的行程是否可以 `setpriority(+nice)`（應可）、`setpriority(−nice)`（預期被拒）、`sched_setscheduler(SCHED_IDLE/BATCH)`（預期可）、`SCHED_FIFO`（預期被拒）；`sched_setattr` 的 `uclamp`（util clamp）是否可寫（**不確定**：Android 核心支援 uclamp，但 app 層可能被 seccomp 擋）。每項的 errno 記錄即可，無副作用。

---
## 6. 我想挑戰其他領域研究員的問題

- **R01（OS/Runtime）**：你若主張「消除 stop 數」（SIGSYS 內聯、PROOT_NO_HEAP、更多 enter-time 自答），請拿手機同核數據當分母：如果同核 stop 只剩 ~5–10 µs，你的方案相對收益會少 3–4×——你的收益聲稱是在跨核成本基礎上算的嗎？
- **R02（編譯器/程式分析）**：tracer user 態 11 µs/fstat＋l2s 4 次 syscall（≈19 µs，約 30%）是否可以預計算（路徑翻譯結果快取＋失效）？這項在同核後會變成最大項。請算出它在 `git status` 上的可消比例。
- **R04（GPU）**：你的往返 2.7–5 ms 與 `W`（µs 級）差 3 個數量級，顯示管線的 CPU 側 syscall 成本不是瓶頸；請確認是否有任何 GPU 路徑依賴 ptrace stop（若有，同核策略會影響到）。另：X server 幀節拍用的 timer slack 是否被你計入？
- **R05（AI Agent）**：Agent 工作負載並行度（2/4/6 路 GO）與 H1 衝突點：同核綁定會犧牲並行。請告訴我實際 Agent 工具鏈有多少比例是「單執行緒 lockstep 為主」（git、find、rg 之類）vs 多執行緒。我需要這個比例去算 H1 的整體收益（Amdahl）。
- **R06（替代架構）**：若採 glibc 原生化或其他無 ptrace 的架構，H1 價值歸零；請告訴我該架構是否仍有 ≥ 1 次跨核喚醒／操作（例如 SIGSYS→tracer 或 USER_NOTIF supervisor），因為那會讓我的 W 模型仍適用於你的方案。

---
## 7. 誠實界限

1. **全部機制數字來自 x86 KVM VM**。跨 vCPU 喚醒在 VM 中要經 IPI vmexit，W≈13 µs 很可能是手機（GIC SGI + WFI 退出，預期單位數 µs）的數倍。手機的 8.2 µs `PTRACE_CONT` 卻與我 VM 的 8.7 µs 量級相同，這是巧合還是同一機制（例如 Qualcomm Gunyah/虛擬化路徑上的 IPI 成本），**我不知道**。
2. **自旋在手機無效 vs 在 VM 有效**未被模型解釋（§1.4）。H1 的預測可能整個錯。
3. 我沒有量到 WALT、EAS、cpuidle（Qualcomm LPM）、big/prime 行為；VM 內沒有 cpuidle 深度狀態可選（只有 halt）。深層 C-state 退出 100 µs 級成本在 VM 中**完全缺席**。手機上「喚醒 18 µs wall」可能含這種成本。
4. 沒有 perf／ftrace，因此無法分離「IPI」「idle 退出」「排程器選核」。`ptdecomp` 只能量到時間段，不能歸因到核心函數。
5. E6 的 PRoot 是 x86 上游版（無 fast9 補丁），而且我的 `-r /` 模式沒有 bind/l2s（l2s 路徑未啟用，所以 B5 的 l2s 成本在雲端未覆蓋）。
6. E6c 的 `find` 兩組命令不同，結論作廢；`git grep` 是 `-i` 忽略退出碼 1。
7. 沒有查證原創性：同核綁定、timer slack 都是既有 Linux 手段；沒有做網路搜尋，所有「原創」標記皆為「未查證」。
8. 單次 pt 未綁核有一筆離群 20.6 µs（`E1-raw.txt`），原因不明，保留。
9. 熱／能耗、電池、並行吞吐的代價只有任務包（D4），沒有任何數據。
10. 程式碼（`r03probe.c`、`ptdecomp.c`、`slack.c`）是我臨時寫的，只自測過在 VM 跑出合理量級；`ptdecomp` 的 tracee 時間戳環形緩衝（1024）以 lockstep 保證不覆蓋，未另行驗證。
