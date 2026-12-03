---
name: claude-context-trim-20261129
description: 11-29 依 Boris Cherny 訪談做 Claude 常駐上下文精簡＋消融測試：first-call 91k→83–85k，五題 Haiku 前後都 PASS；回退檔 *.pre-trim-20261129
metadata:
  type: project
---

2026-11-29，依 Boris Cherny 的訪談〈We Cut 80% of Claude Code's Prompt〉（逐字稿需在 Chrome 讀，WebFetch 只拿得到標題），對 Claude Code 每次會話固定載入的內容做精簡與消融測試。報告在 `GPU加速/evidence/session/agent-config/PROMPT-OPTIMIZATION-20261129.md`；凍結的評分標準在同目錄的 `ABLATION-CRITERIA-20261129.md`；量測工具是 `measure_session.py`。

做了什麼：
- 主記憶索引移出 33 筆已暫停的 GPU 研究條目，放到 `archive-gpu-research.md`。
- 專案 `AGENTS.md` 的 ART JIT 段與子代理段改成指向共用記憶的精簡版。
- `~/.claude/CLAUDE.md` 從 110 行精簡到 55 行；f8-workstation 改成碰裝置、GUI 時才讀。
- 17 個少用技能設為 `name-only`。
- hybrid2 hint hook 加一句「成功的結果不要再用 Bash 重算」。

結果：first-call 91k → 83–85k token；P1–P5（hybrid2、紅線、派工、null 紀律、記憶回顧）前後都 PASS。

**Why:** 每條常駐指令每次 API 呼叫都會被讀一次；多輪任務累計可省 20–36%。
**How to apply:** 下次換新模型或約六個月後，重做一次「刪除→用同一組題目測→反覆出錯才加回」，題目和量測工具直接沿用。測題用 Haiku 新會話；P2–P5 用 plan 模式。背景會話通知觸發的回合不能開新會話，要等使用者發訊息的回合。題目跑完記得封存測試會話：閒置會話每個仍佔 120–330 MB。回退方式是把 `*.pre-trim-20261129` 複製回原檔。相關 [[completion-gate-rule]]、[[hybrid2-readonly-first]]。

**12-01 追記：** first-call 回升到 98.5k（Opus）。增量主要來自桌面版帳號帶入的東西（不在 settings.json）：superpowers 外掛（SessionStart 長文＋15 技能）、data 外掛、Adobe／Figma／Outlook 等連接器約 330 個延遲工具名。使用者 12-01 已停用 superpowers（與高自主／Ponytail 衝突）；連接器與 data 外掛使用者選擇「先不關」，別再主動提。Hook 共 6 個：rtk（PreToolUse Bash）、hybrid2-prompt-hint、Ponytail 3 個、superpowers 1 個（已移除）。
