# D1 部署設計：`f8-offload` 改走 `f8c5`＋`f8d7`（2026-12-02，手機本機 Opus）

> **這是設計，不是授權，也沒有部署。** 依 [`15-HANDOFF-PHONE-20261202.md`](15-HANDOFF-PHONE-20261202.md) 步驟 4：先寫設計，請使用者對殘餘風險表態，再**另外**授權部署。下文的 P0、P1 各自需要一次授權。現役紅線照舊（`AGENTS.md`、`HANDOFF.md`、`mem:global/f8-workstation`）。
>
> 修訂：初稿經 opus 獨立審查（唯讀）找到 4 個 major、7 個 minor；修正版經 fable 最終審查判 **READY_FOR_P0**，另提 2 個 major、3 個 minor。全部處理，見 §12。

## 1. 目的

Claude 的每個 Bash 指令目前走 v1：`f8-offload` → `f8-shard` → `shard-daemon.sh` → `shard-run.sh` → 新 tracer。D1 改成：`f8-offload` → `f8c5`（guest 內的小 client）→ Termux 原生 daemon `f8d7` → 新 tracer。要省的是 v1 的 shell 編排與輪詢，以及這些編排在「介面 tracer」（Claude 本身所在的 tracer）上造成的 ptrace 停頓。

**設計原則：D1 任何「沒有成功交給 daemon」的情況，都退回今天的 v1。** D1 只會比現在快，不會在新的情況下把指令放到介面 tracer 上原地執行。

## 2. 依據（都已在手機驗證）

| 項目 | 結果 | 證據 |
|---|---|---|
| DP-CA1B A4（C 版 `f8d4`） | `GO`：p50 v1 240 → v2 38 ms（0.16×），介面 tracer stop 1285 → 19（0.015×），語意全過 | `evidence/session/f8-x/dp-ca1b-r2-20261201/` |
| DP-CA1B A5（Rust `f8d7`＋`f8c4`） | `GO`：p50 252 → 38.6 ms（0.153×），stop 1284.5 → 19（0.015×），22 項 G 類語意全過，daemon 死亡 0／100 | `evidence/session/f8-x/dp-ca1b-f8d7-20261202/` |
| `f8d7` 手機建置 | `build-f8d7.sh` 7／7、`cargo test` 9／9、aarch64-android 佈局逐行相同 | `evidence/session/f8-x/f8d7-device-build-20261202/` |
| `f8d7` 雲端 | G1–G6 PASS（差分 4,298 輸入零差異、fuzz、F1–F5 修正） | `evidence/session/f8-x/cloud-lab-20261202c-rust-b2/` |

DP-CA1B 量的是直接呼叫 client；部署時前面多一層 `f8-offload`（bash，原本就有），client 也從 `f8c4` 換成 `f8c5`（只改「確定沒啟動」的退路，§5），所以 P0、P1 要在部署路徑上重驗（§7）。

## 3. 架構

```
Claude Code ──CLAUDE_CODE_SHELL_PREFIX──▶ /root/.local/bin/f8-offload '<script>'      （guest，介面 tracer 下）
   │ hooks／MCP（CLAUDE_PROJECT_DIR）、F8_NO_OFFLOAD、TracerPid=0 → 原地執行（不變）
   │ D1 開啟且 f8d7 活著 → exec f8c5 '<script>'（F8C_SOCK、F8C_FALLBACK=f8-offload）
   │        ├─ 交給 f8d7（Termux 原生）：身分閘 → 依呼叫者 tracer T 的選項起新 tracer → relay stdout/stderr/rc
   │        └─ 確定沒啟動（連不上、太大、daemon 啟動前拒絕）→ exec f8-offload（F8D7_SKIP=1）→ v1
   │ D1 開啟但 f8d7 不在 → 經 shard 在背景補啟（最多每 60 s 一次，連續失敗 5 次停止）＋這一次走 v1
   └ D1 關閉 → v1（現行，完全不變）
```

## 4. 元件與路徑

| 元件 | 位置 | 來源 | 現役？ |
|---|---|---|---|
| `f8-offload`（加 D1 分支） | `/root/.local/bin/f8-offload` | 草稿 [`d1-deploy/f8-offload`](d1-deploy/f8-offload)，差異 [`f8-offload.d1.diff`](d1-deploy/f8-offload.d1.diff)（只新增 31 行，v1 本體不變） | **是**（紅線檔，P1 才換） |
| `f8c5` | `/root/.local/bin/f8c5`（新檔） | [`device-packs/ca1/f8c5.c`](device-packs/ca1/f8c5.c)＝`f8c4` 加 `F8C_FALLBACK`，並且不轉送 `F8C_*` 環境變數（[`f8c4-to-f8c5.diff`](device-packs/ca1/f8c4-to-f8c5.diff)）；guest 內 `gcc -O2 -static` | 新增 |
| `f8d7` | `~/build/f8d7/bin/f8d7`（Termux home，新目錄） | 步驟 1 建好的那支：sha256 `acd21d1e…3bf2a`，允許清單＝現役 `out8/bin/proot-fast8` | 新增 |
| 啟動腳本 | `~/build/f8d7/f8d7-start.sh` | 草稿 [`d1-deploy/f8d7-start.sh`](d1-deploy/f8d7-start.sh) | 新增 |
| 執行期檔案 | `$PREFIX/var/run/f8d7/`（0700）：`f8d7.sock`、`f8d7.pid`（`pid starttime`）、`f8d7.log`、`start.log`、`start.lock`、`start.rc`、`start.failcount` | 啟動腳本建立 | 新增 |
| 開關與紀錄 | guest `/root/.config/f8d7/`：`enabled`（開）、`disabled`（強制關）、`start.stamp`、`fallback.log`（每次退回 v1 記一行時間） | 沿用 f8fp 的開關慣例 | 新增 |

`f8-shard`、`shard-daemon.sh`、`shard-run.sh`、`out8/`、`f8-git` 都**不改**；v1 永遠留著當退路。

## 5. `f8-offload` 與 `f8c5` 的變更

在現有的「原地執行」判斷（`CLAUDE_PROJECT_DIR`、`F8_NO_OFFLOAD`、`TracerPid`）**之後**、v1 之前，加一段（D1 開啟時約多 4–6 次路徑類 syscall，全部是 bash 內建，不 exec）：

| 狀態 | 行為 |
|---|---|
| 沒有 `enabled`，或有 `disabled` | v1（與現在完全相同） |
| 開啟，且 pidfile 的 pid 存在、`comm`＝`f8d7`、不是殭屍、starttime 相符、socket 與 client 都在 | `exec f8c5` |
| `f8c5` 確定沒啟動（連不上 socket、請求超過約 36 KB（`f8d7` 只做一次 `recvmsg`，帶 SCM_RIGHTS 時第一次最多收 36,480 位元組；手機目前環境約 7.8 KB，所以腳本超過約 28 KB 就走 v1）、daemon 在啟動前回 `rc 125`：記憶體閘、`MAX_ACTIVE`、身分閘、fork 失敗） | `f8c5` exec `f8-offload`（`F8D7_SKIP=1`），後者記一行 `fallback.log`、清掉 `F8D7_SKIP`／`F8C_*` 後走 v1 |
| 開啟但 daemon 不在（沒啟動、死掉、手機重啟後的舊 pidfile／socket、pid 被重用、殭屍） | 這一次走 v1；若距上次補啟 ≥ 60 s（或時鐘倒退）且失敗次數 < 5，背景經 **shard** 執行 `termux-bg-run --rc-file … f8d7-start.sh` |

- **為什麼不能讓 client 原地執行**：`f8c4` 遇到上述情況會在介面 tracer 上原地執行，等於回到 2026-11-30 以前、會讓 Claude 介面卡住的狀態。其中記憶體閘與 `MAX_ACTIVE` 是 v1 沒有的拒絕條件，手機記憶體吃緊時會讓**每個**指令都原地執行（審查 M2）。`f8c5` 改成交回 `f8-offload` 走 v1，與 D1 關閉時完全相同。代價：記憶體吃緊時仍會多起一個 tracer（與今天相同）。
- **為什麼先檢查活著**：手機重啟後 `$PREFIX/var/run` 的舊 socket 檔還在；若直接交給 client，每次都要等連線失敗再退回。先檢查可以省掉這一步；就算檢查完 daemon 剛好死掉，`f8c5` 也會退回 v1。
- **補啟不在介面 tracer 上跑**：`termux-bg-run` 是 python，還要經 `am`（app_process）。改由 `f8-shard` 起，成本落在新 tracer 上；`--rc-file` 用固定路徑，不在 `~/.cache/termux-bg-run` 累積檔案（審查 M4）。`termux-bg-run` 本身失敗時（缺 `am` 環境、`am` 失敗、逾時），啟動腳本根本沒跑、不會留下 `start.rc`，這時由 `f8-offload` 的背景子殼把 `start.failcount` 加 1，「連續 5 次停止」才會生效（fable F2）。
- **離線測試**：[`d1-deploy/test-offload-d1.sh`](d1-deploy/test-offload-d1.sh)，**19／19 通過**。涵蓋上表每一列，加上時鐘倒退、連續失敗 5 次、client 不存在、殭屍、`F8D7_SKIP` 不外洩給腳本，**用真的 `f8c5`** 跑「連不上 → 交回 `f8-offload` → v1」、補啟鏈本身失敗的計數，以及 `f8c5` 不把 `F8C_*` 帶進指令環境。應紅對照：把 client 換回 `f8c4`，「交回 v1」與「不帶 `F8C_*`」兩項必須失敗（實測都失敗）。
  - 測試抓到並修掉一個缺陷：`read -r n < 檔案 2>/dev/null` 在檔案不存在時，錯誤訊息會先印出（重導向由左到右處理），漏進使用者指令的 stderr。改成 `{ …; } 2>/dev/null`。

## 6. daemon 的啟動、重啟與訊號狀態

- **誰啟動**：`f8-offload` 在 daemon 不在時自動補啟（§5），不必改 `f8desk*`，手機重啟或 daemon 死掉後會自己恢復；補啟的那一次指令走 v1。連續失敗 5 次就停止自動補啟（`start.failcount`），之後一直走 v1，直到有人處理。
- **單一實例**：`flock` `start.lock`。pidfile 對得上且 socket 在 → 直接結束；daemon 活著但 socket 不見了 → 只記錄、不起第二支（exit 5）。
- **就緒判斷**：先刪掉舊的 socket 與 pidfile（`f8d7` 只在自己啟動時 unlink，crash、TERM、重啟後一定會留下舊檔），再啟動；**`comm` 變成 `f8d7` 而且 socket 真的接受連線**才寫 pidfile。5 s 內沒就緒、或 pidfile 寫不進去（磁碟滿）→ 結束剛起的那支（construction）並記錄（審查 M1、m5）。
- **乾淨的訊號狀態**（交接 §4 最後一點）：`termux-bg-run` 的子程序阻擋 SIGPIPE／SIGINT／SIGQUIT／SIGUSR1（SigBlk `0x80001206`），背景啟動又會忽略 SIGINT／SIGQUIT；`f8d7` 只在 exec 前重設 SIGPIPE，其餘會一路傳給 guest。啟動腳本用 python 清空遮罩、把所有可捕捉的訊號設回 `SIG_DFL`、`setsid`，再 exec `f8d7`（同一個 pid），就緒後把 daemon 的 SigBlk／SigIgn 記進 `start.log`。
- **參數**：`f8d7 <sock> relay 32`（`MAX_ACTIVE`=32；`resident_ttl`=0 不限，同 DP-CA1B 與使用者 2026-12-01 的裁決）。
- **日誌**：`f8d7.log`、`start.log` 超過 1 MiB 時於下次啟動輪替一份。
- **離線測試**：[`d1-deploy/test-start-d1.sh`](d1-deploy/test-start-d1.sh) 用 C 寫的替身 daemon（名為 `f8d7`，0.5 s 後才 bind；或永不 bind），**11／11 通過**：首次啟動、重複啟動不動作、舊 socket 上重啟要等到真的能連線、活著但沒 socket、永不 bind 要被結束且計數、成功後清除計數、`--rc-file` 有寫、`start.log` 有訊號狀態、搶不到鎖時不動計數與 rc。應紅對照：把就緒判斷改回「socket 檔存在」並拿掉刪除舊檔，「舊 socket 上重啟」必須失敗（實測失敗）。
  - 注意：在 PRoot 下執行 shebang 腳本時 `comm` 是直譯器的名字，所以替身必須是編譯出來的程式。

## 7. 上線計畫與事先凍結的門檻

每個量測都配一個應紅的對照；應紅的沒紅，該量測判 INVALID。

### P0：安裝並手動驗證（**現役不變**；需要授權 1）
1. guest 內建 `f8c5`（靜態），裝到 `/root/.local/bin/f8c5`；`f8d7`（`acd21d1e…`）與啟動腳本裝到 `~/build/f8d7/`。記錄雜湊。
2. 從 Termux 原生執行 `f8d7-start.sh` 兩次：
   - 門檻：第一次起來、第二次不動作；daemon 的 `SigBlk` 只剩 bit 31（`0000000080000000`），`SigIgn` 只有 SIGPIPE（Rust 執行期自己設的）；依 pidfile 結束 daemon（construction）後再啟動成功。
   - 應紅對照：同一支 `f8d7` 不經 python 重設、直接從 `termux-bg-run` 起一次（另一個 socket），`SigBlk` 必須是 `0x80001206`。
3. 從 Claude 的 Bash 呼叫，用 `F8C_SOCK=… /root/.local/bin/f8c5 '<cmd>'` 直接走部署路徑（`f8-offload` 不變）：
   - `ca1b-semantic.sh` 的 G 類清單全部 PASS（需要一個小 adapter 指向部署路徑；adapter 在 P0 前寫好並審過）；
   - 100 次請求 daemon 死亡 0；
   - 拒絕路徑：以 `F8C_FALLBACK` 指向一個只記錄的替身，觸發 `MAX_ACTIVE`（以 `F8D7_MAX_ACTIVE=1` 起的測試 daemon），必須交回替身、而且指令只執行一次；
   - 大請求：一個約 40 KB 的腳本必須交回 `F8C_FALLBACK` 替身、只執行一次；
   - 應紅對照：`f8c5` 以 `-DF8C_TEST_BREAK_RC` 建置跑同一份清單，必須至少一項 G FAIL。
   - 限制：Bash 工具的指令跑在 shard tracer 下，所以這裡驗的呼叫端是 shard tracer。介面 tracer（Claude CLI 本身）的 exe 與 cmdline 已唯讀確認符合允許清單、沒有分開寫法的選項（審查時讀取），真正的介面路徑在 P1 第一次走到。
4. **補啟鏈**：停掉 daemon（construction）後，從 Claude 的 Bash 呼叫原樣執行 `d1-deploy/f8-offload` 裡的補啟指令（`f8-shard` → `termux-bg-run --rc-file` → `f8d7-start.sh`）。門檻：daemon 起來、`start.rc` 為 0。應紅對照：把啟動腳本路徑指到不存在的檔案，`start.failcount` 必須加 1（fable F2）。
5. Stable `:1` 與 6 個現役雜湊前後不變。

### P1：切換（**現役變更**；需要授權 2）
1. 備份 `f8-offload` 為 `f8-offload.pre-d1-YYYYMMDD`，換成 `d1-deploy/f8-offload`，建立 `/root/.config/f8d7/enabled`。
2. 計時：同一個 Bash 呼叫內，`enabled` 與 `disabled` 輪流各 30 次執行 `f8-offload '<探針>'`。探針印出自己的 `TracerPid` 與該 tracer 的父程序 `comm`。外層的 Bash 呼叫在切換後本身就走 D1，所以只看父程序 `comm` 不夠：巢狀呼叫若原地執行，探針的 tracer 就是外層 tracer，父程序同樣是 `f8d7`（fable F1）。
   - 門檻：`enabled` 的 30 次都必須「`TracerPid` ≠ 外層的 `TracerPid`，而且父程序 `comm` 是 `f8d7`」；p50 比值 ≤ **0.40**（與 DP-CA1B 同門檻，這次含 `f8-offload` 本身）。
   - 應紅對照：把 pidfile 指向一支已結束的 daemon（另一個執行期目錄）跑 5 次，探針必須**全部**判為 v1；再以 `F8_NO_OFFLOAD=1` 跑 5 次，探針必須**全部**判為原地執行（`TracerPid` 等於外層）。
   - 不過 → 建立 `disabled` 回到 v1，回報。
3. 觀察 1 天，記錄：`fallback.log` 行數（退回 v1 的次數）、`f8d7.log` 的拒絕與「handler 被訊號結束」次數、`start.log` 的重啟次數、Claude Desktop `main.log` 的 `[event-loop-stall]` 次數（與切換前一天比，只記錄）。發現重複執行、rc 錯誤或輸出遺失（使用者回報或語意抽查）→ 立刻 `disabled` 並回報。重複執行沒有自動偵測，依據是 P0 的 `exactly-once` 與拒絕路徑測試。

v1 不移除，永遠是退路。

## 8. 回退

| 層級 | 做法 | 生效 |
|---|---|---|
| 立即 | **從 Termux**：`touch $PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.config/f8d7/disabled`。daemon 正常時，也可以從 guest `touch /root/.config/f8d7/disabled`；但 daemon 卡住時，Claude 的 Bash 呼叫本身會卡在 `f8c5` 等回應，所以要用 Termux 那條 | 下一個指令起走 v1，不必重啟任何東西 |
| 停 daemon | 讀 `f8d7.pid`，核對 `comm`＝`f8d7` 與 starttime，送 TERM（construction，記錄 pid） | 立即 |
| 完全還原（依序） | ① 立即層；② 停 daemon；③ 用備份還原 `f8-offload`，核對 sha256 回到 `e0640953…`；④ 刪 `/root/.local/bin/f8c5`、`~/build/f8d7/`、`$PREFIX/var/run/f8d7/`、`/root/.config/f8d7/` | 立即 |

## 9. 與其他項目的關係

- **補丁 15（提案 A）**：允許清單比對的是路徑，不是雜湊；換版後 `out8/bin/proot-fast8` 路徑不變，`f8d7` 起新 tracer 用的就是新版。只有 tracer 改路徑時才要重建 `f8d7`。
- **chroot-ng**：`f8d7` 的身分閘以 ptrace tracer 為前提（`TracerPid`＋`/proc/<T>/exe`）。在 chroot-ng 底下 `TracerPid`＝0，`f8-offload` 在 D1 分支之前就會原地執行；若日後改用 chroot-ng，要重新設計身分與啟動介面（ADR §7.5、§7.8）。
- **與 v1 的語意差異**（DP-CA1B 的記錄項，A4／A5 相同）：rc 之後背景程序的輸出丟棄（v1 也丟）；client 被 SIGKILL 時，`setsid` 離群子程序**會**被清掉（v1 不會）；stdin 是 `/dev/null`（同 v1）。

## 10. 殘餘風險（請使用者表態）

1. **原生 daemon 的記憶體安全**：`f8d7` 是 Rust，`unsafe` 只在 `sys.rs`（系統呼叫包裝），解析與流程禁止 `unsafe`；雲端差分、fuzz、手機 7 項建置檢查都通過。剩下的風險在 `sys.rs` 與 `libc` crate（固定 `=0.2.191`、checksum 釘住）。
2. **信任邊界**：socket 只開給同一個 UID（0700 目錄）。同 UID 的程式本來就能做任何事（包括 ptrace），daemon 沒有增加權限；身分閘（`TracerPid`＋允許清單＋事後再核對）防的是誤用與 pid 重用，不是防同 UID 的惡意程式。
3. **可用性**：daemon 在、但行為錯誤時（例如重複執行、rc 錯），會影響所有 Claude 指令。DP-CA1B 的 `exactly-once`、rc 語意都通過，但樣本只有一次 attempt（30 輪＋100 次請求＋語意清單）；重複執行沒有自動偵測。對策是 P0 的拒絕路徑測試、P1 的觀察期，以及一個檔案就能回退。
4. **daemon 卡住**：已交給 daemon 的指令會一直等（client 讀回應沒有逾時；指令本來就可能跑很久，所以不能設）。回退要從 Termux 做（§8）。
5. **沒量到的**：Claude Code 真正逾時時送的訊號（DP-CA1B 以 TERM 給 client 行程群組模擬）；長時間（數天）的常駐行為；真的 `f8d7` 在手機重啟後的自動補啟（只有替身測試）；介面 tracer 作為呼叫端（P1 才第一次走到）。
6. **`f8c5` 是新 client**：與 A5 的 `f8c4` 只差退路（`here()`），交給 daemon 之後的行為相同；P0 的語意清單會在 `f8c5` 上重跑。

## 11. 需要的授權

| 授權 | 內容 | 改現役？ |
|---|---|---|
| 風險表態 | 接受 §10 | — |
| 授權 1：P0 | 安裝 `f8c5`、`f8d7`、啟動腳本到新路徑；啟動 daemon；跑 §7 P0 測試 | 否（新增檔案；`f8-offload` 不變） |
| 授權 2：P1 | 換 `f8-offload`（紅線檔）、建立 `enabled`、計時與觀察 1 天 | **是** |

## 12. 審查紀錄（opus，唯讀，2026-12-02）

| # | 等級 | 問題 | 處理 |
|---|---|---|---|
| M1 | major | 啟動腳本遇到舊 socket 會提早判定就緒（實測模擬確認），寫進錯的狀態，P0「kill 後再啟動」門檻不會失敗 | 先刪舊 socket／pidfile；就緒＝`comm` 為 `f8d7` 且 socket 接受連線；替身測試＋應紅對照 |
| M2 | major | `f8c4` 在 daemon 啟動前拒絕（記憶體閘、`MAX_ACTIVE`、身分閘…）時原地執行，D1 會在 v1 不會的情況下讓指令跑在介面 tracer | 新增 `f8c5`：確定沒啟動就交回 `f8-offload` 走 v1；端到端測試＋應紅對照 |
| M3 | major | P1 計時可能因為走了原地執行而「通過」；沒有偵測重複執行／輸出遺失的方法 | 探針逐次確認路徑＋應紅對照；`fallback.log`；文件寫明重複執行沒有自動偵測 |
| M4 | major | 補啟在介面 tracer 上跑 python＋`am`，失敗時無限重試，並在 cache 累積檔案 | 經 shard 起；連續失敗 5 次停止；`--rc-file`／`--log-file` 固定路徑 |
| m5 | minor | 幾種情況會累積多支 daemon（活著但沒 socket、pidfile 寫入失敗、逾時） | 活著沒 socket 不起第二支；寫入失敗或逾時就結束剛起的那支 |
| m6 | minor | client 不存在時指令完全不執行（rc 127） | 加 `-x` 檢查，不在就走 v1 |
| m7 | minor | stamp 在未來（時鐘倒退）會壓住補啟 | 差值 < 0 視為過期 |
| m8 | minor | 殭屍 `f8d7` 會被當成活著 | 檢查狀態欄不是 `Z` |
| m9 | minor | P0 訊號狀態門檻沒有應紅對照；P0 沒驗到介面 tracer 這個呼叫端 | 加對照；文件寫明限制 |
| m10 | minor | 回退沒寫順序、daemon 卡住時從 guest 回退會卡、`start.log` 不輪替 | §8 依序並改從 Termux；兩個 log 都輪替 |
| m11 | minor | 「只多讀 2 個小檔」不精確 | 改為 4–6 次路徑類 syscall |

**第二輪：fable 最終審查（唯讀，2026-12-02）**：判 **READY_FOR_P0**；P1 前要補 F1、F2。已在 guest 內跑過兩支測試。

| # | 等級 | 問題 | 處理 |
|---|---|---|---|
| F1 | major | P1 探針只看父程序 `comm`：外層呼叫已走 D1 時，巢狀原地執行也會被判成 D1 | 探針同時比 `TracerPid`；加 `F8_NO_OFFLOAD` 應紅對照 |
| F2 | major | 補啟鏈（shard → `termux-bg-run` → `am`）P0 沒驗到；`termux-bg-run` 自己失敗時不計數，「5 次停止」失效 | 背景子殼在沒有 `start.rc` 時計數；P0 加第 4 步驗整條鏈＋應紅對照 |
| F3 | minor | 實際請求上限約 36 KB，不是 128 KiB（實測） | 改正數字；P0 加 40 KB 腳本 |
| F4 | minor | `f8c5` 把 `F8C_SOCK`／`F8C_FALLBACK` 帶進 D1 路徑的指令環境 | 轉送時略過 `F8C_*`；加測試，舊 client 會紅 |
| F5 | minor | 搶不到鎖時 `exit 0` 會清掉計數並寫 rc 0；`--rc-file` 模式不寫 `--log-file` | 該路徑先 `trap - EXIT`；拿掉 `--log-file` 與 `start.out` |

兩輪都確認沒問題的部分：不會重複執行（`rc 125` 且沒有 `pid` 只出現在起 tracer 之前）、部分送出、fd 1／2、`F8D7_SKIP` 沒有來回跳轉、訊號、巢狀 D1 的 argv 解析。
