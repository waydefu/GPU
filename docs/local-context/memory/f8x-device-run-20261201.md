---
name: f8x-device-run-20261201
description: "12-01 晚 F8-X 手機實驗全包結果（PR #76）與任務包在裝置上的 5 個工具缺陷；再跑 device-packs 前必讀"
metadata:
  node_type: memory
  type: project
  originSessionId: 91f5b128-e752-4ac3-b3cf-82f261606229
  modified: 2026-12-02T10:53:30.067Z
---

2026-12-01 21:00–21:50 依 `13-DEVICE-RUNBOOK.md`（PR #75）跑完：DP-00 VALID、CA1A CHOREO_DOMINANT、CA1B NOT_GO（v2 0.199× 但 SIGPIPE 語意差 2 項）、DP-01 先導 UNDERPOWERED（n=50>12，4b 未跑）、GITCFG null、CA3 D2 INCONCLUSIVE 1.178×、EXITKILL D4 PASS。證據 PR waydefu/GPU#76，總表 `evidence/session/f8-x/DEVICE-RUN-20261201.md`；job 目錄在 Termux home `f8x-*-20261201-*`，啟動器產生器 `~/f8x-runs-20261201/{mklaunch.sh,fillhdr.py,snap.sh}`。

**Why:** 雲端乾跑抓不到的裝置差異，下次照手冊直接跑會再踩。
**How to apply:** 再跑任何 `device-packs/` 前：
- `f8x-guard.sh` 的 `cpu*` 會讀到 `cpu-hw-trip-0/1`（恆 95000）→ 用 `F8X_THERMAL_ROOT` 鏡像排除。
- `/sys/class/power_supply/battery/temp` 對 app UID 讀不到 → 用 `battery` thermal zone 換算檔＋`F8X_BATTERY_TEMP`（使用者 12-01 同意）。
- `termux-bg-run` 只收一個腳本、不帶參數 → 每個 job 寫 `launch.sh`。
- EXITKILL runner 用 Termux clang 編 `fast9_regress` → Bionic、guest 執行不了 → 用 guest gcc 預編 glibc 版。
- 手機的「效能模式」開著時，突發負載會讓熱點感測器（`cpu-1-1-1`）在 2 秒內衝到 87–93 °C，**有沒有半導體製冷都一樣**，guard 的 85 °C 規則就會中止（CA1B 第二輪 A2、A3）。關掉後峰值約 52 °C，A4 跑完判 GO。這個模式不改 `scaling_max_freq`，所以從 cpufreq 看不出來；計時包開跑前要請使用者確認效能模式已關，可用 `~/f8x-runs-20261201/burst-probe.py` 先量。使用者 12-02 表示日常用平衡模式，所以 85 °C 門檻不調（使用者沒有要求效能模式版的實驗）。
- 第二輪（12-02，PR #79）：CA1B A4 = GO（v2 0.16×、stops 0.015×、語意全過）；EXITKILL 因 zip 與標籤整棵樹相同，沿用 D4 PASS；GITCFG v2 確認 system 層對 Bash 工具的寫入可用。
- **更正（12-01 晚，第二輪前驗證）**：首輪說「guest 繼承被忽略的 SIGPIPE、fast9 沒收 6c8b9ad」是錯的。現役 zip 的 `event.c` 已經有 6c8b9ad，guest 的 SigIgn 也沒有 PIPE。真正原因是 **termux-bg-run（TermuxService 背景路徑）讓子程序的 SigBlk 含 SIGPIPE（0x80001206）**，被阻擋的訊號跨過 exec 繼承下去，寫端拿到 EPIPE。f8d4／f8d5 在子程序清空遮罩，所以跟參考端不同。日常 Claude Bash 的 SigBlk＝0x2，沒有阻擋。量 SigIgn 別用 rtk grep 或 Termux gawk，它們會自己忽略 SIGPIPE，用 sed。
- 補丁 16 對現役 zip 是「已套用」，`patch --batch` 會自動反向套用，等於把重設拿掉；部署腳本 `deploy-proot-candidate.sh:117` 也用 `--batch`。
- `dp01-gen-runner.py` 從 Bash 跑會複製 shard tracer（少 `--kill-on-exit`）。
- 12-02 f8d7（B2 Rust）步驟 1（PR #84）：daemon 在 Termux 原生跑、要 Android 目標；guest 的 rustup 是 glibc 版不能用，使用者同意在 Termux 原生 `apt-get install rust`（1.100.1，PR #84）。`termux-bg-run` 預設 300 s 逾時，長任務要加 `--timeout`。f8d7 的允許清單是編譯期常數，DP-CA1B 要用 job 內 out8 路徑重建。步驟 2 A5（PR #85，疊在 #84 上）= GO（p50 0.153、stop 0.015、語意全過），與 f8d4 無效能差。治理檢查本地跑：`COMPARE_BASE=<origin/main SHA> GITHUB_SHA=<HEAD> GITHUB_EVENT_NAME=push`（pull_request 模式要 merge commit）。
- 12-02 DP-FCNG A1 準備（job `~/f8x-dp-fcng-20261202-A1`）：chroot-ng a41aa92 probe 兩項過；在 PRoot 下 apk 裝的硬連結是指向主機絕對路徑的 l2s 符號連結，chroot-ng 解析不到（gcc not found）→ prep3 換成一般檔案副本。**上游 `make test`（Termux 原生）跑到 M5b 時手機整機重啟**（16:04 log 中斷、尾端 NUL、16:08 開機），因果未證實；Stable :1 PID 因重啟變 26480。M5b 單獨重跑（fsync log＋ADB logcat 串流）NON-REPRODUCED。**整機重啟後效能模式會被打開**（A1 91.5 °C 中止；預檢 38 °C 起跳仍 92.6 °C）。A2 = INCONCLUSIVE（W2 exec 1.449、W3 find 0.53、W5 git 0.512），PR #86 疊在 #85 上。無線偵錯會自己關，計時前先確認。
- 12-02 D1 部署：設計 PR #87（16-D1-DEPLOYMENT-DESIGN.md，f8-offload→f8c5→f8d7，失敗一律退回 v1；§13 supervisor 卡死監測＋對帳）、P0 證據 PR #88（現役未變，daemon 已停；已裝 /root/.local/bin/f8c5 v1、~/build/f8d7/）。審查 opus×1＋fable×2，第三輪修完 M1–M4。**D1 已上線 2026-12-02 18:50**（PR #89）：/root/.local/bin/f8-offload＝D1 版 037b9e5e，備份 f8-offload.pre-d1-20261202（e0640953）；開關 /root/.config/f8d7/{enabled,disabled}；daemon＋supervisor 在 $PREFIX/var/run/f8d7；觀察 24 h，檢查 `bash ~/f8x-d1-p1-20261202-A2/observe.sh`。回退：Termux touch rootfs/root/.config/f8d7/disabled。教訓：清理程序不要比對命令列文字（會命中自己的 f8-offload 包裝），用 pidfile/comm/starttime/environ。
- 使用者 12-01 嫌熱態穩定太久，指示不等；有外接散熱。
相關：[[fastpath-p1-live]]、[[tracer-shard-v7]]、[[verify-before-device-runs]]
