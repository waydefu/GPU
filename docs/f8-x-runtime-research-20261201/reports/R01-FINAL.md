# R01 最終報告（第三輪）｜CA-1 派送路徑重構、CA-1N 原生 git 直通；協作 CA-3、CA-5

標記：`CLOUD-x86_64-VM`＝雲端實測（上游 PRoot `c0b2d09`，非 fast9+09c，非 ARM64）；`推導`；`假說`；`null`＝未量。原始檔都在 `$F8X/work/R01/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）。本輪沒有改 `/home/user/GPU`、`$F8X/lab/`、任何現役元件。

## 1. 摘要（最終立場）

1. **P1 之後的主導項是派送，不是 git。**200 ms 的派送是 shell 編舞（約 24 次 exec、檔案＋`tail -s 0.05 --pid` 輪詢、FIFO 取件、外部命令鏈），不是 PRoot 啟動。雲端我把整條鏈（`f8-offload`→`f8-shard`→daemon→`shard-run.sh`→新 proot）原樣搬進模擬環境量：**p50 145–151 ms**（n=20×2 次），對照 in-place 4.3 ms。
2. **CA-1：事件驅動派送（C daemon＋單次 exec 的靜態 client，stdout/stderr 以 SCM_RIGHTS 直通，client 斷線即殺行程群組）在同一環境 p50 16.8 ms，約 8.6× 更快**，功能與紅色對照 11 項中 10 項直接通過、1 項為模擬環境人為假象（§2.7）。成立的是「機制與相對排序」；裝置上能省多少是 `null`，要靠任務包 P-CA1。它同時惠及**所有**經 f8-offload 的 Bash 工具指令，不只 git。
3. **CA-1N（Claude 簿記 git 直通 Termux 原生 git）：最快（推導 ≈30–40 ms vs 現行 ≈250 ms），但前提比想像多。**雲端新證據：PRoot `-0` 寫入的 index 帶 uid 0，原生 git 讀時 **8,700 個檔全部被重新雜湊**（70.2 ms vs 19.6 ms，3.6×），反向更慘（PRoot 讀原生寫的 index：1.5 s vs 0.43 s）。`core.checkStat=minimal` 可消除（17.5 ms；反向 ≈440 ms），條件是**原生側永遠唯讀（`GIT_OPTIONAL_LOCKS=0`）**，否則會 ping-pong。
4. **CA-1 與 CA-1N 不互斥而是階層**：CA-1N 只服務「合格 repo 的唯讀 git 子命令」，其餘（含不合格 repo 的退路）走 CA-1；我建議順序 CA-1（先做，低風險、廣泛）→ CA-3（源頭消除，CA-1N 的前提）→ CA-1N（有條件、最後）。
5. 我自己的先前主張有三項被削弱或撤回（§5）：heap 模擬（降雜項）、Python zygote 泛化到暖 tracer（R02 雲端已推翻，我的 v1 想法同樣不成立）、R06 H1「改 libc」（維持否決）。

## 2. CA-1 完整規格：派送路徑重構（主筆）

### 2.1 盲點與問題定義
f8-offload 為了「每條 Claude Bash 指令用獨立 tracer」付出約 0.19–0.2 s 固定成本（`HANDOFF.md:63`、`FASTPATH-P1-LIVE-20261201.md`）；P1 把 git 本身壓到 78–84 ms 後，這 200 ms 占端到端的 ≈80%。事實表／第二輪都假設它是「PRoot 啟動」，雲端證明冷開 PRoot 只要約 5 ms（R02）。

### 2.2 現有架構的根本原因（讀 `core-src/f8-proot-fast/shard/*` 與雲端分解）
- **全程以 bash＋外部命令＋檔案＋輪詢編成**：f8-offload 約 24 次 exec（mkdir、mkfifo、tail×2、sleep、rm、env…，雲端 `off/exec.t`）、輸出經 `$D/out`、`$D/err` 檔再由 `tail -q -n +1 -s 0.05 --pid -f` 轉送（`f8-offload:60-61`）；f8-shard 另有 awk／tr／sed／date／cat、`mapfile` 讀 `/proc/$T/cmdline`、寫 7 個 job 檔、`read -t 0.02` 輪詢等待 `app.pid`、再輪詢確認 TracerPid；daemon 以 FIFO 取件後 `setsid shard-run.sh`（又一支 bash，讀 6 個檔再 `exec env -i … proot … env -i … bash -c`）。
- **這些步驟的相當部分跑在「呼叫者的共用 tracer」之下**（f8-offload、f8-shard 自己就是 tracee），每個 exec／檔案操作都是被攔截的 syscall——為了避開共用 tracer 競爭而開 shard，開 shard 的過程本身卻在共用 tracer 上做。
- 雲端分解（`wrapper-cost.txt`、`ca1-results/*`）：空殼 shard（只剩 f8-offload 編舞）p50 **96–101 ms**；完整鏈 **145–151 ms**；兩者差 ≈50 ms 是 f8-shard＋daemon＋shard-run＋新 proot＋新 bash。其中 `tail -s 0.05` 輪詢單獨約 25 ms（改 0.005 後空殼 101.5→75.9 ms）。

### 2.3 可被反駁的研究假說
**H-CA1**：把派送改成「一個 guest 內靜態 client（單次 exec）→ unix socket → Termux 側常駐 C daemon（直接 `fork`+`exec` 新 tracer，stdout/stderr fd 以 SCM_RIGHTS 直通）」，在不改變語意（輸出、exit code、環境、cwd、信號、孤兒處理）的前提下，使固定派送成本降到完整鏈的 ≤25%。
**會推翻它**：(a) 裝置時間戳分解顯示 200 ms 的主體是 Android 專屬項（app seccomp／SELinux 啟動檢查、冷 page cache 載入 proot-fp、`TermuxService`／`am` 路徑），而非編舞，使 v2 裝置端仍 ≥100 ms；(b) 任何語意差異無法修（見 2.7 的差異清單）；(c) 常駐 daemon 在 Android 被殺／被 Doze 凍結的頻率高到抵消收益（v1 同樣有 daemon，已有「`am` 後備」）；(d) 以 `ptrace`-less 快速路徑 P1 並行時出現額外競態。

### 2.4 技術性質
fork-server／fd passing／事件驅動：**既有技術**。把 f8-offload 的隔離語意（每指令獨立 tracer）與 daemon 內建新 tracer 起動合成一個 C 程式：**原創組合（先前技術未查證，不宣稱首創）**。具體實作（`f8d.c`、`f8c.c`，約 90＋45 行）：**原創實作，未驗證於裝置**。

### 2.5 理論上限與成本模型
```
T_v1 = T_wrapper_exec_chain(≈24 exec, 共用 tracer 下) + T_poll(≈25–50) + T_shard_chain(≈8 exec + 0.02 s 輪詢) + T_daemon_fifo + T_shard_run(bash) + T_newproot + T_guest_bash
T_v2 = T_client_exec(1 次、靜態、約 5–10 個 stop) + T_sock_rtt(≈0.1–0.3 ms) + T_newproot + T_exec(guest bash -c)
```
雲端：T_v1 ≈ 148 ms、T_v2 ≈ 16.8 ms、T_inplace ≈ 4.3 ms；**v2 相對 in-place 只多 12.5 ms**，這 12.5 ms 就是「新 tracer＋新 exec」的不可避免部分（上限）。裝置端把 12.5 ms 乘以 PRoot 在手機上的 exec／啟動倍率（未知）得 `null`；若裝置倍率為 5–10×，v2 約 60–125 ms 之間——**此段是推導，不是量測**。理論下限 = 一個新 tracer 的啟動成本（若改用池化，見 2.8）。

### 2.6 最小原型（已做，雲端）
- `ca1/bin/`：原樣複製的 f8-offload／f8-shard／shard-run.sh／shard-daemon.sh（僅以 `sed` 改路徑；`am` 路徑改 `/bin/false`），`ca1/gproot.sh` 以 `--rootfs=…/rt --bind=…` 模擬呼叫者 tracer（`PROOT_L2S_DIR` 設為 `rt/.l2s`，讓 f8-shard 的 rootfs 判定成立）。
- `ca1/v2/f8d.c`（daemon，`ppoll`＋阻塞 `SIGCHLD`，無輪詢）、`ca1/v2/f8c.c`（`gcc -static` client；`CLAUDE_PROJECT_DIR` 或無 tracer 或連不上 daemon 一律 `execl("/bin/bash","-c")` 退回 in-place，與現行 `here()` 同語意；daemon 回 `rc 125`（尚未啟動任何東西）時亦退回）。
- 設計重點：daemon 位於所有 proot 之外，**自己讀 `/proc/<T>/{cmdline,environ}`**（呼叫者 tracer 的 argv／env），因此 client 不必在共用 tracer 下做這些讀取；子指令 `setsid`，stdin=/dev/null，stdout／stderr 直接 dup 自 client 傳來的 fd；等待用「子行程結束（SIGCHLD）或 client 斷線（`POLLRDHUP`）」兩事件；斷線則 `kill(-pgid,SIGTERM)`。

### 2.7 正向／負向（紅）／差異測試（雲端，功能測試未持鎖；計時持鎖）
`ca1/v2-tests.sh`→`ca1-results/v2-tests.out`：
| 項目 | 結果 |
|---|---|
| exit code 0／7／127、`kill -9 $$`→137 | PASS ×4 |
| 300,000 行 stdout＋stderr 合流輸出的 md5 與 in-place 相同（順序保持） | PASS |
| env 傳遞（`FOO=bar`）、cwd（`/opt/node22/bin`、`/root`） | PASS（一個 cwd 案例在模擬環境因 `/lib`→`usr/lib` 合併連結而顯示 `/lib`，是模擬的 rootfs 假象，改用其他目錄 PASS） |
| 子指令 `TracerPid>0` 且 ≠ 呼叫者 tracer（確實在獨立 tracer） | PASS |
| **紅色對照**：client 被 `SIGKILL` → 子行程（`sleep 30`）被清除（無孤兒） | PASS（R02 的 zygote 在同一情境留下孤兒；此處不會） |
| **紅色對照**：daemon 不存在 → in-place 執行 | PASS |
| 4 路並行 `sleep 1` | 1020 ms（沒有序列化；R02 zygote 原型 2212 ms） |
| stdin | `/dev/null`（與現行相同） |
**差異（已知、需決策）**：(i) 現行 f8-offload 刻意「讓背景工作不持有呼叫者 stdout／stderr」，v2 直通 fd，與 **in-place** 語意一致（背景工作會讓管道持續開著），較貼近原始行為但**與 v1 不同**，需確認 Claude Code 對此的假設；(ii) 現行對 TERM／INT／HUP 的轉送在 v2 由「client 結束＝socket 關閉」取代，需補「client 收到 TERM 時主動關 socket」的測試；(iii) `F8_NO_OFFLOAD`、`CLAUDE_PROJECT_DIR` 已保留；(iv) v1 的「claim 避免雙重啟動」在 v2 由單一 owner（daemon fork）取代，但 daemon 當掉的退路語意要重新證明「不會執行兩次」（`rc 125` 只在尚未 `pid` 前才退回，已在碼內實作）。

### 2.8 計時結果（`CLOUD-x86_64-VM`，持 `.bench.lock`，腳本內 `EPOCHREALTIME` 量測，n=20）
| 路徑 | min | p50 | p90 | max（ms） | 檔 |
|---|---|---|---|---|---|
| in-place `bash -c true`（對照） | 3.7 | **4.3** | 4.6 | 4.9 | `ca1-results/inplace.txt` |
| 現行完整鏈（f8-offload→f8-shard→daemon→shard-run→新 proot） | 134.0 | **151.0** | 207.8 | 241.6 | `baseline-chain.txt` |
| 同上，稍後重跑 | 132.1 | **145.3** | 150.7 | 164.0 | `baseline-chain2.txt` |
| 現行，shard 換成空殼（僅編舞） | 88.8 | **96.2** | 102.6 | 104.0 | `stub-chain.txt` |
| **v2（f8c→f8d→新 tracer）** | 15.1 | **16.8** | 18.1 | 19.9 | `v2-chain.txt` |
**相對排序**：v2 ≪ 空殼現行 < 完整現行。注意：雲端是 x86、上游 PRoot，f8-shard 的 `am` 後備路徑被關掉（daemon 已在線），所以雲端基準 **低估**裝置上的現行成本（裝置 ≈200 ms）。常駐池（2.9）在此尚未量。

### 2.9 擴充選項（本輪不做原型，列為條件式）
- **暖 shard 池**（R02 雲端已證明「暖 exec-server」對 git 類 exec 負載零增益，我同意）：我撤回 round 2 的 H4「暖池是主要手段」。v2 已把 shard 開啟壓到 12.5 ms（x86），池化的剩餘空間最多 ≈12 ms，**不值得**增加隔離風險。池化只在裝置上量到 T_newproot ≥50 ms 時重議。
- **條件式同核（CA-4）**：daemon 在 `fork` 後 `sched_setaffinity` 一行即可掛上；不屬 CA-1 的必要條件。

### 2.10 相容性、失敗條件、回退與淘汰
- 相容性：guest client 必須是 aarch64 靜態執行檔（可用 `aarch64-linux-gnu-gcc -static` 交叉建置，或在 rootfs 內建置）；daemon 在 Termux 側以 clang 建置。需新增部署物（不改現役）。
- 安全：socket 置於私有目錄，`SO_PEERCRED` 驗 uid；daemon 只接受 `/proc/<T>/exe` 為允許清單內 proot（與 f8-shard 現行對 `F8_SHARD_PROOT` 的路徑限制同等）；原型尚未做這兩項。
- 失敗條件：見 H-CA1 (a)–(d)。
- 回退：`F8_NO_OFFLOAD=1`（現成）；client 連不上 daemon → v1 鏈 → in-place，三層退路。
- 淘汰：裝置上 v2 對現行的 p50 改善 <2×，或出現任何語意差異無法接受。

## 3. CA-1N 完整規格：Claude 簿記 git 直通 Termux 原生 git（Opus 指定的競爭選項）

### 3.1 為何先前沒被採用？哪些前提現在變了？
先前沒採用的原因（已查證來源）：
1. **Hybrid 2.0 凍結範圍排除它**：`HYBRID2-STANDALONE-ENGINEERING-20261129.md:26` 明寫「沒有 `git_ro`、regex、遠端、任意命令、auto-start、hook」；Stage 7.6 的 `git_ro`（F13）只是研究／預備。**所謂「現有 Hybrid 2.0 daemon 的 `git_ro`」未部署**。
2. **F13／`.l2s`**：PRoot 寫出的 loose object 是 symlink 兩跳形狀（F13 freeze），原生 git 讀到會判 bad sha1（R05 雲端：`git fsck` 失敗）。F13 的做法是在原生側加「只接受精確兩跳 l2s 形狀」的特例，複雜度高。
3. **index stat 不一致沒人量過**（本輪第一次量）。
4. 方向上整個專案把力氣放在「讓 PRoot 內的 git 變快」（P1），沒有重新問「這個 git 為什麼要在 PRoot 內」。

現在變了的前提：
- **CA-3**（`core.createObject=rename`）使**新**物件不再產生 `.l2s`；既有 repo 需遷移（R05 設計）。遷移完成後 F13 的兩跳特例只需「拒絕未遷移 repo」而不是「支援」，複雜度退場。
- 本輪量到 index 不一致的**大小與解法**（下）。
- P1 已有 f8-git 的子命令白名單（`status|diff|ls-files|log|grep|blame|ls-tree|rev-list|show`，`core-src/f8-proot-fast/shard/f8-git`），分流點已存在。

### 3.2 (1) `.l2s`／F13：CA-3＋遷移能否移除？
**部分**。`createObject=rename` 讓新增 object 不再是 symlink（雲端：500 檔 add 後 `.l2s` 0 個 vs 404 個）；但 **pack 檔與既有 loose object 仍可能是 `.l2s`**（歷史 repo、`git gc` 前後）。必要條件：CA-1N 的 repo 合格閘必須**逐 repo 掃描 `.git/objects` 無 symlink（`find -type l` 為空）**，不合格就退回 CA-1。對「合格」的定義是靜態可驗的，因此 F13 可從「支援兩跳形狀」降為「偵測並拒絕」；F14／F15（路徑解析、link 偵測）仍要保留給 daemon 讀取路徑時使用（R05 結論，我同意）。

### 3.3 (2) 假 uid／stat 與原生真 uid：量測（`CLOUD-x86_64-VM`）
實驗（`n1/`，持鎖；repo＝實驗室 8,700 檔合成 repo 的副本，由 uid 1000 擁有；以 `setpriv` 降權，使「PRoot `-0` 的 fake uid 0」與「真實 uid 1000」真的不同）：
| 情境 | 結果 |
|---|---|
| PRoot `-0` 內 `update-index --really-refresh` 之後，`git ls-files --debug` | index 內 **`uid: 0 gid: 0`**（真實檔案擁有者是 1000） |
| 原生寫入的 index → 原生 `git status`：.c 檔被開啟次數（strace -f openat） | **0**；openat 總數 840；p50 **19.6 ms**（n=8） |
| PRoot-0 寫入的 index → 原生 `git status`（`core.checkStat=default`） | **8,700 個 .c 全部被重新開啟雜湊**；openat 10,125；p50 **70.2 ms**（3.6×） |
| 同上，`-c core.checkStat=minimal` | .c 開啟 **0**；p50 **17.5 ms** |
| **反向**：原生寫入的 index → PRoot-0 內 git status | 5 次 **1491–1593 ms**；PRoot 寫的 index 為 398–478 ms（**3.5×**，等於 ping-pong 風險） |
| 反向 + `checkStat=minimal` | 403–478 ms（p50 約 442），與 PRoot 自寫相同 |
檔：`n1/ca1n-index-timing.txt`、`n1/ca1n-reverse.txt`、`n1/cnt.sh`、`n1/tm.sh`。反向的 strace 計數不可用（strace 無法追蹤已被 proot 追蹤的子行程），反向只有計時；標 `INVALID（計數）／有效（計時）`。
**結論**：不一致真實且代價高；`core.checkStat=minimal` 兩個方向都消除。**風險**：minimal 只比 mtime 與 size，忽略 ctime／ino／uid／gid／dev；以 `touch -r`／`rsync -t` 還原 mtime 且大小不變的修改會被誤判為乾淨（git 的 racy 保護只涵蓋 mtime≥index 時間的情形）。
**我的設計約束**：(a) `-c core.checkStat=minimal` 以**單次呼叫的 `-c`** 傳入，**不寫入 repo config**，以免影響使用者在 guest 內的 git；(b) 原生側一律 **`GIT_OPTIONAL_LOCKS=0`（不寫 index）**，否則原生寫回帶真實 uid 的 index 會讓 PRoot 內的 git 付 3.5×；(c) 因此 Claude 那條 `GIT_OPTIONAL_LOCKS=1` 的 status（會寫回 index、推進 fsmonitor token）**不能走 CA-1N**，退回 CA-1／P1。

### 3.4 (2b) `safe.directory`
repo 擁有者在裝置上是 app uid（10365）；Termux 原生 git 與 PRoot guest 都以該 uid 執行（guest 看到的 0 是 fake_id0），擁有者檢查通過。雲端紅色對照：不同 uid 讀 uid 1000 的 repo 會得到 `detected dubious ownership`（`git -C repo status` 以 1001 與 root 皆如此），所以檢查本身有效；**裝置是否因 SELinux／uid 映射而不同：`null`**，需實機。

### 3.5 (3) 輸出路徑語意
相對路徑輸出（`status --porcelain`、`ls-files`、`diff --name-only`）在 guest／host 一致。**會洩漏 host 路徑的**：`rev-parse --show-toplevel`、`--git-dir`、`worktree list`、錯誤訊息、`diff --no-index`、`.git` 為 gitfile 且記絕對 guest 路徑（worktree／submodule 的 `gitdir:`）→ 原生側會以宿主根解析而讀錯位置。對策：(i) 子命令白名單排除這些；(ii) repo 合格閘排除 `.git` 為檔案者（F13 本就限 non-worktree）；(iii) 對 stdout／stderr 做 host→guest 前綴改寫僅作防呆，不作為正確性依據。cwd 映射 `guest cwd → rootfs + cwd`，路徑中若含 guest 內的絕對 symlink 仍會被宿主解析成不同位置——git 對 work tree 內 symlink 不跟隨，風險限於 repo 根本身的路徑組件，合格閘需 `realpath` 比對。

### 3.6 (4) hook／textconv／gpg 等子程序的安全面
- 原生 `git status` 不跑 hook，但**會**執行：`core.fsmonitor`（hook 命令）、`filter.<name>.clean`（當檔案需重算雜湊時，且 `.gitattributes` 指向該 filter）、`diff` 路徑的 `diff.external`／`textconv`、`core.pager`、`core.sshCommand`、`credential.helper`、`include.path`／`includeIf`、`gpg.program`（log --show-signature）。這些由 **repo 內可被寫入的 `.git/config` 與 `.gitattributes` 控制**，而 repo 內容可來自 Agent 處理的第三方程式碼。
- 與 PRoot 內相比：PRoot 不是安全邊界（同 uid、同 app 資料目錄），所以「宿主執行」本身不是新權限等級；**新的是環境不同**——原生側帶 Termux 的 PATH／環境與 `~/.gitconfig`，可碰 Termux 私有檔案。R06 第一輪對原生 git daemon 會在宿主執行 hooks 的警告成立。
- 防護（必須全部成立才合格）：白名單子命令；每次呼叫固定 `-c core.fsmonitor=false -c core.hooksPath=/dev/null -c core.pager=cat -c core.sshCommand=false -c diff.external= -c protocol.allow=never --no-textconv --no-ext-diff`，`GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null`、清除環境至最小集；repo 合格閘**拒絕** `.git/config` 含 `fsmonitor|filter\.|diff\..*(external|textconv|command)|sshcommand|hookspath|alias|include|credential|gpg|uploadpack|receivepack|pager` 之任一鍵，且 `.gitattributes`（全樹）不含 `filter=`／`diff=`；有任一命中 → 退回 CA-1。這些檢查是雲端可寫可測的靜態檢查，本輪**未實作**。
- 結論：安全面可管理但**需要 allowlist＋拒絕清單，維護成本中高**。

### 3.7 (5) 與 CA-1 的成本比較（推導，裝置值以既有紀錄為準）
| 路徑 | 端到端 git status（8.7k 檔 repo） | 依據 |
|---|---|---|
| 現行 P1（含派送） | ≈250 ms（252–309） | `FASTPATH-P1-LIVE` |
| P1 + CA-1（派送降到 ≈？） | 78–84 ms + v2 派送（裝置 `null`；雲端相對現行 1/8.6）→ 約 100–140 ms（推導，最樂觀 ≈95） | 雲端比例＋裝置 git 本體 |
| CA-1N（原生 git，唯讀、checkStat=minimal） | **≈26.8 ms（Step 0）＋socket 往返＋白名單檢查 ≈ 30–40 ms**（推導） | `PTRACE-HOTPATH-STEP0`；雲端 17.5 ms 是 x86 |
| 備註 | CA-1N 只服務**合格 repo 的白名單唯讀子命令**；CA-1 服務**所有** Bash 工具指令 | — |
所以 CA-1N 對 git 的單次延遲遠勝 CA-1（約 3×），但**覆蓋面小、維護成本高、需要 CA-3 做前提**；CA-1 對所有指令都有效。

### 3.8 十項（簡）
1 盲點：簿記 git 為何還在 PRoot 內；2 根因：PRoot 寫的 index／object 與原生不相容＋安全與維護顧慮；3 假說：合格 repo 的白名單唯讀 git 走原生，端到端 ≤50 ms 且輸出與 PRoot 版逐位元相同；**可反駁**：任一白名單子命令輸出差異、index 往返（3.3）在裝置上仍觸發重算、合格閘誤放、原生 git 版本差異造成 porcelain 差異；4 性質：既有技術組合（f8-git 路由＋原生 git），**原創組合（未查證先前技術）**，index 相容分析為**原創量測**；5 上限與成本模型見 3.7；6 最小原型：f8-git 白名單分流＋合格閘腳本（本輪未做）；7 測試：與 PRoot 版輸出 SHA 比對（正向）、塞入 `core.fsmonitor=…` 的 repo 必須被拒（紅）、含 `.l2s` 物件的 repo 必須被拒（紅）、worktree 必須被拒（紅）；8 相容性／失敗：見 3.2–3.6；9 方法：`n1/tm.sh`、`n1/cnt.sh`（雲端）＋ P-CA1N（裝置）；10 回退：f8-git 單一旗標（類似現行 `disabled` 檔）關掉即退回 P1。

## 4. 協作：CA-3（源頭消除）與 CA-5（覆蓋演進）

**CA-3（R05 主筆）**：我提供的證據：500 檔 add＋commit，PRoot `-l`，link 模式 1058–1207 ms vs rename 664–702 ms（跨核，n=6 交錯）；同核（`taskset -c 2`）rename 276–396 ms vs link 612–1315 ms（雙峰，NOISY，約 2.1×）；原生紅色對照 114–141 vs 118–166（無差異）。`git fsck` 在 link 模式下原生報 bad sha1 為 R05 結果，我未重複。**我與 R05 的分歧**：R05 主張 F13 可退場；我主張只能「降級為偵測拒絕」，因為歷史 repo 與 pack 邊界案例無法由 `createObject` 設定消除（3.2）。另補一條新約束：CA-3 的 `createObject=rename` 讓 CA-1N 合格閘成為可驗證的靜態條件，這是 CA-3 對 CA-1N 的主要價值。
**CA-5（R06 主筆）**：我的覆蓋普查證據（§1.1 round 2；`census-results.txt`、`census-redcontrol.txt`、`census-by-function.txt`）：5 個動態 glibc 工作負載的路徑類 syscall 全部發自 libc／ld.so（0 在其外；靜態 C 與 Go 紅色對照會變紅），名稱層缺口為 `__xstat64`（python3.13 非發行版 491/714）、`__open64_nocancel`（git 585/10245，P1 以重做 `opendir` 繞過）、`getcwd`／`readlink`（無包裝）。**我主張**：階段 1＝補 `__xstat` 系與 `getcwd`／`readlink`／`faccessat` 包裝＋覆蓋稽核 CI；階段 2＝依 Tier Router 分流；階段 3＝libc 站點分派，**淘汰條件**：階段 1 完成後裝置上核心工作負載未覆蓋比例仍 >10% 才啟動階段 3；若 CA-1N 對 git 成立，P1 的覆蓋缺口對簿記 git 本就不重要，CA-5 的價值轉向 P2／P3（Electron／Claude）。

## 5. 實機任務包

### P-CA1　派送分解與 v2 驗證（需授權：Termux 側建置與執行實驗前綴；**不改現役**）
- **目的**：量裝置上 ≈200 ms 的真實分解；驗證 v2 是否 ≥2× 改善。
- **指令**：(a) 在實驗前綴複製 `f8-offload`／`f8-shard`／`shard-run.sh`／`shard-daemon.sh`，每段前後加 `EPOCHREALTIME` 時間戳（`BASH_XTRACEFD` 寫檔）；n=20，分「daemon 熱」與「daemon 冷（走 `am`）」兩組；(b) 以 `clang` 建 `f8d`（Termux）與靜態 `f8c`（aarch64 glibc，guest 內執行）；n=20 交錯 ABBA 與現行鏈。
- **控制**：同一 repo、同一 `true` 與 `git status`；平衡電源模式；兩次之間冷卻；不動 `out8/`、`shard2/`、`/usr/local/bin/f8-shard`、`/root/.local/bin/f8-offload`、`f8-git`。
- **先凍結判準**：v2 p50 ≤ 現行 p50 的 50% → GO；50–80% → 小；>80% → 淘汰 CA-1，改查 Android 專屬項。分解必須報告：wrapper 側／f8-shard 側／daemon 取件／新 proot 啟動／新 bash，五段皆需有值，缺任一段 → INVALID。
- **失敗條件**：daemon 被 Android 殺掉率 >1%（以 100 次呼叫計）；輸出／exit code 與現行不同。
- **回退**：刪實驗前綴；現役未動。

### P-CA1N　index 往返與原生 git 直通（需授權：唯讀；在複製的 repo 上執行）
- **目的**：驗證 fake uid 造成的重算、checkStat=minimal 效果、safe.directory、輸出等價。
- **指令**：複製一份 8.7k 檔 repo（含與不含 `.l2s` 兩份）；PRoot 內 `git update-index --really-refresh` 後以 Termux 原生 git `GIT_OPTIONAL_LOCKS=0 git -c core.checkStat=minimal status --porcelain=v2` 量時間與 openat 次數（`strace` 不可用於 tracee，改以 `GIT_TRACE2_PERF` 計 read-object）；反向亦測。
- **先凍結判準**：原生側 p50 ≤ 60 ms 且 openat on tracked files = 0 → 成立；輸出與 PRoot 版 SHA 相同 → 成立；任一不成立 → 淘汰 CA-1N。
- **回退**：丟棄複本。

## 6. 對各候選的評分（見 `matrix.json`）與最不同意的一點
排序（我的總評，考慮證據強度、風險與收益）：**CA-1 > CA-3 > CA-1N ≈ CA-2 > CA-5（階段 1）> CA-4 > CA-7 > CA-8 > CA-6**。
- 最強證據：CA-1（雲端完整鏈對照，紅色對照齊備）、CA-3（原生對照、同核復測）。最弱：CA-6／CA-8（無量測）、CA-1N 的裝置面（`null`）。
- **最不同意的一點**：Opus 補充把 CA-1N 當作 CA-1 的對手。我認為它們是**階層**：CA-1N 的速度最高，但覆蓋與維護成本讓它不能取代 CA-1；且 CA-1N 的 index 不一致問題（3.3）說明「原生直通」若沒有「原生側永遠唯讀」這條硬約束，會把問題從慢變成錯（ping-pong 3.5×），而這條約束同時使 Claude 那條 `GIT_OPTIONAL_LOCKS=1` 的 status 無法受益。另外我不同意 CA-2（NCL）把「refresher 寫 `.git/index`」當可談項：若 CA-1N 與 NCL 並存，兩者對 index 寫入的規則會互相打架，必須在同一條「誰可以寫 index」的規則下裁決。

## 7. 三輪中被推翻或自己撤回的主張
1. **R1 H1（移除 heap 模擬為候選）**：同核分母下約 0.1%，降為雜項（R2）。
2. **R2 H4（暖 shard 池為 f8-offload 主要手段）**：撤回。R02 雲端證明暖 exec-server 對 git 類負載無增益；我的 v2 顯示 shard 開啟已只剩 12.5 ms，池化空間不足。
3. **R1 對「原生 glibc 被殺 syscall」的推論（PRoot 改寫的 syscall）**：仍是假說，未驗證；不再視為決定性。
4. **R2 對 R06 H1 的「後端相同」判斷**：維持；但承認 R06 在「廠商預編二進位引用 `__xstat`」的補充使覆蓋缺口比我估的更重要（對 P2／P3），已在 CA-5 協作中納入。
5. **R2 對 Python zygote 的缺陷清單**：維持（5 項已驗證）；R02 已自行降級。
6. **新**：第一輪我把 f8-offload 的 200 ms 歸因為「stop 成本」，雲端顯示主體是編舞與輪詢（等待），不是 stop 單價。

**工具錯誤留痕**：(1) 第一版 `strace -k` 普查解析器漏處理 `<unfinished>`（已修，round 2 已記）；(2) 第一版 noheap 把 filter 條目改成終止符（已修，round 1 已記）；(3) 第一次 `setpriv` 實驗因 `/tmp/claude-0` 對 uid 1000 不可穿越而失敗，改把測試物放 `/tmp/r01-n1/`（world-traversable，內容為可丟棄複本；我未改上層目錄權限）；(4) 反向 index 測試最初用 `strace -f` 計數，得到 0 次開啟，經判斷是 strace 無法追蹤 proot 的 tracee（巢狀 ptrace 限制），該計數作廢，改用計時；(5) 我曾用 `pkill -f` 針對一個不存在的 daemon 字串（無作用），之後都用明確 pid（`kill $(pgrep -f …)` 精確到我自己的 socket 路徑）。

## 8. 誠實界限
- 所有計時是 x86_64 VM＋上游 PRoot；**裝置分解 `null`**，v2 在裝置上的改善倍率未知；`am` 後備路徑（雲端關閉）可能讓裝置的 v1 更慢，也可能讓 v2 的相對優勢更大，我無法判斷方向。
- 模擬環境的 rootfs（`--rootfs=… --bind=…`）不是裝置 rootfs；`f8-shard` 的 rootfs 判定被我以 `PROOT_L2S_DIR` 騙過。
- CA-1N 的 index 實驗只涵蓋 `uid/gid`（setpriv 製造）；`ino`、`dev`、`ctime` 在裝置 PRoot 下是否也不同（bind、f2fs）未量，`checkStat=minimal` 同時覆蓋這些，但我沒有分項證明。
- Termux 原生 git 的版本與 Ubuntu 2.43 不同；`status --porcelain=v2` 輸出等價性只在同版 git 下成立。
- 沒有查證先前技術，不宣稱首創；安全分析是靜態推理，未做攻擊重現。
