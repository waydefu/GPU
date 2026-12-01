# R02 最終報告｜CA-2（NCL v2）主筆；協作 CA-1、CA-8

標記：`CLOUD-x86_64-VM` 雲端實測；`推導`；`假說`。原始資料與腳本都在 `$F8X/work/R02/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）。計時皆持 `flock $F8X/lab/.bench.lock`。

## 1. 摘要（最終立場）

1. **NCL 的機制已被雲端反覆證實**：PRoot 內 `git status` 672 → 27–29 ms，`git diff --stat` 505 → 22 ms（約 23–25×）；lstat 9.4k → 58–110；增量路徑差異測試全過，紅色對照會紅。手機現役 fast9+09c／P1 上的絕對收益必然小於此（`null`，需實機）。
2. **「寫 `.git/index` vs 唯讀承諾」的最佳解是影子 index（選項 C）**：daemon 持有私有 `GIT_INDEX_FILE`，唯讀 git 只讀它；真 index 位元組級不變（20 次影子讀取前後 sha256 相同）。正確性的代價有兩個必須實作的守則：(a) **每次呼叫前以真 index 檔尾 20 位元組（整檔 SHA-1）比對來源戳，不符就重新同步**（不做就會錯，紅色對照 1 證明）；(b) **只對白名單唯讀子命令設 `GIT_INDEX_FILE`**（否則 `git add` 會靜默只寫影子，使用者的 add 消失，紅色對照 2 證明）。
3. **新發現：native／PRoot 交替寫同一 index 時，uid 視角翻轉會讓 `core.checkstat=default` 付全量內容重算**（雲端以 chown 翻轉模擬：openat 848 → 10,133）；`core.checkstat=minimal`＋`core.trustctime=false` 寫在 repo 本地即可消除（847）。是否實際發生取決於 PRoot fake_id0 在裝置上顯示的 uid（`null`，任務包 P-R02-6）。
4. **與 CA-1N 的關係**：若唯讀簿記 git 改走 Termux 原生 git，則 NCL 對**那一路**幾乎不需要（原生 18 → 8 ms，省不到 200 ms 那個大項）。NCL 的價值轉向「仍必須在 PRoot 內跑的 git」（桌面版自身的 f8-git、IDE 子程序、使用者互動 git）。兩者**不互斥，但 CA-1N 優先、NCL 次之**。
5. daemon 改為 v3（目錄以尾斜線回報而不退回全掃）：新目錄／改名目錄的 lstat 由 9,997 降到 63。
6. 我的優先序判斷：**CA-1（200 ms 派送）＞ CA-1N（原生簿記 git）＞ CA-2（NCL，限 PRoot 內 git）＞ CA-3 ＞ CA-4**。

---

## 2. CA-2 完整規格

### 2.1 盲點
git 的每次 status／diff 以 O(追蹤檔數) 個 lstat 重新驗證「沒變」；PRoot 把每個 lstat 放大約 18×（事實表 B：55 µs vs 3 µs）。fast path 降低單價但不減少次數。census（`census-result.txt`）：git status 13,050 syscall 中 9,403 次 newfstatat（≈每個追蹤檔一次），其中重複僅 11%——**冗餘是跨呼叫的**，只有持久化的失效式快取能消除。

### 2.2 根因
Linux 檔案語意無狀態；git 無「樹自上次以來是否改變」的資訊來源，且其官方答案（fsmonitor）需要 token 寫回 index——這正好撞上唯讀承諾與 `GIT_OPTIONAL_LOCKS=0`。

### 2.3 可反駁假說
**H-NCL**：在 8.7k 檔 repo、PRoot 路徑上，NCL 使 `git status` 與 `git diff` 的 lstat 降到 <3%，輸出與無 fsmonitor 逐字相同，且手機上端到端 ≥3×（相對該路徑現況）。**推翻條件**：(a) 任一差異測試 FAIL（漏報）；(b) 手機 `max_user_watches`／`max_queued_events` 不足；(c) Android 對 app UID 的 inotify 漏事件；(d) bind mount／PRoot 內外寫入未觸發同一 inode 事件；(e) 手機 P1 上收益 <1.3×（不值得常駐）；(f) 影子 index 同步守則在任一情境下讀到過期的 staged 狀態。

### 2.4 技術性質標記
- 既有技術：inotify、git `core.fsmonitor` v2 hook、`core.untrackedCache`、Watchman 概念、`GIT_INDEX_FILE`。先前技術**未查證**（無 WebSearch）；Git 內建 `fsmonitor--daemon` 在 Linux／git 2.43 的狀態未查證。
- 原創組合（未查證首創性）：原生側 daemon＋tracee 側 C hook client；**影子 index＋檔尾 SHA-1 同步戳**作為「唯讀承諾」下的 token 持久化；v3 目錄尾斜線回報。
- 原創實作：`fsm/fsmd.py`、`fsm/fsmd3.py`、`fsm/hook.c`、`fsm/shadow.sh`（皆原型，非產品碼）。
- 未驗證假說：裝置上的收益與 inotify 行為。

### 2.5 設計選項比較（寫 index 問題的完整比較）

| 選項 | 做法 | 對唯讀承諾 | 正確性風險 | 效能 | 複雜度 | 本輪證據 |
|---|---|---|---|---|---|---|
| **A 零寫入** | 只靠 Claude Code 自己的 `LK=1` status 寫回；否則 token 停在舊值 | 完全不動 | 結果**正確**；成本隨「自上次寫回以來改過的檔」線性且不衰減（touch 200 檔 → lstat 59→516） | 取決於別人的寫回頻率；racy-git 使 1 s 內的寫回無效 | 最低 | 第二輪 E1a–E1d |
| **B 真 index 寫回（需授權）** | daemon 於靜止 ≥2 s 後以原生側 `git status`（不帶 `LK=0`）寫回 | **違反**（寫 `.git/index`、`.git/info` 的 UC） | 與使用者並行 git 時寫回被 `index.lock` 靜默擋下（輸出仍正確，token 不前進）；同一 index 還被別的 git 讀 | 最佳；全部消費者共享 | 低 | 第二輪 E1c/E1d |
| **C 影子 index（建議預設）** | daemon 擁有 `shadow.idx`（`cp -p` 自真 index）；白名單唯讀指令以 `GIT_INDEX_FILE=shadow` 執行；每次呼叫前比對真 index 檔尾 20 位元組，不符就重拷貝並在原生側 refresh | **不動真 index**（20 次讀取前後 sha256 相同） | 見 §2.5.1 | status 28.7 ms vs 真 index NCL 27.2 ms（PRoot，n=12，持鎖）；diff 505 → 22.3 ms | 中（wrapper＋同步器＋白名單） | 本輪 X1/X3 |
| **D 使用者授權的定期 `update-index --refresh`** | 排程於使用者許可的時段對真 index refresh | 取決於授權 | 同 B | 同 B | 低 | 未另測，等同 B |
| **E 影子 gitdir（`GIT_DIR`＋alternates）** | 完整第二個 gitdir | 不動真 gitdir | refs／HEAD 同步問題更大 | 同 C | 高 | **未做**；不建議，C 已足 |

#### 2.5.1 影子 index 的正確性分析（本輪實驗）
實驗 `fsm/x1.sh`（`shadow.sh`＋`fsmd.py`），參考＝真 index 拷貝上無 fsmonitor 的完整 status（`GIT_INDEX_FILE` 拷貝，LK=0）：

| 情境 | 結果 | 備註 |
|---|---|---|
| baseline／worktree-modify／untracked | PASS，lstat 59／78／78 | |
| **使用者 stage（真 index 改變）→ wrapper 偵測並重同步** | PASS，lstat 72 | 同步判定＝檔尾 20 位元組不同 |
| unstage | PASS | |
| new-dir、del-dir | PASS，lstat 9,997／9,994 | 當時 daemon 為 v2（退回全掃）；v3 見下 |
| after-commit（真 index 被 commit 重寫） | PASS，lstat 59 | 觸發重同步＋一次 refresh |
| **紅色對照 1**：使用者 stage 後**不**重同步就讀影子 | **變紅**（staged 狀態與參考不同） | 證明同步戳是必要的，不是裝飾 |
| **紅色對照 2**：影子環境下跑 `git add` | 真 index 位元組不變，**add 靜默丟失** | 證明必須以子命令白名單保護 |
| 20 次修改＋影子讀取，真 index sha256 | 前後皆 `ad280e99b0e4…` | 唯讀承諾成立（針對 index 檔） |

正確性論證：
1. 影子的「staged 內容」＝同步時刻真 index 的 byte copy；真 index 由 git 以 lock＋rename 原子替換，**任何時刻拷貝都得到一致檔**。
2. 檔尾 20 位元組是 git 對整個 index 內容算的 SHA-1：不同內容 ⇒（以碰撞機率為界）不同尾碼；相同尾碼 ⇒ 相同內容。比對一次 `pread(20)`，不需讀全檔。
3. TOCTOU：比對後、git 讀影子前，使用者恰好 `git add`，會讀到上一版 staged 狀態——**與任何 git 讀取（含直接讀真 index）等價的先後序，不是新風險**。
4. 工作樹側的正確性與選項 B 相同（由 fsmonitor＋daemon 事件決定），影子不改變它。
5. racy-git：`cp -p` 保留 mtime，且 git 於寫 index 時已對 racy 條目做 size smudge；影子 mtime 不更新於「應 racy」的條目之上。**未做高壓 racy 測試**（誠實界限）。
6. 變更型指令保護：只對白名單（`status`、`diff`、`log`、`show`、`ls-files`、`rev-parse`、`blame`、`describe`、`grep`、`cat-file`；`diff --cached` 在影子同步後正確）設影子；其他一律不設 `GIT_INDEX_FILE`，退回現行行為。
7. 仍需注意：split index（`link` 擴充；sharedindex 檔位於 gitdir，影子仍可解析）與 sparse index **未測**。
8. 影子也有自己的 racy／髒集問題：影子的 refresher 需在變更靜止 ≥2 s 後以**不帶 LK=0**的 status 寫影子（本輪驗證：refresher 後影子 lstat 58，bench 28.7 ms；未 refresher 時 49.8 ms）。**refresher 只寫影子，不違反唯讀承諾。**

#### 2.5.2 daemon v3（目錄回報）
`fsmd.py` 遇到目錄事件原本回 `/`（全掃）。v3 改回「目錄＋尾斜線」，git 視為整個子樹已變。雲端：新目錄樹 lstat 63、改名目錄 63、刪目錄 60、既有目錄下新子目錄 64，**五項與參考皆 PASS**（`fsmd3.py`）。（補充：只做了這五項，未重跑 12 項完整套件；列為待辦。）

### 2.6 成本模型與理論上限
`T_status ≈ T_fixed + N_lstat·c + N_getdents·c_d + N_openat·c_o`；NCL 使 `N_lstat：9.4k → 60–110`、`N_getdents：1,168 → 4`。
- 雲端 PRoot（上游無補丁）：672 → 27–29 ms；`diff --stat` 505 → 22 ms。native：18.1 → 8.4 ms。
- 裝置推導（P1 上，fast path stat≈3 µs）：9.4k×3 µs ≈ 28 ms 可消，git 80 ms → ≈52 ms（`推導`，量級）。**在手機現役 PRoot（55 µs）上**：9.4k×55 µs ≈ 517 ms 可消，與事實表 D 的「8.7k 檔 repo 一次 status 0.65–2 s」同量級。
- 上限＝`T_fixed`（git 行程啟動＋讀 index＋輸出）；daemon 常駐 RSS（原型 Python）≈13.9 MB（ps 讀值，`fsmd.py`，582 watches）；C 版預期 ≈1–2 MB（`假說`）。

### 2.7 最小原型（已做）
`fsm/fsmd.py`（v2）、`fsm/fsmd3.py`（v3）、`fsm/hook.c`（C hook，已修 `getenv==NULL` 崩潰；`sun_path` 108 位元組限制需用短路徑）、`fsm/shadow.sh`（同步＋執行包裝）。

### 2.8 正向／負向（應紅）／差異測試
- 正向：第一輪 12 項、第二輪 E1、本輪 X1（8 情境）＋v3（5 情境）全 PASS。
- 負向（應紅）：stub「什麼都沒變」會漏（第一輪）；影子不同步（RED1）；影子下 `git add`（RED2）；`checkstat=default` uid 翻轉（雲端以 chown 模擬，openat 848→10,133，**這是效能的紅，不是正確性的紅**）。
- 差異：native vs PRoot；with/without fsmonitor；真 index vs 影子；`status` vs `diff`。

### 2.9 相容性與失敗條件
- 僅 git（v2 hook，git ≥2.36 較佳；雲端 2.43）。rg／find 沒有對應協定（已收斂，不再主張）。
- daemon 掉線／token 不認得／queue overflow ⇒ 回全掃（安全）。
- **`GIT_CONFIG_GLOBAL` 私有＋`NOSYSTEM`（Opus 查得 Claude Code 2.1.333 的一組呼叫）**：`core.fsmonitor`、`core.untrackedCache`、`core.checkstat`、`core.trustctime` 一律寫 repo 本地 `.git/config`；雲端驗證 fsmonitor 仍生效（lstat 78）。
- 影子需要 **wrapper 可控的呼叫路徑**（f8-git／f8-offload 設環境變數）。Claude Code 若直接 spawn `git`（不經 f8-git）則影子不套用，退回選項 A。
- 未測：bind mount／PRoot `-b` 的事件一致性、手機 inotify 限制、多寫入者競態、split／sparse index。

### 2.10 回退與淘汰
移除 `core.fsmonitor`＋停止 daemon＋unset `GIT_INDEX_FILE` 即回到現況；影子檔可直接刪。淘汰：任何漏報；手機收益 <1.3×（P1）；daemon 常駐成本（RSS／喚醒功耗）超過預算；wrapper 白名單維護負擔大於收益。

---

## 3. 與 CA-1N（原生唯讀 git）的交互——建議組合

Opus 補充問題：若簿記 git 在 Termux 原生執行，(1) NCL hook 在原生側，(2) index 由誰寫、影子是否仍必要，(3) PRoot git 與原生 git 交替寫同一 index 的 stat 資訊（uid／ino／mtime）是否造成反覆 refresh？

**(1)(2) 影子是否必要**
- 原生 git 對 8.7k 檔 repo 的 status：雲端 18.1 ms（無 fsmonitor）→ 8.4 ms（NCL）。對「唯讀簿記 git」這一路，NCL 只再省約 10 ms；**不值得為此常駐 daemon**。
- 但原生 git **讀**真 index 且（若 `LK≠0`）會**寫**真 index；若唯讀承諾是「Claude 的 git 不寫 repo」，原生 git 在 `LK=0` 下不寫（雲端行為與 PRoot 內相同），仍守承諾。故**CA-1N 單獨即可守承諾，不需影子**（接受原生每次 O(N) lstat，雲端 18 ms；手機原生 stat 單價約 1–3 µs，8.7k×≈2 µs≈17 ms，`推導`）。
- 影子仍然需要的場合：**仍在 PRoot 內執行的 git**（桌面版自身 f8-git 的 366 次 diff、IDE 子程序、互動 git），那裡 NCL＋影子才有 20×+ 的收益。

**(3) 交替寫入的 stat 資訊問題**（雲端以 chown 翻轉模擬 uid 視角，`uidrepo`、無 PRoot；`trustctime=false`、`untrackedCache=false`、無 fsmonitor）：

| `core.checkstat` | 同視角 status openat | 翻轉 uid 視角後 openat |
|---|---|---|
| default | 848 | **10,133（全量內容重算）** |
| minimal | 848 | 847 |

- 含義：若 PRoot 的 fake_id0 對檔案顯示 uid 0、原生顯示 10365，而兩邊輪流**寫**同一 index，則每次換邊 git 看到 uid 不符，視全部 entry 為 stat-dirty、重讀內容（8.7k 次 open＋read）。**是否真的發生取決於裝置（`null`）**；PRoot fast path 的 enter-time stat 自答是否回傳 fake uid 我無證據。
- 建議：**repo 本地設 `core.checkstat=minimal`＋`core.trustctime=false`**（只比 mtime 與 size；ino／uid／gid／ctime 不比）。代價：「同 mtime、同 size、不同 inode 的替換」不再被 stat 偵測（有 NCL 事件時由 daemon 補上；無 NCL 時是弱化，風險小但非零，需使用者知悉）。
- **影子的第二個價值**：每個「視角」一份影子（`shadow-native.idx`、`shadow-proot.idx`）可徹底消除交替寫入造成的 stat 抖動，無須動 `checkstat`。代價：兩份 refresher、兩份同步戳。

**建議組合（依部署階段）**
1. 階段 0（零風險、可先做）：repo 本地 `core.checkstat=minimal`、`core.trustctime=false`；CA-1N 的簿記 git 走原生，`LK=0`。不需 NCL。
2. 階段 1：對「仍在 PRoot 內」的 git（f8-git）採 NCL v3＋影子 index（選項 C）＋白名單＋檔尾同步戳。
3. 階段 2（需授權，可選）：選項 B（真 index 寫回），僅當使用者明示可接受寫 `.git/index`。
4. 不做：選項 E；不做 rg／find 的 NCL。

### 3.1 P1 之後的優先序（再確認）
端到端約 250–309 ms：200 ms 派送（CA-1）＞ NCL（約 28–35 ms）＞ 同核（≈7 ms）。若 CA-1N 成功，PRoot 路徑上的簿記 git 消失，NCL 的受益面縮到桌面版與使用者互動 git。這就是為什麼我把 NCL 排在 CA-1、CA-1N 之後。

---

## 4. 協作：CA-1（暖程序經驗）與 CA-8（資源治理）

### CA-1（給 R01 的經驗）
- 暖 exec-server（單一常駐 PRoot＋每請求 fork+exec）在雲端**零增益**：`/bin/true` 6.2 vs 6.0 ms，`git status` 634.5 vs 672.1 ms（`xs.json`，n=10，持鎖）；冷開 PRoot 僅 ≈5 ms。故 200 ms 的主因在編排而非 PRoot；R01 的事件驅動化方向正確。
- 子程序確實在同一 tracer 下（`TracerPid≠0`），rc 0／5／127 傳遞正確；SCM_RIGHTS 傳 stdio 在 PRoot 內可行（`zyg/zc2.c`、`zyg/execd.py`），可作為 R01「把呼叫者 stdout／stderr fd 直接交給 shard」的**可行性旁證**（雲端、未含 tty／訊號轉送／fake_id0）。
- 我的警告：常駐 shard 池要處理隔離（一個請求壞了不能污染下一個）與孤兒回收；R01 驗出 zygote 的 5 個缺陷（hash seed、env／argv、併發序列化、孤兒、BrokenPipe）同樣適用。

### CA-8（給 R05 的資源治理）
- NCL daemon 是**每 repo 一個、被多個 agent 共享**：N 個 agent 並行 status 不增加 daemon 數，只增加 hook 的 unix socket 往返（約 µs 級）。對 R05 的「共享索引」是唯一已證實的共享機制。
- 記憶體：原型 Python daemon RSS ≈13.9 MB／repo（582 watches，雲端）；inotify 核心記憶體約每 watch 數百位元組至 1 KB（`推導`，未量）；手機 `max_user_watches` `null`。必須納入 Hybrid 治理的 PSS 預算（分級 4 路時日用 relay 的預算）。
- 與 CA-4（同核）的交互：daemon 不應綁在 tracee 核上；其事件處理為低頻。未量其喚醒功耗（`null`）。
- 啟動閘：每 repo 常駐只在偵測到「同一 repo 的 git 呼叫頻率 ≥ X 次／小時」時才啟動（延遲啟動，類似 Serena 5.65 s／520 MB → 0.21 s／13 MB 的作法）；門檻 X 需實機 trace 決定（`null`）。

---

## 5. 實機任務包

> 全部只在實驗前綴、副本 repo；不碰 Stable `:1`／`com.termux.x11`；不改現役 `f8-git`、`f8-shard`、`f8-offload`。需要的授權在各項標明。

### P-R02-1｜NCL＋影子在裝置上的收益與正確性（授權：隔離前綴內執行常駐 daemon）
- **目的**：驗 H-NCL 於 fast9+09c 與 P1；驗影子同步守則。
- **先凍結的判準**：(1) 差異測試 8 情境＋v3 5 情境全 PASS（任一 FAIL＝淘汰）；(2) 影子讀取前後真 index sha256 相同；(3) PRoot（現役）`git status` 中位數相對無 NCL ≥3×；P1 上 ≥1.3×；(4) daemon 常駐 RSS ≤20 MB（C 版）、24 h 內無漏事件。
- **指令概要**：`cat /proc/sys/fs/inotify/max_user_watches`（不可讀記 `null`）；Termux 側啟動 daemon（C 版）；ABBA 交錯 n=10 比較 {現況、真 index NCL、影子 NCL}；記 wall、CPU、lstat 計數；RED 對照同雲端（stub、不同步影子、影子下 `git add`）。
- **控制變因**：同 repo、同 git 版本、平衡電源模式、記溫度；關閉其他寫入者。
- **預期**：PRoot ≥8×（雲端上限 23×）；P1 約 1.5×。
- **失敗條件**：漏報、事件遺失、watch 上限不足。
- **回退**：停 daemon（明確 pid）、刪影子、unset 環境變數。

### P-R02-6｜uid 視角翻轉是否造成全量 refresh（授權：唯讀＋副本 repo）
- **目的**：判定 `core.checkstat=minimal` 是否必要。
- **指令**：副本 repo 內，以 PRoot（現役 `proot-fast8`，fake_id0）與 Termux 原生交替各跑兩次 `git status`（`LK=1` 使 index 寫回）；每次以 `strace -f -c -e trace=openat`（若 Termux 有）或 `git trace2` 的 `read_directory`／`index` 事件記錄 openat 次數與 index 檔 mtime 變動；再以 `stat -c '%u %g %i' <某檔>` 在兩邊各看一次。
- **判準（先凍結）**：翻轉後 openat 增量 >0.5×追蹤檔數 ⇒ 判定「視角抖動成立」，建議 minimal；增量 <5% ⇒ 判定不需要。
- **失敗條件**：無法取得 openat 計數 → 以 wall time 差 ≥2× 為代理。

### P-R02-5｜讀 Claude Desktop 啟動的 git 子程序環境（沿用第二輪）
讀 `/proc/<pid>/environ` 統計 `GIT_OPTIONAL_LOCKS`、`GIT_CONFIG_GLOBAL`、`GIT_CONFIG_NOSYSTEM`，n≥50；不可讀記 `null`。授權：僅讀自己 UID 的 /proc。

### P-R02-4｜200 ms 派送分解（沿用第二輪；R01 的 CA-1 主導，此處不重述）

---

## 6. 我對其他候選的評分與最不同意的一點

評分見 `matrix.json`（`perf_ceiling`、`evidence`、`reversibility` 越大越好；`compat_risk`、`impl_cost`、`maint_cost` 越大越差）。總排序（我的判斷，端到端價值／證據／可逆性綜合）：
**CA-1 ＞ CA-3 ＞ CA-2 ＞ CA-5（至 `__xstat` 補丁為止）＞ CA-4 ＞ CA-8 ＞ CA-6 ＞ CA-7（資料不足，僅供參考）**。

**我最不同意的一點**：把 CA-4（條件式同核）與 CA-5（libc 站點分派）視為「架構層」並行投資。P1 後同核邊際只有端到端約 2.5–19%，且需要凍結的手機判準，而 CA-1 的 200 ms 一旦解決，分母縮小，同核比例反而變大——但那是 CA-1 之後才能量的事，現在不應預先投入。CA-5 的 libc 站點分派只在 P2／P3（Electron／Claude）才有用，而現役 P1 只管 git；在沒有 P2 授權前，應只做「補 `__xstat` 系＋覆蓋稽核」，不做站點分派。

---

## 7. 三輪中被推翻或自己撤回的主張

| 主張 | 結果 |
|---|---|
| 負向 ENOENT 記憶化／路徑翻譯記憶化是主要槓桿（第一輪進場直覺） | **推翻**：git／rg／python 的重複 ENOENT 僅 15／6／2 次；只有 node 的 pnpm 樹有（805 次 `package.json`），且 P1 後僅值 ≈5 ms（推導） |
| ld.so 預連結／靜態連結有槓桿 | **推翻**：雲端 6.4 vs 6.2 ms；重定位 <0.06 ms |
| 暖 tracer／常駐 PRoot 可消 200 ms | **推翻（雲端）**：冷開 PRoot ≈5 ms；git status 無增益 |
| zygote 對一般 agent 指令有 37× | **降級**：僅限可預載的解譯器；R01 驗出 5 個缺陷；37× 只是 import 型上界 |
| 目錄 stat 記憶化是顯著槓桿 | **削弱**：約 −9%（PRoot），且與不可變層預計算合併為小項 |
| `resolve()` 可壓到 <0.3 µs 並擴到工作樹 | **撤回**：R03 量到下限約 1.15 µs；工作樹不得放寬 TOCTOU（紅線） |
| 「`GIT_OPTIONAL_LOCKS=0` 使 NCL 失效」 | **修正**：結果仍正確，只是髒集不衰減；Claude Code 的 `LK=1` 呼叫可前進 token；影子 index 為更穩的解 |
| NCL 的 12/12 PASS 證明增量正確（第一輪） | **部分作廢**：第一版測試因參考指令抹掉 token 而沒走到增量路徑；第二輪已重做 |
| 同核（Opus O1／R03 H1）是 git 路徑主要槓桿 | **削弱**：P1 後約 2.5% 端到端（推導） |
| daemon 遇目錄事件回 `/` 即可 | **改進**：v3 以尾斜線回報 |

---

## 8. 誠實界限

1. **全部是 x86_64 雲端**；PRoot 是未打補丁的上游版。手機現役路徑（fast9+09c／P1）的絕對收益必然較小；22–25× 是上界，不是預測。
2. **影子 index 只驗了單寫入者、無高壓競態**；racy-git、split index、sparse index、index v4、worktree（`git worktree`）、子模組皆未測；`GIT_INDEX_FILE` 對 `git diff --cached`、`git ls-files` 以外子命令的行為未逐一驗。
3. **v3 daemon 只跑了 5 個情境**，未重跑第一輪 12 項套件；`/` 全掃的退路被拿掉後的風險（例如目錄事件遺失）未做壓力測試。
4. **uid 翻轉實驗用 chown 模擬**，沒有真的跑 PRoot fake_id0（`setpriv` 到 uid 1000 時 proot 與路徑不可讀，改用 chown；因此「PRoot 實際顯示什麼 uid」＝`null`）。`trustctime=false` 與 `untrackedCache=false` 為隔離變因，非建議的最終設定。
5. **Python daemon 的 RSS 13.9 MB 是 ps 單次讀值**；C 版 1–2 MB 是估計。喚醒功耗、inotify 核心記憶體皆未量。
6. 先前技術全部未查證；不宣稱首創。
7. **工具錯誤留痕（本輪）**：(a) `shadow.sh` 初版把輔助函式命名為 `tr`，遮蔽系統 `tr` 造成無限遞迴、約 60 個程序；已用 `SIGSTOP` 再 `SIGKILL` 針對 `R02/fsm/shadow.sh`／`x1.sh` 清除，未殘留，並改名為 `trailer`；(b) 未 refresh 的影子測得 49.8 ms，易誤讀為「影子較慢」，實為髒集未衰減，refresh 後 28.7 ms；(c) `uidtest.sh`（真 PRoot＋uid 1000）因目錄權限失敗，結果不採用，改以 chown 模擬；(d) 沒有在 `$F8X/lab/` 下寫入任何檔案；實驗 daemon 皆以明確 pid 停止。
8. 我沒有 R04 第二輪、R03 第三輪的內容；CA-4、CA-6、CA-7 的評分主要基於前兩輪摘要，`evidence` 欄對它們偏保守。
