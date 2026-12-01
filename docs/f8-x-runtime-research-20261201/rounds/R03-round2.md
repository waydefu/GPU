# R03｜第二輪報告（交叉研究與技術辯論）

全部雲端數字標 `CLOUD-x86_64-VM`，計時均持 `flock $F8X/lab/.bench.lock`。原始檔在 `$F8X/work/R03/`（E7–E11）。我沒有在 `$F8X/lab/` 下寫檔；repo 使用的是第一輪 `cp -a` 的副本 `work/R03/repo`。
R04 第一輪 `round1.md` 目錄存在，但我只確認了它沒有點名 R03，未做深讀；對 R04 的攻擊任務不在我的指定列，略過並註明。

---
## 1. 交叉攻擊

### 1.1 驗證 Opus 的 `wait_task_inactive()` 假說　→ **部分成立（機制存在，但不是 8 µs 的來源，也不解釋自旋矛盾）**
- 預測 A：跨核時每個 stop 的**第一個** ptrace 請求特別貴，之後便宜。預測 B：同核都便宜。預測 C：尾端出現 jiffy 峰（`CONFIG_HZ=250` → 4 ms）。
- 實驗 E7（`ptreq.c`、`run6.sh`、`E7-raw.txt`；每組 30,000 stop；持鎖）。逐請求 p50（ns）：

| 組態 | 第 1 個 GETREGSET | 第 2 個 GETREGSET | PEEKUSER | `PTRACE_SYSCALL` 放行 |
|---|---|---|---|---|
| 同核 (0,0) | 546 | 497 | 280 | 629 |
| 跨核 (0,1) | 837 | 557 | 305 | **7,277** |
| 跨核＋tracer 自旋 | **1,800** | 528 | 301 | 7,162 |
| 未綁 | 1,103 | 714 | 383 | 9,815 |

- 結論：(A) 方向成立但幅度小：第 1 個請求比第 2 個貴 +0.3 µs（跨核）、**+1.3 µs（自旋）**，後者符合「tracer 醒得太早、要在 `wait_task_inactive` 自旋等 tracee 離開 CPU」。(B) 同核差 +0.05 µs。(C) **無 jiffy 峰**：4 組 × 30,000 stop，最大值 85–412 µs，p99.9 ≤ 59 µs，沒有任何 ≥ 1 ms 的事件。
- 它不能解釋 8 µs：那 7–10 µs 在「放行呼叫」（喚醒 tracee），不是在請求等待。它也不能解釋手機自旋無效：在 VM，自旋反而使第 1 個請求變貴 1 µs，但同時省掉 L1 的 13 µs（`E2-raw.txt`），淨賺。手機若自旋完全沒賺，`wait_task_inactive` 的吸收量需要 ≥ 13 µs，與我量到的 ≤ 1.3 µs 差一個數量級。
- 仍保留：arm64、ART/Android 核心的 tracee 離核路徑（`ptrace_stop` → `schedule` 尾端；WALT 的 `walt_*` hook）可能更長。**手機上以 `ptreq` 驗證（見 §2 與 §6）**，並特別看是否有 4 ms 峰。標記：雲端 `部分成立`；手機 `無法判定（需手機）`。

### 1.2 我附帶推翻／修正了我自己的一項詮釋（E8）：VM 的 W 不是 idle 退出，是 IPI 本身
- 實驗 E8（`run7.sh`、`E8-raw.txt`）：在 cpu0、cpu1 各放一個 nice 19 忙迴圈（用明確 pid），讓目標核不 idle，再量 `ptdecomp`。若 W 主要是 idle 退出（HLT/C-state），忙迴圈應使 C1、R 降低。結果 C1 8.6 µs（無忙迴圈對照 10.1 µs）、R 16.8 µs（對照 14.6 µs）、L1 17.6 µs（對照 15.4 µs）：**沒有降低，甚至略升**。→ 雲端 W 主要是「IPI／ttwu 的虛擬化成本」，而不是 cpuidle 退出。
- 後果：第一輪 §7-3 提到「手機的 18 µs 可能含深層 C-state 退出」這個猜測在雲端**沒有支持**，且 VM 的 W 作為手機外推基礎更站不住（IPI vmexit 是 VM 特有）。這**削弱**我自己的 H1 外推，也削弱 Opus O1 的「W 即主導項」。

### 1.3 盡力推翻同核結論（Opus O1／我的 H1）
我提出 5 個攻擊並盡量在雲端測：

| 攻擊 | 實驗 | 結果 | 結論 |
|---|---|---|---|
| (a) 並行時靜態綁核會把工作壓在少數核上 | E10：4 路並行 PRoot `git status`（`par.sh`，每模式 6 輪，持鎖，原始：`E10-raw.txt`）。批次牆鐘 ms：未綁 436–541；**各自綁不同核 293–365**；**全部綁同一核 910–1201** | 各自綁不同核仍贏約 1.46×（中位 ≈ 320 vs 480）；全綁同核慘輸 2× | 成立（有條件）：必須「每個 shard 一顆核」，絕不能共用 |
| (b) 綁到被別人佔用的核，靜態 pin 失去排程器躲避能力 | E10 後半：cpu0 上放 1 個忙迴圈，單次 `git status`：pin 到 cpu0 **534±68 ms**、pin 到 cpu2 **239±29 ms**、未綁 **386±32 ms** | 綁到忙核比未綁慢 1.38×，比綁到閒核慢 2.2× | **成立，是 H1 的最大實務風險**：必須挑閒核並可重挑。手機上系統 UI／IRQ 集中處未知（避開 cpu0 只是猜測） |
| (c) 只是 `PRoot` 本身的 clone/exec 啟動變快還是真的 stop 變快 | E11（`E11-raw.txt`）：`proot -r / /bin/true`：未綁 6.1 ms vs 綁核 5.9 ms（無差）；`bash` 迴圈 50× spawn：**141.9→86.7 ms（1.64×）** | 一次性啟動無差；每次 spawn 連鎖的 stop 才有差 | 部分成立：增益來自持續 lockstep，不是啟動 |
| (d) 多執行緒 tracee 退步 | 第一輪 E6c：`git grep` 綁 1 核仍 1.40× 贏 | VM 上沒有被推翻；但 git grep 的 preload 並行度低。node worker/Chromium 未測 | 無法判定（需手機／更多執行緒的工作負載） |
| (e) P1（去 ptrace 快速通道）上線後，剩下的 stop 還值不值得 | 推導：P1 把 git status 從 514 ms 降到約 58 ms（事實表），剩餘 stop 主要是 brk/mremap、`get*id`、`set_robust_list`、getcwd | 若剩餘 stop 占 P1 時間的比例為 `f`，同核最多再省 `f×(1−1/k)`；以 k=1.6（E6）：f=0.5 → 最多 −19%；f=0.2 → −7% | **削弱**：P1 之後，同核的邊際價值很可能 < 20%；但對**不走 P1 的路徑**（f8-offload 的 200 ms 開 shard、node、python、非唯讀 git、桌面版的其他 git）仍有價值 |

- 整體：同核**仍然成立為雲端機制**，但被我削弱成「**需要 per-shard 單核＋忙核迴避＋只用於 stop 密集的 lockstep**，並且在手機上 W 是否大於 VM 的 IPI 虛擬化成本是未知數」。我把 H1 自評從「強」降為「中，待 D1」。
- 與 Opus O1 的差異（保留分歧）：Opus 把主導項歸為「跨 CPU 會合」；我現在認為這是**VM 的 IPI**，而手機的 8.2 µs `PTRACE_CONT` 若出自另一原因，O1 的外推會落空。

### 1.4 R06 H1（libc 站點分派 `c_stub`）與 `resolve()` 實測成本　→ **部分成立：stub 成本可忽略、`resolve()` 比 R06 估的 6 µs 低，但驗證成本仍是主導且 <0.3 µs 不可能**
- 實驗 E9（`resolvebench.c`、`run8.sh`、`E9-raw.txt`；3 輪×300,000；持鎖；路徑深度 13 層，與 `libf8fp::resolve()` 的 syscall 序列對齊：`openat(O_PATH)`＋`readlinkat(/proc/self/fd/N)`＋`memcmp`＋`fstat`＋`close`）：

| 項目 | ns（3 輪） |
|---|---|
| 原生 `newfstatat` | 1041 / 919 / 702 |
| **resolve 式 4 syscall** | **2381 / 2661 / 2406（≈2.4–2.7 µs，約 2.3–3.4× 原生）** |
| open+fstat+close（無 readlink 驗證） | 1151 / 1150 / 1133 |
| `openat2(RESOLVE_NO_SYMLINKS…)`+fstat+close（**裝置上 SIGSYS，僅 x86 參考**） | 1268 / 1235 / 1172 |
| stub 額外開銷（函式指標包裝 vs 內聯 svc） | ≈ 19–37 ns |

- 結論：(1) `c_stub ≈ 20–40 ns`，**與 R06 引 ASC-Hook 的 33 ns 同量級**（雲端 x86，非 arm64）。(2) R06 悲觀估 `c_xlat ≈ 6 µs`，實測 x86 約 **2.4–2.7 µs**；以 R06 公式 `26.8 + 10.3k×(0.03+2.5) ≈ 53 ms`，**與現役 fast path 的 ≈58 ms 同量級，不是 17×**。(3) R06 希望把 `c_xlat` 壓到 <0.3 µs：**用「提前驗證」做不到**——最便宜的無驗證版本（open+fstat+close）就已 1.15 µs；任何仍靠核心走查證明「沒跨 symlink／bind」的做法，下限 ≈ 一次路徑走查。要 <0.3 µs 只能不走核心（用預計算的不可變 rootfs 目錄表），那會失去 `resolve()` 目前對「別人改動」的動態保證。(4) 因此 R06 H1 相對現役 fast path 的**增量**在於省掉 LD_PRELOAD 無法覆蓋的站點（`__xstat` 系、靜態內部呼叫），**不在 stat 單價**。
- 我只能以 x86 確認以上；arm64 的 `readlinkat /proc/self/fd` 在 Android 上是否因 SELinux 檢查更貴：`null`（手機任務 D7）。標記：`部分成立`。

### 1.5 對其他提案的定性攻擊（沒有雲端量測者，標明）
- **R05 H1／R02 H3（fsmonitor＋untracked cache，22×）**：我同意機制；我的補充：它的常駐 daemon 在手機上增加一個被喚醒的 task。inotify 事件 → daemon 的喚醒成本在雲端與 pipe 同量級（E1：跨核 13.5–16.5 µs／同核 1.3–1.8 µs，**VM**）；每日只有數百次寫入事件則可忽略，但「大量 build 產物寫入」時 daemon 會在每個事件喚醒一次，需 coalescing（延遲 ≥ 50 ms 批次）。標記：`無法判定（需手機：inotify 喚醒、電量）`。
- **R02 H1（Python zygote）**：增量上界 37× 來自「不重做 import」；我補一項我可量的成本項：zygote fork 後 child 與 supervisor 的 handoff 是**兩次跨核喚醒**（W≈13 µs VM），相對 359→9.7 ms 可忽略。真正風險在 R01 要攻擊的語意（cwd/env/fd）。`成立（成本面）`。
- **R06 H3（AVF）**：不在我領域；但從記憶體系統角度：pKVM 客體記憶體為預留，14.66 GiB 機器上已有 ZRAM 壓力（事實表），預留只會推升 swap；TLB 反而是兩階段轉譯（客體 4K 頁在 stage-2 之上，TLB miss 成本最高 ≈ 單階段的數倍，未量）。`無法判定（需手機）`。

---
## 2. 點名問題的回答

- **R01**（stop 模型漏了跨核變數？）：是，漏了。模型應為 `S = S_sw + n_rw·W`（第一輪 §1.2）；E6 的真 PRoot 證明單變因（綁核）即可造成 1.58–1.70×。你的「stop 單價」必須同時報跨核與同核。我另外確認：stop 成本中 tracer 端一般請求只有 0.3–0.5 µs（E3、E7），不是 `process_vm`／GETREGSET 的錯。
- **R02**（tracer user 態＋l2s ≈19 µs 可消比例？）：我只能給界：它 ≈ `62.8 − (2 stops × 同核 S_stop)`，在雲端同核 S_stop ≈ 4.1 µs 的 VM 數字下，不是 62.8 的 30%，而是「同核之後的剩餘大頭」。我沒有量 l2s 查找（`-l` 在 E6 沒開），`null`。
- **R05**（daemon 的 tracee→daemon 喚醒落在慢核？）：雲端 VM 無法回答 WALT。提供可用數字：跨核喚醒一次 13–16 µs（VM）、同核 1.3–1.8 µs，與 30 ms 固定成本相比兩者都可忽略（差 3 個數量級）；真正影響 30 ms 的是 daemon 冷快取，不是喚醒。`推導`。
- **R06**（stub vs SIGSYS 在 big／prime 核之間差異；`resolve()` 的 syscall 在 big 核上多少 ns）：雲端沒有 big／prime；x86 上 stub ≈ 20–40 ns、SIGSYS 1.7–2.5 µs（第一輪 E4）、`resolve()` 2.4–2.7 µs（E9）；big／prime 差異 `null`（任務包 D7）。
- **R04**（GUI 與同核）：我自己的題目是對你的：綁核可能傷互動延遲（見 §3 的 v2 限定「不碰 X server／合成器／輸入執行緒」）。

---
## 3. 自身假說 v2（變更紀錄）

| 假說 | v1 | v2 | 為何 |
|---|---|---|---|
| H1 同核配對 | 把 tracer＋tracee 綁同核，預期手機 stop ≤0.6× | **降級為「條件式」**：只對 per-shard、stop 密集、單執行緒 lockstep 的短命令啟用；**挑閒核且可重挑**；明令不碰 X server／合成器／輸入執行緒；W 的手機外推改標「未知」 | E8 顯示 VM 的 W 是 IPI 虛擬化成本不是 idle 退出（外推削弱）；E10(b) 綁忙核慘輸；E10(a) 全綁一核慘輸；P1 上線後邊際 ≤ 7–19%（推導） |
| H2 動態同核 | 跟隨 tracee | **升級為必要條件**，不再是可選：因為 E10(b) 需要「閒核選擇與重挑」，H2 的核心是選核策略，而不是跟隨；輪詢來源：`/proc/stat`（非 root 可讀）的各核 idle 比 | 同上 |
| H3 timer slack | 手機上降 10 µs sleep p50 ≥40 µs | 不變；補充雲端紅色對照已有（slack=1ms 變 1.06 ms）；仍標小、尾延遲 | — |
| H4 成本階梯 | 行程內攔截不受核位置影響 | 不變；補充 E9：行程內 stub 本身 20–40 ns，成本在 `resolve()` 2.4–2.7 µs | — |
| 新 H6 | — | **成本量測的 clock 修正**：手機證據表以 tick 型 CPU 時間加總；用 `ptdecomp`/`ptreq` 取代 | 第一輪 B1／B6 |
| 新 H7（被我自己的 E7 推翻前的候選） | `wait_task_inactive` 為主導 | **推翻（作為 8 µs 主因）**；保留為 ≤1.3 µs 的次要項，需在手機上看是否有 jiffy 峰 | E7 |

H1 被推翻的條件（更新、凍結）：手機上 `ptdecomp` 同核 vs 跨核的 stop p50 比值 > 0.85，或同核 `PTRACE_SYSCALL` 放行呼叫（C1）仍 > 5 µs。

---
## 4. 跨領域組合提案

**C1：「P1 殘餘＋同核＋shard 預熱」＝ R03 同核選核器 × R01（stop 清單）× R06 H1（站點分派）× 事實表（f8-offload 200 ms）**
- 想法：P1 已把路徑類 stop 消掉，剩下的是兩類：(i) 不可消的 stop（brk/mremap 等，R01 H1 量到可去除 5–26%）；(ii) f8-offload 每次呼叫 ≈200 ms 固定成本（含 shard tracer 啟動、fork/exec 連鎖）。(ii) 是 spawn 型連鎖，E11 顯示 spawn 迴圈同核 1.64×；單次 `proot true` 無差。所以：把 f8-offload 的「shard tracer＋第一批 tracee」作為一個**配對單位**，啟動時選一顆閒 M 核，tracer 與其整棵 tracee 樹（`sched_setaffinity` 被子行程繼承）同綁；結束即釋放。
- 成本模型：`T_call = T_fixed + Σ stops × S_stop`。P1 之後 `Σ stops` 縮小，使 `T_fixed(200 ms)` 主導。同核只能影響其中的 stop 連鎖部分。設 f = 200 ms 中屬於 stop 連鎖的比例，k = 同核加速：`T' = 200·(1 − f + f/k)`。f=0.5、k=1.6 → 162 ms（−19%）；f=0.2 → 188 ms（−6%）。**需要 R01 回答 200 ms 的拆分（f 未知）**，我在此標 `null`。
- 反駁條件：f < 0.15，或手機 k < 1.15。原創性：`未驗證假說`；單項皆既有技術。

**C2：「選核器」＝ R03 H2 × R05（記憶體／負載監控）**：單一輕量守護行程每 100 ms 讀 `/proc/stat` 各核 idle 比，向 f8-shard 提供「現在哪顆 M 核最閒」；shard 啟動時綁定。成本：每 100 ms 一次 `read` ≈ 數 µs＋喚醒（跨核 13 µs VM），佔 CPU < 0.01%；風險：資訊過時（E10(b) 的失敗模式）。反駁：選核器的建議命中率 < 90%（以手機 ABBA 驗證）。

---
## 5. 本輪雲端實驗紀錄（皆 `CLOUD-x86_64-VM`、持鎖）

| ID | 目的 | 指令（`$F8X/work/R03`） | 樣本 | 原始檔 | 紅色對照／結果 |
|---|---|---|---|---|---|
| E7 | `wait_task_inactive` 逐請求 | `run6.sh`（`ptreq`）4 組態 | 各 30,000 stop | `E7-raw.txt` | 同核為「應無差」對照（成立）；無 jiffy 峰 |
| E8 | W 是否 idle 退出 | `run7.sh`：cpu0／cpu1 各一個 nice19 忙迴圈（明確 pid，結束後 kill 該 pid）＋`ptdecomp`、`ptreq` | 各 20,000 | `E8-raw.txt` | 無忙迴圈對照在同批；忙迴圈未降低 C1 → 推翻 idle-exit 假設。注意：對照組與忙迴圈組之間有排程噪訊（L1 p95 35 µs 在對照），結論只用 p50 |
| E9 | `resolve()`／stub 成本 | `run8.sh`（`resolvebench`） | 3×300,000 | `E9-raw.txt` | 路徑為 13 層；`openat2` 僅 x86 參考；`native fstatat` 三輪 702–1041 ns，離散大，所以只引比值區間 |
| E10 | 並行與忙核 | `run9.sh`／`par.sh`：4 路並行 PRoot `git status`（`GIT_OPTIONAL_LOCKS=0`，唯讀副本），3 模式×6 輪；cpu0 忙迴圈 | 6 批；10 次 | `E10-raw.txt` | 「全綁同核」「綁忙核」為應紅案例，皆變差（符合預期） |
| E11 | 啟動 vs spawn 連鎖 | `hyperfine -N -w3 -r40`：`proot -r / /bin/true`、`bash` 迴圈 50× | 40 | `E11-raw.txt`、`E11-hf.json` | 單次 true 無差（應為紅色對照：增益不該出現，確實沒出現） |

工具錯誤留痕：E10 的 `par.sh` 以背景 `&` 收集 `$!`，並非每次都在 `taskset`/`proot` 同一個 pid，但 `wait $pids` 等待所有；批次牆鐘因此是有效的。E6c 的 find 無效比較（第一輪）仍作廢。

---
## 6. 保留的分歧與設計：手機一次分辨「自旋矛盾」

### 6.1 保留分歧
1. 與 Opus O1：O1 的主導項是「跨 CPU 會合」；我認為雲端的 W 是 IPI 虛擬化，不一定適用手機（E8）。我同意同核是值得先測的最便宜手段，但不同意把 62.8 µs 的 3–5 倍收益當預期。
2. 與 R06 H1：`resolve()` 下限約 1.15–2.7 µs（x86），<0.3 µs 不可能同時保有動態驗證。
3. 與 R02：快取 `resolve()` 結果需要失效機制，雲端我沒量；我不同意把「預計算不可變 rootfs」當成零風險。
4. 我自己：H1 外推在 P1 之後變小，但對不走 P1 的路徑仍有價值。我保留對 H1 的保守肯定。

### 6.2 實機實驗 D1'（一次分辨「自旋矛盾」的所有解釋；判準先凍結，再看資料）
**執行**（Termux 殼內，實驗前綴副本，ABBA×10，螢幕亮、平衡模式、電量 >50%、起始溫度記錄；`sched_getcpu` 記錄實際落點）：
`ptdecomp A B s 20000` 與 `ptreq A B s 20000`，(A,B) ∈ {(2,2)、(2,3)、(2,6)、(−1,−1)}，s ∈ {0,1}；加 E8 式對照：目標核放 nice19 忙迴圈（記錄 pid，結束 kill 該 pid）。另加 `r03probe pp 2 2/2 3/2 6` 取 W。

| 解釋 | 預測（凍結） | 推翻條件 |
|---|---|---|
| X1 手機的遠端 tracer 喚醒本來就小（自旋無用） | 跨核、s=0 時 L1 p50 < 3 µs | L1 p50 ≥ 8 µs |
| X2 tracee 側喚醒（C1/R）才是主因 | 跨核 C1 p50 ≥ 5 µs 且同核 C1 p50 ≤ 1.5 µs | 同核 C1 > 3 µs |
| X3 `wait_task_inactive` | 跨核第 1 個請求 − 第 2 個請求 ≥ 5 µs，或出現 ≥ 1 ms 峰（p99.9 ≥ 1 ms） | 差 < 1.5 µs 且無峰 |
| X4 PRoot v4 自旋實作缺陷 | 我的獨立 `ptdecomp s=1` 使跨核 stop p50 降 ≥ 25% | 降幅 < 5%（則 X4 假，自旋確實無用） |
| X5 與核位置無關的 Android 核心路徑固定成本 | 同核 stop p50 / 跨核 stop p50 > 0.85 | ≤ 0.6 |
| X6 DVFS／idle 狀態 | 目標核加忙迴圈使 C1 降 ≥ 30% | 降幅 < 10%（同 E8 VM 結果） |

- H1 支持 iff 同核 stop p50 ≤ 0.6×未綁，且 ≥ 8/10 ABBA 對成立；0.6–0.85＝弱；>0.85＝H1 推翻。
- 成功判準的前置：實際落點（`sched_getcpu`）與要求一致的樣本 ≥ 95%，否則 `INVALID` 而非 FAIL。
- 風險／回退：只動自己的行程 affinity，無持久變更；避開 prime 核長時間持續測（既有證據：效能模式 90–180 s 越 85 °C）；測前後記 `thermal_zone`（可讀者）。
- **D7**：`readlinkat(/proc/self/fd/N)`、`openat(O_PATH)` 在 Android 上的單價（`resolvebench` 重編 arm64），big 核 vs prime 核；`openat2` 預期 SIGSYS，記為紅色對照（已知被擋）。
- **D8**：在 f8-offload 的 200 ms 拆分（需 R01 的結果）後，對實驗副本做 C1 的 ABBA。

## 7. 誠實界限（第二輪）
- 全為 x86 KVM；沒有 arm64、WALT、cpuidle、big/prime、SELinux。E8 推翻的是「VM 的 W 是 idle 退出」，**不是**手機。
- `ptdecomp`／`ptreq` 在 VM 內 `clock_gettime`（vDSO，TSC）；arm64 arch timer 解析度 ≈ 52 ns（19.2 MHz 時）對 µs 級量測足夠，但我沒在 arm64 驗證。
- E9 的 `native fstatat` 三輪離散（702–1041 ns），我用比值區間；沒有重跑第四輪，因為單次持鎖時限。
- E10 的批次 `wait` 以背景程序啟動，啟動時間差約 ms 級；與 300 ms 量級相比小，但存在。
- 未讀 R04／R05／R02 第二輪相關細節；對它們的攻擊僅限指定與我可量部分。
