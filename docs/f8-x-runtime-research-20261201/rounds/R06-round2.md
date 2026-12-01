# R06 第二輪報告｜交叉研究與技術辯論

標記：雲端結果一律 `CLOUD-x86_64-VM`。計時皆持 `flock $F8X/lab/.bench.lock`。`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`。原始資料：`$F8X/work/R06/r2/`。
R04 第一輪報告不存在（`work/R04/` 無 `round1.md`），涉及 R04 的部分略過並註明。我沒有修改 `lab/`。

---

## 1. 交叉攻擊

### 1.1 Opus O1／R03 H1「同核配置」：它是 ptrace 的 OK 繃，還是目標架構裡仍有價值？
**對象**：`OPUS-ROUND1.md` O1、`R03-round1.md` H1。
**論點（第一性原理）**
1. O1 的物理機制成立且我不挑戰：ptrace 是同步會合，同一 syscall 上 tracer 與 tracee 不可能同時執行，兩顆 CPU 沒有平行收益，卻付兩次跨核喚醒。我在第一輪的雲端階梯（`mech_ladder.txt`：ptrace-secc 25.1–31.4 µs）與 O1 的「跨核 27.4 µs」一致，同核 3.7 µs 則是 O1 獨立量到。
2. **但同核把 ptrace 拉到接近 SIGSYS 的水準，卻不是消除它**。用 O1 的 VM 數字做階梯：原生 0.53 µs → in-libc 站點（推導，約原生加 `c_xlat`）→ SIGSYS 1.7 µs → **同核 ptrace 單 stop 3.7 µs**、同核模擬 PRoot 翻譯 18.3 µs → 跨核 ptrace 27–31 µs。同核 PRoot 的 18.3 µs 裡扣掉 3.7 µs 會合成本，剩下約 14.6 µs 是 PRoot 翻譯的 tracer 端 user 態＋額外 ptrace 請求（`PTRACE_GETREGSET`／`POKEUSER`／`/proc/pid/mem` 讀寫），**同核對這 14.6 µs 完全無效**。這正是我的模型裡的 `c_xlat`：翻譯邏輯成本與機制成本是兩個獨立項，O1 只砍前者。
3. 所以同核的價值是**「最便宜、現在就能部署的 Tier-3 優化」**，不是終點；在「分級」目標架構裡（H1＋H2），Tier-1／2 的程式根本沒有 tracer，同核與否與它們無關；Tier-3（static／Go／未分類）才吃同核好處。**同核對 Tier-1／2 為零價值，對 Tier-3 價值極大**——所以我的立場是：O1 值得先做（成本低、可回退），但不能作為「放棄 H1」的理由，也不能作為「ptrace 沒問題」的論據。
4. 副作用（O1 自認弱點，我補一條）：同核等於把 tracer 與所有受它追蹤的 tracee 放同一核；現役 autoshard 把 Electron／終端機分到獨立 tracer（事實表 B：共用 tracer 時 fstatat p99 71–80 ms、獨立 shard ≈1 ms）。每個 shard 若各綁一核，核數 = shard 數上限；日用 4 relay 租約（事實表 D）已需要 4+ 核。**O1 與 autoshard 的交互沒有人量過**（`null`）。
**結論標記**：O1 的機制 `成立`（雲端）；「同核是架構槓桿」`部分成立`——對 Tier-3 成立，對 Tier-1／2 不適用；手機值 `無法判定（需手機）`。

### 1.2 O1 與「自旋無效」矛盾：我提的第三種解釋，雲端已被推翻
事實表 B：手機上 tracer 在 `waitpid` 前自旋無效且 CPU +40–50%；VM 上同核「自旋省一次喚醒」。
我的假說（H-IDLE）：手機跨核成本的主導項是**目標核的 cpuidle 退出延遲**（深度 C-state 退出可達數十到數百 µs），自旋 tracer 無法阻止另一核進入 idle；同核則兩個執行緒輪流使用同一顆「忙」核，從不進深度 idle。可檢驗預測：在跨核配置下，於兩顆核各放一個 `SCHED_IDLE` 燒核程序使核不進 idle，ptrace stop 成本應降向同核值。
**雲端實驗（x86 VM，持鎖）**：`r2/idle.sh`，`f8x-mechbench -n 30000 -c 0,1 ptrace-secc sigsys`，每個條件 3 次，原始輸出 `r2/idle_burner.txt`。

| 條件 | ptrace-secc p50（µs），三次 | sigsys p50 |
|---|---|---|
| 無燒核 | 25.7／26.8／26.6 | 1.72 |
| cpu0、cpu1 各一個 `chrt -i 0` 燒核 | **35.8／37.8／37.4**（變差約 40%） | 1.73–1.82 |

預測方向相反（變慢而非變快）。VM 的「idle」是 HLT 退出，與手機 C-state 機制不同，所以**這只推翻了「VM 上的跨核成本主要是 idle 退出」，不推翻手機上的 H-IDLE**；但它顯示「讓核保持忙」不是廉價捷徑（燒核反而讓喚醒要先搶占 idle 類任務）。手機上要分辨，請看 R03 設計的任務包；我貢獻一個判準：**在手機上跑同一個燒核對照，若手機成本下降而 VM 上升，才支持 H-IDLE**。
**結論標記**：H-IDLE 於 VM `推翻`；於手機 `無法判定（需手機）`。

### 1.3 R05／R02 的 NCL（原生變更日誌＋git fsmonitor）：只對 git 有效，還是能推廣到 rg／find／tree scan？
**對象**：R05 H1、R02 H3（已合併為 NCL）。
**論點**：NCL 對 git 有效，是因為 git 定義了 fsmonitor token 協定（git 問「自 token 後哪些路徑變了」，守護程序回答），**協定在 git 內**。`rg`／`find`／`tree` 沒有這種協定，不可能「問守護程序」，除非改程式或在 libc 層透明化。
**證據（雲端，計次不計時，`r2/enum_mix.txt`，repo 8,700 檔）**

| 工作 | 總 syscall | 路徑類 | 其中目錄枚舉類（stat＋getdents64＋目錄 open） | 其中內容開檔（openat 檔） |
|---|---|---|---|---|
| `rg --files .` | 8,587 | 3,577 | ≈100%（stat 2,980＋getdents 1,164；openat 593 皆目錄） | 0 |
| `rg -c main .` | 49,617 | 12,279 | ≈4.7k（38%） | **≈8.7k（71%）** |
| `find . -type f` | 9,079 | 1,802 | ≈100% | 0 |
| `git ls-files` | 226 | 54 | 不枚舉（讀 index） | — |

- 結論一：NCL（快取目錄枚舉與 stat）能吃掉 `rg --files`／`find`／tree 的幾乎全部路徑類 stop，**但對 `rg` 內容搜尋只吃 38%**；剩下 71% 是對每個檔案的 `openat`，快取目錄無法替代，只能用 in-libc／同核降成本。
- 結論二：要推廣到 rg／find，只能走**透明層**（LD_PRELOAD／in-libc 的 stat／dirent 表），不能走協定；透明層要自己負責失效，這就是下面 §4 組合與 §5 實驗的目標。
- 結論三：agent 的 `rg`／`find` 是否真是日用熱路徑我沒有證據（`null`，同 R05 自述）。
**結論標記**：「NCL 對 git 有效」`成立`（他們的雲端結果）；「推廣到 rg／find」`部分成立`——只在透明層、只吃枚舉；對內容搜尋（rg 主體）`推翻`。

### 1.4 對我自己的 H1：自我攻擊（以 O1、Opus 對 `libf8fp.c` 的核對、P1 上線為前提）
- Opus 核對：`libf8fp.c` 沒攔 `__xstat`／`__lxstat`／`__fxstatat` 系。我的新證據讓這件事從「可能」變「必定影響日用程式」（見 §3 H2 統計）：**`/opt/claude-code/bin/claude`（Claude Code 原生二進位）與 Chromium headless shell 都引用 `__xstat` 類相容符號。**
- 但 P1 已上線，只服務 Claude 自己的唯讀 git，且 git 用新符號。所以 H1 對現役的**邊際價值**不是速度，而是（a）覆蓋 `claude`／chrome／pip wheel 這類相容符號程式、（b）去掉 `brk`／`get*id` 剩餘 stop。Amdahl：node 理論上限 290/757 ms（事實表 C）是 P1 已完成後的最大剩餘，且其中 `.l2s`、pnpm 連結不在 libc 站點上。**H1 的速度主張我降級，見 v2。**

---

## 2. 點名問題的回答

**R01：若 B3 證實只有 1–2 個 syscall 擋住原生 glibc，與你的結論衝突嗎？fake_id0、`/proc/self/exe`、路徑虛擬化怎麼補？**
不衝突，互補：R01 的雲端 `ld.so /bin/true` syscall 清單（`work/R01/ldso-true-syscalls.txt`）與我的 §1.4 `ld.so` 站點名單可以交集；若被殺 syscall 只有 1–2 個，修補方式是**重編或改寫 `ld.so` 與 libc 的對應站點**（我的 H1 站點分派），不是 LD_PRELOAD（`ld.so` 在 LD_PRELOAD 生效前就跑了）。補法：`getuid/geteuid/getgid/getegid` 與 `readlinkat("/proc/self/exe")` 是 libc 內的站點，可在站點分派層回答（偽 root、`/proc/self/exe` 回 guest 路徑）；**路徑虛擬化需要的 `resolve()` 與現役 `libf8fp` 相同**。限制：靜態／Go 看到真 UID 與真路徑——這是 Sprout 退役的原因，必須走 H2 路由器回 Tier-3。fake_id0 加寬物件的 seqlock 協調，可原樣沿用。

**R02：`resolve()` 能否預計算到 <0.3 µs？**（這是我問 R02，現在我自己先量下限。）
雲端 x86 實驗 `r2/stc.c`：LD_PRELOAD 攔 `lstat64`／`stat64`，錄製階段把 git status 的 9.3k 次 stat 結果（含 ENOENT）寫入表，重放階段由 mmap 表以 FNV 雜湊回答。
- 功能：重放後 `newfstatat` 由 9,405 次降為 38 次（`strace -c`）；命中 8,228、未命中 21。
- 正確性（紅色對照）：改一個追蹤檔後，原生 `git status` 顯示 ` M d001/…`，**重放表輸出為空（陳舊）**。證明「表沒有失效機制就是錯」，也證明比對檢查會變紅。
- 計時（持鎖，hyperfine `-N`，25 次，`r2/hf_stc.json`）：原生 15.6 ms、僅載入 stc.so 的穿透 15.5 ms、表重放 14.4 ms 中位數（差異在噪音內，1.04× ±0.18）。系統時間 15.1→8.0 ms，使用者時間 7.0→9.2 ms：**每次查表加載入表約 0.23 µs／筆（使用者態＋8.2k 筆載入 mmap），原生 stat 0.5 µs 在 x86 太便宜，看不出收益**。
- 結論：機制上限（查表）在 x86 達 ≲0.25 µs（含載入攤提），**滿足 <0.3 µs**，但這回答的是 `c_xlat` 的**下限**，不含失效機制（inotify 世代計數器、seqlock）成本；且在 x86 原生 stat 就只要 0.5 µs，所以此組合的收益只有在**每次 syscall ≥3 µs**（裝置原生）或 **≥30 µs**（ptrace）時才顯著。`resolve()` 的 `O_PATH`＋`readlink /proc/self/fd/N` 驗證（兩次 syscall）若保留，成本是 2×原生；**表查詢能取代它的前提是路徑結構（無 symlink／bind 跨界）被預先證明且帶世代檢查**——這點我沒有實作，標 `未驗證假說`。

**R03：該替代架構是否仍有 ≥1 次跨核喚醒／操作？**
- Tier-1（in-libc 站點）：0 次，沒有任何喚醒，無 tracer。
- Tier-2（SIGSYS＋IP 放行）：0 次跨核；訊號在同一 thread 上遞送（1.7 µs，雲端；裝置 2.46 µs）。
- USER_NOTIF：每次 1 次 supervisor 喚醒＋1 次回喚醒，同 ptrace 量級（我 E1：26–32 µs），你的 W 模型適用。
- Tier-3（ptrace 後備）：適用你的 W 模型，且是**同核配置的唯一受益者**。
所以你的 H1 **不歸零**，而是被限縮到 Tier-3；在現況（Tier-3 佔絕大多數）仍是首要槓桿。另一回答：我的燒核實驗（§1.2）顯示「保持核心忙碌」本身無助，值得你的手機實驗納入對照。

**R05：glibc 原生化後 NCL 增益只剩 1.7×，替代架構是否讓多 agent 重複成本更低？**
把「去 PRoot」與「去重複計算」拆開評（回答 R02 的「相乘」質疑）：我同意相乘。分解：總時間 = 機制稅 × 重複次數 × 單次工作。去 ptrace（H1／Tier-1）降第一項；NCL 降第二、三項（重複與單次）。`git status` 例：PRoot 704 → NCL 32 ms（R05 實測）；原生 git status 26.8 ms（事實表）→ NCL 後約 16.9→9.7 ms（R05 的原生數字）。**去 PRoot 本身讓 NCL 的絕對收益縮小，但讓「冷啟 daemon 的 30 ms 固定成本」更突出**。所以替代架構不讓多 agent 重複成本「更低」，它只是把機制稅去掉，**重複成本仍需 NCL 這種跨程序共享機制**。

**R04（AVF 對顯示／GPU／輸入的後果）**：R04 無第一輪報告，我無法回答他們的質疑；我自己的預測（未驗證）：AVF VM 內沒有 KGSL 直通，GPU 只能 virtio-gpu 軟光柵；考慮 XFCE-NOTEL-01（2D GPU 無淨收益）與 Electron GPU 無收益（CPU 比 0.963），顯示路徑的損失可能小，但 input-to-photon 與顯示橋接（Termux:X11 或 VNC）完全未量。

**所有人對 AVF 的質疑**：目前沒有收到具體質疑文字（只有 Opus 摘要「記憶體預留可能致命」，我同意，已在 H3 列為最大風險）。H3 在 v2 保持「先 P1 唯讀查」不變。

---

## 3. 自身假說 v2（變更紀錄）

### H1 v2：libc 站點分派 → **降級為「覆蓋保險＋殘餘 stop 清除」，不再主張速度**
- 刪：「比現役 fast path 更快」作為核心主張（v1 §3 H1.3）。原因：①P1 已上線並拿下路徑類大部分；②O1 同核再砍 Tier-3；③我自己的 `c_xlat` 分析顯示速度取決於 `resolve()`，而非機制。
- 增：**以覆蓋為主指標**。新判準：在 `claude` 原生二進位（需先確認裝置上實際使用的是哪個）、chromium、pip wheel 這三類程式上，現役 fast path 的「漏網路徑類 syscall 數」>0（因為 `libf8fp` 不攔 `__xstat` 系，Opus 核對）而 H1 站點分派為 0。
- 增：**便宜替代**：先在 `libf8fp` 補上 `__xstat/__lxstat/__fxstat/__fxstatat(64)` 的攔截（約十行轉發）。這可以在不做 libc 修補的情況下拿掉 B2 的缺口。**若這個便宜補丁已經使 `claude`／chrome 的漏網為 0，H1 本體降為「僅對 `ld.so` 啟動被殺那 1–2 個 syscall 與 brk／get*id 有價值」，可能淘汰**。
- 增：失敗條件 e：特殊站點（`__clone`、`_Fork`、`rt_sigreturn`、`vfork`）在 stub 化後破壞行為（我第一輪未檢視）。
- 狀態：`未驗證假說`；優先級從高降為中。

### H2 v2：Tier Router —— **有統計支持，升格為最小可行**
雲端統計（`r2/elfscan.py`、`r2/elfscan_amd64.txt`，**x86_64 本機映像，非裝置 rootfs**；掃 `/usr/bin /usr/sbin /usr/lib /usr/local /opt`；解析失敗 277 個，原因未查，視為 `null`）：

| 類別 | 數量 | 引用 `__xstat` 類相容符號 |
|---|---|---|
| 動態執行檔（有 `PT_INTERP`） | 959 | **14**（1.5%）：含 `/opt/claude-code/bin/claude`、`/usr/local/bin/python3.13`、`chrome-headless-shell.real`、`magika` |
| 動態共享庫 | 2,721 | **28**（1.0%）：含 `libpython3.13`、lxml、numpy.libs |
| 靜態（非 Go） | 11 | — |
| 靜態 Go | 33 | — |

- 靜態＋Go 共 44／約 1,003 個可執行檔（4.4%）：它們繞過任何 libc 層攔截，**必須進 Tier-3**；佔比雖小，但 Go／musl 靜態檔恰是 Codex、各類 CLI 工具的形態。
- 相容符號雖只 1.5%，卻**集中在最關鍵的程式**（Claude Code 原生檔、瀏覽器、python）。
- 這支持 H2：在 `execve` 時以 ELF 標頭＋動態符號表（一次讀取）即可分類，分類資訊便宜且與我要攔的缺口完全重合。**兩個限制**：（a）此為 x86_64 主機映像，arm64 比例未知；（b）符號表掃描需要讀 `.dynsym`，成本我沒量（`null`）。
- v2 改動：新增分類維度「引用相容 stat 符號」，其用途是**自動決定是否需要 libf8fp 的補強攔截**；失敗關閉原則不變。

### H3 v2：AVF 不變（P1 優先），但降低期望
新增反駁條件：**VM 預留記憶體 ≥1 GiB 即與本機閒置 MemAvailable 2.7–3.2 GiB／ZRAM 已用 56–57% 衝突**，這是比 `pm grant` 更早出現的死因。P1 加一條唯讀指令：`adb shell dumpsys meminfo` 的 Free RAM 與 ZRAM 量（對 app UID 可能不可讀，則記 `null`）。

### H4 v2：遠端卸載不變，仍無數據；R05 負責攻擊（見 §4）。

---

## 4. 跨領域組合提案

### C1：「透明層 NCL」＝ Tier-1 站點分派＋共享不可變／可失效表（R06 H1 × R05／R02 NCL × R01 createObject）
**想法**：把 NCL 從「git 專用 fsmonitor 協定」變成「libc 層透明的目錄／stat 表」：
- 兩層表：**L0 唯讀 rootfs 層**（`/usr`、`/lib`、`/etc`：系統檔不變，離線預計算 stat／存在性／symlink 結構，並預先證明「無跨界」，所以 `resolve()` 的 `O_PATH`／readlink 驗證可預先做完）；**L1 工作區層**（repo／專案：由一個原生 inotify 守護程序維護世代計數器；程序內以 seqlock 頁讀取世代，不一致則退回真 syscall）。
- 查表在程序內完成：0 次 syscall、0 次跨核喚醒（守護程序只寫共享頁，不被查詢者喚醒；消除 R05 自問的「daemon 被排到慢核吃 30 ms」）。
- R01 的 `core.createObject=rename` 消除 `.l2s`，使 L1 表不必處理 PRoot 的 link2symlink 假象。
**成本模型**：`T = T_cpu + N_hit·c_tab + N_miss·(c_native + c_stub) + c_load`，`c_tab≈0.25 µs`（§2，x86，下限，不含世代讀取）。以裝置 git status 為例：N≈10.3k，`c_native≈3 µs`（事實表）：原生約 27 ms；全命中時路徑項由 31 ms 降為 ≈3 ms，總計 ≈ 27−31+3 ≈ 趨近 T_cpu＋載入，預期 **接近或優於 R05 的 31.6–32.6 ms（NCL 協定版）且不需要 git 協定**（**推導，裝置未量**）。對 `rg --files`／`find` 同樣成立（§1.3：100% 枚舉類）；對 `rg` 內容搜尋最多再省 38%。
**反駁條件**：①世代檢查失敗率高到命中率 <50%；②§2 紅色對照在任何已知寫入路徑（編輯器、`git checkout`、`pnpm` 連結）上輸出陳舊；③Electron／Chromium 的 dlopen 路徑繞過。
**性質**：`原創組合`，先前技術未充分查證（fsmonitor、Watchman、Bazel 的 file-watch、NFS attribute cache 都是相近概念；不宣稱首創）。
**最小原型（雲端）**：把 `stc.c` 的 `rec/rep` 加上 inotify 世代＋seqlock 頁，跑「寫入→讀取→必須新鮮」的紅色對照。**本輪沒有做到這一步**。

---

## 5. 本輪雲端實驗紀錄

| # | 目的 | 指令 | 樣本／持鎖 | 原始檔 | 紅色對照 | 結果 |
|---|---|---|---|---|---|---|
| F1 | 查表式 stat 重放（回答 R02 `<0.3 µs`） | `stc.so`：`STC_MODE=rec` 錄、`rep` 重放；`hyperfine -N --warmup 3 --runs 25` | 25 次，持鎖 | `r2/stc.c`、`r2/tab.bin`、`r2/hf_stc.json`、`r2/hf_stc.txt` | 改檔後重放必須陳舊（輸出空 vs 原生 ` M`）——**符合** | newfstatat 9405→38；時間 15.6／15.5／14.4 ms，1.04×±0.18，**不顯著** |
| F2 | 同核對「燒核」假說 H-IDLE | `r2/idle.sh` | 各條件 3 次（n=30000），持鎖 | `r2/idle_burner.txt` | 無燒核基線 | 燒核使 ptrace 26→37 µs，**推翻 VM 上的 H-IDLE** |
| F3 | NCL 推廣性：枚舉 vs 內容 | `strace -f` 計次 rg／find／git ls-files | 各 1 次（確定性） | `r2/enum_mix.txt` | `git ls-files`（不枚舉）應顯示極少路徑 stop——符合（54） | 見 §1.3 |
| F4 | H2 ELF 分類統計 | `python3 -I r2/elfscan.py /usr/bin /usr/sbin /usr/lib /usr/local /opt` | 1 次掃描 | `r2/elfscan_amd64.txt` | — | 見 §3 H2 v2；277 個解析失敗未查 |

**工具錯誤留痕**：①`stc.c` 第一版以 `struct stat` 宣告 `lstat64`／`stat64` 導致編譯衝突，改 `struct stat64`；②第一版錄製用 `fopen/fwrite`，git 內部 fork 使緩衝區重複排出而破壞記錄，重放時於 constructor 內 SIGSEGV，改用 O_APPEND 單次 `write`；錯誤的第一版沒有跑出任何計時，所以沒有結果被污染。③`rg -c main`（無路徑引數、stdin 非 TTY）在 `strace` 下卡住，後來改 `rg -c main .` 並 `</dev/null`，之前被中止的背景工作已停止。
**未量**：in-libc 站點 stub 實際耗時（`null`）、失效機制成本（`null`）、arm64 rootfs 分類統計（`null`）、Electron。

---

## 6. 保留的分歧

1. **與 Opus／R03**：我同意同核機制，但不同意把它當作主架構決策。它只救 Tier-3；若 Tier-3 佔比隨 H2／H1 下降，其價值也同步下降。兩者不是替代關係，順序應是「O1（便宜、先做）→ 補 `__xstat` 攔截（便宜）→ H2 路由 → H1（若仍需要）」。
2. **與 R05／R02（NCL）**：NCL 的協定版（fsmonitor token）只服務 git；若目標是 agent 的 rg／find／tree 與多 agent 重複，透明層（C1）才是通用答案，但它的失效正確性遠比協定版難，我不認為協定版可直接推廣。
3. **與 R01（`createObject=rename`）**：我同意它是便宜好用的設定；但它是 git 內的 knob，不能推廣到 pnpm／npm／編譯器的 link 行為，`.l2s` 的結構性來源（PRoot link2symlink）仍在。
4. **與 Opus 對 O1 的「勿用 USER_NOTIF」不分歧，但**：我拒絕把「USER_NOTIF≈ptrace」解讀為「ptrace 在日用上不值得替換」；在 Tier-3 之外它沒有存在必要。
5. **未解**：手機上跨核成本到底是 IPI／喚醒路徑還是 cpuidle，我的 VM 實驗無法回答；手機任務包（R03）需要含「燒核對照」。
6. **對自己的誠實界限**：F1 在 x86 看不到顯著收益（1.04×），因此 C1 的所有裝置收益都是推導；H2 統計來自 x86_64 映像；`libf8fp` 缺 `__xstat` 系的結論來自 Opus 的核對，我沒有自己讀 `libf8fp.c`。
