---
name: proot-tracer-saturation
description: 日常桌面卡頓的主要嫌疑：PRoot 單執行緒追蹤器常駐 ~1 核滿載（未證明因果）；GPU 加速 X 碰不到它
metadata:
  type: project
---

2026-09-23 夜量到：只開 Claude Desktop + Claude Code 時，proot 追蹤器（proot-distro ubuntu，Threads: 1，
參數含 --link2symlink --sysvipc）就吃 0.97–1.01 核＝單執行緒滿載；Stable X 只有 0.03–0.14 核，
Claude Desktop（--disable-gpu）畫面行程 ~0.2–0.3 核、RSS 521 MB。同晚 Termux:X11 桌面與 Claude Desktop 視窗
先後卡死黑屏（使用者重開），手機端紀錄因重開機遺失。

**Why:** 使用者目標是「解決卡頓、解放 CPU」並否決了「預設 CPU」與「窄路由」；若瓶頸在追蹤器，
GPU 專案再怎麼修都解決不了卡頓。
**How to apply:** 先用 daily_sampler 證明「卡頓時追蹤器 100%＋X :1 往返尖峰同步」，再做可逆的 proot 設定實驗
（seccomp、sysvipc、link2symlink、重 app 改 Termux 原生）。交接：HANDOFF-NEXT-SESSION-20260923-NIGHT.md。
相關：[[gpu-path-slower-than-cpu]] [[lmk-kills-termux-stable]]

2026-09-24 PROOT-BENCH-01：只拿掉 socket 攔截（proot-fast）讓 Cursor 活動時追蹤器 0.40 → 0.28 核，總 CPU 只少 5–9% → `PROOT_FAST_NO_BENEFIT`。
追蹤器剩下的負載來自其他仍被攔的 syscall，尚未拆解。

2026-09-25 **已解**：根因是 kompat 白攔 futex 等（[[proot-kompat-traps-futex]]）加上 stat 類的兩次停頓；日常換成 proot-fast6 後，
追蹤器 30 s 窗 0.007 核（原版 0.360）。上面 ~1 核的數字是 09-23 原版 proot 的歷史紀錄。
