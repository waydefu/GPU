---
name: adbwifi-roaming-disable
description: 家裡 Wi-Fi 有兩台 BSSID，手機每 10–15 秒漫遊一次；每次漫遊 AdbDebuggingManager 就把無線偵錯關掉（2026-09-26 logcat 實證）
metadata:
  node_type: memory
  type: project
  originSessionId: 2b576e5c-9ca6-4d82-b667-0e3596c80caa
  modified: 2026-09-26T02:51:31.928Z
---

2026-09-26 實測：手機 IP 固定 `<LAN-IP>`，但同一 SSID 底下有兩台 BSSID（AP1／AP2），
10:47 一分鐘內 `wpa_supplicant CTRL-EVENT-CONNECTED` 來回 3 次。每次關聯到另一台，43 ms 內
`AdbDebuggingManager: Detected wifi network change. Disabling adbwifi.`；10:37–10:47 共 10 次。
HyperOS 自己也印 `AmlWifiScoreReportInjector: current network is in roaming environment`。
IP 不變所以表面上看不出換網路。

另外兩件同日發現：
- 手機會「忘記配對」：金鑰正確（Termux key，fingerprint `3BC04004…E86C`）卻回 `SSLV3_ALERT_CERTIFICATE_UNKNOWN`，重新 `adb pair` 後恢復。
- `adb_find.py` 掃到的埠事後一連就 111：懷疑是對本機 IP 掃描時 TCP 自連（來源埠＝目的埠），未證實；
  scratchpad 的 `adbwifi_watch.py` 已用 `getsockname()==getpeername()` 排除。
- 5038 server 的 log 檔已被刪但 fd 還開著：讀 `/proc/<server pid>/fd/2`。

**Why:** 無線偵錯撐不過幾十秒，長時間裝置量測必然中途斷線、整批作廢。
**How to apply:** 裝置 runner 前先確認 lane 不會因漫遊斷掉（固定單一 AP，或改用使用者同意的其他 lane）；
連不上時先抓 logcat 找 `Detected wifi network change`，別先懷疑金鑰。見 [[device-run-hazards-20260923]]。
