# P-CA1 裝置任務包（ET-07 `dp-ca1a`、ET-08 `dp-ca1b`）

> **倉庫版說明（Opus 收錄時加）**：本目錄不附 `src/` 與 `f8x-guard.sh` 副本，避免與正本分歧。準備 job 時：`mkdir -p <J>/src && cp core-src/f8-proot-fast/shard/{f8-offload,f8-shard,shard-daemon.sh,shard-run.sh} <J>/src/`（R01 的 `src/` 與這四個正本逐位元相同，已核對），`cp ../f8x-guard.sh <J>/`。雲端乾跑腳本（`cloud-dryrun.sh`、`cloud-run.sh`）、乾跑輸出與 `f8d3→f8d4` 差異在 `evidence/session/f8-x/cloud-lab-20261201b/CA1-PACKS/`；文中的 `../packs-report.md` 也在那裡。


> **尚未在裝置上執行。** 本研究在雲端完成，沒有碰手機。執行前需使用者授權（實驗前綴 job 目錄；不改現役）。需要的授權種類：**在 Termux native 於 job 目錄內建置並執行實驗程式、在 job 內啟動 daemon 與 proot 副本**；不含任何現役替換（`f8-offload`、`f8-shard`、`shard-daemon`、`shard-run`、`out8/`、`shard2/`、`f8desk*`、`f8-git`、Hybrid 2.0 全部不碰）。`dp-ca1b` 另含 v2 原生 daemon 的**風險接受**（C 的殘餘記憶體安全風險，ADR D1/1c），須由使用者在授權中表態。


> **第二輪（2026-12-01，PR #77 手機審閱後更正）**：v2 臂維持 `f8d4`。
> - 曾改用 `f8d5`（照抄呼叫端的 `SigIgn`），已撤回。首輪 `NOT_GO` 的兩項 SIGPIPE 差異，來自 `termux-bg-run` 讓整個測試環境**阻擋** SIGPIPE（參考端與 v1 都繼承，f8d4 清空），不是呼叫端忽略，也不是日常行為（`evidence/session/f8-x/dp-ca1b-20261201/CORRECTION-20261201.md`）。
> - 新 attempt 改用 [`launch.template.sh`](../launch.template.sh) v3，讓 runner 回到空遮罩。這是新 attempt，開跑前需使用者重新確認。首輪 `NOT_GO` 保留不改判。
> - `f8d5` 的雲端紀錄留在 `evidence/session/f8-x/cloud-lab-20261201c/F8D5/`（已標撤回）。

## 共同步驟（兩包相同）
1. 在 Termux 建 job 目錄 `<J>`（私有；與 `dp-ca3`、`dp01` 相同慣例）。把本目錄所有檔案複製進去；`src/` 是倉庫 `core-src/f8-proot-fast/shard/` 四個檔案的**原樣副本**（`f8-offload f8-shard shard-run.sh shard-daemon.sh`）；`f8x-guard.sh` 是 `device-packs/f8x-guard.sh` 的原樣副本。
2. `<J>/out8/`：同 DP-01 第 1 步（雜湊核對的 fast9+09c 副本，`proot-fast8` sha256 `4a6bc677…`）。
3. 在 PRoot guest 內 `python3 dp01-gen-runner.py <J>` 產生 `run-copy.sh`，再複製成 `run-copy-l2s.sh`，只把 `PROOT_L2S_DIR=…` 改成 `<J>/l2s`（job 私有）；**不得發布**。
4. 填 FREEZE：`cp dp-ca1X-FREEZE.template.md <J>/FREEZE.template.md`，確認 §A 數值與日期／授權；`bash ca1-freeze-fill.sh <J> <J>/FREEZE.template.md` 會算出 §C 的所有 `INPUT_SHA256` 並寫 `<J>/FREEZE.md`。**把 `FREEZE.md` 的 sha256 記錄在 job 目錄之外**。
5. 記錄現役 `f8-offload／f8-shard／shard-daemon／shard-run` 與 Stable `:1` 的 PID／sha256（結束時核對不變）。
6. 執行：把 [`launch.template.sh`](../launch.template.sh) 複製成 `<J>/launch.sh`、填入 job、`dp-ca1a-run.sh` 與 FREEZE 雜湊後執行 `termux-bg-run <J>/launch.sh`（`termux-bg-run` 只接受一個腳本路徑、不帶參數）（或 `dp-ca1b-run.sh`）。兩包**依序**執行（V2 → V3）；ET-07 判為 `HANDOFF_DOMINANT+ANDROID_AM_PATH` 時 ET-08 不開（D1 轉向）。
7. 判讀：runner 末尾自動執行 `ca1a-judge.py`／`ca1b-judge.py`，產生 `ca1a-judge.json`／`ca1b-judge.json` 與 `sha256sums.txt`。判決狀態寫死在 FREEZE §B 與 judge。結果另存 append-only 的 `evidence/session/f8-x/dp-ca1{a,b}-YYYYMMDD/`（**不含** `run-copy*.sh`、`cloud.env`）。
8. 失敗處理：guard 會在溫度（CPU≥85 °C、電池≥42 °C）、MemAvailable<1500 MB、STOP 檔、總時限時中止並只對**自己登記的 pid** 發訊號；`run_cell` 逾時先送 SIGQUIT（PRoot 清自己的 tracee）。**結束前 runner 檢查沒有留下失去 tracer 的孤兒**（它們會空轉）；有則 INVALID。
9. 回退：無部署。刪除 job 目錄即可（先確認 `ps` 沒有 job 路徑的程序）。

## dp-ca1a（ET-07）：派送分解
- 量什麼：副本 f8-offload／f8-shard／shard-run 加時間戳，五段：S1 client 進入、S2 請求寫出（daemon FIFO 或 am）、S3 shard 端開始（新 tracer 內的 guest bash）、S4 指令結束、S5 輸出轉送完成；另記 SD（daemon 取件）、SE（新 tracer exec 前）、VIA（daemon／am）；另以 `--verbose=5` 的 caller tracer 與標記法量**介面 tracer 每條指令的 stop 數**。
- 控制：`v1p`（未插時間戳的副本）量時間戳擾動；`v1x`（移除 S3）為**應紅對照**（judge 必須看到 0 個五段齊全樣本）；`monots` 檢查牆鐘跳動。
- 判讀（見 FREEZE §B）：`INVALID`／`HANDOFF_DOMINANT+ANDROID_AM_PATH`（D1 轉向、v2 不進 V3）／`HANDOFF_DOMINANT`／`CHOREO_DOMINANT`／`MIXED`。

## dp-ca1b（ET-08）：v1／v1.5／v2 同場 ABBA
- 臂：`v1`（現行鏈的 job 副本）、`v1b`（第二份 v1 副本；**A/A 對照**）、`v15`（shell 瘦身版）、`v2`（`f8d4` relay＋`f8c3`；**只裝在 `<J>/ca1/v2`**）、`v2x`（`f8c3` 以 `-DF8C_TEST_BREAK_RC` 建置，把 rc 0 改成 1；**語意清單的應紅對照**）。
- 量什麼：派送 p50（`true`）、介面 tracer stop 數、daemon 存活（`DAEMON_REQS` 次請求內被系統終止的次數）、語意差異清單（`ca1b-semantic.sh`）。
- 語意清單（G＝門檻；R＝只記錄）：exit code 0／7／127、`kill -9 $$`、30 萬行雜湊（合流／單獨）、env、cwd、stdin=/dev/null、獨立 tracer、`CLAUDE_PROJECT_DIR` 原地、`F8_NO_OFFLOAD` 原地、daemon 不在退回（且只執行一次）、`cmd &` 不阻塞讀端、背景工作不收 SIGPIPE、`seq|head`／`yes|head` 管線語意、exactly-once、client SIGKILL 後一般子行程與 `setsid` 離群子行程清理（v2 必須 0 存活；v1／v1.5 為 R）、Claude Code 逾時（TERM 給 client 行程群組）。**R 類：** rc 後背景輸出（`late-output-after-rc`；v1／v1.5／relay 丟棄，直通與 in-place 保留）。G 類另含 `nohup-survives-rc`。
- **`RESIDENT_TTL_S`＝0（不限）是 2026-12-01 使用者裁決的預設**：rc 後常駐背景程序不設時限（並行上限 `MAX_ACTIVE`=32 仍在，滿了回 `rc 125` 原地執行）；`nohup server &` 在 rc 後持續存活是**必須通過**的語意項（`nohup-survives-rc`）。
- 判讀（FREEZE §B，優先序 INVALID > ELIMINATED_NATIVE_DAEMON > V15_PREFERRED > GO > CONDITIONAL_V15 > NOT_GO）：照 `10-MVP-AND-EXPERIMENTS.md` V3。
- 先決條件：guest 內要有 `gcc`（f8c3 以靜態 glibc 建置）；沒有 → `PREREQ` 失敗、整包 INVALID。

## `f8d6`：ET-03 加固版（2026-12-02，雲端；手機已建置、readelf 6／6 PASS，**尚未在手機執行 daemon**）

DP-CA1B 第二輪判 `GO` 的是 `f8d4`。部署前要先補完 ET-03 的剩餘硬化，所以有 `f8d6`（`f8d5` 已撤回，故跳號）。與 `f8d4` 的差異見 `f8d4-to-f8d6.diff`：
1. **tracer 允許清單**：通過 `TracerPid` 身分閘之後，還要確認 `readlink /proc/<T>/exe` 等於編譯期 `F8D_TRACER_EXE`（冒號分隔的絕對路徑）中的一項，否則回 `rc 125`，client 改在原地執行。沒給這個值就編不過。
2. **防 pid 重用**：讀完 T 的 cmdline／environ 後，再確認一次 peer 仍由 T 追蹤，T 的 exe 也仍在允許清單內（手機審查修正，PR #81 後續）。
   - **TracerPid 解析錨定行首**（`"\nTracerPid:"`）：手機實證，同 UID 的程序能把 comm 設成 `TracerPid:<pid>`，讓未錨定的 `strstr` 命中 Name 行。紅綠測試見 `test-f8d6-gate.c`。`f8d4` 也有同樣的舊解析，但它只用於實驗，沒有改。
3. **記憶體閘**：MemAvailable < 1500 MiB 或讀不到時，在 fork 前回 `rc 125`。
4. **恢復 `buf[n]=0`**：`f8d4` 這一句被誤併進註解。現行解析都有長度界限，沒有造成越界，但仍恢復這個不變式。
5. **發行建置**：[`build-f8d6.sh`](build-f8d6.sh) 用 `-fstack-protector-strong -D_FORTIFY_SOURCE=2 -fPIE -pie -Wl,-z,relro,-z,now` 編譯，再用 `readelf` 驗 6 項（PIE、RELRO、BIND_NOW、stack protector、FORTIFY、不可執行堆疊），把結果寫成 `<out>.hardening.txt`。任一項不過就以非 0 結束。

手機上的用法（建置與檢查本身不改現役；**安裝或啟動屬部署，需另行授權**）：
- 允許清單的值要用**實際的** tracer 路徑：從一個 Bash 呼叫讀 `readlink /proc/<TracerPid>/exe`，不要手寫。腳本會確認每一項是絕對路徑、可執行，而且等於 `readlink -f` 的結果。
- `CC=clang bash build-f8d6.sh <out> <allowlist> /data/data/com.termux/files/usr/bin/env`

6. **client 改用 `f8c4`**（2026-12-02，雲端重跑時發現，見 `f8c3-to-f8c4.diff`）：daemon 在讀取請求之前就拒絕（記憶體閘、並行上限）時，會回 `rc 125` 並立刻關閉連線。`f8c3` 若在連線關閉之後才 `sendmsg`，會被 SIGPIPE 殺掉（rc 141），**指令完全沒有執行**；雲端記憶體閘 40 次中 36 次如此，並行上限 20 次中 19 次。`f8c4` 改用 `MSG_NOSIGNAL`，送不出去時照既有邏輯在原地執行，結果 40/40、20/20，每次剛好執行一次。部署時 `f8d6` 必須搭配 `f8c4`。DP-CA1B 量的是 `f8c3`，但它沒碰到拒絕路徑，所以結果不受影響。

雲端證據：`evidence/session/f8-x/cloud-lab-20261202-hardening/`（第一次加固）、`evidence/session/f8-x/cloud-lab-20261202b-f8d6fix/`（TracerPid 修正之後的重跑、端到端冒充測試、`f8c4`）。

## `f8d7`：Rust 重寫（B2，2026-12-02；雲端通過 G1–G6，**手機尚未建置或執行**）

Fable 依最新事實重新裁決，建議部署版改為整支 Rust（B2）。使用者同意，並允許使用一個固定版本的 `libc` crate。程式在 [`f8d7/`](f8d7/)：
- **`unsafe` 只在 `src/sys.rs`**：解析（`proto.rs`、`ident.rs`）與流程（`daemon.rs`）都用 `#![forbid(unsafe_code)]`，`main.rs` 用 `deny`。
- **行為與 `f8d6` 相同**（雲端差分 4,298 個輸入零差異），另外補上 Fable 審查 `f8d6` 的四點：
  - 執行**驗證過的** tracer 執行檔路徑，不再用 caller 的 argv[0]；
  - 收訊息有逾時（預設 10 s）；
  - handler 被訊號結束會記錄；
  - tracer 選項若是分開寫法（`-r 路徑`）就拒絕、原地執行。
- **只實作 relay 模式**。用法與 `f8d6` 相同：`f8d7 <sock> relay [max_active] [ttl_s] [root_override]`。
- **建置**：[`f8d7/build-f8d7.sh`](f8d7/build-f8d7.sh) `<out> <allowlist>`。
  - 先 `cargo fetch --locked` 一次（需網路）。
  - 建置檢查 7 項：PIE、RELRO、BIND_NOW、不可執行堆疊、`panic=abort`＋`overflow-checks`、`libc =0.2.191` 有 checksum、`unsafe` 只在 `sys.rs`。
- **G2 佈局**：`cargo test --release --locked layout -- --nocapture` 的輸出，要和 `clang -O0 -o layout f8d7/layout.c && ./layout` 逐行相同。
- **client 用 `f8c4`**：2026-12-02 又修了一個溢位，指令太長時原地執行，不再寫出緩衝區。
- **DP-CA1B**：FREEZE 設 `V2_DAEMON=f8d7`，即可讓 v2 臂改用預先建好的 `ca1/v2/f8d7`（見 `dp-ca1b-run.sh` v3 開頭說明）。允許清單要填**本 job 的** `out8/bin/proot-fast8`。
- **測試用 crate**（`f8d7/fuzz/`、差分 harness）只在雲端用，手機不需要。

雲端證據：`evidence/session/f8-x/cloud-lab-20261202c-rust-b2/`。

## 雲端乾跑（CLOUD-x86_64-VM；已完成，見 `../packs-report.md`）
`cloud-dryrun.sh <ca1a|ca1b> <job>` 以上游 PRoot 代替 fast9+09c 建 job；`cloud-run.sh` 持量測鎖執行。與裝置包的**全部差異**：`cloud.env`（路徑）、雲端版 `run-copy-l2s.sh`、FREEZE 的 N 縮小與 `out8` 雜湊、`F8X_ALLOW_NO_THERMAL`／假感測器；差異以 `dry-overrides.txt` 與 `ca1/*.diff` 留存。
