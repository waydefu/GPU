---
name: phantom-process-killer
description: 新手機裝 Termux 桌面必做「停用子程序限制」；沒關時桌面約 3 秒就自己消失，HyperOS logcat 看不到原因
metadata:
  type: reference
---
Android 12+ 的 phantom process killer 會殺掉 Termux 底下的子程序（proot、X、xfce、Electron）。
2026-09-26 在 POCO F6 上的症狀：小工具開桌面，畫面出現一下就消失，每次約 3 秒；logcat 被 HyperOS 壓掉，沒有任何 Termux 訊息。
能回推的只有 `$PREFIX/tmp/fcitx5.log`：連上 `:1` 後 3 秒就開始 Unloading；dbus-launch --exit-with-session 會把整個 session 收掉。

**How to apply:** 在新裝置上裝這套時，把「開發人員選項 → 停用子程序限制」列為第一步，由使用者自己點，因為這是系統設定。
檢查方式（唯讀）：`getprop persist.sys.fflag.override.settings_enable_monitor_phantom_procs` 應為 `false`。
`settings get global settings_enable_monitor_phantom_procs` 在 Android 16 上是 null，不能拿來判斷。
F8 和 F6 目前都是 false。相關：[[latest-handoff]]、[[device-run-hazards-20260923]]。
