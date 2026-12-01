# R05 第二輪報告

標記：`CLOUD-x86_64-VM`、`推導`、`假說`、`null`。R04 第一輪原文本輪未讀（任務未指定攻擊它），已略過。計時皆持 `flock $F8X/lab/.bench.lock`。原始檔皆在 `$F8X/work/R05/`（`r2-tok.sh`、`r2-tok.out`、`r2-A.json`、`r2-B.json`、`co/`）。

## 1. 交叉攻擊

### 1.1 R01 H2（`core.createObject=rename`）對 f8-git、Hybrid `git_ro` F13／F14／F15 的影響 — 結論：**部分成立**（F13 可退場，F14／F15 不可）

新增雲端實驗（功能，不計時；`proot -l`，100 檔 add＋commit，各模式一個 repo）：

| 模式 | `.l2s*` 檔 | `.git/objects` 內 symlink | loose object | 原生 `git fsck` |
|---|---|---|---|---|
| link（預設） | 204 | 204 | 102 | **報錯**：`bad sha1 file: .git/objects/fe/.l2s.tmp_obj_…` |
| rename | 0 | 0 | 102 | 乾淨（無輸出） |

- **支持**：R01 的 1.6× 之外，rename 模式使 repo 對**原生側工具**乾淨。這直接命中 F13 存在的理由（`git_ro` 為了接受「PRoot link2symlink 的精確兩跳物件形狀」才需要 F13；link 模式的 repo 連原生 `git fsck` 都認為壞）。每個 object 兩個額外 inode 的 2× 也消失。
- **限制 1（F13 不能立刻退場）**：既有 repo 已含大量 l2s object（現役 8.7k 檔 repo、`/root/projects` 全部）。F13 只能在「所有受信 repo 已遷移」後退場。遷移＝一次性原生側把兩跳物件展開成真檔（未做，會改動現役資料，**只列任務包**）。
- **限制 2（F14／F15 必須保留）**：F14／F15 的根因是「任何以 `.l2s.` 為目標名的 link，`lstat` 失敗或回報目標，使 `realpath`／`islink` 誤判」。這是 PRoot 屬性，不限 git：pnpm 硬連結（事實表 498/385 次）、`cp -l`、任何呼叫 `link()` 的程式都會產生。章程紅線也禁止放寬 F14/F15。rename 只能**降低暴露面**（git 是最大產生者），不能把防護變成多餘。我主張：F14/F15 維持，F13 轉為「遷移後的退場候選」，複雜度只退一半。
- **限制 3（覆蓋範圍）**：`core.createObject` 只管 git 自己；Claude Code／Codex 若附帶自己的 git 二進位或設 `GIT_CONFIG_GLOBAL`，全域設定不一定生效；`f8-git` 在原生側寫入本來就是真檔。**需實機核對各客戶端實際用的 git 與 config 路徑（`null`）。**
- **新增風險（R01 未提）**：rename 以 `rename(tmp, final)` 覆蓋已存在 object。內容定址，覆蓋同內容無害；但在 f2fs 上 crash 時 loose object 原子性依賴 rename，與 link 相同等級，**未做斷電測試**。

### 1.2 R06 H4（粗粒度遠端卸載） — 結論：**部分成立（機制成立、適用窗口窄）；本身不原創，我提出 NCL 作為同步清單的組合（見 4）**

損益式 W/s > RTT + D/B + W/(s·k)，即 W > (RTT + D/B)/(1 − 1/k)。
- 對 repo 查詢類（git status／grep／tree scan）：NCL 後手機本地 32 ms，**永遠不值得**遠端（遠端 RTT 本身就更大）。R06 的「≤1 s 永遠不值得」成立且被我加強：遠端卸載與 NCL 互斥於這一類。
- 值得遠端的只有長 W：建置／測試／索引。事實表的熱約束（cpu6 掉到 2.23 GHz；效能模式 90–180 s 越 85 °C）暗示 W≳60–90 s 的持續負載才受熱限，這時 `k`（手機有效降頻後 vs 遠端）才變大。
- **反駁點**：D 不是常數。若每次整份同步（8.7k 檔），D/B 吃掉利益；必須增量同步。而「哪些檔案變了」正是 NCL 日誌。→ 這是組合 C1，不是反駁。
- 其他風險 R06 未寫：①隱私／secret（agent 工作樹含憑證）②離線③Agent 工具回傳延遲讓 LLM 回合等待更長——遠端把 T_tool 換成 RTT，與 T_llm 相比通常不是主項，但**重複 W 小的呼叫會被 RTT 放大**，必須有 W 預測器（歷史均值）才能路由。`k`、RTT、B 全為 `null`。

### 1.3 順帶（對 Opus 附記）
Opus 的 R02 B3 指出 `GIT_OPTIONAL_LOCKS=0` 使 token 不持久，我實測量化（§5 E2）：見下。

## 2. 點名問題的回答

**R01 → R05**：每條 shell 指令 spawn（prctl/prlimit64/execve）的固定 stop 成本是否主導？證據：f8-offload 每條 +0.19 s（事實表 D）已大於一般 20–50 ms 的小工具本體；PRoot 每 stop 30–38 µs。若一條指令只有 20 ms 本體，固定成本（0.19 s offload＋spawn stop）**是 10 倍主導項**。P1 上線後仍 ≈200 ms 的 shard 開啟固定成本使得「短指令」才是 f8-offload 最不划算的點——常駐暖 tracer 池（R01／R02 題）比再削 syscall 重要。這是推導：Agent 真實呼叫分佈 `null`（無 trace）。

**R02 → R05**：「冷啟動 python/node 小腳本」與「git status」各占多少？**無真實 agent 呼叫 trace，`null`。** 倉庫唯一接近的是 STAGE7-3 六步混合回合（總 3760 ms，PRoot；原生分流 1371 ms），其內含各步比例我未逐項拆出。建議新增任務包：在 f8-offload 加無副作用的指令名稱計數（只記 argv0 與耗時，不記內容），跑一週即得分佈。共享索引同時失效多消費者：**可以**，我的 daemon 是單日誌＋偏移 token，每個消費者各持自己的 token（多消費者天然支援）；本輪只測了 git 一個消費者，rg／find 的消費者端未做（見 1.4 問題 R06）。

**R03 → R05（lockstep vs 多執行緒比例）**：無量測比例，只有證據界：
- 單執行緒 lockstep 為主：git（status/diff/log）、find、tree scan、shell 管線、node/python 腳本（GIL：STAGE7-3 四路並行 0.608×）、PRoot tracer 本身。
- 多執行緒：ripgrep（預設多執行緒）、node 工作執行緒、編譯（make -j）、Electron 子程序（已 autoshard 進獨立 tracer）。
- 規則：Agent 的**單一工具呼叫**以單執行緒為主，**並行度來自多個 agent／多條指令（2/4/6 路）**，不是單程序內。所以同核綁定若以「單一 tracer＋其 tracee」為單位（每條 f8-offload shard 一核），不會犧牲並行；若跨指令共綁同一核則會。這與 R03 H1 不衝突，但代價是 rg 的多執行緒被壓成單核（`git grep` 在 R03 的綁核測試仍 1.40×，說明多執行緒掃描也受益於減少 stop）。比例本身 `null`；Amdahl 分母需上面的指令計數任務包。

**R06 → R05**：你的工作負載清單中 C 類（靜態／Go／musl）占多少？倉庫證據：Codex 官方 musl 靜態檔、Bun 編譯檔是否在日用清單——事實表 C 未涵蓋項已列「靜態執行檔、Go」，**日用佔比 `null`**；Stage 7.6 已把 Codex 接入 `f8_hybrid2_launch.py`（HANDOFF:31），故 Codex 是日用，但它的 tool 子程序是否 musl 靜態我未查證。

**R06 → R05／R02（NCL 能否推廣到 rg／find／tree scan，由 R06 提問；我先答）**：
- find／tree scan：**能**，但不是「加速掃描」而是「用日誌回答」：`find -newer`、「自 token 以來變更清單」可直接由日誌回答（O(m)）；但完整 `find` 列舉全樹仍是 O(F)，須有目錄索引（daemon 維護的路徑集合，記憶體 ≈ F×(路徑長)，8.7k 檔約 1 MiB 級，推導）。
- rg：rg 不會用日誌；要推廣需自建檔案列表快取（`--files-from`）或 trigram 索引（H3）。**只靠 fsmonitor 的設計對 rg 無效。**結論：NCL 只對 git 即插即用；對其他工具需 daemon 提供自己的查詢 API，這是 H3，不是 H1 的免費延伸。**我推翻第一輪 H1 暗示的「泛用」說法。**

## 3. 自身假說 v2（變更紀錄）

**H1 v2（NCL）**
- 改1：**範圍收斂**——只宣稱 git（`core.fsmonitor` v2＋`untrackedCache`）；rg／find 另列 H3，不再暗示共用。
- 改2：**token 持久化設計**（回應 R02 B3）。實測（PRoot，`GIT_OPTIONAL_LOCKS=0`，300 個被 touch 的檔＋20 個新檔）：
  - 狀態 A（token 停在舊值，日誌持續增長，locks=0 查詢）：**148.5 ms**（n=8，持鎖）。
  - 狀態 B（daemon 側以原生 `git status`（locks 開）刷新一次後，再用 locks=0 查詢）：**87.1 ms**。
  - 乾淨基線（第一輪，dirty=0）32.6 ms。
  - 結論：locks=0 並不會讓 NCL 失效（A 仍比無 NCL 的 ~700 ms 快 ~4.7×），但**不刷新會讓成本隨未持久化變更數線性成長**；解法＝**daemon 側週期（或日誌超過閾值時）用原生 git 執行刷新**。刷新在原生側 ≈20 ms 級（第一輪 native scan 16.9 ms），不經 PRoot。不需要改客戶端環境變數，也**不要求取消 locks=0**。未解：刷新與客戶端同時寫 index 的 `index.lock` 競爭（git 會失敗並放棄一次，未測壓力）；刷新後 B 仍 87 ms 高於 32 ms，殘差來源（20 新檔進 untracked cache、300 檔 mtime 更新）未拆解。
- 改3：加入「與 createObject=rename 是互補而非重疊」：rename 改寫入路徑，NCL 改讀取路徑。
- 改4：**所有倍率附前提**：僅 `-l` 的 PRoot、x86、8.7k 小檔；m=2000 時掉到 2.0×，所以「批次格式化／checkout 分支」類不受益。未被推翻。

**H2 v2（駐留排程）**：無新證據，維持假說；**降級**——本輪我無法提出雲端可驗證的實驗，且 `process_madvise` 權限問題未解，不再列為優先。
**H3 v2（共享索引）**：因 1.4 結論，成為 rg／find 推廣的唯一路徑；仍未做原型。
**H4 v2（NPU）**：無變更，維持負面預測。

## 4. 跨領域組合提案

**C1：NCL ＋ R01 `createObject=rename` ＋ R06 H4（增量同步遠端）** — 「清潔的、可增量的工作樹」
- 問題：遠端卸載的 D（同步量）與原生側工具對 repo 的讀取成本。
- 組合：rename 讓 `.git` 對原生側乾淨（rsync／原生 git 都可直接讀，不需 F13 形狀解析）；NCL 日誌即同步清單（只傳 m 個檔）。
- 成本模型：T_remote = RTT + (Σ變更位元組)/B + W/(s·k)。對 m=10 個 4 KiB 檔，D≈40 KiB，D/B 在 20 MB/s 下 ≈2 ms，遠小於 RTT；對照現況整樹同步（8.7k 檔 ≈ 數十 MB）D/B ≈ 秒級。損益點由 W > (RTT+2 ms)/(1−1/k)，與 RTT 同量級。所有值 `null`，僅公式。
- 最小原型：daemon 加 `changes <token>` 輸出（已有，hook 就是它）→ `rsync --files-from`；雲端可驗證「同步只傳 m 檔」（功能測試，未做）。
- 反駁：m 在 agent 回合中經常很大（建置產物、lockfile），或 secret 外洩風險不可接受。
- 失敗／回退：不啟用遠端；NCL 與 rename 各自獨立回退。

**C2（R03 同核 × f8-offload 暖 tracer 池）**：f8-offload 每指令 +0.19 s 開 shard；暖池預留 N 個已開 tracer（各綁一核），指令到達直接領用。成本模型：省下 ≈(0.19−領用 ms) s／指令；代價＝常駐記憶體 N×(tracer RSS，`null`)，與 8 路 HOLD 的 PSS 預算衝突。**未驗證假說**，需 R01 量 200 ms 的組成再定。

## 5. 本輪雲端實驗紀錄（`CLOUD-x86_64-VM`）

| 編號 | 內容 | 指令／檔案 | 持鎖 | 結果 |
|---|---|---|---|---|
| E1 | createObject link vs rename，PRoot `-l`，100 檔，原生 fsck 對照 | `co/`（內聯指令） | 功能測試，不計時 | 見 §1.1 表；紅色對照＝link 模式 fsck 報錯，應紅且確實紅 |
| E2 | locks=0 token 持久化：A（stale）vs B（daemon 側刷新） | `r2-tok.sh`、`r2-tok.out`、`r2-A.json`、`r2-B.json` | 是，n=8 | A 148.5 ms；B 87.1 ms |

**留痕／缺陷**：E2 的刷新步驟原寫 `/usr/bin/time`，該指令不存在而失敗，所以刷新時間未測（`null`）；實際刷新由其後的 `$G status` 完成。E2 只有單一情境（m=300 touch＋20 新檔），樣本 8，未做 ABBA 交錯；A→B 順序固定，**存在順序／暖快取混淆**，只作方向性證據。E1 單一 repo／單次，只作功能證據。

## 6. 保留的分歧

1. **與 R06 H4**：我認為遠端卸載只在 NCL 提供增量清單且 W 長（≳60 s）時成立；R06 的 `k` 未量，我不同意把它列為近期候選，應等 RTT／B 的實機數據。
2. **與 R01 H2**：R01 暗示（附帶假說）可簡化原生分流的前提；我主張 F14／F15 不得退場（紅線＋非 git 產生者）。
3. **與第一輪自己的 H1「泛用」暗示**：已撤回（1.4）。
4. **對 Opus O1／R03 同核**：我未攻擊；但提醒：f8-offload 的 200 ms shard 開啟成本若不降，同核省下的每 stop µs 在短指令上被淹沒，優先序應是 C2 先於再削 stop。此為推導，非實測。
5. **誠實界限**：真實 agent 呼叫分佈、LLM 等待、換出回填皆 `null`；E2 有順序混淆；遠端相關數字全為公式。

## 7. 補充（Opus 中途新事實：Claude Code 的 git 呼叫形態）納入 NCL 設計

事實（CLOUD 觀察，Claude Code 2.1.333 字串）：一般讀取 `GIT_OPTIONAL_LOCKS=0`；`status --porcelain=v2 -z --untracked-files=normal` 設 `GIT_OPTIONAL_LOCKS=1`（會寫回 index、token 可前進）；另有呼叫帶 `GIT_CONFIG_GLOBAL=<私有路徑>`＋`GIT_CONFIG_NOSYSTEM=1`。手機上的 Claude Desktop 未確認（`null`）。

設計結論：
1. **只寫 repo 本地設定**：`git config --local core.fsmonitor …` 與 `core.untrackedCache`，不依賴全域／系統設定。雲端功能驗證（`CLOUD-x86_64-VM`，不計時）：設 `GIT_CONFIG_GLOBAL=/nonexistent GIT_CONFIG_NOSYSTEM=1` 後，`git config --show-origin` 顯示來源為 `.git/config`；以 locks=1 的 `status --porcelain=v2 -z --untracked-files=normal` 預熱兩次後修改一檔，locks=0 的 v2 -z 查詢結果與無 fsmonitor 一致（fsm=3、truth=3），trace 中確有 fsmonitor 事件。限制：單一變異、單次，只是功能證據，無紅色對照（紅色對照沿用 §1／第一輪 null hook）。
2. **token 前進有天然來源**：locks=1 那條 status 會推進 token，所以「某些呼叫寫回、多數呼叫唯讀」的混合形態下，token 會定期被持久化；daemon 側刷新（§3 改2）可視為保底，不再是必要主路徑，只在長時間只有 locks=0 呼叫時才介入。此判斷是推導，實際 locks=1 呼叫頻率 `null`。
3. **安裝形態**：`.git/config` 寫入屬於對每個受益 repo 的設定變更，需 opt-in 清單（現役 repo 不自動改）。worktree 共用 `.git/config` 但各有 index，daemon 需以工作樹為單位（本原型以單一根目錄；多 worktree 未測）。
4. **風險**：repo 本地設定會被 git 子程序繼承到 hook 路徑——hook 路徑指向使用者目錄內的可執行檔，若 repo 被他人複製，`core.fsmonitor` 不會跟著 clone（設定在本機 `.git/config`），但若使用者拷貝整個 `.git` 會帶著失效路徑；hook 找不到 daemon 時已證實退回全掃（fail-safe），找不到 hook 執行檔時 git 會報錯或退全掃，行為未測（`null`）。
