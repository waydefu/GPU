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
| `f8-offload`（加 D1 分支） | `/root/.local/bin/f8-offload` | 草稿 [`d1-deploy/f8-offload`](d1-deploy/f8-offload)，差異 [`f8-offload.d1.diff`](d1-deploy/f8-offload.d1.diff)（只新增 34 行，v1 本體不變） | **是**（紅線檔，P1 才換） |
| `f8c5` | `/root/.local/bin/f8c5`（新檔；P0 裝的是 v1，P1 第 0 步換成 v2：加退回原因碼） | [`device-packs/ca1/f8c5.c`](device-packs/ca1/f8c5.c)＝`f8c4` 加 `F8C_FALLBACK`，並且不轉送 `F8C_*` 環境變數（[`f8c4-to-f8c5.diff`](device-packs/ca1/f8c4-to-f8c5.diff)）；guest 內 `gcc -O2 -static` | 新增 |
| `f8d7` | `~/build/f8d7/bin/f8d7`（Termux home，新目錄） | 步驟 1 建好的那支：sha256 `acd21d1e…3bf2a`，允許清單＝現役 `out8/bin/proot-fast8` | 新增 |
| 啟動腳本 | `~/build/f8d7/f8d7-start.sh` | 草稿 [`d1-deploy/f8d7-start.sh`](d1-deploy/f8d7-start.sh) | 新增 |
| 健康監測 | `~/build/f8d7/f8d7-supervise.py`（新檔，§13） | 草稿 [`d1-deploy/f8d7-supervise.py`](d1-deploy/f8d7-supervise.py) | 新增 |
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

### P0：安裝並手動驗證（**現役不變**；需要授權 1）——**2026-12-02 已完成**，結果見 `evidence/session/f8-x/d1-p0-20261202/`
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
0. **P0 增補**（現役不變，P1 授權內先做；任一門檻不過就停、不進第 1 步）。全部用**測試用**的執行期目錄與開關目錄（`F8D7_RUN`、`F8D7_CONF_NATIVE` 指到 job 內），不碰正式的 `$PREFIX/var/run/f8d7` 與 `/root/.config/f8d7`。門檻在此凍結：
   - 0a 重裝 `f8c5` v2、`f8d7-start.sh` v3、新檔 `f8d7-supervise.py`，記錄雜湊。
   - 0b 語意清單（同 P0 第 3 步的 adapter）：v2 22／22 G PASS；應紅對照 `f8c5x` 至少 1 項 G FAIL。
   - 0c 交回原因碼（`F8C_FALLBACK` 替身記錄 `F8D7_SKIP`）：並行上限 → `125`、40 KB → `125`、socket 不存在 → `conn`；每次指令只執行 1 次。
   - 0d 補啟鏈：同 P0 第 4 步，含應紅對照。
   - 0e **實機卡死**（測試 daemon＋由啟動腳本帶起的 supervisor，探測週期 15 s）：先起一個長指令（每秒輸出 1 行、共 120 行、最後 `exit 7`），10 s 後對 daemon 主程序送 SIGSTOP。門檻：① SIGSTOP 後 **≤ 20 s** 出現 `unhealthy`；② **≤ 75 s** 內 supervisor 記錄 HANG、結束主程序並起新 daemon（新 pid）；③ 長指令拿到 **120 行輸出與 rc 7**；④ 恢復後新請求 rc 0、在自己的 tracer 下；⑤ SIGSTOP 後 2 s 送出的冪等探針請求（只往計數檔寫一行）得到 rc 125「狀態不明」，而且計數檔在 SIGSTOP 後 **150 s 時仍是 0 行**（沒有被延後執行）。應紅對照：不起 supervisor 做同樣的 SIGSTOP（不送新請求），**90 s** 內 pidfile 不變、沒有 `unhealthy`；之後 SIGCONT＋TERM 清掉（construction）。
   - 0f **實機對帳**：測試 daemon 健康時，在測試的 `fallback.log` 手動加一行 `<epoch> 125`，**≤ 2 個週期（≤ 40 s）**內出現 `anomaly` 與測試開關目錄的 `disabled`。應紅對照：先送一個格式錯誤的請求（daemon 會記一行 reject），再加一行 `125`，**3 個週期**內不得出現 `anomaly`。
   - 0g Stable `:1` 與 6 個現役雜湊不變。
1. 備份 `f8-offload` 為 `f8-offload.pre-d1-YYYYMMDD`，換成 `d1-deploy/f8-offload`，建立 `/root/.config/f8d7/enabled`。
2. 計時：同一個 Bash 呼叫內，`enabled` 與 `disabled` 輪流各 30 次執行 `f8-offload '<探針>'`。探針印出自己的 `TracerPid` 與該 tracer 的父程序 `comm`。外層的 Bash 呼叫在切換後本身就走 D1，所以只看父程序 `comm` 不夠：巢狀呼叫若原地執行，探針的 tracer 就是外層 tracer，父程序同樣是 `f8d7`（fable F1）。
   - 門檻：`enabled` 的 30 次都必須「`TracerPid` ≠ 外層的 `TracerPid`，而且父程序 `comm` 是 `f8d7`」；p50 比值 ≤ **0.40**（與 DP-CA1B 同門檻，這次含 `f8-offload` 本身）。
   - 應紅對照：把 pidfile 指向一支已結束的 daemon（另一個執行期目錄）跑 5 次，探針必須**全部**判為 v1；再以 `F8_NO_OFFLOAD=1` 跑 5 次，探針必須**全部**判為原地執行（`TracerPid` 等於外層）。
   - 不過 → 建立 `disabled` 回到 v1，回報。
3. 觀察 1 天。**停止條件**（任一成立 → 建立 `disabled`、回報，不再嘗試）：出現 `anomaly`；使用者回報重複執行、rc 錯誤或輸出遺失；24 h 內 supervisor 恢復 > 3 次；`fallback.log` 的 `125` 一天 > 50 行。**通過**：24 h 內沒有停止條件、第 2 步已過 → D1 維持開啟（仍可一個檔案回退）。另記錄：`fallback.log` 行數（退回 v1 的次數）、`f8d7.log` 的拒絕與「handler 被訊號結束」次數、`start.log` 的重啟次數、Claude Desktop `main.log` 的 `[event-loop-stall]` 次數（與切換前一天比，只記錄）。發現重複執行、rc 錯誤或輸出遺失（使用者回報或語意抽查）→ 立刻 `disabled` 並回報。重複執行由 supervisor 的對帳自動偵測（§13）：一旦出現 `anomaly`，D1 會被自動關閉，並回報。另記錄 supervisor 的 `health.json`（探測成功／失敗、恢復次數、對帳）。

v1 不移除，永遠是退路。

## 8. 回退

| 層級 | 做法 | 生效 |
|---|---|---|
| 立即 | **從 Termux**：`touch $PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.config/f8d7/disabled`。daemon 正常時，也可以從 guest `touch /root/.config/f8d7/disabled`；但 daemon 卡住時，Claude 的 Bash 呼叫本身會卡在 `f8c5` 等回應，所以要用 Termux 那條 | 下一個指令起走 v1，不必重啟任何東西 |
| 停 daemon | 先建立 `disabled`（否則 supervisor 會重啟它）；讀 `supervise.pid` 結束 supervisor，再讀 `f8d7.pid`，核對 `comm`＝`f8d7` 與 starttime，送 TERM（construction，記錄 pid） | 立即 |
| 完全還原（依序） | ① 立即層；② 停 daemon；③ 用備份還原 `f8-offload`，核對 sha256 回到 `e0640953…`；④ 刪 `/root/.local/bin/f8c5`、`~/build/f8d7/`、`$PREFIX/var/run/f8d7/`、`/root/.config/f8d7/` | 立即 |

## 9. 與其他項目的關係

- **補丁 15（提案 A）**：允許清單比對的是路徑，不是雜湊；換版後 `out8/bin/proot-fast8` 路徑不變，`f8d7` 起新 tracer 用的就是新版。只有 tracer 改路徑時才要重建 `f8d7`。
- **chroot-ng**：`f8d7` 的身分閘以 ptrace tracer 為前提（`TracerPid`＋`/proc/<T>/exe`）。在 chroot-ng 底下 `TracerPid`＝0，`f8-offload` 在 D1 分支之前就會原地執行；若日後改用 chroot-ng，要重新設計身分與啟動介面（ADR §7.5、§7.8）。
- **與 v1 的語意差異**（DP-CA1B 的記錄項，A4／A5 相同）：rc 之後背景程序的輸出丟棄（v1 也丟）；client 被 SIGKILL 時，`setsid` 離群子程序**會**被清掉（v1 不會）；stdin 是 `/dev/null`（同 v1）。

## 10. 殘餘風險（請使用者表態）

1. **原生 daemon 的記憶體安全**：`f8d7` 是 Rust，`unsafe` 只在 `sys.rs`（系統呼叫包裝），解析與流程禁止 `unsafe`；雲端差分、fuzz、手機 7 項建置檢查都通過。剩下的風險在 `sys.rs` 與 `libc` crate（固定 `=0.2.191`、checksum 釘住）。
2. **信任邊界**：socket 只開給同一個 UID（0700 目錄）。同 UID 的程式本來就能做任何事（包括 ptrace），daemon 沒有增加權限；身分閘（`TracerPid`＋允許清單＋事後再核對）防的是誤用與 pid 重用，不是防同 UID 的惡意程式。
3. **可用性**：daemon 在、但行為錯誤時（例如重複執行、rc 錯），會影響所有 Claude 指令。DP-CA1B 與 P0 的 `exactly-once`、拒絕路徑、rc 語意都通過。重複執行只有一條可能路徑（client 收到 daemon 沒記錄的 `rc 125` 後交回 v1），由 §13 的對帳**盡力**偵測並自動關閉 D1（時間窗內若剛好有一筆良性多出的 reject，會遮住一筆真的異常）；rc 錯誤或輸出遺失沒有自動偵測，靠 P1 觀察期與一個檔案就能回退。
4. **daemon 卡住**：§13 的 supervisor 在約 45 s 內偵測並只重啟 daemon 主程序，期間新指令走 v1；正在跑的指令不受影響。仍有缺口：(a) 卡住時已排進 backlog、還沒被接受的指令，重啟時會收到「狀態不明（125）」而**不會**自動重跑，要使用者重試；(b) 個別指令的 handler 卡住（relay 迴圈）時，該指令的輸出會停住，supervisor 不處理（避免誤殺長指令），要使用者中斷；(c) supervisor 自己死掉時沒有人監看它（下次 daemon 重啟時會被帶起）。
5. **§13 新增的元件與副作用**：supervisor 是常駐的 python（每 15 s 醒來一次，讓 daemon fork 一次並記一行 reject，`f8d7.log` 每天約 120 KB，只在 daemon 重啟時輪替）；記憶體吃緊、daemon 回應變慢時可能被誤判成卡死而重啟，當時排隊中的指令會拿到 125（不重跑）；自動關閉 D1 是**靜默**的，要看 `$RUN/anomaly` 或 `health.log` 才知道；`fork()` 失敗會誤報（方向安全）；真 `f8d7` 對無 fd 探測的回應目前只有讀碼與替身測試，P1 第 0 步才第一次實機跑；supervisor 健康時若自己死掉，要等下一次 daemon 被判不在或 unhealthy 才會被帶回。
6. **沒量到的**：Claude Code 真正逾時時送的訊號（DP-CA1B 以 TERM 給 client 行程群組模擬）；長時間（數天）的常駐行為；真的 `f8d7` 在手機重啟後的自動補啟（只有替身測試）；介面 tracer 作為呼叫端（P1 才第一次走到）。
7. **`f8c5` 是新 client**：與 A5 的 `f8c4` 只差退路（`here()`），交給 daemon 之後的行為相同；P0 的語意清單會在 `f8c5` 上重跑。

## 11. 需要的授權

| 授權 | 內容 | 改現役？ |
|---|---|---|
| 風險表態 | 接受 §10 | — |
| 授權 1：P0 | 安裝 `f8c5`、`f8d7`、啟動腳本到新路徑；啟動 daemon；跑 §7 P0 測試 | 否（新增檔案；`f8-offload` 不變） |
| 授權 2：P1 | 第 0 步 P0 增補（重裝 `f8c5` v2、啟動腳本 v2、supervisor；實機卡死測試）→ 換 `f8-offload`（紅線檔）、建立 `enabled`、計時與觀察 1 天 | **是**（第 0 步不改現役） |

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

**第三輪：fable 獨立複審（唯讀，2026-12-02，P0 之後）**：判 **NOT_READY**（無 blocker；沒有會重複執行或傷到執行中指令的路徑）。修正後重跑全部離線測試。

| # | 等級 | 問題 | 處理 |
|---|---|---|---|
| M1 | major | 對帳先讀 `f8d7.log` 再讀 `fallback.log`，正常使用會誤關 D1（注入重現） | 順序對調；單元測試＋應紅對照 |
| M2 | major | `anomaly` 存在狀態檔，清掉後不再偵測；第 0 步會自己踩到 | 改看 `$RUN/anomaly` 檔；第 0 步用測試開關目錄 |
| M3 | major | P1 第 0 步門檻沒有數字、應紅對照過寬、對帳沒有實機對照、第 3 步沒有停止條件 | 第 0 步 0a–0g 寫死數字；第 3 步加停止與通過條件 |
| M4 | major | supervisor 死後不會被帶回；迴圈沒有例外保護 | 啟動腳本在 daemon 已在跑時也帶起它；每個週期包例外保護 |
| m1 | minor | 全新狀態把舊 `125` 當成新事件 | 從檔尾開始 |
| m2 | minor | 恢復時在鎖外刪 socket／pidfile | 拿掉，交給啟動腳本 |
| m3 | minor | 探測送出遇 EPIPE 就判失敗 | 送出失敗後仍讀回覆 |
| m4 | minor | `f8d7.log` copy-truncate 有競態；`health.log` 不輪替；啟動失敗沒有退避 | supervisor 不再輪替 `f8d7.log`；`health.log` 自己輪替；啟動退避 |
| m5 | minor | P0 RESULT 的 2-紅 實測 `0x80001204`，沒註明與事前寫的 `0x80001206` 字面不符 | RESULT 補註 |
| m6 | minor | 對帳有假陰性 | §10、§13 改寫為「盡力偵測」 |

**P1 第 0 步實機（attempt 1）抓到的缺陷**：啟動腳本以 `[ -r ] && setsid … &` 帶起 supervisor，`&` 讓 bash 先 fork 一個子殼，子殼握著 `start.lock`（fd 9）並等 supervisor 結束，之後每次啟動都拿不到鎖、以 0 結束，所以 0e 卡死後 daemon 沒被重啟（unhealthy 12.6 s、長指令 120 行 rc 7、卡住期間的請求 125 且未執行，這幾項當時都過）。改成直接在背景執行 `setsid`；`test-start-d1.sh` 加「supervisor 常駐時鎖必須是空的」並確認舊寫法會紅。第 0 步以 attempt 2 從頭重跑。

修正時另外抓到兩個缺陷（整合測試抓到）：KILL 後沒等程序結束就呼叫啟動腳本（看到「還活著」就不重啟）；`recover()` 裡 `pid, st = d` 把狀態變數蓋掉（例外保護把它記進 log 才被發現）。都已修正，測試會紅的情況已確認。

## 13. 卡死監測、自動恢復與重複執行偵測（使用者 2026-12-02 要求的研究；不限制長指令）

**前提事實**（讀 `f8d7` 原始碼）：主程序只做 accept 與 fork；每個指令由各自的 handler 子程序負責，起 tracer 之後先送 `pid`，再 relay 到結束。所以「daemon 卡住」與「指令跑很久」在程序上是分開的：前者是主程序不再 accept／fork，後者只是某個 handler 還在 relay。

| 問題 | 做法 | 為什麼不會限制長指令 |
|---|---|---|
| **偵測卡死** | `f8d7-supervise.py`（Termux 原生、常駐、單一實例）每 15 s 送一個**格式錯誤**的請求。daemon 必須從新 fork 的 handler 在 3 s 內回 `rc 125`；這條路走過 accept、fork、handler，卻**不會起 tracer、不會執行任何東西**（`daemon.rs` 的 `reject("parse")`；沒有附 fd 時 `recv_request` 也會走到這裡）。 | 探測不碰既有連線，也不看指令跑了多久 |
| **卡死期間** | 第一次探測失敗就建立 `$RUN/unhealthy`；`f8-offload` 看到這個檔就把新指令送 v1（只多一次 `[ -e ]`）。下一次探測成功就刪掉。 | 只影響**新**指令的路由 |
| **自動恢復** | 連續 3 次失敗（最壞約 55–60 s：3×(15 s 週期＋3 s 逾時)＋TERM 等待）→ 記錄 `stat`／`wchan`／`status` 診斷 → 對**主程序 pid** 送 TERM，2 s 後還在就 KILL，再等它真的結束（construction，記錄 pid）→ 執行啟動腳本（舊 socket／pidfile 由啟動腳本在鎖內清除）。啟動一直失敗時退避（15 s 加倍到 15 min）。supervisor 每個週期包在例外保護裡：出錯只記 log、繼續跑；daemon 已在跑時，啟動腳本也會順便帶起死掉的 supervisor。 | handler 是獨立程序，主程序被結束後照常 relay 到指令結束；新 daemon 重新 bind 新 socket，不影響舊連線 |
| **daemon 死掉** | supervisor 看到 pidfile 對不上就直接重啟（D1 關閉時不啟動）；`f8-offload` 的補啟仍保留作為第二道。 | — |
| **重複執行偵測** | **對帳**，不改 daemon：daemon 每次拒絕都會寫一行 `f8d7: reject (…)`；client 收到 `rc 125` 交回 v1 時，`f8c5` 帶原因碼（`125`／`conn`／`big`／`send`／`sock`），`f8-offload` 把 `<epoch> <原因>` 寫進 `fallback.log`；supervisor 每個週期把每個 `125` 交回與每個成功探測，配對到最近 3 個週期內的一行 reject（先讀 `fallback.log` 再讀 `f8d7.log`：daemon 先記 reject 才回覆，所以已讀到的 125 一定找得到它的 reject）。`anomaly` 以檔案為準，使用者清掉後會重新偵測；全新狀態從既有 log 的檔尾開始，不把舊紀錄當新事件。**找不到配對 = 唯一可能重複執行的情況**（client 收到 daemon 沒有記錄的「尚未啟動」，卻交回 v1）→ 寫 `$RUN/anomaly`、建立 D1 的 `disabled`（全部回 v1）並記錄。 | 只讀 log |

- 為什麼用時間窗：用累計數字比對時，較早的良性多出（例如 client 在收到 `rc 125` 之前就被結束）會一直當成額度，蓋掉之後真正的異常。離線測試就是這樣抓到初版的缺陷，所以改成 3 個週期的時間窗，過期就作廢。
- 已知會誤報的情況（方向是安全的）：`f8d7` 的 accept 迴圈在 `fork()` 失敗時會回 `rc 125` 但**不記 log**，會被當成異常、關掉 D1。這只會在極度缺記憶體時發生。
- 沒有採用的做法：
  - client 端等 `pid` 的逾時：逾時當下無法判斷 daemon 會不會稍後才啟動指令，退回 v1 就可能重複執行。要安全就得改協定（兩階段：daemon 回「準備好」、client 回「開始」後才起 tracer），這要改 daemon 並重做 B2 閘門。目前由 supervisor 在約 45 s 內恢復來處理，等確實觀察到卡死再考慮。
  - daemon 端記錄請求 nonce 做精確比對：同樣要改 daemon。只有在對帳真的報出異常時才需要。
- 離線測試：[`d1-deploy/test-supervise-unit.py`](d1-deploy/test-supervise-unit.py) **8／8**（讀檔順序競態、`anomaly` 重新偵測、全新狀態、例外後繼續、啟動退避；應紅對照：讀檔順序改回舊版，競態那一項會紅）；[`d1-deploy/test-supervise-d1.sh`](d1-deploy/test-supervise-d1.sh) **10／10**。用 C 替身（收到請求就回 `rc 125` 並記 reject；有旗標檔時卡在 accept 迴圈且忽略 TERM）測：自動啟動、健康、D1 關閉時不啟動、卡死 → `unhealthy` → 第 3 次失敗 KILL 並重啟、恢復後清除、未配對的 125 → 異常且 D1 被關閉（較早的多出已過期，不會遮住它）、`conn` 不算 125、有配對的 125 不誤報。`test-offload-d1.sh` 增至 **22／22**（原因碼、`unhealthy`）。
  - 在 PRoot guest 裡無法用 SIGSTOP 模擬卡死（guest 的 tracer 會讓被停的程序繼續），所以用旗標檔；手機上原生 daemon 沒有被 trace，P1 第 0 步用真的 SIGSTOP。
