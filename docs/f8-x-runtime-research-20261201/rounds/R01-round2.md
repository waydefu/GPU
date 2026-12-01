# R01 第二輪報告｜交叉攻擊與修正（Sonnet 5.5）

標記：`CLOUD-x86_64-VM` 雲端實測；`推導`；`假說`。原始檔都在 `$F8X/work/R01/`。R04 第一輪報告不存在，本輪略過 R04 相關項。我沒有改 `$F8X/lab/` 與倉庫（`proot-noheap/`、`zyg2/`、`off/`、`census/` 都是自己的目錄）。

## 1. 交叉攻擊

### 1.1 R06 H1（libc 站點分派取代 LD_PRELOAD）　→ **部分成立**：完整性稽核有價值；「取代 LD_PRELOAD」被推翻

**(a) H1 的動機有一半來自雲端測試機的特殊 python，不是裝置的 python。**
- R06 §1.3 說 python3.13「`__xstat` 繞過名稱攔截」。我核對：雲端 `/usr/local/bin/python3.13` 是非發行版建置（`GCC: (Debian 4.8.4-1)`，undefined 符號含 7 個 `__xstat` 系），但 Ubuntu 套件的 `/usr/bin/python3.12` 引用的是 `stat64@GLIBC_2.33`、`lstat64@GLIBC_2.33`、`fstatat64@GLIBC_2.33`，**零個 `__xstat`**；`/opt/node22/bin/node`、`git`、`find`、`rg` 也都是 0 個 `__xstat`、用 plain `stat`/`fstatat`。
- 事實表說裝置 rootfs 是 Ubuntu 24.04（python 3.12、git 2.43），因此裝置上「`__xstat` 繞過」只會出現在 python-build-standalone／uv／conda／manylinux 這類自帶舊 ABI 的二進位。這是**稀有而非主流**；`libf8fp` 補 `__xstat`／`__lxstat`／`__fxstatat`（＋64）三個薄包裝（忽略第一個 version 參數）就補上。R06 的 B3 不需要改 libc 才能解決。
- 證據：`census-by-function.txt`（python3.13 的 stat 全從 `__xstat64`，491 次／714）、上述 `nm -D` 結果（在本檔 §5 E10）。

**(b) 完整性不是正確性。** `libf8fp` 沒攔到的 syscall 會落回 ptrace，PRoot 照樣翻譯，結果正確、只是慢。所以「漏網」是**效能缺口，不是安全／正確缺口**；H1 把成本（改信任根 ld.so、dpkg-divert、每次 libc6 更新重生成）花在一個只影響速度的缺口上。這是它最弱的地方。

**(c) H1 與已上線 P1 的關係：後端相同，只換前端。** P1 的後端是「BPF 對固定 IP 的 trampoline 放行＋`resolve()` 驗證」。BPF 只能比對**安裝 filter 時已知**的 IP，libc 被 ASLR 重定位，所以 R06 的 62 個站點最後仍要跳到同一個固定 trampoline 才能放行。H1 實際替換的只是「怎麼把呼叫導向 trampoline」（名稱 PLT vs `svc` 站點），`c_xlat`（`resolve()` 的 `O_PATH`＋readlink）完全不變。這與 R06 自己的成本式一致（上限由 `c_xlat` 決定），但我補一句：**H1 對速度的貢獻 = 0，只對覆蓋率有貢獻**；R06 §5 的 17× 是 `c_xlat` 降到 0.3 µs 的結果，與 H1 無關，應歸因給 R02/R03 的快取題。

**(d) 雲端完整性普查（取代 R06 的「site 外零漏網」的便宜版）：`strace -f -k` 找每個路徑類 syscall 的第一個堆疊框所屬模組。**
- 結果（x86_64、glibc 2.39，路徑類 syscall 總數／**落在 libc.so 或 ld.so 之外的數量**）：`git status` 10245／**0**、`git grep` 18047／**0**、python3.13 import 714／**0**、node require 28／**0**、`find` 類 792／**0**。
- **紅色對照**（必須紅，否則普查是廢的）：同一程式編成靜態 C（51／**51 在程式本身**）、Go（52／**52**），動態版 53／0。普查會變紅，所以「5 個動態工作負載無站點外漏網」是有效結果。
- 這是 R06 H1 反駁條件 (a) 的**雲端 x86 版**：未推翻。結論：對動態 glibc 程式，「所有路徑類 svc 都在 libc/ld.so 內」成立；我只否定「因此要改 libc」。
- 函式層（`census-by-function.txt`）：git status 的 9404 次來自 `fstatat`（已被 libf8fp 攔）、837 次 open 來自 `__open64`（252）與 **`__open64_nocancel`（585）**——後者是 libc 內部直呼、**不能被 LD_PRELOAD 名稱攔截**，P1 以 `opendir` 整個重做 DIR 才避開（事實表 C 已提）；python 的 `getcwd` 52、`readlink` 2 在 libf8fp **沒有包裝**（我 grep `libf8fp.c` 無 getcwd/readlink/access/faccessat），與事實表「剩餘 stop：getcwd」吻合。

**(e) 特殊站點（推導，未實作）**：`execve/execveat` 站點必須繼續落 PRoot（改寫成 loader）；`vfork` 子行程共用父棧，stub 若動棧會破壞父行程；ld.so 的 10 個路徑站在重定位與 TLS 之前執行，stub 不能碰 errno／TLS；7 個動態 x8 的 `syscall()` 站要在 stub 內解碼；訊號處理函式內的路徑 syscall 要求 stub 可重入；自帶 libc 的應用（AppImage／conda）不受益；Ubuntu 每次 libc6 更新站點偏移改變，必須 fail-closed。

**(f) 我建議的版本（取代 H1 的「改 libc」）**：保留 LD_PRELOAD，加 `__xstat` 系、`getcwd`、`readlink`、`faccessat` 包裝；把「svc 站點普查」（R06 的 `svc_paths.py`＋我的 `census.py`）做成 **CI／上線前稽核工具**：對每個要走 P1 的程式報告「站點外漏網數」與「名稱未覆蓋函式清單」。只有當裝置實測在**加完這些包裝後**，核心工作負載的未覆蓋路徑 syscall 比例仍 >10%，才啟動 H1。**凍結門檻**：10%（路徑類 syscall 中未被 libf8fp 攔到的比例，以 PRoot `-v` stop 計數量）。

### 1.2 R02 H1（Python zygote）　→ **部分成立**：37× 是上界，原型有 5 個已驗證缺陷

我複製 R02 的 `zygote.py`／`zc.c` 到 `zyg2/`，在上游 PRoot 下用 python3.12 起 zygote（未持鎖，功能測試）：

| 項目 | 結果 | 嚴重度 |
|---|---|---|
| `hash("a")` 兩個子行程 | **兩次完全相同**（`8331889117197128036`）；`random.random()` 不同（stdlib 有 at-fork 重種） | 中：字串 hash 隨機化被消除，set／dict 的迭代順序在所有請求間固定；與冷啟動行為不同；對「靠隨機順序抓缺陷」的測試與對 hash-flooding 防護都有影響 |
| `sys.argv`、`sys.path[0]` | 子行程看到 zygote 的 `argv=['zygote.py', '<sock>']`、`sys.path[0]` 不是 `''` | 中：與 `python -c` 不同 |
| 環境變數 | client 設 `FOO=bar`，子行程 `FOO= None` | 高：Agent 工具鏈靠 env 傳 token／cwd／PATH |
| 併發 | 兩個各 sleep 1 s 的請求耗時 **2212 ms**（序列化，`waitpid` 阻塞 accept 迴圈） | 高：Hybrid 日用 4 路並行，直接退化成 1 路 |
| client 被 SIGKILL | 子行程 4812 **成為孤兒仍存活**；且 zygote 在 `c.sendall` 對已關閉 socket 拋 `BrokenPipeError`，**整個 zygote 死亡**（`zyg.log`） | 高：Bash 工具逾時殺 client 是常態；一次逾時就弄死 zygote，後續請求全 `connection refused`（R02 原型 rc 111 未自動回退） |

PRoot 專屬的語意問題（推導，雲端未全測）：
- **tracer 歸屬**：zygote fork 的所有子行程由 zygote 的 tracer 負責，等於把 TRACER-SHARD 要避免的「共用單一 tracer」又做回來（同一 zygote 的所有請求共用一條 tracer）。解法是每個 zygote 本身要在自己的 shard，且最多 N 個（回到 N 個暖 tracer 的池，見 §4）。
- **fake_id0／binding 狀態**：子行程繼承 zygote 起動時的 `-0`、`-b` 集合；client 呼叫當下若 bind 不同（`f8-offload` 傳的是呼叫者 tracer 的 argv／env），zygote 內的語意是**過期的**。需要以「綁定集合簽章」當路由鍵，不符就冷啟動。
- **cwd**：子行程在 fork 後 `chdir` 是被 PRoot 攔的 syscall，語意正確（我跑的 `-r /` 不能證明 `-r rootfs` 下相同，標未驗證）。
- **訊號／pgrp／ctty**：Claude Code 逾時會對行程群組送 TERM；子行程不在 client 的 pgrp 內就收不到（上表孤兒已證）。
- 結論：zygote **機制成立**（R02 量到 PRoot 359→9.7 ms），但要上線至少要補：env/argv 重建、`PYTHONHASHSEED` 重種、並行（每請求 fork 後 accept 繼續）、client 斷線偵測（`SO_PEERCRED`＋`MSG_PEEK` 或把子行程放進 client 可殺的 pgrp）、zygote 例外不得退出。這些是**已知工程量**，不是原理障礙；R02 §H1 反證條件 (c)「fork-unsafe 狀態」已被我證實命中（hash seed）。
- 另：這個形狀與 §4 的「暖 shard 池」是同一個機制（fork-server）；Python 版只是特例。

### 1.3 Opus O3（`core.createObject=rename`）與我自己 H2 在同核下的行為（回答 R03 的分母要求）　→ **成立，且增益在同核下變大**
見 §2 R03 項。

## 2. 點名問題的回答

**R03：「你的收益是在跨核成本基礎上算的嗎？同核 stop 只剩 ~5–10 µs，收益少 3–4×？」**
- **H1（heap 模擬移除）：是，而且重算後更小。** 單價換成同核：cloud 3.7–5.1 µs（R03 值）。`git status` 51 次 brk×（enter＋exit）≈ 102 stop → 0.4–0.5 ms（同核）／3.1 ms（跨核 30 µs）／3.6 ms（裝置 35 µs，推導）；而 `git status` 整體（事實表）數十到數百 ms。**同核下 H1 約 0.1%**。我撤回「重要」：H1 降為「小、無風險的刪除」，不再當候選的賣點。
- **H2（`createObject=rename`）：不是 stop 單價問題，同核下增益反而變大（雲端實測，持鎖，n=6 交錯）。** 500 檔 add+commit 的 PRoot `-l`：跨核 link 1058–1207 ms／rename 664–702 ms（1.6×）；`taskset -c 2`（tracer 與 tracee 同核）rename **276–396 ms**（中位約 350）／link **612–1315 ms**（雙峰，中位約 730，**NOISY 性質：link 變異大**）→ 約 **2.1×**。解釋：同核消去喚醒成本（R03 的主張，rename 664→約 350 ms 也證實了同核約 2× 的機制），剩下的是 tracer user 態＋l2s 的額外 syscall（R03 B5 預測的 ≈19 µs 項），l2s 因此在分母變小時占比上升。這支持 R03 B5。檔：`createobject-timing.txt`、`createobject-samecore.txt`。
- 這個結果也回答 R03 自己的 H1：同核與 H2 **相乘**，不是互斥（350 ms vs 原跨核 link 1120 ms ≈ 3.2×，若兩者都成立，雲端）。

**R05：NCL 的 watcher 與 PRoot 的 inotify 語意？**（原始碼閱讀，未跑）`PR_inotify_add_watch` 在 `syscall/enter.c:3540` 做路徑翻譯（`IN_DONT_FOLLOW` 用 SYMLINK 否則 REGULAR），在 filter 表為 `0`（只在 enter 停）。**watch 掛在 host inode 上，事件只帶 `wd`＋相對檔名，不帶絕對路徑**，因此不存在 host／guest 路徑不一致；PRoot 的 bind 異動（fd 900 失效）不影響既有 watch（watch 跟 inode，不跟路徑）。真正風險是：(1) l2s 檔（`.l2s*`／symlink）的事件名稱與使用者看到的不同；(2) 在 PRoot 內 `rename` 模擬產生的事件序列（`f8x-` 未實測）；(3) watch 數量上限對 app UID 不可讀。H2 的 `createObject=rename` 同時讓 `.git/objects` 事件更接近原生（沒有 `.l2s`），是對 NCL 有利的副作用。

**R02：「被省的 syscall 中，有多少是 `N_stop` 本身可被消除的（重複／輸入不變），而不只是降單價？」** 我的三項分類：H1 heap（降 N_stop，與輸入無關，小）、H2 createObject（降 N_syscall 的**來源**：消除呼叫者，`git add` 每 object 少 2 次 symlink／`.l2s` 寫入，是「輸入無關但可整類刪除」）、H3 sigsys-probe（不降 N，只決定能否把整條路換成原生）。R02 的 O(Δ) 模型（9,403 → 60–110 次）是更大的槓桿，我沒有反例；差別在 O(Δ) 只對讀端（status）有效，我的 H2 對寫端（add/commit）有效，**兩者互補不重複**。

**R06：「你的相容層方案是否有完整站點清單？有沒有人量過舊 ABI 二進位比例？」** 站點清單：我的 §1.1(d) 只證明「站點全在 libc/ld.so」，名稱層覆蓋缺口 = 上述函式名單。舊 ABI 比例：**我只有 4 個二進位的 `nm -D` 結果（雲端 x86，`census-results.txt`）**：Ubuntu 的 python3.12／git／find／rg／node 用新符號，只有非發行版 python3.13 用舊符號；沒有 arm64 套件統計，`null`。

## 3. 自身假說 v2

| 假說 | v1 | v2 變更與原因 |
|---|---|---|
| H1 移除 heap 模擬 | 「架構級」候選之一 | **降級為雜項**（同核 0.1%）；留下「無風險刪除」＋功能差異（4 負載輸出相同）。**不再以它作為效能賣點** |
| H2 `createObject=rename` | 1.6×（跨核） | **維持並強化**：同核 ≈2.1×；增加限定：僅在 `-l`（l2s）啟用時有意義；仍待實機確認 `-l` 是否為現役參數與 `f8-git`／`git_ro` 的互動（R05 受託研究） |
| H3 `sigsys-probe`（原生 glibc 被殺 syscall） | gate 於 X04 | **不變**；新增交叉證據：R06 §1.4 的 `ld.so` 啟動 syscall 名單（29 個號碼，含 293 rseq）可與我的探針輸出直接比對，縮小嫌疑；探針是**唯一把「推論」變「觀察」的低成本手段** |
| 新 H4 | — | **暖 shard 池**（§4 的核心）：f8-offload 的 200 ms 是固定成本，zygote 與 f8-offload 本質是同一個 fork-server 問題 |
| 新 H5 | — | **libf8fp 覆蓋稽核＋補 `__xstat`／`getcwd`／`readlink`／`faccessat`**（取代 R06 H1 的最小可行版本；§1.1(f)） |

## 4. 跨領域組合提案

### H-X1　暖 shard 池（Warm Shard Pool；R01 f8-offload 分析＋R02 zygote＋R03 同核＋Opus O6）

**f8-offload 的 200 ms 花在哪（下面分成「雲端量到的」與「推導」，裝置分解 = `null`）：**
- 雲端（上游 PRoot，`stubshard` 替身直接 exec、沒有新 tracer）：只跑 f8-offload 的 bash 編舞，**p50 101.5 ms**（min 80.1，max 111.8，n=20，持鎖）vs 同一環境 `bash -c true` 4.9 ms；本身 539 個 sysenter stop、24 個 execve（`wrapper-cost.txt`、`exec.t`）。
- 其中一項可直接消去：`tail -s 0.05 --pid` 的輪詢把「rc 已到、等 tail 發現 holder 死亡」固定成 ≈25–50 ms。把 `-s` 改 0.005 後 p50 **101.5→75.9 ms**（n=20，持鎖；大量輸出 200000 行 md5 與原版相同，`wrapper-cost-tail5ms.txt`）。這是 f8-offload 的**純 bash 編舞缺陷，與 PRoot 無關**，一個參數可修（不動現役；列為建議）。
- 其餘 ≈70 ms 是 wrapper 自己的 ≈24 次 exec（mkdir、mkfifo、tail×2、sleep、rm、env、bash…）在**共用的**單一 tracer 下的成本；加上 `f8-shard` 自己的 awk／tr／sed／date／cat 等外部命令（靜態閱讀 `shard/f8-shard`：約 6–8 次 exec）、daemon 取件與新 proot 啟動（0.02 s 輪詢粒度）、新 tracer 內的 `bash -c`（`INNER`）。這幾項在裝置上各占多少 = `null`。
- 順帶的雲端觀察：以 `time proot … bash f8-offload true` 量到 540 ms，與腳本內量到的 ≈100 ms 差 440 ms，是因為 PRoot 頂層要等背景 holder 子殼（`read -t 1`）與 `sleep 0.5` 全部退出；呼叫端若量的是「proot 退出」會被高估，量測時要量腳本內時間戳。留痕。

**組合設計（假說）**：每個 Claude session 常駐 K 個（K=2–4，與 Hybrid 治理的 2/4/6 路 GO 一致）暖 shard：各是 `proot-fp` 下一個常駐 server（`fork-server`），**各自綁一對核（R03 同核：tracer 與其 tracee 同核，雲端 1.58–2.1×）**；Bash 工具指令走「單一小型靜態 client（一次 exec）→ unix socket → server `fork`+`setsid`+`chdir`+`exec bash -c`」，stdio 以 SCM_RIGHTS 傳遞，client 斷線偵測後殺子行程群組。子行程在暖 tracer 之下執行，不經呼叫者的共用 tracer，保有 f8-offload 的隔離收益，同時去掉：daemon 取件、新 proot 啟動、外部命令鏈、輪詢。
- 這與 R02 的 Python zygote 是**同一機制**：Python zygote 是它的特例（server 內預載 import 再 fork，不 exec）；§1.2 的五個缺陷（env、argv、hash seed、併發、斷線）在此全部適用，且 bash 版因為 `exec` 新 bash，env／argv 自然重建、hash seed 不存在，反而**比 Python zygote 簡單**。
- 成本模型（推導）：`T_call = T_connect_and_exec_client + T_fork_exec + T_run`，client 一次 exec（≈ P1 下 1 個 execve＋3–5 stop）≈ 數 ms；與現行 ≈200 ms 相比理論可省 ≈150–190 ms／次（若 ≈200 ms 的主體是我估的編舞＋啟動）。以每日 N 次 tool call 計：N=300 → 省 45–57 s／日；不是 CPU 瓶頸，是**每條指令的互動延遲**（Claude Code 感受到的是「延遲」）。
- **可反駁條件**：(1) 裝置時間戳分解顯示 200 ms 的主體是新 proot 的初始化而不是編舞，且暖 server 內的 fork+exec bash 仍 ≥150 ms（exec 在 PRoot 下本身就貴）→ 暖池只省一小部分；(2) 池內命令互相拖慢（K 路共用 tracer 時尾延遲 > 現行 per-command tracer）；(3) 殘留行程／孤兒（§1.2 已示範）無法可靠清理；(4) 呼叫端環境差異（bind、`-0`）造成語意錯誤。
- 分類：既有技術（fork-server、Nailgun、`multiprocessing.forkserver`）的**原創組合**（組合：f8-offload 隔離＋同核綁定＋P1 fast path）；先前技術未查證，不宣稱首創。
- 紅色對照：把 client 斷線偵測關掉，必須看到孤兒；讓呼叫端 env 不同，必須看到簽章不符而走冷路徑。
- 最小原型（雲端可做的部分，**本輪未做**）：bash+socat／或 30 行 C 的 server＋client，在上游 PRoot 下量 `T_call` vs `stubshard` 版；裝置驗證另做（§5 任務包）。回退：`F8_NO_OFFLOAD=1` 現成開關。

## 5. 本輪雲端實驗紀錄（皆 `CLOUD-x86_64-VM`）

| # | 內容 | 持鎖 | n | 檔案 |
|---|---|---|---|---|
| E8 | 路徑類 syscall 站點歸屬普查（`strace -f -k`＋`census.py`）：git status/grep、python import、node、find；紅色對照：靜態 C、Go | 否（非計時） | 各 1 | `census-results.txt`、`census-redcontrol.txt`、`census/*.t` |
| E9 | 函式層分組＋libf8fp 包裝名單（`census2.py`、`f8fp-names.txt`） | 否 | 4 | `census-by-function.txt` |
| E10 | 二進位符號：`nm -D --undefined-only` 查 `__xstat` 系 vs plain `stat` | 否 | 5 個二進位 | 本檔 §1.1(a)（原始命令輸出見終端，結果已抄寫） |
| E11 | Python zygote 語意測試（hash、argv、env、併發、斷線） | 否（功能） | 各 1–2 | `zyg2/zyg.log`；結果表在 §1.2 |
| E12 | f8-offload wrapper 成本（stub shard）p50 | **是** | 20 | `off/wrapper-cost.txt` |
| E13 | 同上，`tail -s 0.005` 變體；輸出完整性（200000 行 md5） | **是** | 20 | `off/wrapper-cost-tail5ms.txt` |
| E14 | `createObject` 同核（`taskset -c 2`）link vs rename | **是** | 6+6 交錯 | `createobject-samecore.txt` |
| E15 | stop 計數：f8-offload wrapper（539）、xtrace 時間線找 51 ms 缺口 | 否 | 1 | `off/xt.log` |

**錯誤留痕**：
1. 第一版 `census.py` 對 `strace -f` 的 `<unfinished ...>`／`<... resumed>` 行處理錯誤，git status 只計到約 1,000（實為 10,245）；修正後重跑，**表中數字都是修正版**。舊輸出已被覆蓋，修正在 `census.py`。
2. 在 `ls` 取 PRoot noheap 前我曾以 `PR_void` 當刪除記號（第一輪已記，這裡重述；E2/E3 用的是修正版）。
3. 我在 `/tmp/zyg-child.pid` 寫了一個暫存檔（為了取孤兒 pid），已刪除，並以明確 pid 4812 結束孤兒子行程；沒有使用 pkill。

**實機任務包草稿（本研究不執行）**
- **P4（f8-offload 200 ms 分解）**：複製 `f8-offload`／`f8-shard` 到實驗前綴（不動現役 `/usr/local/bin/f8-shard`、`/root/.local/bin/f8-offload`），在每一行前加 `EPOCHREALTIME` 時間戳（`BASH_XTRACEFD`），在實機量 20 次；同時記錄呼叫者 tracer 的 stop 計數（`PROOT_VERBOSE`）。判準：wrapper 側／f8-shard 側／daemon 取件／新 proot 啟動／新 bash 各占比。回退：還原複本即可。**資料先於設計**：沒有這份分解，不應動手寫暖池。
- **P5（libf8fp 覆蓋稽核）**：在裝置上對 git、Ubuntu python3.12、node、rg 各跑 `proot-fp`，以 `-v 5` 統計未被攔到的路徑類 syscall 清單（名稱層）；門檻 10%（§1.1(f)，先凍結）。
- 繼承第一輪的 P1（`sigsys-probe`）。

## 6. 保留的分歧

1. **R06 H1**：我不同意「改 libc」是 Tier-1 的方向。理由：後端不變、覆蓋缺口只是效能缺口、成本是信任根與維護。R06 可以回應「`__open64_nocancel` 那類內部呼叫會一直有新的出現」；我的立場是用稽核工具發現它們並加進 P1 的包裝（git 的 opendir 已這樣做）。分歧留給裝置 P5 的 10% 門檻判定。
2. **R02 zygote**：我認為它應併入通用 fork-server（§4），而不是 Python 專用；R02 可能認為 Python import 的 37× 值得專用路徑，這點我不反對，只是缺陷清單必須先補完。
3. **Opus O1／R03 H1（同核）**：我的結果支持它在寫端（l2s）上更有價值；但我不能判定「手機自旋無效 vs VM 自旋有效」的矛盾（R03 的任務）。
4. **H2**：同核下 link 模式雙峰（612–1315），NOISY；我主張方向（rename 較快且穩定），不主張 2.1× 這個精確數字。

## 7. 誠實界限
- 所有雲端數字是 x86_64 VM、上游 PRoot（不含 fast9+09c 補丁）；f8-offload 的裝置分解 = `null`。
- zygote 測試用的是 `proot -r /`，不是裝置 rootfs；fake_id0／binding 的語意問題是推導。
- 「Ubuntu python3.12 無 `__xstat`」是雲端 x86_64 套件結果；aarch64 套件應相同但我未下載驗證。
- 函式名稱層普查依賴 strace 的 `-k` 堆疊解析，ld.so 內的框常標成 `_dl_mcount`（解析偏差），我只用它區分模組，不用它精確定位函式。
- 先前技術未查證，不宣稱首創。
