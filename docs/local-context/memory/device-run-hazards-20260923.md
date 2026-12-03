---
name: device-run-hazards-20260923
description: 2026-09-23 實測的裝置執行陷阱：鎖屏、mdns 舊 endpoint、Monitor 30 分鐘會殺子程序、/proc 迴圈殺到自己
metadata:
  type: feedback
---

- **螢幕暗掉／鎖屏時跑的結果無效**：Activity surface 變 1200×2464、X root 1200×2239、renderer 0 幀，
  composite 不進 Gate A（probe-03）。runner 前後都要查 `mWakefulness=Awake` 與 `isKeyguardShowing=false`。
  不可替使用者解鎖（需要憑證）；鎖屏時只做 host 端工作，裝置端用 `run-device-queue.sh` 等使用者解鎖。
- **mdns 會同時廣播舊 endpoint**（41637 refused、另一筆才是活的）：逐筆試 connect，不要只取第一筆。
- **Monitor 工具 30 分鐘上限會殺掉整條 pipeline**：長系列要 `setsid nohup` 背景跑，Monitor 只 `tail -F` log。
- **`for p in /proc/*` 配 `case "$cmdline" in *關鍵字*)` 會匹配到正在執行這段指令的 shell 自己**
  （指令字串裡就有關鍵字）——一律用完整前綴比對並排除 `$$`。
- **Termux 被殺／PRoot 重啟會清空 `/tmp`（含 scratchpad 與 `/tmp/p_r10_ledger`）**：terminate fixture 要重建，
  原始碼註解的指令少一個檔；正確是 `cc -O2 -o /tmp/p_r10_ledger tests/r10/p_r10_ledger.c tests/r8/r8_xcb_request.c -lxcb -lxcb-render`
  （在 fork `tests/` 下執行，產出 sha `2aca8ae1…` 與 runner 鎖定值相同，build 是確定性的）。
- **adb 35.0.2 沒有 mdns 子命令、PRoot 沒有 avahi daemon**：用 python `zeroconf` 瀏覽
  `_adb-tls-connect._tcp.local.`，逐筆試 connect（舊 endpoint 會一起被廣播）。`-H` 不會自動起 server，先 `adb -P 5038 start-server`。
- **遠端 `grep -c` 沒匹配回 exit 1**，經 adb＋pipefail 再接 `|| echo x` 會得到 `"0\nx"`。

**Why:** 每一條都在這一天燒掉過一次執行或造成誤判。
**How to apply:** 寫新 runner 前對照這份清單。
- **adb 不可放在 `safe-run.sh` 底下執行**（RLIMIT_AS 1 GB）：adb client 不會快速失敗，而是一路卡到 timeout
  （09-23 19:30 的空跑 11 秒變 34 秒，下一條 prlimit adb 卡了 10 分鐘，同時整個 Termux 凍結）。
  safe-run 只包主機端分析；裝置 runner 改用 `safe-run.sh --check-only` 預檢，本體以正常優先權執行
  （nice 19 也會讓延遲探針失真）。
- **runner 的 exit trap 在失敗時不清理**（opstream-g-01 實測）：`trap 'cleanup; b_cleanup; mg_stop' EXIT` 在 set -e 下，
  harness-lib 的 `cleanup` 回傳原結束碼（2/3）就中斷 trap，X3 與 mem-guard 會一直跑下去。寫成 `cleanup || true; b_cleanup || true; mg_stop`。
  run-oplat.sh / run-b3.sh 等同一系列 runner 都是舊寫法。
- **renderer 執行緒在 X3 程序內，comm 是 `main` 不是 `LorieRendererTh`**：`pthread_setname_np("LorieRendererThread")` 19 字元超過上限而失敗。
  用 logcat `gles-renderer: ... Initialized EGL` 的 tid 認定。X→renderer 是同程序兩執行緒的交接。
- **PRoot 裡啟動的 adb server 用錯金鑰會連不上**（2026-09-24 實測）：手機只信任 Termux 那把
  （`/data/data/com.termux/files/home/.android/adbkey`），PRoot 的 `/root/.android/adbkey`（`9272c45b`）沒配對。
  症狀：TCP 埠通、`adb connect` 只回 `failed to connect`，`/tmp/adb.0.log` 有 `No match for [...]`／`SSLV3_ALERT_CERTIFICATE_UNKNOWN`。
  server 若是別人從 Termux 側起的就正常；一旦死掉由 PRoot 重起就壞。修法：
  `adb -P 5038 kill-server; ADB_VENDOR_KEYS=/data/data/com.termux/files/home/.android/adbkey adb -P 5038 start-server`，不用重新配對。
- **Termux 的 pgrep／ps（procps-ng 4.0.7）把程序名截成 7 字**（2026-09-25）：`pgrep -x xfce4-session` 永遠失敗（它看到 `xfce4-s`）。
  Termux 端腳本要判斷長名稱程序，直接讀 `/proc/*/comm` 比對（bash `read`，不 fork）；`pgrep -f` 比對 cmdline 則正常。

- **adb exec-in 會提早返回**（2026-09-26 F6）：`adb exec-in run-as <pkg> sh -c "cat > f"` 在本機 stdin 關閉時就返回，裝置那頭的 cat 可能還在寫；緊接著讀回會拿到截短的內容。讀回驗證要輪詢，而且 `cat >` 會先清空檔案，**寫之前先備份**。
