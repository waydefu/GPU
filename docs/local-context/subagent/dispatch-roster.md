# Dispatch roster (cross-client, user-defined 2026-11-28)

Standing user request: proactively delegate safely-splittable work to subagents. The parent keeps architecture decisions, high-risk root cause, and final verification.

| Channel | Model | Use |
|---|---|---|
| Claude Code subagent (applied by f8-route from the `description` kind; `model:` only when the user names one) | `haiku` | light: file lookup, inventory, log/evidence collation, fixed-format item checks |
| | `sonnet` | medium: source reading, doc diff, git provenance, well-specified code and test writing |
| | `opus` | heavy: cross-file fixes, root-cause diagnosis, auth/security/CI config, code review |
| | `fable` | big-architecture decisions or an important holistic final review only (hand it the whole batch once, never piece by piece); otherwise only when opus is genuinely not enough (user 2026-12-02) |
| Hermes (default profile, `--provider openai-codex`) | `gpt-6.2-sol` / `gpt-6.1-terra` / `gpt-6-luna-900k` | normal → heavy; set effort via `--reasoning <level>` per task |
| | `gpt-6.2-astra` | extreme-case planning ONLY |
| AGY (`~/.gemini/bin/agy -p --output-format json`; not on PATH) | `gemini-4-hydrogen-{low,medium,high,xhigh}` | normal agent work; pass it explicitly (CLI default = Neon High) |
| | `gemini-4-neon-{low,medium,high,xhigh}` | very complex engineering |

Claude subagents (user 2026-12-05): f8-route starts the level by task class and raises it one level only after an objective acceptance failure, which the caller reports by dispatching again as `<kind>+N:` — haiku/medium → sonnet/medium (default for well-specified implementation) → sonnet/high → opus/medium → opus/high (review, root cause, cross-file design, security start here). Prefix the Agent `description` with the kind (`implement:`, `review:`, …) and pass a `model` only when the user names one: f8-route applies model, effort and caps at dispatch from `scripts/f8_dispatch_params.json`.

- Claude subagents (2026-11-30, plan upgraded to Ultra): every Claude model is available; f8-route picks by task kind and failures, never downgrading to save quota nor upgrading "to be safe". Hermes/AGY: pick by weight and quota. Ask before using models not listed here.
- Limits: the synced blocks below are the single source: `dispatch-limits` (edit `global/shared-rules/dispatch-limits.md`, then `f8-rules sync`) and `dispatch-table` (rendered from `scripts/f8_dispatch_params.json` by `f8-rules sync`). Raised from 4/2/1 (11-28) on 2026-11-30 after the pilots in `dispatch-measurements`. Team roles: `~/.claude/agents/f8-{implementer,reviewer,visual-qa,scout}.md`. The 1500 MB floor is also enforced in code, outside the synced block: `/root/.local/bin/f8-heavy` (`F8_HEAVY_MIN_MB` default), the redline hook (`~/.claude/hooks/f8-redline.py` and its Rust binary `~/.claude/hooks/bin/f8-redline`), and `f8d7` (`F8D_MEM_MIN_KB`, compile-time). Change them together with the block; `f8-rules check` does not compare them. `f8-heavy` also holds the slot count (2 since 2026-12-02) and the per-job needs (1500 MB, browser command lines 3000, `f8-shot` 500); the block states the resulting thresholds (floor + need).
<!-- f8-shared:dispatch-limits:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/dispatch-limits.md 後執行 f8-rules sync -->
- 子代理數量依當下資源**動態調整**，數字是**硬上限**，不得超過：Claude Code 由 f8-route 在派出當下套用，其他客戶端照 `dispatch-table` 段的表。在上限內，再依檔案歸屬、審查量與工作量取最少夠用的數量：

  - 每個 writer 各用一個 linked worktree，派工前先分好檔案歸屬；檔案會重疊時不並行，不論檔位多高。
  - Claude Code workflow 同時最多 1 個，裡面的 agent 也算進上限。**workflow 腳本一定要自己設並行上限**（工具預設同時開 min(16, CPU 數−2) 個，這台 8 核所以是 6）：把 `parallel()`／`pipeline()` 分批，每批不超過當下的上限（Claude Code：`f8-route <類別>` 印的上限；其他客戶端：`dispatch-table` 的檔位）。
  - 降檔時不再開新的子代理，已在跑的讓它跑完，不要殺掉。升檔要等下一次判定：Claude Code 由 f8-route 在派出當下重新判定，其他客戶端重新量過才算。
  - 任何模式都適用，包括 ultracode 或其他「不計成本」的指示：它們只放寬輪數與模型選擇（Claude Code 的模型仍由 f8-route 套用），不放寬上限。
- build／整套測試／瀏覽器等重指令，以及中量指令（`eslint`、`tsc`、指到目錄或超過 5 個檔的測試）一律經 `f8-heavy` 排隊；只有指定 5 個檔以內的單元測試可以直接跑（2026-12-06 實測：單檔 vitest 約 150 MB，`eslint` 兩個檔約 670 MB，`tsc` 一個專案 440 MB 以上，72 個測試檔約 640 MB，整套約 870 MB）。（截圖用 `f8-shot`）：同時最多 2 個，且 `MemAvailable` 要夠（一般 3000 MB、瀏覽器 e2e 4500 MB 起）；exit 75 表示沒排到或記憶體不足，過一陣再試，不要繞過。
- 等待長指令：前景跑並給工具 timeout，或背景執行後等完成通知／讀輸出檔；禁止 `while/until pgrep -f …; sleep` 等待迴圈（`pgrep -f` 會比對到迴圈自己的命令列而永不結束，子代理結束後還殘留；Claude Code 自 2026-12-07 由 `~/.claude/hooks/no-pgrep-wait.py` 擋下）。派工說明不寫「背景跑 build」；子代理回報前停掉自己開的背景工作。
- `grep`／`sed`／`awk` 的樣式不用 1000 次以上的有界重複（如 `[^"]{0,4000}`）：記憶體隨次數暴增（2 MB 樣本實測 `{0,400}` 8 MB、`{0,4000}` 559 MB），2026-12-08 曾因此讓整個 Termux 重啟。從 JSONL 抽欄位用 Python 逐行解析，或拿掉上限（`[^"]*`）；Claude Code 由 `~/.claude/hooks/no-regex-bomb.py` 擋下。
- 開 Hermes／AGY 子代理要 4100 MB 以上（冷啟動約吃 2.6 GB）；lmkd 會在記憶體不足時殺掉整個 Termux，所以低於 1500 MB 不開任何子代理或 workflow（Claude Code 由 f8-route 在派出當下判定，不必自己量）。
- 寫入一律 `ONE WRITER = ONE SESSION = ONE LINKED WORKTREE`；不給 `--yolo`／`--dangerously-skip-permissions`；遇 429／額度用完換管道不重試。
<!-- f8-shared:dispatch-limits:end -->
<!-- f8-shared:dispatch-table:begin 自動同步段：不要直接改，改 waydefu/GPU 的 scripts/f8_dispatch_params.json，部署後執行 f8-rules sync 重新產生 -->
- Codex／Hermes／AGY 派子代理前量 `MemAvailable`，並把正在跑的重指令算進去，依下表取檔位，表內數字是**硬上限**（由 `scripts/f8_dispatch_params.json` 產生，`f8-rules sync` 重寫；Claude Code 由 f8-route 在派出當下套用同一張表）；這三個客戶端自己的子代理另以唯讀合計 4、writer 1 為上限，同樣受表的記憶體門檻約束：

  | `MemAvailable` | Claude 唯讀 | Claude writer | 外部 CLI（Hermes＋AGY 合計） |
  |---|---|---|---|
  | 低於 1500 MB 不開 | 0 | 0 | 0 |
  | 1500–3000 MB | 4 | 1 | 0 |
  | 3000–4100 MB | 8 | 3 | 0 |
  | 4100 MB 以上 | 8 | 3 | 2 |
  | 4500 MB 以上，且本機沒有瀏覽器或 e2e 在跑 | 12 | 5 | 2 |
<!-- f8-shared:dispatch-table:end -->
- Ultracode harness facts (Claude Code 2.1.330 binary, read 2026-12-01; rules live in `~/.claude/CLAUDE.md` § Ultracode 開啟時). Not standing (user 2026-12-02): it turns on per turn via the `ultracode` keyword (`workflowKeywordTriggerEnabled`, default true) or per session via `/effort ultracode on` (CLI; Desktop UI unverified); a settings key `"ultracode": true` would make it standing — don't. A session effort change turns it off for that session. Needs workflows enabled and a model with `xhigh_effort` (haiku/sonnet/opus 5.5, fable 5.2 all qualify). Under ultracode the built-in concurrent-subagent cap (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, default 20) is skipped; Workflow concurrency is min(16, CPUs−2) = 6 here per workflow, and workflows can stack. `workflowSizeGuideline` (small/medium default/large/unrestricted) is advisory. Env `CLAUDE_CODE_SUBAGENT_EFFORT` (overridable default) and `CLAUDE_CODE_WORKFLOW_SUBAGENT_MODEL` (pins every workflow agent's model) exist; unused here.
- Memory gate (Codex, Hermes and AGY; Claude Code does not measure, f8-route applies the caps at dispatch): before launching any subagent measure with `awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo`; if under the gate in the block above, launch none and wait. Acceleration saved CPU, not RAM, and lmkd kills all of Termux.
- Rule-file consistency (2026-11-29): after changing these limits or any shared rule, run `f8-rules check` (exit 1 on drift). Shared blocks are edited only in `global/shared-rules/*.md`, then `f8-rules sync` copies them into every client rule file.
- Review models (user 2026-12-01, narrowed 2026-12-02): code review, blind visual QA and follow-up re-checks use `opus` (f8-route applies it to `review:` and `blind-test:`); `fable` gets one holistic final review of the whole batch for a major rewrite, port or release, never per-PR or per-slice. On the 12-01 Rust port each caught a real bug the other had missed, so keep both stages.
- All redlines apply to children; writers = one session + one linked worktree; never `--yolo` / `--dangerously-skip-permissions`.
- On a 429 / exhausted quota, switch channel; don't retry.
- AGY notes: v1.5.22 native aarch64; reuses the desktop login; flag is `--model gemini-4-hydrogen-<effort>`; whether CLI uses hybrid2 MCP is unverified. 2026-12-02 probe: hydrogen-low print mode OK (~14 s, exit 0, ~16.7k input tokens per call), quota available again.
- Hermes invocation details: `hermes-luna-subagent-sop`. On openai-codex the Luna ID is `gpt-6-luna-900k` (verified in Hermes ui-preferences 2026-11-28; plain `gpt-6-luna` is the opencode-zen ID).
- Pointer lines live in `~/.claude/CLAUDE.md` (the f8-route rule line), `~/.codex/AGENTS.md`, `~/.hermes/SOUL.md`, `~/.gemini/GEMINI.md`.
- Dated measurements and pilot results: `dispatch-measurements`.
