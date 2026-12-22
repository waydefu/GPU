# Dispatch roster (cross-client, user-defined 2026-11-28)

Standing user request: proactively delegate safely-splittable work to subagents. The parent keeps architecture decisions, high-risk root cause, and final verification.

| Channel | Model | Use |
|---|---|---|
| Claude Code subagent (applied by f8-route from the `description` kind; `model:` only when the user names one) | `haiku` | light: file lookup, inventory, log/evidence collation, fixed-format item checks |
| | `sonnet` | medium: source reading, doc diff, git provenance, well-specified code and test writing |
| | `opus` | heavy: cross-file fixes, root-cause diagnosis, auth/security/CI config, code review |
| | `fable` | paused (user 2026-12-22): dispatch it only when the user names it for that piece of work. A big-architecture decision or an important holistic final review goes to a fresh `opus` agent that took no part in the work (hand it the whole batch once, never piece by piece) |
| Hermes (default profile, `--provider openai-codex`) | `gpt-6.2-sol` / `gpt-6.1-terra` / `gpt-6-luna-900k` | normal → heavy; set effort via `--reasoning <level>` per task |
| | `gpt-6.2-astra` | extreme-case planning ONLY |
| AGY (`~/.gemini/bin/agy -p --output-format json`; not on PATH) | `gemini-4-hydrogen-{low,medium,high,xhigh}` | normal agent work; pass it explicitly (CLI default = Neon High) |
| | `gemini-4-neon-{low,medium,high,xhigh}` | very complex engineering |
| | `gemini-helium-{low,medium,high,xhigh}` | listed by `agy models` on 2026-12-19; `f8-ship review --reviewer agy` uses `gemini-helium-high` (waydefu/GPU#253, #259), for when Hermes / openai-codex quota is exhausted |

Claude subagents (user 2026-12-05): f8-route starts the level by task class and raises it one level only after an objective acceptance failure, which the caller reports by dispatching again as `<kind>+N:` — haiku/medium → sonnet/medium (default for well-specified implementation) → sonnet/high → opus/medium → opus/high (review, root cause, cross-file design, security start here). Prefix the Agent `description` with the kind (`implement:`, `review:`, …) and pass a `model` only when the user names one: f8-route applies model, effort and caps at dispatch from `scripts/f8_dispatch_params.json`.

- Claude subagents (2026-11-30, plan upgraded to Ultra): every Claude model is available; f8-route picks by task kind and failures, never downgrading to save quota nor upgrading "to be safe". Hermes/AGY: pick by weight and quota. Ask before using models not listed here.
- Limits: the synced blocks below are the single source: `dispatch-limits` (edit `global/shared-rules/dispatch-limits.md`, then `f8-rules sync`) and `dispatch-table` (rendered from `scripts/f8_dispatch_params.json` by `f8-rules sync`). Raised from 4/2/1 (11-28) on 2026-11-30 after the pilots in `dispatch-measurements`. Team roles: `~/.claude/agents/f8-{implementer,reviewer,visual-qa,scout}.md`. The 1500 MB floor is also enforced in code, outside the synced block: `/root/.local/bin/f8-heavy` (`F8_HEAVY_MIN_MB` default), the redline hook (`~/.claude/hooks/f8-redline.py` and its Rust binary `~/.claude/hooks/bin/f8-redline`), and `f8d7` (`F8D_MEM_MIN_KB`, compile-time). Change them together with the block; `f8-rules check` does not compare them. `f8-heavy` also holds the slot count (2 since 2026-12-02) and the per-job needs (1500 MB, browser command lines 3000, `f8-shot` 500); the block states the resulting thresholds (floor + need).
<!-- f8-shared:dispatch-limits:begin 自動同步段：不要直接改，改 /root/.serena/memories/global/shared-rules/dispatch-limits.md 後執行 f8-rules sync -->
### 資源與安全上限（含 Workflow 內的 agent）

- **子代理數量有硬上限**，依當下資源動態調整，任何模式都不得超過（ultracode 與其他「不計成本」的指示只放寬輪數與模型選擇，不放寬上限）。Claude Code 由 f8-route 在派出當下套用；其他客戶端（Codex、AGY、Hermes）用各自規則檔裡的派工表。上限之內，再依檔案歸屬、審查量與工作量取最少夠用的數量。
  - 降檔時不再開新的子代理，已在跑的讓它跑完，不要殺掉。升檔要等下一次判定（Claude Code 由 f8-route 重新判定，其他客戶端重新量過才算）。
  - Claude Code 的 workflow 同時最多 1 個，裡面的 agent 也算進上限。workflow 腳本要自己把 `parallel()`／`pipeline()` 分批，每批不超過當下的上限（工具預設會同時開 6 個）。
- **寫入隔離**：`ONE WRITER = ONE SESSION = ONE LINKED WORKTREE`。派工前先分好檔案歸屬；檔案會重疊就不並行，不論上限多高。不給 `--yolo`／`--dangerously-skip-permissions`。
- **記憶體門檻**：`MemAvailable` 低於 1500 MB 不開任何子代理或 workflow（記憶體不足時 lmkd 會殺掉整個 Termux）；開 Hermes／AGY 子代理要 4100 MB 以上。Claude Code 由 f8-route 在派出當下判定，不必自己量。
- **重指令經 `f8-heavy` 排隊**：build、整套測試、瀏覽器，以及 `eslint`、`tsc`、指到目錄或超過 5 個檔的測試。只有指定 5 個檔以內的單元測試可以直接跑；截圖用 `f8-shot`。
  - exit 75：沒排到或記憶體不足。過一陣再試，不要繞過。
  - exit 76：這是該倉庫的 CI 會跑的整套檢查，本機不跑（見「任務完成判定」）。不要重試，也不要繞過 `f8-heavy`；改成在指令裡指定這次改到的測試檔（一次 1–5 個、不含目錄，改到更多就分次跑），推上去看 CI。CI 不跑這一項或 CI 故障時，才用 `F8_HEAVY_LOCAL='<原因>'`（會留紀錄）；CI 慢或還沒推不是理由。
- **等長指令**：前景跑並給工具 timeout，或背景執行後等完成通知／讀輸出檔。禁止 `while/until pgrep -f …; sleep` 等待迴圈（`pgrep -f` 會比對到迴圈自己而永不結束）。派工說明不寫「背景跑 build」；子代理回報前停掉自己開的背景工作。
- **`grep`／`sed`／`awk` 的樣式不用 1000 次以上的有界重複**（如 `[^"]{0,4000}`；記憶體隨次數暴增，會讓整個 Termux 重啟）。從 JSONL 抽欄位用 Python 逐行解析，或拿掉上限（`[^"]*`）。
- 遇 429 或額度用完：換管道，不重試。
- 以上各項的實測數字在 `mem:global/dispatch-measurements`。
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
- Ultracode harness facts (Claude Code 2.1.330 binary, read 2026-12-01; rules live in `~/.claude/CLAUDE.md` § 大研究與 ultracode). Not standing (user 2026-12-02): it turns on per turn via the `ultracode` keyword (`workflowKeywordTriggerEnabled`, default true) or per session via `/effort ultracode on` (CLI; Desktop UI unverified); a settings key `"ultracode": true` would make it standing — don't. A session effort change turns it off for that session. Needs workflows enabled and a model with `xhigh_effort` (Haiku 5.5, Sonnet 5.6 and Opus 5.6 all qualify). Under ultracode the built-in concurrent-subagent cap (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, default 20) is skipped; Workflow concurrency is min(16, CPUs−2) = 6 here per workflow, and workflows can stack. `workflowSizeGuideline` (small/medium default/large/unrestricted) is advisory. Env `CLAUDE_CODE_SUBAGENT_EFFORT` (overridable default) and `CLAUDE_CODE_WORKFLOW_SUBAGENT_MODEL` (pins every workflow agent's model) exist; unused here.
- Memory gate (Codex, Hermes and AGY; Claude Code does not measure, f8-route applies the caps at dispatch): before launching any subagent measure with `awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo`; if under the gate in the block above, launch none and wait. Acceleration saved CPU, not RAM, and lmkd kills all of Termux.
- Rule-file consistency (2026-11-29): after changing these limits or any shared rule, run `f8-rules check` (exit 1 on drift). Shared blocks are edited only in `global/shared-rules/*.md`, then `f8-rules sync` copies them into every client rule file.
- Review models (user 2026-12-01, narrowed 2026-12-02): code review, blind visual QA and follow-up re-checks use `opus` (f8-route applies it to `review:` and `blind-test:`); a fresh `opus` agent that took no part in the work gets one holistic final review of the whole batch for a major rewrite, port or release, never per-PR or per-slice (it was `fable` until 2026-12-22). On the 12-01 Rust port each stage caught a real bug the other had missed, so keep both.
- All redlines apply to children; writers = one session + one linked worktree; never `--yolo` / `--dangerously-skip-permissions`.
- On a 429 / exhausted quota, switch channel; don't retry.
- AGY notes: v1.5.22 native aarch64; reuses the desktop login; flag is `--model gemini-4-hydrogen-<effort>`; whether CLI uses hybrid2 MCP is unverified. 2026-12-02 probe: hydrogen-low print mode OK (~14 s, exit 0, ~16.7k input tokens per call), quota available again.
- Hermes invocation details: `hermes-luna-subagent-sop`. On openai-codex the Luna ID is `gpt-6-luna-900k` (verified in Hermes ui-preferences 2026-11-28; plain `gpt-6-luna` is the opencode-zen ID).
- Pointer lines live in `~/.claude/CLAUDE.md` (the f8-route rule line), `~/.codex/AGENTS.md`, `~/.hermes/SOUL.md`, `~/.gemini/GEMINI.md`.
- Dated measurements and pilot results: `dispatch-measurements`.
- Ultracode closing report (moved here from `~/.claude/CLAUDE.md` on 2026-12-15): attach the dispatch table (agent, model, effort, purpose, acceptance, result, reason for a re-dispatch) and the `journal.jsonl` path. Read the actual model and effort from the session files (`~/.claude/projects/<proj>/<session>/subagents/agent-*.jsonl`, fields `message.model` and `effort`); when they differ from the requested values write both; write `requested=<value>` only when they cannot be read.
- Claude Code subagent effort (moved here 2026-12-15): `~/.claude/agents/f8-*.md` set `effort:` (scout and implementer `medium`; reviewer and visual-qa `high`). A subagent on another model than the main session does not inherit the session's effort; f8-route applies the effort at dispatch (opus / high for review kinds).
