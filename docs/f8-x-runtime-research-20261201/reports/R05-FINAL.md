# R05 最終報告（第三輪）：CA-3 源頭消除、CA-8 Agent 層資源治理、CA-2 協作

標記：`CLOUD-x86_64-VM` 雲端實測；`推導`；`假說`；`null` 未量。路徑前綴 `W=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R05`，鎖 `L=…/f8x/lab/.bench.lock`。

## 1. 摘要（最終立場）

1. **CA-3 成立且是三輪中證據最乾淨的一項**：`core.createObject=rename` 讓 PRoot 內 git 寫入 987→613 ms（1.61×，n=8，兩組範圍不重疊），原生對照 134→128 ms（1.05×，紅色對照）；並使 `.git/objects` 對原生工具乾淨（link 模式原生 `git fsck` 報 bad sha1，rename 為 0 輸出）。
2. **但「源頭」不只 git 一處**：`git clone --local` 與 `cp -al` 同樣在 PRoot 製造 `.l2s`（本輪新增雲端證據），`createObject` 設定管不到；需 `--no-hardlinks` 或原生側操作。pnpm 未能驗證（網路安裝被權限拒絕，`null`）。
3. **既有 repo 可無損遷移**：我寫了 `l2s-migrate.py`，339 個兩跳 l2s 物件全部轉為真檔，遷移後原生 fsck 0 行輸出、PRoot fsck 0 行、HEAD 不變；紅色對照（把一個 object 換成指向 /etc/passwd 的 symlink）被拒、整批 abort（rc=3）。F13 因此有明確退場條件；**F14／F15 不得退場**。
4. **CA-8**：記憶體治理已有紀律（MemAvailable≥1500 MB、2/4/6 路）；我新增雲端證據顯示**每個 tracer 常駐僅 ≈2.4 MB（x86 建置）**，暖 tracer 池的記憶體成本不是障礙；並行吞吐在 4 vCPU 上 N=1/2/4/8 → 1.5/2.9/4.2/6.1 查詢／秒（次線性），說明並行上限由核數與記憶體共同決定。**遠端卸載我修正了第二輪錯誤**：損益點是秒級而非 60 s（見 §2.2），但只適用有增量同步且環境一致的長任務；NPU 維持負面預測。
5. 我給各候選的最終排序（綜合）：CA-3 > CA-2 > CA-1 > CA-5 > CA-4 > CA-8(治理規則，非效能) > CA-7 > CA-6。

## 2. 主筆候選完整規格

### 2.1 CA-3 源頭消除

**1 盲點與問題**：PRoot `-l`（link2symlink）把 `link()` 變成「symlink＋`.l2s.*` 檔」，每個 loose object 兩個額外 inode；寫入慢、原生工具視為損壞、安全面需 F13／F14／F15 補丁維持。既有工作把它當成 PRoot 內部成本與安全補丁，沒追問「誰在呼叫 link()」。
**2 根因**：git 預設 `core.createObject=link`（`link(tmp,final); unlink(tmp)`）；`git clone --local`、`cp -al` 亦用硬連結；PRoot 無法提供真硬連結語意（跨 tracee 硬連結計數以檔名尾綴 `0001` 模擬）。
**3 可反駁假說**：(a) 實機同樣量測 rename 與 link 無差異；(b) rename 模式在 f2fs/fscrypt 下產生損壞或讀取變慢；(c) 遷移工具改變任何 object 位元組（fsck／HEAD 不同）；(d) 客戶端 git 不吃全域 config 使覆蓋率過低。任一成立即降級。
**4 技術性質**：`既有技術`（git config；l2s 為 PRoot 內建）；`原創實作`＝`l2s-migrate.py`（嚴格形狀檢查的兩跳→真檔轉換器）；診斷「歸因到呼叫者」為`原創組合`，先前技術未查證，不宣稱首創。
**5 上限與成本模型**：寫入路徑 T ≈ N_obj·(c_write + c_link2sym)。雲端：500 檔 add+commit，PRoot link 987 ms vs rename 613 ms（中位，n=8）；原生 134 vs 128。即使去 l2s，PRoot 仍是原生的 4.8×（613/128），故 CA-3 只回收「l2s 專屬」部分（≈38%），其餘屬 ptrace 成本。每 object inode 數 2→1（`.l2s` 檔數 1054→0 / 500 檔）。
**6 最小原型**：已做。(i) `git config core.createObject rename`（repo 或全域）；(ii) `W/l2s-migrate.py <repo> [--apply]`，預設 dry-run，形狀不符一律 abort（見 §2.1 測試）。
**7 測試**：
- 正：`W/co/`（100 檔）link 204 `.l2s`／204 symlink／原生 fsck 報錯；rename 0／0／乾淨。
- 差異：`W/co-time.sh` → `W/co-time.csv`（持鎖 L，8 對交錯＋原生 6 對）：proot link 中位 987（934–1191）、rename 613（504–796）；native link 134（125–155）、rename 128（118–142）。
- 遷移：`W/mg/`（300 檔、2 commits、link 模式）dry-run 339 可轉／0 拒；`--apply` 後 `.l2s`=0、symlink=0；原生 `git fsck --full` 0 行；PRoot `git fsck` 0 行；`git log` 2 筆；HEAD 不變；重跑 idempotent（0 轉換）。
- 應紅：`W/mg-red/` 把一個 object 換成指向 `/etc/passwd`：dry-run 報 `hop1 shape/dir` 拒絕，`--apply` rc=3 且零改動。（留痕：第一版遷移器忘了跳過 `.l2s.*` 自身，把 339 個第一跳也當物件而全數拒絕，已修正為跳過；未修正版本的錯誤輸出保留在對話紀錄。）
- 源頭掃描（`W/cl2/`）：`git clone --local` 10 個 l2s 名／15 symlink；`--no-hardlinks` 0；`cp -al .git/objects` 10／15；`git worktree add` 0；對照 baseline 0。→ createObject 管不到 clone --local。
**8 相容性與失敗**：僅對 `-l` 的 PRoot 有意義；loose object 以 rename 覆蓋同內容，語意安全，但 f2fs 斷電原子性**未測**（`null`）；遷移器**必須在無並行 git 寫入時執行**（沒有鎖協議，需獨占）；device 上 symlink 目標是 guest 路徑，我只驗「basename＋同目錄名」形狀，**未用真實 device rootfs 驗證**；packfile、`info/`、worktree 的 `.l2s` 不處理（本原型只處理 loose object）；遷移後若舊 config 仍為 link，下一次寫入會再產生 `.l2s`（本輪實測 commit three 後 fsck 8 行輸出），所以**必須先改 config 再遷移**。
**9 可重現**：`W/co-time.sh`、`W/l2s-migrate.py`；指令見上，雲端：`flock $L W/co-time.sh`。
**10 回退／淘汰**：`git config --unset core.createObject`；遷移前備份 `.git/objects`（遷移為單向，不可逆除非重建 l2s，故需備份）。淘汰：實機 rename 增益 <1.2× 或發現客戶端不吃 config。

**F13 退場條件（我的設計）**：(i) 全部受信 repo `core.createObject=rename` 已落在 repo 本地 `.git/config`；(ii) 對每個 repo `l2s-migrate.py` dry-run 為 `refused=0` 並 apply；(iii) `find .git/objects -name '.l2s*'` 為 0 且持續 N 週（N 由使用者定）；(iv) 另有非 git 的 `link()` 來源（clone --local／cp -al／pnpm）已被政策排除或同樣處理。滿足前，F13 保留。**F14／F15 永遠保留**（非 git 的 `.l2s.` 目標可由任何程式產生；紅線也不允許放寬）。實機未驗證，需實機任務包 P3-1。

### 2.2 CA-8 Agent 層資源治理

**1 盲點**：資源治理只看個別元件（MemAvailable 閾值、PSS 預算），沒有把「並行度、暖 tracer 池、遠端卸載、NPU」放在同一個預算模型。
**2 根因**：資源（RAM≈3 GiB 可用、核心數、熱預算）被多 agent 與 UI 共享，LLM 等待期間 CPU 閒置但記憶體仍佔用；PSI／zram mm_stat 對 app UID 不可讀（`null`）。
**3 可反駁假說**：(H8a) 暖 tracer 池的常駐記憶體相對 8 路 PSS 預算可忽略；反駁：fast9 tracer RSS ≫ 2.4 MB。(H8b) 遠端卸載只在 W>W*（§下表）且有增量同步時值得；反駁：實機 RTT／k 使 W* >10 s。(H8c) NPU 對 agent 工作站無真實工作負載；反駁：app UID 能開 FastRPC 且語意索引確有使用者。(H8d) 並行上限由 min(核數-1, ⌊(MemAvail−1500 MB)/PSS_agent⌋) 決定；反駁：實機吞吐在 N=核數-1 前已飽和。
**4 性質**：規則集＝`既有技術`（現役 MemAvailable 閘門）＋`未驗證假說`（模型）；遠端卸載`既有技術`；NPU 負面預測`推導`。
**5 成本模型**：
- 並行吞吐（雲端 4 vCPU，PRoot git status，各自獨立 tracer，`W/conc.out`，持鎖，每 N 三次）：N=1 640–730 ms、N=2 667–705、N=4 839–1013、N=8 1266–1340 ms；等效吞吐 ≈1.5／2.9／4.2／6.1 次/秒。N≤核數近乎線性，N>核數牆鐘約線性增加。
- 暖 tracer 常駐：單一 proot tracer RSS 2464 kB、其 tracee 1764 kB（x86 建置，閒置 `sleep`）；N 條池 ≈N×(2.4+tracee)。裝置 fast9 `null`。
- 遠端損益：W* = (RTT + D/B)/(1−1/k)，下表為公式敏感度（**非量測**，RTT、B、k 皆 `null`）：

| RTT | D/B | k=1.5 | k=3 | k=6 |
|---|---|---|---|---|
| 50 ms | 10 ms（增量） | 0.18 s | 0.09 s | 0.07 s |
| 50 ms | 500 ms（整樹） | 1.65 s | 0.82 s | 0.66 s |
| 200 ms | 10 ms | 0.63 s | 0.32 s | 0.25 s |
| 200 ms | 500 ms | 2.10 s | 1.05 s | 0.84 s |
| 500 ms | 10 ms | 1.53 s | 0.76 s | 0.61 s |
| 500 ms | 500 ms | 3.00 s | 1.50 s | 1.20 s |

  重點：**損益點是秒級，主要由 D/B 與 RTT 決定，不是 k**；整樹同步（D/B 大）使 W* 增加 ≈8 倍；增量清單（CA-2 日誌）是前提。限制：W 無法事先知道（需歷史預測器）、環境一致性（aarch64 vs x86、套件版本）、機密外洩、離線。**第二輪我說「≳60 s」是錯的，該數字來自熱降頻觀察，與延遲損益不同；已撤回。**
- NPU：增量 embedding 一次性建索引 ≈10–20 分鐘 CPU（推導，22M 參數、300 token/檔、100–200 GFLOPS 假設，未量測），之後每變更檔毫秒–秒級；邊際價值＝功耗／熱而非延遲。
**6 最小原型**：本輪無原型，只有規則與模型。治理規則草案：(1) 並行上限 = min(N_cores−1, ⌊(MemAvailable−1500 MB)/PSS_agent⌋)；(2) 暖 tracer 池大小 ≤ 並行上限；(3) 遠端卸載預設關閉，僅 opt-in；(4) NPU 不立項。
**7 測試**：吞吐曲線已測（正）；紅色對照＝N 超過核數時吞吐不再線性（`conc.out` N=8 牆鐘 ≈2× N=4，符合預期）；負向（應失敗）＝記憶體預算超限時是否拒絕新 agent（需實機，`null`）。
**8 相容性／失敗**：雲端 4 vCPU≠手機 8 核（含 WALT、大小核、熱降頻）；吞吐曲線形狀可參考，絕對值不可。
**9 可重現**：`W/conc.sh`（持鎖）；表格由 Python 公式計算。
**10 回退／淘汰**：治理規則為文件規範，可隨時廢止；暖池淘汰條件＝實機 tracer RSS 使 8 路 PSS 超標或增益 <20 ms／指令。

### 2.3 CA-2（協作，R02 主筆）：agent 整合與部署條件
- Claude Code 的 git 呼叫形態（Opus 補充事實）：locks=0／locks=1 混合、私有 `GIT_CONFIG_GLOBAL`＋`NOSYSTEM`；**`core.fsmonitor` 只能寫 repo 本地 config**。我的功能驗證（`CLOUD`，單次）：在 `GIT_CONFIG_GLOBAL=/nonexistent GIT_CONFIG_NOSYSTEM=1` 下 `--show-origin` 顯示 `.git/config`，locks=1 預熱後 locks=0 的 `status --porcelain=v2 -z` 與無 fsmonitor 結果一致（3=3）。
- 與 CA-3 的關係：互補（寫路徑 vs 讀路徑）。同一 repo 的「受益設定包」＝`core.createObject=rename`＋`core.fsmonitor`（repo 本地）＋`core.untrackedCache=true`；一條設定集一次性 opt-in，回退＝刪除這三行。
- 對「refresher 寫 `.git/index` vs P1 唯讀」衝突，我的立場：**不要讓 refresher 寫現役 index**；候選方案依風險排序：(a) 只依賴 locks=1 呼叫自然推進 token（零新增寫入者，代價：不推進時成本隨未持久化變更數線性增長，我實測 stale 狀態 148.5 ms vs 刷新後 87.1 ms，皆遠小於 ~700 ms 無 NCL，見 round2 §5；單情境、有順序混淆）；(b) 影子 index（`GIT_INDEX_FILE` 指向 daemon 私有檔，只給唯讀 git 用）——需客戶端設環境變數，與私有 config 呼叫型態衝突，我未驗證；(c) 使用者授權的原生側寫回。建議先 (a)，並保留 (c) 為選項；(b) 不建議（侵入客戶端）。此為推導，需 R02 與實機驗證。
- 部署條件：必須 opt-in repo 清單；daemon fail-safe（掛掉退全掃，已測）；watch 數上限需實機讀 `/proc/sys/fs/inotify/*`（`null`）。

## 3. 實機任務包

**P3-1 `createObject=rename` 與遷移（授權：需使用者授權修改受測 repo 的 `.git/config`；遷移需另行授權且先備份；不碰 Stable）**
- 目的：驗 H(a)(b)(c)(d)。
- 指令：在隔離前綴複製一份既有 repo（`cp -a`，不動原 repo）；對複本跑 `proot-fast9` 下 500 檔 add+commit（link vs rename ABBA，n≥10）；記錄 `find -name '.l2s*'`；以 Termux 原生 git 跑 `git fsck`；對複本跑 `l2s-migrate.py` dry-run，若 `refused=0` 才 `--apply`，再跑 `fsck`、`git log`、`rev-parse HEAD` 比對。
- 控制變因：同核集合、平衡模式、同 rootfs、同 git 版本（Ubuntu git 2.43）。
- **凍結判準（先於看資料）**：rename 增益 ≥1.3× 且原生 link 對照 ≤1.1× 才算成立；遷移後原生 fsck 0 行輸出、HEAD 不變、PRoot `git fsck` 0 行；紅色對照（改成指向宿主外檔的 symlink）必須被拒且零改動。
- 失敗條件：增益 <1.15×；任何 fsck 輸出；遷移器遇到我未觀察到的形狀（拒絕可，改寫不可）。
- 回退：複本直接刪除；原 repo 未動。

**P3-2 客戶端 git 覆蓋率（只讀）**：列出 Claude Desktop／Claude Code／Codex／Antigravity／Hermes 實際使用的 git 二進位與 config 來源（`GIT_CONFIG_*`、HOME）。判準：所有客戶端的 git 若有任一不讀 repo 本地 `.git/config` 即淘汰「全覆蓋」主張。授權：只讀。

**P3-3 並行吞吐曲線**：在隔離前綴重現 `conc.sh`（N=1,2,4,8，3 次），同時記 `MemAvailable`；凍結判準：吞吐在 N≤核數−1 近線性，否則並行上限規則改寫。授權：只讀工作負載、不改現役。

**P3-4 NPU／GPU 能力探針（只讀）**：`access`／`dlopen` `/dev/adsprpc-*`、`libcdsprpc.so`；任一不通即永久關閉 H8c 的正面分支。

## 4. 對其他候選的評分（詳 matrix.json）與最不同意點
排序理由：CA-3 證據強、風險低、可逆；CA-2 增益最大（PRoot 22×）但有 index 寫入與 token 持久化的未決設計；CA-1 派送 200 ms 是 P1 後主導項，但裝置分解 `null`；CA-5 對 P1 無影響、對 P2/P3 才有價值；CA-4 增益 2.5–19% 且機制爭議（IPI 虛擬化）；CA-6 逃生口，永遠是備案；CA-7 R04 未完成，僅粗評。
**最不同意的一點**：Opus 將「固定派送成本」排在首位是合理的，但 CA-1 的最大收益（去 `tail -f` 輪詢）可能只拿到 25 ms／200 ms，剩下 ~100 ms 的來源尚未歸因；在歸因前把 CA-1 排在 CA-2 之前會高估其確定性。我不同意「同核降級後 CA-4 仍占獨立候選」——它應併入 CA-1 的「暖池條件」，否則增加維護面。

## 5. 被推翻／自己撤回的主張
- 第一輪 H1「NCL 泛用」：撤回（只對 git；rg／find 需 H3）。
- 第二輪「遠端卸載損益點 ≳60 s」：撤回，更正為秒級公式（§2.2），60 s 是熱降頻觀察，混淆了兩件事。
- 第二輪「F13 可在遷移後退場」：保留但**補上四項條件**，且本輪發現 `clone --local`／`cp -al` 也是來源，原先只考慮 git createObject 不夠。
- 第二輪 E2（token 持久化）只是方向性證據（順序混淆），本輪未重做，維持降級標註。
- H2（記憶體駐留排程）：降為不優先，無新證據。
- 遷移器第一版 bug（見 §2.1），已修並留痕。

## 6. 誠實界限
- 全部數字 `CLOUD-x86_64-VM`；PRoot 開銷倍率與裝置相近但不等同；裝置上 rename 增益必須實機。
- pnpm `package-import-method` 的驗證因安裝被權限拒絕而**未做**（`null`），pnpm 是否為 l2s 大宗只有事實表的 498/385 次紀錄。
- 遷移器只處理 loose object；pack、`info/`、worktree 內部、非 object 的 `.l2s` 未處理；device 上 guest 路徑形狀未驗證；無並行寫入保護；f2fs 斷電原子性未測。
- 並行曲線為 x86 4 vCPU；tracer RSS 為空 `sleep`，非實際 git 負載；device fast9 的 RSS 未知。
- 遠端損益表為公式，無任何 RTT／k 實測。
- 未讀 R04 第二輪、未核對各候選在其他研究員報告中的最新版本，CA-1／4／5／6／7 評分的證據分數是根據簡報摘要而非逐項複核，已在 `matrix.json` 的 note 標明。
