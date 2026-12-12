---
name: f8-widgets-external-display
description: F8 外接小工具 09-26 修好：mDNS 在這支手機查不到 adb → f8-adb-port 改掃埠＋adb 協定驗證＋快取；滑鼠描述碼要從 Event Hub 區塊抓；setsid 要 -f
metadata:
  type: project
---

2026-09-26 晚上檢查修正（紀錄 `evidence/session/daily/F8-WIDGETS-CHECK-20260926.md`）：
- **mDNS（zeroconf `_adb-tls-connect`）在這支手機查不到**，連原版都逾時。`$PREFIX/bin/f8-adb-port` 已改成：快取 `~/.cache/f8-adb-port.last` → 平行掃 Wi-Fi IP 30000–50000 → 候選埠必須在 127.0.0.1 連得上、不是自連，而且對 adb CNXN 回 STLS/CNXN/AUTH → mDNS 備援。有快取時 0.08 s，冷啟動約 2.4 s。**光看「埠開著」不夠**（44319 就是別的服務）。
- 無線偵錯常被 Wi-Fi 漫遊關掉（[[adbwifi-roaming-disable]]）；小工具失敗時先確認它開著。
- Android 16 `dumpsys input`：InputReader 的「Device N:」區塊沒有 Descriptor；描述碼在 Event Hub 的「N: 名稱」區塊（兩邊編號不同）。這個 build 的 `service call input 42` = addUniqueIdAssociationByDescriptor（baksmali 看 framework.jar 的 IInputManager$Stub）。
- 背景叫常駐程式要用 `setsid -f`：`setsid X &` 會讓父 shell 永遠等 X（舊桌面 proot 因此殘留）。**09-27 Termux 重開後已驗 PASS**：shard-daemon PPid 1，只剩日常（父 com.termux）＋分流（父 daemon）兩個 proot-fast8，沒有 0 tracee 殘留；檢查腳本 `evidence/session/daily/list-proot-tracers.py`。PRoot 內 /proc/uptime 與 /proc/stat btime 是假的，別拿來算啟動時間。
- **Termux 重開會清空 $PREFIX/tmp**（com.termux pid 不變也會清）→ 常駐程式的 flock lock 檔被刪，`setsid -f` 起的舊常駐程式活下來睡在已刪除的 fifo 上，每次重開多一個（09-27 發現 3 個）。fix 3（shard-daemon.sh `read -t 60`＋`/proc/$$/fd/9 -ef lock` 不同就退出）09-27 10:44 已部署，紀錄 `evidence/session/proot/SHARD-DAEMON-FIX3-20260927.md`。改正在跑的 bash 腳本要用 cp＋mv 原子替換（bash 邊跑邊讀 fd 255）。
- **fix 4（09-27 10:55）**：常駐程式開分流原本會把 fd 9（flock）／fd 3（fifo）繼承給整棵 app 樹 → 常駐程式死掉後新的拿不到 lock，每次分流走 am（+1 s）直到分流結束。現在 `setsid … 3>&- 9>&-`；現役 sha `8becae04`。**別在分流還活著時殺常駐程式**（舊分流樹仍握舊 lock，要先移開 lock／fifo）。數常駐程式用 cmdline 開頭比對，否則會算到自己的 shell。
- 外接螢幕是 HDMI、displayId 19、1920×1080，X root 1920×980（工作列佔 100 px）；換螢幕時 uniqueId 沒變（推測跟著轉接頭）。
- 實測用 5038（`ANDROID_ADB_SERVER_PORT=5038` 從 Termux 那側），別碰使用者的 5037；測完 kill 5038。

- 09-26 另加第 4 個小工具「F8 自動」（`$PREFIX/bin/f8-auto`）：有外接螢幕就 f8desk-external＋背景綁滑鼠，沒有或無線偵錯沒開（f8-adb-port 限 4 s）就 f8desk；原本三個不動。
- 12-12 「F8 自動」併入「F8 工作站」：桌面沒開時工作站直接跑 `f8-auto`；已開著的選單多一項「重啟音訊」（`f8-pulse-restart`）。小工具共五個，來源在 `core-src/f8-tools/termux-shortcuts/`；舊的「F8 自動」「F8 工作站」在 `~/.shortcuts-backup-20261212/`。

**Why:** 小工具壞了使用者只會看到「沒反應」或「ADB 連線失敗」；原因分散在 mDNS、dumpsys 格式、寫死的埠。
**How to apply:** 小工具再出問題，先跑 f8-adb-port（看 rc／埠），再用 5038 讀 dumpsys display／input。相關：[[tracer-shard-v7]]。
