# 快速通道 P1 上線：只給 Claude 自己跑的 git 用（2026-12-01 15:08）

> 接續 [`PTRACE-HOTPATH-STEP1C-20261201.md`](PTRACE-HOTPATH-STEP1C-20261201.md)（第 3 刀，已發布不再修改）。資料在 [`fastpath-p1-live-20261201/`](fastpath-p1-live-20261201/)（`sha256sums.txt`）。使用者授權：「完成後沒問題就上線，我用診所專案體驗」。現役 `out8/`、`shard2/`、`/usr/local/bin/f8-shard`、`f8-offload` 都沒動。

## 上線了什麼
Claude Desktop／Claude Code 每隔幾秒就會跑 `git status` 等唯讀指令做簿記。原本這些 git 經 `f8-offload` 移到獨立 tracer，仍要為每個路徑類 syscall 停一次。P1 只改這一段：

- `~/.local/bin/git`（`shard/f8-git`）在開關打開時，讓 f8-shard 改用 `proot-fp` 起新 tracer（`F8_SHARD_PROOT`），並只對那一個 git 預載 `libf8fp.so`。其他程式（終端機、Electron、Claude 的 Bash）全部照舊走 `out8/`。
- tracer 的 rootfs 與 bind 從現役 tracer 的 argv／environ 讀；看到不認識的選項、奇怪的 bind 寫法或沒有 rootfs，就走舊路（fail closed）。
- 安裝目錄：`~/build/proot-fast/outfp-20261201-9e8e24e3/`（唯讀），雜湊見 `deploy-record.txt`。
- 開關：`/root/.config/f8fp/enabled` 寫著安裝目錄；有 `disabled` 就關。關閉只要 `touch /root/.config/f8fp/disabled`（Termux 側的路徑寫在 f8-git 的註解裡）；完全還原用 `~/.local/bin/git.pre-fp-20261201`。

## 自動保護
1. **不在 proot-fp 上就關**：新 tracer 起來後、git 執行前檢查 `/proc/<TracerPid>/exe`；不是 proot-fp（f8-shard 沒起成，f8-offload 原地執行）就寫 `disabled` 並記 log。這次 git 仍正確，因為函式庫在其他 proot 底下會保持關閉。
2. **抽樣比對**：約每 50 次抽 1 次，在背景依序跑「舊路、快速通道、舊路」。只有兩次舊路結果相同、快速通道不同才算不一致，此時寫 `disabled` 並保留三份輸出。這樣工作樹在比對途中被改動也不會誤判。
3. **glibc 版本鎖**（新增，gate 12）：執行中的 glibc 不是編譯時那一版，函式庫就不啟用。`apt upgrade` 換掉 glibc 後會自動退回 PRoot。
4. **子程序不繼承預載**（新增 `F8FP_STRIP_PRELOAD`）：函式庫在 git 啟動時移除 `LD_PRELOAD`。git 叫起的 Termux 程式（textconv、gpg 等）才不會因為 bionic linker 拒絕 glibc 預載而起不來。

## 上線前關卡（`reg-p1-final.log`，全部通過）
| 項目 | 結果 |
|---|---|
| 審查案例 | `REVIEW_RESULT unexpected=0` |
| stat 差異（124 組） | 0 差異；5 個紅色對照全紅 |
| 開檔／讀目錄差異（146 組） | 0 差異；10 個紅色對照全紅 |
| glue（bind 上層不存在） | stat、開檔都是 0 差異；`mut-noglue` 紅 |
| review-2 探針（fork 中開檔、`fdopendir(O_PATH)`、取消點） | 與無預載相同；審查前版本紅 |
| glibc 版本鎖 | 本版 `on=1 gate=99`；假裝 glibc 2.38 的變種 `on=0 gate=12`（RED-OK） |
| 多執行緒壓力 240 s（8 執行緒、無計時器） | stat 2,382,962、open 597,754、讀目錄 59,592、cwd 切換 247,650、fork/exec 45,614；**0 不一致**（比對含 mtime／ctime） |
| 多執行緒壓力 60 s（加 100 Hz 計時器訊號） | 142 次訊號中查詢；0 不一致 |
| 並行 `git status` 4 迴圈 | 887 次，0 不一致 |
| 現役 fast9+09c 對 proot-fp（兩邊都不預載） | 124 組 0 差異 |
| 相容性 | headless Chromium 截圖正常；另 9 項相同 |
| Electron | 沒有崩潰 |

壓力測試另有對照：沒有預載的控制組 0 不一致，拿掉 uid 改寫的 `mut-nouid` 必須出錯，實際 rc=1、15 秒內 85,126 個不一致。

## f8-git 本身
- `tests/test_f8_git_fp.sh`（離線、假的 f8-offload）19/19；5 個變種各自讓 1–3 項變紅（`f8-git-mutants.txt`，變更內容見 `f8-git-mutants.diff`）：
  - 拿掉「其他選項走舊路」
  - 拿掉安裝路徑的 `..` 檢查
  - 拿掉 tracer 是否為 proot-fp 的檢查
  - 拿掉奇怪 bind 寫法的檢查
  - 拿掉 `F8FP_STRIP_PRELOAD`
- 原有的 `tests/test_f8_git.sh` 12/12。這次加上 `F8FP_CONF=/nonexistent`，避免現役開關影響舊路徑案例。
- opus 兩輪審查。主要問題（SIGKILL 會留下孤兒程序、rc 3 時靜默退回舊路）都已修正並補測試。

## 端到端（`e2e-p1.txt`，16:00 重跑）
真實的 f8-offload、f8-shard、proot-fp 與 git，父程序偽裝成 Claude Desktop。每個 repo 跑 3 輪，時間單位 ms：

| repo | 舊路 | 快速通道 | 輸出 |
|---|---|---|---|
| clinic | 698 / 285 / 357 | 244 / 251 / 249 | 逐位元組相同 |
| waydefu-GPU | 1851 / 742 / 800 | 309 / 304 / 252 | 逐位元組相同 |

- 兩邊都含 f8-offload 開 shard 的固定成本，約 200 ms。
- `.git/index` 的 mtime／ctime 沒變，代表快速通道不會讓 git 改寫 index。
- 函式庫統計 `on=1 gate=99`；waydefu-GPU 每次約 1 萬次自答、18–41 次交回 PRoot。

## 小指令有沒有變慢（`execperf.txt`）
在 proot-fp 下，每格啟動 200 次，跑 3 輪，單位 ms：

| 指令 | 無預載 | 預載 |
|---|---|---|
| `/bin/true` | 4.8–6.5 | 4.1–6.1 |
| `git rev-parse HEAD` | 8.3–11.3 | 8.2–8.8 |
| `git status` | 748–752 | 78–84 |

函式庫初始化沒有讓短命程序變慢。

**工具錯誤留痕**：`g-execperf.sh` 的輸出標籤原本寫「x0.1 ms per launch」，但算式實際是微秒。原始輸出原樣保留在 `execperf.txt`，上表已換算成 ms。腳本標籤已修正。

## 上線後
- 15:08 啟用。到 15:55 抽樣 2 次，都 `sample ok`（`deploy-record.txt`），沒有產生 `disabled`。
- 使用者在 clinic 專案實際使用中。

## 限制
- 只涵蓋 Claude 自己的唯讀 git（status／diff／ls-files／log／grep／blame／ls-tree／rev-list／show）。Claude 的 Bash、終端機、Electron 都還沒用上快速通道（P2／P3 另行決定）。
- 每次呼叫仍有 f8-offload 開 shard 約 200 ms 的固定成本。常駐暖 tracer 是另一個題目。
- PRoot 下有計時器的多執行緒程式吞吐量會大跌，有沒有快速通道都一樣（既有問題）。
- 沒驗證：長時間 soak；glibc 真的升級時的行為（只用變種模擬）。
