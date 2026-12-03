# Dispatch roster (cross-client, user-defined 2026-11-28)

Standing user request: proactively delegate safely-splittable work to subagents. The parent keeps architecture decisions, high-risk root cause, and final verification.

| Channel | Model | Use |
|---|---|---|
| Claude Code subagent (Agent tool `model:`) | `haiku` | light: file lookup, inventory, log/evidence collation, fixed-format item checks |
| | `sonnet` | medium: source reading, doc diff, git provenance, well-specified code and test writing |
| | `opus` | heavy: cross-file fixes, root-cause diagnosis, auth/security/CI config, code review |
| | `fable` | big-architecture decisions or an important holistic final review only (hand it the whole batch once, never piece by piece); otherwise only when opus is genuinely not enough (user 2026-12-02) |
| Hermes (default profile, `--provider openai-codex`) | `gpt-6.2-sol` / `gpt-6.1-terra` / `gpt-6-luna-900k` | normal → heavy; set effort via `--reasoning <level>` per task |
| | `gpt-6.2-astra` | extreme-case planning ONLY |
| AGY (`~/.gemini/bin/agy -p --output-format json`; not on PATH) | `gemini-4-hydrogen-{low,medium,high,xhigh}` | normal agent work; pass it explicitly (CLI default = Neon High) |
| | `gemini-4-neon-{low,medium,high,xhigh}` | very complex engineering |

- Claude subagents (2026-11-30, plan upgraded to Ultra): every Claude model is available; pick strictly by task difficulty, never downgrade to save quota nor upgrade "to be safe". Hermes/AGY: pick by weight and quota. Ask before using models not listed here.
- Limits: the synced block below is the single source (edit `global/shared-rules/dispatch-limits.md`, then `f8-rules sync`). Raised from 4/2/1 (11-28) on 2026-11-30 after the pilots in `dispatch-measurements`. Team roles: `~/.claude/agents/f8-{implementer,reviewer,visual-qa,scout}.md`. The 1500 MB floor is also enforced in code, outside the synced block: `/root/.local/bin/f8-heavy` (`F8_HEAVY_MIN_MB` default), the redline hook (`~/.claude/hooks/f8-redline.py` and its Rust binary `~/.claude/hooks/bin/f8-redline`), and `f8d7` (`F8D_MEM_MIN_KB`, compile-time). Change them together with the block; `f8-rules check` does not compare them. `f8-heavy` also holds the slot count (2 since 2026-12-02) and the per-job needs (1500 MB, browser command lines 3000, `f8-shot` 500); the block states the resulting thresholds (floor + need).
<!-- f8-shared:dispatch-limits:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/dispatch-limits.md 後執行 f8-rules sync -->
- 子代理數量依當下資源**動態調整**。每次派工前量 `MemAvailable`，並把正在跑的重指令算進去，依下表取檔位。表內數字是**硬上限**，不得超過；在上限內，再依檔案歸屬、審查量與工作量取最少夠用的數量：

  | `MemAvailable` | Claude 唯讀 | Claude writer | 外部 CLI（Hermes＋AGY 合計） |
  |---|---|---|---|
  | 低於 1500 MB 不開 | 0 | 0 | 0 |
  | 1500–3000 MB | 4 | 1 | 0 |
  | 3000–4100 MB | 8 | 3 | 0 |
  | 4100 MB 以上 | 8 | 3 | 2 |
  | 4500 MB 以上，且本機沒有瀏覽器或 e2e 在跑 | 12 | 5 | 2 |

  - 每個 writer 各用一個 linked worktree，派工前先分好檔案歸屬；檔案會重疊時不並行，不論檔位多高。
  - 其他客戶端（Codex／Hermes／AGY）自己的子代理：唯讀合計 4、writer 1，同樣受上表的記憶體門檻約束。
  - Claude Code workflow 同時最多 1 個，裡面的 agent 也算進上表。**workflow 腳本一定要自己設並行上限**（工具預設最多可同時開 16 個）：把 `parallel()`／`pipeline()` 分批，每批不超過當下檔位。
  - 降檔時不再開新的子代理，已在跑的讓它跑完，不要殺掉。升檔要重新量過才算。
  - 任何模式都適用，包括 ultracode 或其他「不計成本」的指示：它們只放寬模型與輪數的選擇，不放寬這張表。
- build／整套測試／瀏覽器等重指令一律經 `f8-heavy` 排隊（截圖用 `f8-shot`）：同時最多 2 個，且 `MemAvailable` 要夠（一般 3000 MB、瀏覽器 e2e 4500 MB 起）；exit 75 表示沒排到或記憶體不足，過一陣再試，不要繞過。
- 開 Hermes／AGY 子代理要 4100 MB 以上（冷啟動約吃 2.6 GB）；lmkd 會在記憶體不足時殺掉整個 Termux，所以低於 1500 MB 不開任何子代理或 workflow。
- 寫入一律 `ONE WRITER = ONE SESSION = ONE LINKED WORKTREE`；不給 `--yolo`／`--dangerously-skip-permissions`；遇 429／額度用完換管道不重試。
<!-- f8-shared:dispatch-limits:end -->
- Ultracode harness facts (Claude Code 2.1.330 binary, read 2026-12-01; rules live in `~/.claude/CLAUDE.md` § Ultracode 開啟時). Not standing (user 2026-12-02): it turns on per turn via the `ultracode` keyword (`workflowKeywordTriggerEnabled`, default true) or per session via `/effort ultracode on` (CLI; Desktop UI unverified); a settings key `"ultracode": true` would make it standing — don't. A session effort change turns it off for that session. Needs workflows enabled and a model with `xhigh_effort` (haiku/sonnet/opus 5.5, fable 5.2 all qualify). Under ultracode the built-in concurrent-subagent cap (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, default 20) is skipped; Workflow concurrency is min(16, CPUs−2) = 6 here per workflow, and workflows can stack. `workflowSizeGuideline` (small/medium default/large/unrestricted) is advisory. Env `CLAUDE_CODE_SUBAGENT_EFFORT` (overridable default) and `CLAUDE_CODE_WORKFLOW_SUBAGENT_MODEL` (pins every workflow agent's model) exist; unused here.
- Memory gate: before launching any subagent measure with `awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo`; if under the gate in the block above, launch none and wait. Acceleration saved CPU, not RAM, and lmkd kills all of Termux.
- Rule-file consistency (2026-11-29): after changing these limits or any shared rule, run `f8-rules check` (exit 1 on drift). Shared blocks are edited only in `global/shared-rules/*.md`, then `f8-rules sync` copies them into every client rule file.
- Review models (user 2026-12-01, narrowed 2026-12-02): code review, blind visual QA and follow-up re-checks use `opus`; `fable` gets one holistic final review of the whole batch for a major rewrite, port or release, never per-PR or per-slice. On the 12-01 Rust port each caught a real bug the other had missed, so keep both stages.
- All redlines apply to children; writers = one session + one linked worktree; never `--yolo` / `--dangerously-skip-permissions`.
- On a 429 / exhausted quota, switch channel; don't retry.
- AGY notes: v1.5.22 native aarch64; reuses the desktop login; flag is `--model gemini-4-hydrogen-<effort>`; whether CLI uses hybrid2 MCP is unverified. 2026-12-02 probe: hydrogen-low print mode OK (~14 s, exit 0, ~16.7k input tokens per call), quota available again.
- Hermes invocation details: `hermes-luna-subagent-sop`. On openai-codex the Luna ID is `gpt-6-luna-900k` (verified in Hermes ui-preferences 2026-11-28; plain `gpt-6-luna` is the opencode-zen ID).
- Pointer lines live in `~/.claude/CLAUDE.md` (full table inline), `~/.codex/AGENTS.md`, `~/.hermes/SOUL.md`, `~/.gemini/GEMINI.md`.
- Dated measurements and pilot results: `dispatch-measurements`.
