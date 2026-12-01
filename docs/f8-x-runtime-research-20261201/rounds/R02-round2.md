# R02 第二輪報告｜交叉攻擊與修正

標記：`CLOUD-x86_64-VM` 雲端實測；`推導`；`假說`。原始資料同目錄 `$F8X/work/R02/`。
R04 第一輪報告不存在（`$F8X/work/R04/round1.md` 找不到），與 R04 相關項目略過。我只精讀了 R05 H1、R03 H1/E6、R06 H1 的相關段落、Opus O1 與事實表 C 節末條；其餘報告僅讀點名我的段落。

---

## 1. 交叉攻擊

### 1.1 R05 H1（NCL）＋ R02 H3 → 合併為 **NCL v2**（本輪主體）
**成立（機制）／部分成立（部署）**。兩人獨立做出同一機制（inotify→fsmonitor v2 hook＋untrackedCache），雲端數字吻合（R05 約 32 ms，我 31.6 ms，PRoot 704 → 31.6），可信度高。真正的問題在部署。

**A. `GIT_OPTIONAL_LOCKS` 與 token 持久化——用 Opus 補充的事實重評**
Opus 補充（CLOUD 觀察，Claude Code 2.1.333）：一般讀取呼叫 `LK=0`；`status --porcelain=v2 -z --untracked-files=normal ...` 設 `LK=1`；另有一組帶 `GIT_CONFIG_GLOBAL=<私有>`、`GIT_CONFIG_NOSYSTEM=1`。我在雲端逐項驗證（`fsm/e1.sh`、手動序列）：

| 實驗 | 結果 | 結論 |
|---|---|---|
| E1a 只有 `LK=0`，已有 token，工作樹乾淨 | lstat 59、openat 39（穩定增量） | 有 token 後 LK=0 本身不妨礙增量 |
| E1b 只有 `LK=0`，touch 200 檔（內容不變）後連跑兩次 | lstat 516、openat 288，**兩次相同、永不衰減**；輸出與無 fsmonitor 參考相同（皆空） | **正確但退化**：成本 ≈ 59 + 每個「自上次寫 index 以來改過」的檔案 ×2.2 lstat ＋1.2 openat，直到有人寫 index |
| E1c 一次不帶 LK=0 的 status（等同 Claude Code 那條 LK=1 的 status） | **立即**重跑仍 497/261（racy-git：改動與 index 寫入落在同一秒內，檔案被視為 racy-clean 而重讀內容）；**等 ≥2 s 後再寫一次** → 59/39 | 寫回必須在改動後 ≥1 s（index mtime 解析度）才會真正清掉髒集；refresher 需 debounce ≥2 s |
| E1d 外部（使用者）持有 `.git/index.lock` 時 `LK=1 status --porcelain=v2` | 輸出正確、rc=0、**靜默不寫回** | LK=1 的寫回是 best-effort；與使用者並行 git 不會互相擋，但 token 可能不前進 |
| E1e `GIT_CONFIG_GLOBAL=<空>`＋`NOSYSTEM=1` | lstat 78（fsmonitor 仍生效） | **repo 本地 `.git/config` 的 `core.fsmonitor` 不受影響**；寫在 `~/.gitconfig` 才會被忽略（與 Opus 一致） |

→ **重評結論**：在「Claude Code 混合 0/1」下，增量**仍成立**：只要同一 repo 偶爾出現那條 LK=1 的 status（Claude Code 的狀態列／分支資訊），index 就會被寫回，token 前進。最壞情況是兩次 LK=1 之間改了 K 個檔，期間每次 `LK=0` 呼叫付 `≈2.2K` 次 lstat（正確、不會漏報）。但我**不建議依賴**別人的 LK=1：頻率不可控，且 f8-git 的使用者／其他工具未必有這條。

**NCL v2 設計（解決持久化，不改 tracee 端行為）：**
1. watcher/daemon 在 PRoot 外（Termux 原生側）；hook client 是靜態小 C 程式（已有 `fsm/hook.c`，本輪補了 `getenv==NULL` 的崩潰修正，見 §5 留痕）。
2. **daemon 自帶 refresher**：偵測到「事件靜止 ≥2 s」且距上次寫回 >N 秒，就在原生側以**不帶 LK=0** 的 `git status`（native，約 8 ms，雲端值）寫回 index 與 untracked cache。寫入由 daemon 發起，不經 tracee；lock 被占用時靜默略過（E1d）。
3. daemon 對**未知／過舊 token 一律回 `/`**（全掃），log 以「最舊仍可能被引用的 gen」壓縮；refresher 前進後可截斷。
4. `core.fsmonitor`、`core.untrackedCache` **只寫 repo 本地 `.git/config`**（Opus 補充的 `GIT_CONFIG_GLOBAL` 事實）。
5. 政策衝突需裁決：P1 的賣點是「唯讀 git」。refresher 會寫 `.git/index`／`.git/info`。這是 git 自己的快取檔，語意上不改變工作樹與 refs，但**它改變了「Claude 的 git 不寫 repo」這個承諾**——需要使用者決定，我不替他決定（分歧，見 §6）。
6. 不碰 `GIT_OPTIONAL_LOCKS`：維持 Claude Code 自己的 0/1 語意，不在 f8-git wrapper 內改環境變數。

**B. 對 NCL 的攻擊與限制**
- 只對 git 有效（需 v2 hook）。對 rg／find／tree-scan 見 §2（回答 R05、R06）。
- bind mount／PRoot `-b` 路徑：inotify 在 host inode 上，PRoot 內寫入若經不同路徑仍會觸發同一 inode 的事件（理論），**未測**。
- daemon 啟動前、queue overflow、跨 watch 邊界改名＝保守回全掃（已測 12/12 與 R05 的溢位測試相互印證）。
- **新增限制（E1c）**：racy-git 使「修改後 <1 s 的寫回」無效；refresher 的 debounce 不是優化而是正確性前提（效能面）。

**結論標記**：機制 **成立**；P1 上的絕對收益 **無法判定（需手機）**；LK=0 風險 **部分成立（可由 refresher 化解）**。

### 1.2 Opus O1／R03 H1（同核）——P1 上線後還剩多少？（Amdahl，推導）
數據：P1 端到端 252–309 ms，其中 f8-offload 開 shard ≈200 ms、proot-fp 下 `git status` 本身 78–84 ms（事實表 C 末條）。STEP1C：第三刀後 `git status` 被攔 283 次（49.6 ms 版本；P1 實際值未知）。

- 殘餘可被同核影響的只有「仍陷入 ptrace 的 283 次 stop」。每 stop 跨核→同核最多省 `≈25 µs`（R03 雲端 29.5→4.1；手機值 `null`，且「自旋無效」矛盾未解）：`283 × 25 µs ≈ 7 ms`。
- 佔 80 ms 的 **≈9%**；佔端到端 280 ms 的 **≈2.5%**。即使手機單價比 VM 大 2×，也只有約 5%。
- 對照：NCL 在 proot-fp 上可再省 `≈9.4k lstat × ~3 µs ≈ 28 ms`（推導，吻合 49.6 vs 26.8 的缺口 23 ms），約占端到端 10%；而 **200 ms 固定成本占 70%**。

| 項目（以 280 ms 為母數） | 省多少（推導） | 端到端占比 |
|---|---|---|
| 消除 200 ms 開 shard | ≈200 ms | **≈71%** |
| NCL（lstat/getdents） | ≈28–35 ms | ≈10–12% |
| 同核（283 stops） | ≈7 ms | ≈2.5% |

**結論：削弱**。同核在 P1 之後對 git 路徑只是第三順位；它仍可能對「未走 fast path 的 PRoot 工作負載」（node、python、Electron 子程序）有意義，這部分是 R03 的主場，我不否定。**標記：部分成立（對 P1 路徑被削弱至 ≲3%；其他路徑無法判定，需手機）。**

### 1.3 我自己的 H1（zygote）被我自己攻擊：「常駐暖 tracer」假設不成立於雲端
Round 1 後 R01 與 Opus 都問：200 ms 的 shard 開啟能否用常駐暖 tracer 消除？我做了直接對照（`zyg/execd.py`＋`zyg/zc2.c`）：在**一個**常駐 PRoot（內有 exec-server）之下，每請求 fork+exec，stdio 以 SCM_RIGHTS 傳遞；驗證：子程序 `TracerPid≠0`（確實在同一個 tracer 之下）、rc 0／5／127 正確傳遞（紅色對照：不存在的指令回 127）。

| `CLOUD-x86_64-VM`，持鎖，n=10，中位數 | 冷開 shard | 暖 exec-server |
|---|---|---|
| `/bin/true` | 6.2 ms | 6.0 ms |
| `git status`（無 fsmonitor） | 634.5 ms | 672.1 ms（無差，被 git 本身主導） |

**冷開 PRoot 在雲端只要 ≈5 ms（`proot -r / true` 6.2 ms 減原生 1.3 ms）。裝置上的 200 ms 因此不是「PRoot 啟動」本身**，而是 f8-offload／f8-shard 的編排（腳本啟動、tracer 就緒握手、記憶體／lease 檢查）或 Android 專屬成本（app seccomp、SELinux、冷 page cache 載入 proot-fp／libf8fp）。雲端無法分辨。**常駐暖 tracer 的收益上限 ≤ 200 ms，但無法保證可達；而且暖 tracer 必須解決 shard 隔離語意**（tracer 一旦服務多個請求，一個請求的 tracee 壞了／洩漏就污染下一個；`TRACER-SHARD-01` 的「每指令獨立 tracer」正是為了隔離）。
**標記：推翻「暖 tracer 在雲端可證明有益」；對裝置 無法判定（需手機任務包 P-R02-4）。**

### 1.4 R06 H1（libc 站點分派）——只攻擊 `resolve()` 成本這一點
R06 問：`resolve()` 能否預計算到 <0.3 µs？（見 §2）。簡答：**對不可變 rootfs 層可以，對工作樹不行（除非與 NCL 的失效訊號合併）**。

---

## 2. 點名問題的回答

**R06／R03：`resolve()`（`O_PATH`＋readlink 證明沒跨 symlink）能否預計算到 <0.3 µs？** 雲端微測（`resolve.c`，持鎖，8,700 個真實路徑，`resolve-result.txt`）：
- `open(O_PATH|O_NOFOLLOW)`＋`readlink(/proc/self/fd/N)`＋`close`：**≈3.3–4.5 µs**（x86 VM，三個 syscall）。
- 預計算路徑表（開放定址雜湊，65k 槽，FNV）查表：**≈178 ns**（含 cache miss 與 strcmp）。→ **<0.3 µs 在機制上可行，約快 20×。**
- 但表只證明「離線建表那一刻這條路徑沒有 symlink 組件／bind 跨越」。**不可變層（`/usr`、`/lib`、rootfs 唯讀部分）**可用，因為不會變；**工作樹（git status 的 9.4k stat 所在處）不能用**，symlink 可在任何時刻被換掉。
- 兩者結合（跨領域，見 §4 的 C1）：用 NCL 的 inotify 當失效訊號，daemon 把「目錄結構代數（generation）」寫進共享頁（seqlock 頁已存在於 fake_id0 設計），查表前讀該頁（記憶體讀，約 1 ns，無 syscall）。**風險**：inotify 傳遞延遲使 TOCTOU 視窗從現有的「微秒級」擴大到「事件投遞延遲級」，這**會放寬 F14/F15 防護**——依紅線**不能為效能放寬安全限制**，所以工作樹路徑必須維持嚴格 `O_PATH` 驗證，只有不可變層可走查表。→ 對 R06 H1 的實際影響：路徑類站點中，**載入器／Python import／`/usr` 下 stat**可降到 <0.3 µs，**工作樹 stat 不行**；R06 的 `c_xlat≈0.3 µs` 假設只對前者成立。

**R03：tracer user 態＋l2s（≈19 µs）可消比例（git status）？**
- git status 在 P1 之後 **fstat 類已不經 tracer**（enter-time／fast path），19 µs 的 user 態與 l2s 4 次 syscall 只在「仍被攔」的 283 次上發生；若全部是路徑 stop：`283 × 19 µs ≈ 5.4 ms`（推導，上限，假設每次都含 l2s，實際 l2s 只在 symlink 路徑，會更小）。
- 我的 census（`census-result.txt`）顯示 git status 的 **9,403 次 stat 在 NCL 下降到 ~60–110**：消除比例 **≈99%**，遠大於 R03 的 30%（那是對「單次 fstat 成本拆解」，不是「次數」）。兩者不同分母：R03 問「每次 stop 內能省多少」，NCL 回答「根本不要有這個 stop」。
- 對 `git grep`／`rg`：冗餘不是重複查詢而是 O(N) 開檔（census：9,305 openat、重複僅 21），**預計算不可消**；只有索引（R05 H3）能省。

**R05：能否把「檔案掃描結果」視為部分求值，與 NCL 的 token 合併成通用增量掃描 ABI？**
- 部分成立。統一語意：`scan(root, predicate, since_token) → (new_token, changed_paths)`。git 只是消費者之一。我的程式分析視角給出**一個限制**：**ABI 只能傳遞「路徑變動集合」，不能傳遞「結果」**——結果依賴消費者的謂詞（git 的 ignore 規則、rg 的 glob、find 的 `-newer`），把謂詞求值放進 daemon 會讓 daemon 變成第二個 git（正確性風險）。daemon 保持「單調變動日誌＋epoch」，各工具自己的快取（git index、rg 索引）以 token 驗證。
- 失效條件三條：epoch 不符→全部重算；queue overflow→epoch 換新；watch 尚未建立的新目錄→標為「整個子樹已變」（本原型已做：回 `/`）。
- 我同意與 R05 在第三輪合併成**一節**，不另立 ABI 文件。

**R01：spawn 固定成本（prctl×3、prlimit64、brk、execve loader）能否用 fork-server／snapshot 消滅？**
- 雲端：Python 以 zygote 消除 import 成本是真的（359 → 9.7 ms，上界）；但**exec 本身**不消失（`git` 是新執行檔，必須 exec；zygote 只對「可預載的解譯器」有效）。對 exec-server（§1.3）無增益。
- 靜態 vs 動態連結在 PRoot 無差（6.4 vs 6.2 ms，持鎖 n=300，第一輪）。**因此 R01 描述的 per-exec 固定 stop 若在裝置上 ≈1–2 ms，只能靠減少 exec 次數（批次化、`git` 內建 builtin）而不能靠快取。**

**R01：用同核 stop 單價重算收益分母？** 我已在 §1.2 做 git 路徑；結論：分母從 55 µs 降到 ≈30 µs 只改變 `N_stop×c_stop` 項，**不改變「N_stop 的大小」**；NCL 與同核正交相乘，乘積的瓶頸在 200 ms 固定項。

---

## 3. 自身假說 v2（變更紀錄）

| 假說 | v1 → v2 | 原因 |
|---|---|---|
| H3 fsmonitor | 與 R05 H1 **合併為 NCL v2**；新增：daemon 內建 refresher（≥2 s debounce、native git、LK 不帶 0）；`core.fsmonitor` 僅寫 repo 本地 config；修正 hook 的 `getenv==NULL` 崩潰 | E1b：LK=0 only 時成本隨髒檔線性且永不衰減（雖正確）；E1c：racy-git；Opus 的 LK=0/1 混合事實；E1e |
| H1 zygote | **降級為「僅限可預載的解譯器」**；提出的「泛化到常駐暖 tracer」被雲端實驗推翻（§1.3） | 冷開 PRoot ≈5 ms，200 ms 不在 proot 啟動；exec 型負載（git）零增益 |
| H2 目錄 stat 記憶化 | **維持小槓桿；與 R06 的路徑表合併為「不可變層預計算」** | 只有 `/usr`、site-packages 可用；與 resolve() 預計算共用「唯讀層不變量」，且 Python 路徑本來就在 `/usr` 下 |
| H4 node 解析 | 優先度下調至「僅 census」 | P1 後 node 瓶頸是 pnpm 連結／`.l2s`；ENOENT 重複在 fast path 只值 ≈5 ms（推導） |
| B5 ld.so 預連結 | **確認淘汰** | 雲端無差；R01 的 per-exec 成本在 PRoot 本身 |
| JSON 0.669× | 仍無法歸因；第一輪的小樣本不足以下結論 | 待 P-R02-3 |

---

## 4. 跨領域組合提案

### C1：**NCL generation page + 不可變層預計算路徑表**（R02＋R06 H1＋R03）
- 目的：把 libc 站點分派（R06 H1）的 `c_xlat` 從 3–4.5 µs（`O_PATH` 驗證）降到 ≈0.2 µs，**僅針對不可變 rootfs 層**。
- 成本模型：`T_path = N_imm × (c_stub + c_table) + N_mut × (c_stub + c_resolve)`；`c_table≈0.18 µs`（雲端）、`c_resolve≈3.3–4.5 µs`（雲端）。對 git status：N_mut≈9.4k 為主，**不受益**；對 Python／node 啟動（路徑大多在 `/usr`、`node_modules` 的唯讀部分）受益。
- 失效：rootfs 層 bind 改變→整表作廢（已有 fd 900 失效機制，可重用）。
- 為何不是首創：路徑快取是 dentry cache 的使用者態版；**未查證**。對 F14/F15：不放寬（工作樹維持嚴格）。
- 最小原型：已做查表微測；完整版需 aarch64。**標記：未驗證假說。**

### C2：**NCL ＋ 單核 tracer 集中（Opus O1）＋ P1 的組合分母**
- 如 §1.2 的表；整合預期 `280 → ~245 ms`（NCL＋同核，不含 200 ms 項），**對 200 ms 項無辦法時，整體上限僅約 1.14×**。要拿大頭只能先解 200 ms。→ 這是給 Opus 的優先序建議，不是新機制。

### C3：**NCL 的 epoch／token 同時餵給 Claude Code 的 `status` 與 f8-git 的 `diff`**（R02＋R05）
- `git diff` 也吃 fsmonitor（`diff-files` 路徑）；f8-git 在 11-30 的 366 次 diff 中 115 次 >1 s（事實表 D）。成本模型：`T_diff ≈ N_lstat×c + T_content`；NCL 消 lstat 項。**雲端未量 diff**，標記 假說。

---

## 5. 本輪雲端實驗紀錄（皆 `CLOUD-x86_64-VM`）

| # | 實驗 | n | 持鎖 | 原始檔 | 紅色對照／結果 |
|---|---|---|---|---|---|
| E1 | LK=0 only 髒度累積（touch 200 檔）；寫回；racy；lock 占用；GIT_CONFIG_GLOBAL | 計數類（確定性），各 1–2 次 | 否（不計時） | `fsm/e1.sh`、終端輸出轉錄於 §1.1 | 紅：stub 版第一輪已驗證會漏；本輪 E1b 輸出與無 fsmonitor 參考皆空，**相同**（touch-only 無內容差異） |
| E2 | 暖 exec-server 對冷 shard：`/bin/true`、`git status` | 10 | 是 | `xs.json`、`xs-bench.sh`、`zyg/execd.py`、`zyg/zc2.c` | 子程序 `TracerPid≠0`（確在 tracer 下）；rc 0／5／127 正確；結果：true 6.2 vs 6.0 ms，git status 634.5 vs 672.1 ms（無增益） |
| E3 | `resolve()` 對查表微測 | 20k／200k 次 | 是 | `resolve.c`、`resolve-result.txt` | `O_PATH+readlink+close` ≈3.3–4.5 µs vs 查表 ≈178 ns（兩次執行的 resolve 數字不同：3,255 與 4,546 ns，**離散度未量**；第一次輸出的 `table_lookup` 欄因我的計時變數覆寫為 0，**已修正後重跑**）|

**工具出錯留痕**
1. E1 第一版腳本把 `$PWD/../fsmd.sock` 傳給 C hook，路徑超過 `sun_path` 108 位元組被截斷，hook 靜默回退成「全掃」，使「baseline lstat≈9,985」看似 fsmonitor 失效；實因 hook 連不上 daemon。**這同時暴露 hook 的另一個缺陷：`getenv("F8X_FSM_SOCK")==NULL` 會 SIGSEGV**（E2 中 git 的 hook 因此「died of signal 11」，且 git 卡住，我手動停掉該背景工作）。**已修（NULL 檢查→回「全掃」）**，部署版必須用短路徑（如 `$XDG_RUNTIME_DIR/ncl.sock`）。
2. E1 腳本的第一次正確性判定顯示 `WRONG`，原因是我的 index 拷貝路徑替換（`sed`）寫壞；重做後兩邊輸出皆為空（0 行），判定為 **腳本錯誤不是 NCL 錯誤**。
3. `resolve.c` 第一次輸出 `table_lookup_ns=0.0`（變數覆寫），重寫後得 177.7 ns。
4. 實驗 daemon 與 execd 已用明確 pid 停止，確認無殘留程序；未在 `$F8X/lab/` 下寫任何檔案。

---

## 6. 保留的分歧

1. **R05 與我 vs 「唯讀 git」承諾**：NCL v2 需要 refresher 寫 `.git/index`。若維持 P1「Claude 的 git 完全不寫」，就只能依賴 Claude Code 那條 LK=1 的 status；我認為這太脆（頻率不可控），但這是政策取捨，**請 Opus／使用者裁決**。
2. **與 R03/Opus 的優先序**：我認為在 P1 之後，**200 ms 固定成本 ＞ NCL ＞ 同核**；若 R03 的手機實測顯示 stop 在手機上遠比 VM 貴（>100 µs），則同核排序可前移。目前沒有手機數據，我不同意把同核列為 git 路徑的主要槓桿。
3. **與 R06 H1**：我同意 `resolve()` 可預計算，但**不同意**把它擴到工作樹（會放寬 TOCTOU）；維持嚴格驗證是紅線，因此 R06 的 `c_xlat≈0.3 µs` 只適用不可變層。
4. **暖 tracer（R01／Opus）**：雲端推翻「PRoot 啟動貴」，**但我不同意因此放棄**：200 ms 在裝置上的組成未知，P-R02-4（見下）可一次分解。若分解顯示大頭在 shard 編排腳本，則解法是改編排，不是暖 tracer。
5. **ld.so 預連結**：與所有人一致，淘汰；但 R01 若在手機上量到 exec 的 loader stops 占大宗，我願意重開。

### 新增實機任務包草稿 P-R02-4｜f8-offload 開 shard 200 ms 的分解（不執行）
- **目的**：區分 (a) 編排腳本、(b) proot-fp／libf8fp 載入（冷 page cache）、(c) tracer 就緒握手、(d) Android seccomp／SELinux 對 exec 的附加成本。
- **指令**：在隔離前綴，對一次 `f8-offload git status` 以 `strace -f -tt -e trace=execve,clone,openat,connect`（若可用）或 `PROOT_VERBOSE`＋時間戳記，記每個 `execve` 的時間；兩種狀態各 n=10：page cache 熱／冷（以同一指令序列先 `cat` 載入檔 vs 不做）。
- **控制變因**：平衡電源模式；固定同一 repo；不用 stable；記溫度。
- **預期**：若 (a)+(c) >60% → 改編排；若 (b) >40% → 預熱檔案（`vmtouch` 類，Android 上 `posix_fadvise` 可用性**未知**）。
- **失敗條件**：無法取得 exec 時間戳（strace 不可用）→ 以 `date +%s%N` 手動插入編排腳本的複本。
- **回退**：不修改現役；只在副本腳本內加戳記。

### 另附 P-R02-5｜讀 Claude Desktop 啟動的 git 子程序環境（Opus 建議）
- 讀 `/proc/<pid>/environ`（同 UID 可讀）統計 `GIT_OPTIONAL_LOCKS`、`GIT_CONFIG_GLOBAL`、`GIT_CONFIG_NOSYSTEM`，n≥50 個 git 子程序，以確認手機版是否與雲端 2.1.333 一致。無需 root；若 `environ` 不可讀則記 `null`。

---

## 7. 誠實界限
- 全部雲端 x86；NCL 22× 與 §1.2 的占比都是**推導上界**，手機現役路徑（fast9+09c／P1）上必然更小。
- `283 stops` 來自 STEP1C 的第三刀版本，**不是 P1 版本**；Amdahl 的 7 ms／28 ms 都是「量級」不是預測。
- E3 的 resolve 數字有兩次不同結果（3.3／4.5 µs），離散度未量；查表 178 ns 含 8.7k 路徑的 cache 行為，不代表真實 libc 站點。
- E2 的暖 exec-server 以 Python 實作，未處理訊號轉送、tty、行程群組、fake_id0／vpid；因此只能證明「沒有雲端收益」，不能證明「裝置上無收益」。
- 我沒有查證先前技術（無 WebSearch）；NCL 的元件都是既有技術，只有組合與實作是我們自己的。
- R04 報告缺席，GUI／顯示相關的交叉攻擊（綁核對互動延遲）我沒有證據可說。
