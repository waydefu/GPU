---
name: gpt-config-optimization-20261129
description: 11-29 Sol 做的 GPT 側指令最佳化：改 7 檔、前後判定相同、429 中斷；基線與還原指令、Codex CLI bwrap 與 Hermes stream-json 兩個框架坑
metadata:
  node_type: memory
  type: project
  originSessionId: 5bf7d885-d921-4efb-87d9-3925be6b6d6d
  modified: 2026-11-29T14:10:53.503Z
---

2026-11-29 21:26–22:02，Sol（Hermes `gpt-6.2-sol` xhigh）最佳化 GPT 側指令，22:02 遇到 ChatGPT 額度 429 中斷，報告由 Claude 整合：`GPU加速/evidence/session/agent-config/GPT-OPTIMIZATION-20261129.md`。

- 改了 7 個檔：專案 `AGENTS.md`（Entry order 改成依任務範圍；Claude 也會讀）、`~/.codex/AGENTS.md`（10.6→8.2 KB）、`~/.hermes/SOUL.md`、`hermes-luna-subagent-sop`，以及 Hermes skill `codex/SKILL.md`、`cli-reference.md`、`project-context-files.md`。
- 基線 `/root/.agent-config-baselines/gpt-20261129-2132/`，用 `restore.sh --dry-run|--apply` 還原。
- 對照：Hermes 與 Codex 各兩題短題，前後判定相同。官方承認 6.2 較易漏報阻礙，但這次的題目沒有觸發。
- Claude 用新版專案 `AGENTS.md` 補跑 P2／P5（Haiku），兩題 PASS。第一次呼叫多出的約 3k token 幾乎都來自產品端加長的 `Artifact` 工具說明（+11.7 KB），不是規則。要拆解 first-call 差異，比對會話 jsonl 的 `api-request-shape` 各工具大小。
- 框架坑：
  - Codex CLI 用 `-s read-only` 時，shell 在 PRoot 會因 bwrap 建不了命名空間而失敗，只剩 MCP 可用。
  - Hermes v0.23.4 的 `--format stream-json` 會拒絕 `--run-budget`，要改用 `--cli --oneshot -Q`。
  - Hermes 每次都會去找名稱寫錯的 ponytail skill。

**Why:** 下次再做 GPT 側最佳化時，可以直接沿用基線、題目與評分程式（`GPT-EVAL-RUNS-20261129/`）。
**How to apply:**
- 評分程式也要放進凍結雜湊；這次的 `gpt-opt-score.py` 沒有放進去，而且事後改過。
- 要測長任務的過早結案，得另外設計多步驟、會遇到失敗的題目。
- Codex 對照要嘛在桌面版做，要嘛先由使用者決定沙箱設定。
- 相關 [[claude-context-trim-20261129]]、[[completion-gate-rule]]。
