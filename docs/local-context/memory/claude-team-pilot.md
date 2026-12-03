---
name: claude-team-pilot
description: 11-30 Claude 團隊實測 6 個同時跑 0 卡頓並已安裝：f8-* 角色定義（寫入後下一輪才載入）、f8-heavy 佇列、f8-shot 截圖；上限改唯讀 8／writer 3
metadata:
  type: project
---

2026-11-30 使用者要研究「Claude 特化 4–6 位可審查、改碼、視覺驗收」的團隊。實測（scratch repo，數字與細節在 `mem:global/dispatch-roster` 最後幾段）：6 個子代理同時跑（4 writer＋2 opus 審查）0 次 event-loop-stall、tracer 最高 0.44 核、記憶體 −400 MB。sonnet 視覺驗收放過 blocker，opus＋「先逐項列出看到什麼」抓到。審查抓到 f8-mcp-lazy 與 f8-offload 的真 bug，已修。

**Why:** f8-offload 上線後子代理的 Bash 不再壓介面 tracer，11-28 定的「唯讀 4／writer 1」上限是在那之前定的。
**How to apply:** 11-30 22:20 使用者核准並已安裝：`~/.claude/agents/f8-{implementer,reviewer,visual-qa,scout}.md`（寫入後同一輪叫不到，下一輪使用者訊息後才出現；f8-scout 實測工具＝Read／Bash／ToolSearch／hybrid2，無 Edit／Write）；`~/.local/bin/f8-heavy`（全機一個 flock 佇列＋1500 MB 門檻，exit 75＝拒絕）與 `f8-shot [--full] <file|url> <out.png> [WxH]`（經 f8-heavy、預載 libnopci），測試 `~/.local/share/f8-shot/test_f8_shot.sh` 9/9；上限改為 Claude 唯讀 8／writer 3（各一 worktree）、外部 CLI 2、其他用戶端 4/1、重指令 1，5 份規則檔＋roster 已改、`f8-rules` 正則跟著改（備份 `*.pre-team-20261130`）。headless `claude -p` 在這台沒登入，不能拿來測 agent 定義。相關：[[claude-ui-lag-cold-scan]]、[[serena-lazy-proxy]]。
