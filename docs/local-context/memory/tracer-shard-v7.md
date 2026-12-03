---
name: tracer-shard-v7
description: 主線 A：日常卡頓＝Electron 啟動塞滿單執行緒追蹤器；修法 f8-shard（每個重 app 自己一個 proot 追蹤器）＋ proot-fast7（跨追蹤器 D-Bus）；TRACER-SHARD-01 SHARD_REMOVES_STUTTER，日常已套用（09-26）
metadata:
  node_type: memory
  type: project
  originSessionId: 15593d4c-0bff-4617-8ec3-20c0b027bf16
  modified: 2026-09-25T13:08:43.619Z
---

2026-09-25 使用者說「主線兩個都處理」（A 日常卡頓、B EXA）。

- **原因（描述，對已凍結 Part A 資料）**：v6 的 60 次 fstatat 停頓有 59 次落在追蹤器滿載的秒，集中在 Cursor／Hermes 啟動。
- **f8-shard**（fork `tests/tracer_shard/`，本地 commit `27f72e5`；Termux 端 `~/build/proot-fast/shard/shard-run.sh`）：
  讀呼叫者追蹤器的 argv／environ／rootfs，經 TermuxService 重建同一個追蹤器跑程式；app pid 由 guest bash 寫進 job 目錄（別在日常追蹤器下掃 /proc）。
  `F8_SHARD_PROOT` 只供測試換 proot。`setsid` 可能 fork，`$!` 不一定是 f8-shard 本身。
- **跨追蹤器 D-Bus 會失敗**：fake_id0 的 SO_PEERCRED 只認自己的 tracee → **proot-fast7**（`out7`，sha `4f9d10ad`）修；v7 smoke 與 v6 逐字相同。
  SysV IPC（--sysvipc）仍是每個追蹤器各一份。
- Electron renderer 沿用 zygote 的 cmdline（永遠不會出現 `--type=renderer`）；VS Code 系的輔助程序用同一執行檔且無 `--type=`，別用 cmdline 猜主程序。
- **TRACER-SHARD-01 凍結**（`evidence/session/proot/TRACER-SHARD-01-FREEZE.md`，PR #32）：P S S P P S；T1 `SHARD_REMOVES/REDUCES/NO_CLEAR_EFFECT`。
  日常 09-25 21:37 起是 **proot-fast7**（使用者自己跑 apply-v7-f8desk.sh＋重開；pid 29525 sha 4f9d10ad），跨追蹤器 D-Bus 對真實日常 bus 實測成功。
  **結果 2026-09-26 01:30：`JUDGED` → `SHARD_REMOVES_STUTTER`**（P E 20/20/18、S E 0/0/0；T0 CONTROL_REPRODUCES、T2 X_SERVER_NO_STALLS）；
  p-01 被觸控作廢、p-r1 補上。P 日常追蹤器峰值 0.94–1.16 核、fstatat p99 71–80 ms；S 日常 0.02–0.04 核、fstatat p99 ~1 ms。
  凍結 §12、`evidence/session/proot/tracer-shard-01/`、PR #32（c803ef3）。
  **2026-09-26 01:38 使用者自己套用（日常已分流）**：`~/build/proot-fast/shard/apply-shard-launchers.sh`（桌面內執行）裝 `/usr/local/bin/f8-shard`（sha 須 b2f11d3d），
  在 cursor-gpu、hermes-gpu、**hermes-desktop-f8**（Hermes 桌面圖示直接 exec Hermes，不經 hermes-gpu）開頭加分流區塊，備份 `*.bak-20260926-shard`；
  f8-shard rc 3（拒絕）就退回原地啟動；`F8_NO_SHARD=1` 略過。副本與假啟動器已測：預設分流、NO_SHARD 日常、拒絕退回日常。
  **套用後**：任何量「不分流」（P 組、Part A 類）的實驗都要設 `F8_NO_SHARD=1`，否則 P 會被自動分流（判定器會判 INVALID）。
- **ChatGPT／Codex＋ChatGPT Web（09-26）**：Codex＝ChatGPT 桌面版（`/usr/bin/chatgpt`→套件的 `codex-launcher`，不能改）；ChatGPT Web＝`chatgpt-web`→`/usr/local/bin/hermes-chrome`（背景 Chromium＋CDP 9222，Hermes 自動化共用）。
  套用腳本 `~/build/proot-fast/shard/apply-shard-chatgpt.sh`（新 `~/.local/bin/chatgpt-f8`、改兩個自用 .desktop＋覆蓋系統選單項、桌面圖示重算 xfce-exe-checksum（＝檔案 sha256）維持信任、
  hermes-chrome 的背景 Chromium 改經 f8-shard）；假根目錄測試全過、chatgpt-f8 直接執行分流成功、HERMES_CHROME_SHARD_TEST_PASS。**09-26 使用者已執行、已核對（與測試版逐位元相同、桌面圖示信任 OK）；備份 `~/.local/share/f8-shard-backup-20260926/`**。
  注意：ChatGPT renderer 會改名 `--type=renderer`（Cursor／Hermes 不會）；直接用 f8-shard 叫已加區塊的啟動器會分流兩層（測試要設 F8_SHARDED=1）。
- 主線 B（EXA）：先處理 [[xfce-runner-telemetry-firehose]]（Part B 的 X3 CPU 被 telemetry 灌水）→ 凍結 telemetry 關的 C／GT 重量；simpleperf 要使用者自己 setprop perf_harden 0。

**Why:** 修法與阻礙都是實測／原始碼證實；日常切換是使用者的決定。
**How to apply:** 接手先看使用者是否已同意 v7、ADB 是否恢復；見 [[xfce-v6-baseline-results]]、[[proot-kompat-traps-futex]]、[[mainline-priority-20260925]]。
- **分流的啟動成本（09-26 14:24 現場量）**：`f8-shard /bin/sleep 3` 的 F8_SHARD 行在 +1.05–1.12 s 出現 → **每次分流多約 1 s**（推測多半是 app_process 版 `am` 的啟動）；追蹤器 RSS 約 9 MB。
  **陷阱**：立刻結束的程式（`/bin/true`）要 4.1 s——app 已結束時 TracerPid 檢查迴圈仍重試滿 30×0.1 s（f8-shard 第 64–72 行，沒有「/proc/$APP 不在就停」）。
  自動分流前要修（Electron 的第二實例轉交、`cursor --version` 這類都會立刻結束）。使用者 09-26 同意終端機也要分流、正在規劃 proot 層自動分流（Electron 認 `v8_context_snapshot.bin`）。
- **2026-09-26 16:25 自動分流做完：AUTO-SHARD-01 `AUTOSHARD_RULES_PASS`**（`evidence/session/proot/AUTO-SHARD-01-RESULT.md`）。proot-fast8（out8 sha `10121cc4`，patch 只改 execve/shebang.c：Electron＝同目錄有 v8_context_snapshot.bin、終端機＝xfce4-terminal／xterm → 虛擬 `#!f8-shard --auto=`），
  f8-shard v2＋`~/build/proot-fast/shard2/`（shard-daemon 常駐 → 分流 0.12 s；3 秒 bug 已修；job claim）。stdout／stderr 是 pipe、`--type=`、`--remote-debugging-pipe`、ELECTRON_RUN_AS_NODE、同目錄 helper、舊明確區塊都不分。
  **尚未換進日常**：使用者在桌面跑 `shard2/apply-v8-autoshard.sh`＋重開 F8 工作站（會關掉 Claude Desktop）。認 Chromium 程序別用 /proc/environ（setproctitle 會弄亂），用追蹤器＋規則 log。
- **2026-09-26 16:41 已套用**（apply-v8-autoshard.sh，使用者在 Termux 跑被拒兩次後由 Claude 在桌面內代跑）：/usr/local/bin/f8-shard＝v2（7158e011，v1 備份 b2f11d3d）、f8desk／f8desk-external 選 out8＋export PROOT_F8_AUTOSHARD（備份 .bak-20260926-v8）。**重開 F8 工作站才生效**；重開後驗：/proc/<日常 tracer>/cmdline 是 proot-fast8、environ 有 PROOT_F8_AUTOSHARD=1、daemon.pid 活著、開 Claude／終端機後 autoshard.log 有 shard 行。
- **陷阱（09-26 16:50）**：proot-distro login 只把呼叫者的 `PROOT_NO_SECCOMP`／`PROOT_VERBOSE`／`PROOT_L2S_DIR` 交給 proot（login/__init__.py ~477）；在 f8desk export 的 `PROOT_F8_*` 會被丟掉 → 第一次套用後日常是 proot-fast8 但自動分流沒開。
  修法：`PD_PROOT_BIN=out8/auto/proot-fast8`（包裝程式 sha f1c211fd，設變數後 exec 真正的 binary；同 basename 讓 proot-distro 的 comm 比對不壞），腳本 `shard2/apply-v8-fix1.sh`（Termux 可跑）。**改日常 f8desk 會被自動模式分類器擋，要使用者自己跑。** 驗證「變數有沒有傳到」要實際 login 後讀 /proc/<tracer>/environ，別只看 f8desk。
- **17:05 自動分流在日常生效**（fix1 後重開驗證）：日常追蹤器是 proot-fast8＋PROOT_F8_AUTOSHARD=1；Claude Desktop 自動分流（log `shard electron`）；本 session 的 shell 在分流追蹤器下。
