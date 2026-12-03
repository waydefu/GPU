---
name: lmk-kills-termux-stable
description: 手機記憶體被吃光時 lmkd 殺掉 com.termux（Stable :1、日常桌面、Claude 全死）；主機分析與裝置測試本身都會觸發
metadata:
  type: feedback
---

2026-09-23 發生兩次，都等於碰了 Stable 紅線：

1. 16:17 主機端：Python 把 2.2 GB raw-logcat 整份讀進記憶體 → lmkd 殺 com.termux。
   已修：`tests/common/safe-run.sh`（MemAvailable 下限、RLIMIT_AS 上限、nice 19）＋所有 collector 串流化。
2. 17:08 **裝置端**：B.3 S 模式（staging，PROTO 未設）開跑 13 秒就開始記憶體壓力，40 秒後
   lmkd 先殺 com.termux.x11（Stable，當時不在前景 adj 400），再殺 com.termux。
   X3 是 com.termux 的子程序，它（和 Activity 的 AHB）吃的記憶體直接威脅整個 Termux。
   safe-run 只保護主機分析，**跑測試期間沒有任何東西在看記憶體**。
   事故紀錄：evidence/session/gate-a-a1/INCIDENT-20260923-LMK-KILLED-TERMUX.md 與 INCIDENT-20260923-2-LMK-B3-S.md。

**Why:** PRoot、Stable X、Claude、adb server、實驗版 X3 全在 com.termux 的程序樹下；手機缺記憶體時被殺的
是整個 Termux，不是肇事的那一支。實驗版 Activity 在前景時 Stable app 變成背景（adj 400），最先被殺。

**How to apply:** 主機分析一律經 safe-run.sh。裝置 runner 必須內建記憶體 watchdog（每 0.5 s 看
MemAvailable，低於下限立刻以 exact pid 結束 X3 並 force-stop 實驗版 app）才可以再跑。
會配大量 AHB 的模式（staging / S）在查清記憶體行為前不跑。使用者的日常環境被弄掉之後，
重新跑裝置測試前先取得明確同意。相關：[[device-run-hazards-20260923]]
