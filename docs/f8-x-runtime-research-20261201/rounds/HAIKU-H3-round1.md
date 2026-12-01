# H3 報告（第三輪反證）：邊界條件、失敗模式與紅線

標記：`CLOUD-x86_64-VM`；功能重現，未計時（不需持鎖）。git 2.43.0。工作目錄：`$W/t/`。
注意：本沙箱 `/root/.gitconfig` 已設 `core.checkStat=minimal`、`core.trustctime=false`，與 R02 階段 0 建議相同（見 F-3）。

## 反證清單
| ID | 被挑戰主張 | 證據 | 嚴重度 | 建議 |
|---|---|---|---|---|
| F-1 | CA-1 v2 的清理語意「斷線即殺行程群組」足以無孤兒（R01 §2.7 紅色對照 PASS） | T1：script 以 `set -m` 獨立 pgid，內含 `setsid sleep 300`；對 pgid 送 TERM 後子行程存活（orphan）。R01 的測試只用一般子行程，未涵蓋 setsid／雙重 fork | 重大 | 清理改用 cgroup／subreaper（`PR_SET_CHILD_SUBREAPER`）或 pid 命名空間；補 setsid 與 double-fork 的紅色對照 |
| F-2 | CA-1 v2「fd 直通 stdout/stderr，語意與 in-place 一致，較貼近原始行為」 | T2：`bash -c 'sleep 3 & echo hi' \| cat` 讀取端等到 3005 ms 才 EOF。現行 f8-offload 的 INNER 把腳本 stdout 導到檔案（`>>"$D/out"`），背景工作不持有呼叫者管道，故不會此類阻塞。v2 直通後，背景工作（`cmd &`、`nohup`、dev server）會讓 Bash 工具讀端阻塞，直到背景行程結束 | 重大 | 這是相對現行的行為變更，不是「與 in-place 一致」；需決策：保留檔案中轉的背景語意，或明確定義 client 何時回傳（不等 EOF），並加此項差異測試 |
| F-3 | CA-2 階段 0「repo 本地 `core.checkstat=minimal`＋`trustctime=false`，零風險」（R02 §3） | T3（sleep 2 跨過 racy 窗後）：同大小、mtime 以 `touch -r` 還原的內容變更，strict（default＋trustctime=true）報 1 行，minimal 報 0 行（漏報）。R02 §2.5 自己寫「弱化」，§3 卻標「零風險」，自相矛盾。R01 §3.3 的約束 (a)「單次 `-c`、不寫 repo config」與 R02 的「寫 repo 本地」直接衝突 | 重大 | 不得標零風險；不得寫入使用者 repo config；若採用，限 `-c` 單次且只給 CA-1N 白名單 |
| F-4 | CA-1N「原生側 `GIT_OPTIONAL_LOCKS=0` 守唯讀」 | 本沙箱全域 config 已是 minimal＋trustctime=false，所以 `git status` 在此環境已套用弱化比對；原生 git 與 PRoot 內 git 的設定來源若不同，同一 repo 的結果會不同。R01 §3.6 的 `-c` 清單未涵蓋 `.git/info/attributes`、`core.attributesFile`、`GIT_CONFIG_COUNT/KEY_n` 環境注入（未實測；屬靜態推論） | 重大（待實測） | 合格閘需：清除 `GIT_CONFIG_*`、`GIT_DIR`、`GIT_INDEX_FILE` 等環境變數；`.git/info/attributes` 與 `core.attributesFile` 納入拒絕條件 |
| F-5 | CA-2「影子 index 下 split index 未測」 | T4：split index 後以影子 index（不同目錄）執行 `git status` 正常（`A b`、`?? shadow/`），sharedindex 由 gitdir 解析。未重現失敗 | 輕微（負面結果） | 記為「未重現」；仍需 sparse index、多寫入者 |
| F-6 | DP-01 任務包「CPU>85°C 即停」（README 紅線） | `dp01-run.sh` 的 `gate()` 只檢查 MemAvailable，沒有溫度與電池檢查；README 聲稱有 | 重大 | 補溫度／電池 gate，寫入 FREEZE.md 再跑；否則不得執行 |
| F-7 | DP-01 `native-control` 以 `-c safe.directory='*'` 對使用者真實 repo（`waydefu-GPU`）跑 `status` | 放寬了 git 擁有者檢查（紅線 §7「不為效能放寬安全限制」）；且 `status` 會寫該 repo 的 index（未設 `GIT_OPTIONAL_LOCKS=0`），與唯讀控制不符 | 重大 | 移除 safe.directory 萬用字元；控制組加 `GIT_OPTIONAL_LOCKS=0`，或改在副本 repo 上跑 |
| F-8 | DP-01 `dp01-gen-runner.py` 產生的 `run-copy.sh` | 逐字寫入現役 tracer 的全部環境變數（僅排除 3 個前綴），可能含 API token；且 `<job>/` 下檔案會被 hash 與收錄；README 規定 evidence 只推判決依據 | 重大 | 改 env 白名單；`run-copy.sh` 權限 600；不進 evidence |
| F-9 | DP-01 在 cpu6–7（prime）上以 spinner 與 PRoot tracer 佔核 | 日常 Stable `:1` 與 Termux:X11 可能在同一批核上運行；紅線只禁碰 `:1`，但未禁止干擾其資源 | 輕微 | 實機前須確認 Stable 已停或記錄其互動狀態；本身不碰 `:1` |
| F-10 | CA-3 `l2s-migrate.py` 單向遷移 | R05 寫明「無並行寫入保護」「f2fs 斷電原子性未測」。本輪未重現（未斷電） | 重大（未驗） | 遷移前確認無 git 行程（含 Claude Desktop 子程序）；`fsync` 後再 rename；先備份 |
| F-11 | CA-5 丟棄 `ver` 參數轉發 `__xstat` | 只在 x86_64 測；aarch64 的 `_STAT_VER_LINUX` 與 x86_64 不同，非 Linux 的 ver 值應回 EINVAL，轉發後會被吞掉。未實測 | 輕微 | 轉發前檢查 `ver == _STAT_VER_LINUX`，否則回 EINVAL |
| F-12 | R02 `git add` 靜默丟失（紅色對照 2） | 已由 R02 證實；本輪未重做 | — | 同意，白名單必要 |

## 確認成立的主張（核對方式）
- R02 影子 index 的檔尾 20 位元組同步判準：是 git 對整檔內容的 SHA-1 trailer（index v2/v3/v4 皆然），比對方式合理（R02 原文，未重跑）。
- R01 CA-1 的「rc 125 只在未 pid 前退回」與 f8-offload 現行 `started` claim 邏輯一致（讀 `core-src/f8-proot-fast/shard/f8-offload` 第 49–52、76–82 行）。
- R05 遷移器的 dry-run／形狀拒絕（紅色對照）：採信 R05 原文，未重跑。

## 無法判定（需手機）
- Android seccomp 對 `membarrier`、setsid、subreaper 的允許情況。
- 裝置上背景工作與 Bash 工具的 EOF 行為（F-2 需對照現行 Claude Code 的輸出捕獲方式）。
- FastRPC、KGSL、AVF 可用性（R05／R06 的探針）。

## 紅線檢查
- 無 Stable `:1` 相關操作；無 broad kill（T1 僅 kill 自己的 pgid 與明確 pid）。
- 本研究未改 `/home/user/GPU`、`$F8X/lab/`、他人工作目錄。
- 工具留痕：(a) 第一次 T1 對 `$$` 的 pgid 送 TERM，殺掉自己的 shell（exit 144），已改寫為獨立 pgid；(b) T3 第一次因 racy 窗（同秒）未重現，改 sleep 2 後才重現；(c) 第一次 T3 誤以為 default，實為全域 config 的 minimal＋trustctime=false，已以 `-c core.trustctime=true` 重做。
- 未閱讀 `OPUS-CHIEF-REPORT.md` 草稿（coordinator 通知；本報告未涵蓋其內容）。R04 第三輪 final（已存在）只讀了 CA-7 段落與 matrix。

## 評分總結（給 Fable）
- 最需先修的三項：F-2（背景語意）、F-3（minimal 不是零風險）、F-6／F-7／F-8（DP 包的 gate、safe.directory、secret 落盤）。
- 無致命反證推翻 CA-3 的核心機制；CA-1 的清理語意需改寫後才能宣稱無孤兒。
