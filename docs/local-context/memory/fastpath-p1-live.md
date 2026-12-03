---
name: fastpath-p1-live
description: 12-01 15:08 快速通道 P1 上線：Claude 的 git 簿記經新 f8-git 走 proot-fp＋libf8fp；開關 /root/.config/f8fp/enabled、關閉 touch disabled、備份 git.pre-fp-20261201
metadata:
  type: project
---

2026-12-01 15:08，使用者授權「完成後沒問題就上線，我用診所專案體驗」。

- 上線內容：`~/.local/bin/git`（f8-git P1，sha `10628139…`）；`~/build/proot-fast/outfp-20261201-9e8e24e3/`（proot-fp＋loader＋libf8fp，唯讀）；開關 `/root/.config/f8fp/enabled`。
- 關閉：`touch /root/.config/f8fp/disabled`。完全還原：`cp ~/.local/bin/git.pre-fp-20261201 ~/.local/bin/git`。
- 自動保護：git 不在 proot-fp 上就自動寫 `disabled`；每 50 次抽 1 次「舊、新、舊」比對；glibc 升級則函式庫自動關閉。log 在 `/root/.config/f8fp/log`。
- 端到端：clinic 346→247 ms、waydefu-GPU 750→310 ms，輸出逐位元組相同，index 沒被改寫。

**Why:** 第 1–3 刀只在隔離環境；P1 是第一個真正進日常的部分，範圍收窄到 git（fable 裁決：收益最集中、子程序可控、避開 bionic 問題）。
**How to apply:**
- 使用者回報異常就先 `touch disabled`。
- 改 f8-git 要同步 `waydefu/GPU` 的 `core-src/f8-proot-fast/shard/f8-git`（目前還沒推）。
- 下一步：P2（所有 Bash 改用 proot-fp，只有 git 掛 lib）、常駐暖 tracer。
- 計畫與上線紀錄：`docs/FASTPATH-ROLLOUT-PLAN-20261201.md`；坑：PITFALLS-LOG F1–F5。相關：[[ptrace-step1b-open-dir]]。

上線證據與原始碼已進 `waydefu/GPU` main：PR #71 合併 `2247319`（報告 `FASTPATH-P1-LIVE-20261201.md`；HANDOFF 列為 P1 LIVE）。
