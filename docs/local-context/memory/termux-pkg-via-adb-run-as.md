---
name: termux-pkg-via-adb-run-as
description: Termux 原生 apt/pkg 在 PRoot 會被 root 檢查擋；用 adb run-as com.termux 以 Termux uid 執行即可
metadata:
  node_type: memory
  type: reference
  originSessionId: 2a86b333-976c-4d85-a50e-c4ea4c52b50a
  modified: 2026-09-24T01:35:29.981Z
---

PRoot 內身分是假 root，Termux 的 apt 直接拒絕（"Ability to run this command as root has been disabled"）。
本機 Termux 是 GitHub 版、`DEBUGGABLE`，所以 `adb -P 5038 -s <serial> shell run-as com.termux ...` 拿到 uid 10365（Termux 本身）。
2026-09-24 用這條路裝了 glmark2 / vkmark（+assimp、libjpeg-turbo、xcb-util-wm），dpkg --audit 乾淨。

環境要自己帶（env -i）：`HOME=/data/data/com.termux/files/home PREFIX=$P PATH=$P/bin TMPDIR=$P/tmp LD_PRELOAD=$P/lib/libtermux-exec.so`，`$P=/data/data/com.termux/files/usr`。

**Why:** 使用者提醒「用 adb 應該能裝」；我原本以為只能叫使用者在原生 Termux 手動跑。
**How to apply:** 需要 Termux 原生套件操作時，先 `apt-get install -s` 模擬（確認 0 upgraded / 0 removed），再真的裝；下載仍須先告知並取得同意。adb 會換網段，失聯就 mdns 重探（見 [[device-run-hazards-20260923]]）。
