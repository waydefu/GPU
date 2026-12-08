# 快速通道 P2 設計與凍結門檻（2026-12-08）

> 對應 [#116](https://github.com/waydefu/GPU/issues/116)。使用者 2026-12-08 授權**動工**（「做 P2」，並決定 P1 的修復併入 P2，不單獨小修）。**部署另需授權**：會改現役 `f8d7`、`f8c5`、`f8-offload`。本文的門檻在任何 P2 受判資料產生前寫定，之後不改；要改就作廢重來並留痕。

## 1. 目標與現況

- **目標**：Claude Code 的 Bash 指令（含其子程序）在 `proot-fp` tracer 下執行並預載 `libf8fp.so`，路徑類 syscall 不再為每次呼叫停一次 ptrace。
- **P1 現況**：自 2026-12-02 18:50:10 起自動關閉（D1 版 `f8-offload` 不看 `F8_SHARD_PROOT`，`f8d7` 一律起呼叫端自己的 tracer binary；P1 保護寫入 `disabled`）。P2 透過 D1 一併修好。
- **為何必須走 D1**：v1（`f8-shard`）每條指令 p50 383 ms，D1 112 ms；多數 Bash 指令很短，改走 v1 是淨虧。

## 2. 架構（四個切片）

### S1 `f8d7`：可選的 fp tracer

- 編譯期新增 `F8D_FP_DIR`（選填；一個已安裝的 `outfp-*` 目錄，絕對、canonical）。未設定時行為與現役逐位元相同。
- 請求第 0 欄由 `T` 擴為 `T` 或 `T+fp`。舊 daemon 的 `atoi("1234+fp")` 得 1234，會照舊起呼叫端的 tracer——由 S3 的守門偵測並不載入函式庫（相容、fail closed）。
- 新 daemon 收到 `+fp` 且有 `F8D_FP_DIR`：身分閘照舊（呼叫端 tracer 必須在允許清單），exe 改用 `F8D_FP_DIR/bin/proot-fp`（啟動時驗證存在、可執行、canonical），tracer 環境的 `PROOT_LOADER`／`PROOT_LOADER_32` 換成該目錄的 loader（移除原有同名項後加入）。argv 其餘部分（rootfs、bind）沿用呼叫端 tracer。
- 收到 `+fp` 但沒有 `F8D_FP_DIR`，或 fp 檔案驗證失敗：照舊起呼叫端 tracer，`f8d7.log` 記一行（不拒絕：讓指令照常跑，守門會關掉預載）。
- 客戶端不能指定任何路徑；只有一個位元。

### S2 `f8c5` → `f8c6`

- 環境有 `F8C_FP=1` 時送 `T+fp`。`F8C_*` 照舊不轉進指令環境。其餘與 `f8c5` 相同。

### S3 `f8-offload`

- fp 開關沿用 P1：`/root/.config/f8fp/enabled`（內容是安裝目錄）且沒有 `disabled`，安裝目錄的驗證與 `f8-git` 相同。
- 開著且走 D1 時：設 `F8C_FP=1`，並把腳本包成「守門＋預載」：
  - 新 tracer（`TracerPid` 的 `/proc/<t>/exe`）不是該目錄的 `proot-fp` → **不預載**照跑，記一行 log，不寫 `disabled`（舊 daemon 或 fp 未編入時的正常退化）。
  - 是 → `LD_PRELOAD=<dir>/lib/libf8fp.so F8FP_ROOT F8FP_BINDS` 後執行原腳本；**不設** `F8FP_STRIP_PRELOAD`，讓子程序繼承（S4 處理 bionic）。
- 帶 `F8_SHARD_PROOT` 的呼叫（P1 的 `f8-git`）在 D1 開著時，`F8_SHARD_PROOT` 等於啟用中的 `proot-fp` 才送 `F8C_FP=1`，腳本不包（`f8-git` 自己的守門與預載照舊）。
- `f8-git` 改一行：抽樣比對的兩次「舊路」加 `F8_NO_FP=1`，否則 Bash 預載開著時舊路也會跑在 fp 上，比對失去意義（2026-12-08 實作時發現，設計修訂）。
- `F8_NO_OFFLOAD`、hook/MCP（`CLAUDE_PROJECT_DIR`）、v1 退路：行為不變，不預載。
- Bash 預載要**主動開啟**：`/root/.config/f8fp/bash-enabled` 存在才包腳本（2026-12-08 實作時由 opt-out 改為 opt-in，部署時預設不開）；不影響 P1 git。
- client 預設路徑改為 `/root/.local/bin/f8c6`；`f8c5` 交回（`F8D7_SKIP`）時一併移除 `F8C_FP`。
- 審查修訂（2026-12-08，opus 審查 M2／MINOR2／3／6）：
  - Bash 預載另需安裝目錄有 `P2-EXECSTRIP`（`build-fp.sh` 在含補丁 17 時寫入）；沒有補丁 17 的 `proot-fp` 不會被拿來跑 Bash 指令。
  - 前綴與原腳本第一行同一行，`LINENO` 不變；起始的 `$_` 由自刪的 `__f8r` 還原。
  - 讀不到 tracer 的 cmdline／environ 時不輸出錯誤字樣。
  - 交回 v1 的包裝腳本帶 `F8FP_HANDBACK`，守門不記「不在 proot-fp」的 log；前綴會移除這個變數。

### S4 `proot-fp` 補丁 17：exec 時去掉不相容的預載

- `execve` 進入時，proot 已讀目標 ELF 的 `PT_INTERP`。若 interp 不是 glibc 的 `/lib/ld-linux-aarch64.so.1`（或其 canonical 目標），或目標是靜態連結，就把 envp 中 `LD_PRELOAD` 的 `libf8fp.so` 項目移除（其他預載保留；`LD_PRELOAD` 變空就整項移除）。
- shebang 腳本：以最終解譯器為準。
- 理由：bionic linker 拒絕 glibc 預載會讓 Termux 程式起不來；在 tracer 端做可涵蓋直接 syscall、`posix_spawn` 內部的 `__execve` 與靜態程式，函式庫端的 `execve` 攔截做不到。
- 編號 17：15、16 已被 EXITKILL 提案使用。

## 3. 凍結門檻（受判資料產生前寫定）

### 正確性（任一不過 = FAIL）

1. 既有 slice 1–3 差異測試（stat 124 組、開檔／讀目錄 146 組、glue）在新 `proot-fp` 下 **0 差異**，原有紅色對照全紅。
2. 新增寫後讀語料（建檔、寫入、`rename`、`unlink`、`link`（含 `.l2s`）、`symlink`、`chmod`、`truncate`、`mkdir`/`rmdir`，每步後 stat／open／readdir），預載對不預載 **0 差異**（比對含 `st_nlink`、`st_mode`、`st_size`、mtime／ctime）。
3. 補丁 17：bionic 程式（至少 3 個 Termux 二進位）、靜態二進位、glibc 程式、shebang 腳本（解譯器分別為 glibc 與 bionic）各在預載環境下啟動；bionic／靜態**不得**看到 `libf8fp.so`，glibc **必須**保留。拿掉補丁的紅色對照：bionic 程式必須起不來或看到預載。
4. 多執行緒壓力 240 s（8 執行緒，含寫入執行緒）與 60 s（100 Hz 計時器）**0 不一致**；拿掉 uid 改寫的對照必須出錯。
5. `f8d7`：既有單元測試、fuzz 目標、G6 七項加固檢查全過；新增：`+fp` 無 `F8D_FP_DIR` → 起原 tracer；`+fp` 有 → 起 `proot-fp` 且 loader 環境正確；`T+fpX`、`T+`、`+fp` 單獨等畸形 → 照舊規則拒絕或當一般請求（寫入測試，不可起 fp）；客戶端無法以任何欄位指定路徑。
6. `f8-offload`／`f8c6`：既有 `test-offload-d1.sh` 22 項＋新增（fp 開→送旗標；守門不符→不預載、不寫 `disabled`；沒有 `bash-enabled`→不預載但 git 仍送旗標；`F8_SHARD_PROOT`→送旗標）全過；每個新分支有突變版變紅。

### 相容性（任一不過 = FAIL）

以真實 Bash 指令在預載下執行，結果（stdout、rc、產生的檔案）與不預載相同：`git`（status、commit、checkout、worktree add）、`rg`、`grep -r`、`find`、`python3`（import 與寫檔）、`node`／`npm`（含 `pnpm install` 一個小專案）、`cargo build`（小 crate）、`make`、`tar`／`zstd`、`apt list`（唯讀）、`f8-adb-port`（bionic，只跑到列出、不連線）、`termux-bg-run --help`。不相容者必須自動退回（補丁 17 或守門），不得失敗。

### 效能（主要結論只看 W1）

- **W1（主要）**：從本機 Claude Code 會話檔抽 200 條真實 Bash 指令，排除寫入 `/root/projects` 以外、需網路、裝置、互動與超過 60 s 者，於拋棄式副本上重播。A＝現役 D1；B＝D1＋fp。ABBA 至少 n=20 輪。
- **門檻**：W1 每條指令牆鐘中位數的配對比值 B/A ≤ **0.90**（至少快 10%），p95 比值 ≤ **1.05**（不退化超過 5%）。
- **W2（描述性，不判定）**：`git status`／`git grep`／`find`／`rg` 單項倍率；短指令（`echo`、`cat` 小檔）固定成本差異。
- 資源：B 的 tracer CPU 中位數不高於 A 的 1.10 倍；PSS 增量 ≤ 8 MiB。

### 驗收裁決

- 正確性與相容性全過＋W1 達門檻 → **GO（隔離）**，交使用者決定部署。
- 正確性全過、W1 未達 → **NO-GO（無淨收益）**，只部署 P1 修復部分（S1–S3 但 Bash 不預載）也要另行授權。
- 任何正確性 FAIL → 停，修正後整批重跑；失敗紀錄保留。

## 4. 實作分工（writer 各一個 linked worktree，檔案不重疊）

| 切片 | 檔案 | 建置 |
|---|---|---|
| S4 補丁 17 | `core-src/f8-proot-fast/patches/17-*.patch`、`fastpath/build-fp.sh`、新測試 | Termux 原生（`build-fp.sh`），輸出 `~/build/proot-fastpath/out`，不碰 `out8/` |
| S1＋S2 | `device-packs/ca1/f8d7/src/*`、`f8c6.c`、`build-f8d7.sh` | Termux 原生 cargo，輸出到隔離目錄；測試 daemon 用獨立 socket |
| S3 | `d1-deploy/f8-offload`、`test-offload-d1.sh`、`shard/f8-git`（一行）、`tests/test_f8_git_fp.sh` | 無 |

整合測試全部用隔離的 `F8D7_RUN`、`F8D7_CONF`、`F8FP_CONF`，現役 daemon 與開關不動。審查：opus 獨立審查 S1、S4（安全邊界與 tracer 行為），修正後重跑全部測試。

## 5. 部署與回退（另需授權）

順序（2026-12-08 依審查 MINOR5／7 修訂）：

1. 安裝新的 fp 目錄 `~/build/proot-fast/outfp-p2-<日期>-<sha8>/`（`proot-fp`、loader、`libf8fp.so`、`P2-EXECSTRIP`）。
2. 備份現役 `f8d7`、`f8c5`、`f8-offload`、`f8-git`。
3. 以 `F8D_FP_DIR=<新 fp 目錄>` 重建 `f8d7`，允許清單（`F8D_TRACER_EXE`）同時含現役 `proot-fast8` 與新 `proot-fp`：在 proot-fp 下的指令再走 D1 時，否則會被拒而退回 v1。
4. 先裝 `f8c6`，再換 `f8-offload`（新版預設呼叫 `f8c6`；反過來會有一段時間找不到 client 而退回 v1）。換 `f8-git`。
5. 換 `f8d7` 並重啟一次（在途指令會退回 v1，已驗證行為）；確認新 daemon 健康後，才把 `/root/.config/f8fp/enabled` 指向新目錄並刪掉 `disabled`（反過來，舊 daemon 會讓 P1 守門再寫一次 `disabled`）。
6. P1 觀察 24 小時再建立 `bash-enabled`。
- 回退：`touch /root/.config/f8fp/disabled`（全關）或刪掉 `bash-enabled`（只關 Bash）；完全還原用備份檔。

## 6. 不在範圍

P3（終端機、Electron）、常駐暖 tracer、pnpm／`.l2s` 最佳化、其他客戶端、CA-5 階段 0（`__xstat`）。
