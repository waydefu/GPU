# f8-route (Claude Code mod)

Asks `~/.local/bin/f8-route decide` about every agent about to start and applies the answer. Installing, rolling back and
turning it off: [`../README.md`](../README.md).

| Event | What the mod does |
|---|---|
| `agent.spawn` | Sends the request of design 8.2 (the brief on stdin, cut at 64 kB). Sets the model and the effort variant when the call named no model, appends the one skills line, or refuses with the text of a `hold`. Then `note start`. Since 2026-12-13 the appended line may also carry the note about an implement or test brief that lacks one of its lines, and a `hold` may be a brief hold: a line its kind needs is missing, or the call names another agent type than the kind's (design 8.5). Resumes, forks and teammates pass untouched. |
| `agent.report` | Passes the report on unchanged, but for the `kind_hint` of a description prefix that named no kind (design 5.1), put above the agent's first report; `note finish` with status, model, effort, tokens, the verdict of a closing `F8-REVIEW:` line, and whether the first line with text is `F8-BRIEF: UNCLEAR` (`unclear`), read from the report as the agent wrote it |
| `turn.complete` | A workflow agent raises no `agent.report`, so its finish is noted here; its slot is free again |
| `session.start`, `prompt.compose` | `f8-route status-line` once; its text becomes the last section of the system prompt |

**It fails open.** A missing CLI, exit 2, an answer that is not valid, no answer within 6 s (`decide.timeout_ms`) or an exception of the mod: the
agent starts exactly as the caller wrote it, an `error` row is noted, and one toast a session says so. One exception (design
14.11): without an answer the memory protection is gone, so when `FAULT_MAX_AGENTS` (2) agents the mod knows of already run
(those it counts as running, plus earlier spawns still on their way), a main-loop spawn is refused with
`f8-route HOLD fault: …`, and a workflow agent waits as on a hold (asking again every 15 s, up to 90 s), starting as written
once the count is below 2 and refused only when the wait is over. Otherwise only a valid `hold` refuses an agent.

**An agent list the host does not give is not an empty list.** Then the mod sends the agents it remembers and
`running_unknown: true`, and the CLI answers with the lowest working caps (one writer at a time) until a list is readable again.
Each `running` and `pending` slot is `{type, class, kind}`: `kind` is the lower-cased kind word of the description (`KIND_RE`
of the CLI), the only part of a description the mod keeps, so a spawn still waiting for its own answer is classed by its kind
and not by its type alone (design 14.11).

**A refused rewrite loses the spawn**, because the host settles a spawn once. So an effort variant is named only after the host
has offered that type in this session (`agent.offer`) and `status-line` has compared the variants with the live base files. An
agent started by another agent gets no variant (the offers seen are the main loop's). The host does not say why a spawn failed
(its own agent limit, a worktree, a stop look the same), so one failure never turns the policy off: a failed spawn sent as a
variant stops variants for that base, and three failures in a row with the same model of ours stop that model, each for the
rest of the session and with a toast. The caller always sees the host's own refusal and can send the piece again.

**A held workflow agent waits** up to 90 s inside the hook, asking again every 15 s (an unanswered question keeps the last hold), because a refusal makes `agent()` throw
and loses the piece. The number is `hold.workflow_wait_s` in the parameters and `WORKFLOW_WAIT_S` in `hooks/register.ts`, which
must be equal; 0 turns the wait off.

`agents/` holds the variants: the base agent with another `effort`. `variants.json` records the base each was built from; a
base that changed on the machine gets no variant until they are rebuilt.

## Known limits

- The count is per session, and it lives in the module: after a reload of the plugin, or in a resumed session, running
  workflow agents are not counted and reports of earlier agents are noted without a dispatch id.
- A stalled workflow agent that the host restarts gets a new id the mod never sees: the restart is not counted, and its verdict
  is lost. The first id keeps its slot until the two hours below.
- A workflow agent with a structured answer reports through a tool: its verdict is null even if a field holds the line.
- A verdict counts only as a plain last line `F8-REVIEW: APPROVE|BLOCK <sha>`: bold, quoted, indented or fenced it is null.
- A stop of variants for a base, or of one model, lasts until the session ends, also when its cause (a broken worktree, the host's
  agent limit) is gone: it fails toward the agent definition's own model. The CLI's `decide` row still names the variant it chose;
  the `variant_failed` or `not_offered` error row is what says it was not applied.
- A workflow agent without a `turn.complete` for two hours stops being counted and writes a `stale_id` error row.
- While the host's list cannot be read, resumed agents, forks and teammates started since the last readable list are not counted, nor is an agent
  that rests while its own background agents run.
- The event does not carry the `effort` of the call. The call's effort still wins; the ledger cannot see it.
- Each question of a waiting workflow agent writes its own `decide` row with `hold`.
- A waiting workflow agent stops waiting, with its last hold, when less than `DECIDE_TIMEOUT_MS` plus one second of the hook's
  own budget (`next.budget.remainingMs`) is left before a question. `claude plugin test` meters that budget in real time
  and gives a test no way to shorten it, so this stop is not covered by `register.test.ts`.
- Tokens of a workflow agent are summed from its turn and are close to, not equal to, the count the host shows for others.
- The variants appear in the model's list of agent types. The model should name the base type.
- Nothing is written when the CLI is missing: the toast, and the missing `F8-ROUTE on`, are the only signs.
