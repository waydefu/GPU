# f8-route (Claude Code mod)

Asks `~/.local/bin/f8-route decide` about every agent about to start and applies the answer. Installing, rolling back and
turning it off: [`../README.md`](../README.md).

| Event | What the mod does |
|---|---|
| `agent.spawn` | Sends the request of design 8.2 (the brief on stdin, cut at 64 kB). Sets the model and the effort variant when the call named no model, appends the one skills line, or refuses with the text of a `hold`. Then `note start`. Resumes, forks and teammates pass untouched. |
| `agent.report` | Passes the report on unchanged; `note finish` with status, model, effort, tokens and the verdict of a closing `F8-REVIEW:` line |
| `turn.complete` | A workflow agent raises no `agent.report`, so its finish is noted here; its slot is free again |
| `session.start`, `prompt.compose` | `f8-route status-line` once; its text becomes the last section of the system prompt |

**It fails open.** A missing CLI, exit 2, an answer that is not valid, no answer within 3 s or an exception of the mod: the
agent starts exactly as the caller wrote it, an `error` row is noted, and one toast a session says so. If the host refuses
what the mod changed, the caller's own spawn is tried once. Only a valid `hold` refuses an agent.

**A held workflow agent waits** up to 90 s inside the hook, asking again every 15 s, because a refusal makes `agent()` throw
and loses the piece. Set `WORKFLOW_WAIT_S` in `hooks/register.ts` to 0 to turn the wait off.

`agents/` holds the variants: the base agent with another `effort`. `variants.json` records the base each was built from; a
base that changed on the machine gets no variant until they are rebuilt.

## Known limits

- The count is per session, and it lives in the module: after a reload of the plugin, or in a resumed session, running
  workflow agents are not counted and reports of earlier agents are noted without a dispatch id.
- A workflow agent that runs longer than 900 s stops being counted and writes a `stale_id` error row (design, section 6).
- The event does not carry the `effort` of the call. The call's effort still wins; the ledger cannot see it.
- Each question of a waiting workflow agent writes its own `decide` row with `hold`.
- All agents of a workflow run share one `tool_use_id`, so an open arm assigns them all the same level.
- Tokens of a workflow agent are summed from its turn and are close to, not equal to, the count the host shows for others.
- The variants appear in the model's list of agent types. The model should name the base type.
- Nothing is written when the CLI is missing: the toast, and the missing `F8-ROUTE on`, are the only signs.
