# F8-ROUTE: decision core for dispatch (issue #153, S3) — final design

Date 2026-12-10. Status: design ruling, amended by the controller after live probes (section 9); not implemented. Scope: Claude Code on the POCO F8 Ultra
(S2–S6 are Claude-only by the 2026-12-09 scope decision), except the shared redline guard.
Supersedes the two earlier drafts (v1, v2); what they got right is kept and named below.

Evidence labels used throughout: **[V]** verified today (sources in section 15), **[I]** inferred,
**[U]** unknown, **[P]** observed in the live probe of section 9.

## 1. Ruling

1. **Decisions are applied at the moment of dispatch by a Claude Code mod, not requested by the model.**
   A thin mod (`agent.spawn` hook) asks one GPU-owned program, `f8-route decide`, and applies the answer:
   it sets the model when the call named none, and refuses the spawn (with a fallback and a bounded
   retry) when a cap is reached. The model no longer measures memory or looks up a table.
2. **One decision program, three entry points.** `f8-route decide` (called by the mod per spawn),
   `f8-route plan` (called by the model once per task; wraps the agent-skills router with measured
   facts) and bare `f8-route` (caps now; client-neutral, also the degraded path when the mod is absent).
   All numbers stay in `scripts/f8_dispatch_params.json`.
3. **The mod is owned by GPU**, shipped as its own plugin from this repository. agent-skills receives
   only the Q4 routing-policy change. The `decide` JSON contract is written so that a later
   agent-skills host package (its R3 step 8) can call the same device provider unchanged.
4. **Work category** travels as a prefix of the Agent tool's `description` (`explore: map callers`,
   `implement+1: retry parser fix`); the first line of the prompt is read as a second place so that
   workflow agents are covered. Absent or unknown: the agent definition's own model applies, nothing is
   overridden, and the absence is recorded.
5. **Explicit values always win.** A `model` given in the call is never lowered or raised (user-named
   model, or an escalation the main agent chose); it is recorded as `model_source: "call"`.
6. **B2 (heavy commands outside `f8-heavy`)** is a redline reroute rule `heavy-direct`, conditional on
   memory and on jobs still ramping, in the shared guard for all four clients. No command rewrite.
   Every heavy-classified command, allowed or denied, is logged so that the next step is decided on data.
7. **Running agents** are counted from the host's own list (`$.agent.list()`), plus in-flight
   reservations, per session; workflow agents by the ids the hook hands out and their `turn.complete`
   **[P]**. The classic Start/Stop ledger is not used for counting (it does not pair).
   `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` is set to the table's maximum as a static native backstop.
8. **The router is called per task, never per dispatch**, through `f8-route plan`. Host capability is
   never asserted: `nativeState` is sent only when the caller states it; otherwise the `execution`
   block is omitted.
9. **Q4** is a router check `report-unchecked-scope` in agent-skills, delivered with cited evidence and a
   frozen before/after comparison; live model behaviour is recorded as NOT_RUN. On F8 the reviewer
   agent definition requires the same closing list.
10. **Q5**: a batch goes out as one Workflow (one result). v1's "parallel foreground Agent calls" does
    not work in the desktop app (section 7.6). Its agents count against the same caps. Wake-ups per
    batch are measured; enforcement waits for that data.
11. **Effort is applied at spawn too**, by rewriting `subagentType` to a variant of the same agent with
    the ladder's effort (section 5.4) **[P]**.
12. Probe P1 passed, so the mod is the design. The rule line plus CLI remains the degraded path.

## 2. What changed from v2, and why it is better

| Topic | v2 | This ruling | Why |
|---|---|---|---|
| Where a decision takes effect | The model must run `f8-route` before each dispatch (rule line) | Applied by the mod at spawn; the model runs nothing | 561 dispatches and 859 manual memory reads in 7 days, each a main-session model call that rereads about 231k tokens; optional tools were consulted 6% of the time. A hook covers 100% and costs no model call. |
| Caps | Printed advice | Enforced: spawn refused above the cap | The table says "hard cap"; nothing enforced it. |
| Workflow and Ultracode agents | Not covered | Covered: `agent.spawn` fires for a workflow's `agent()` **[V]** | Ultracode is exempt from the native limit **[V]**; the rules say it must not relax the table. |
| Kind vocabulary | One `route_facts` map from dispatch kinds to router facts (judgement) | Two vocabularies kept apart: dispatch kinds at spawn, router task facts at task start | Removes 18 unmeasured mapping guesses; the router is no longer called for lookups at all. |
| Router `nativeState` | Always `"off"` | Tri-state; default unknown, `execution` omitted | Closes gap 2: nothing unverified is stated as verified. |
| Running count | Constant `null` | Host list plus reservations | The host API is authoritative for Agent-tool subagents **[V]**. |
| B2 | Memory-conditional deny | Same, plus ramping reservations and a pass/deny log | Closes the case "a queued job was admitted seconds ago and its memory is not visible yet". |
| Q4 | One line in `route.mjs` | Same line, plus evidence, frozen before/after fixture, NOT_RUN mark, and the F8 reviewer definition | Closes gap 1 (agent-skills R6: policy changes need same-case comparison). |
| Q5 | Foreground parallel Agent calls | One Workflow per batch; measured | Desktop sessions cannot wait for a subagent while fork mode is on **[V]**. |
| Failure | Tool absent: model has no numbers | Mod failure passes the spawn through and is visible; status line disappears and the rule line falls back to the CLI | A failure must not stop dispatching. |

Kept from v1/v2: Python core importing the unchanged `f8_dispatch.py`; all numbers in the params file;
hold outcomes with fallback and bounded retry; memory-conditional B2 with v2's shortened command list;
the split of the shared dispatch block so Claude stops reading the table; drift tests against the
constants in live tools; no rewrite hook.

## 3. Alternatives compared

| # | Option | Verdict | Reason |
|---|---|---|---|
| a | CLI plus rule line only (v1, v2) | Fallback only | Voluntary; costs one model call per batch; cannot enforce; blind to workflow agents. |
| b | Settings `PreToolUse` on Agent returning `updatedInput` (what oh-my-claudecode ships) | Rejected | Agent is not on the list of tools a command hook may rewrite in auto mode without a denial **[V]**; 148 such denials in 7 days locally with a Bash rewriter; 2.1.339 announces a change for input-editing hooks **[V]**; does not see workflow agents. |
| c | Mod `tool.call` hook rewriting the Agent input (model, effort, background) | Rejected for now | Same input-editing surface as (b); behaviour under auto mode unknown **[U]**. Not needed: effort is set through agent variants (section 5.4). |
| d | **Mod `agent.spawn` hook calling a GPU CLI** | **Chosen** | Documented override point for the model **[V]**; can refuse; covers Agent tool, nested agents, workflow agents; fails open by default **[V]**; not a tool-input edit. |
| e | Mod with the policy ported into TypeScript (no process call) | Rejected | Saves about 190 ms on a spawn that runs minutes; duplicates the tested Python and moves device rules into a file CI cannot run. |
| f | Registered tool (`$.tool.register`) replacing Agent for dispatch | Rejected | A second dispatch tool beside the native one; a plugin's spawn always runs in the background **[V]** and `$.agent.spawn` has no `effort` or `isolation` **[V]**; more schema in every context. The schema-enforced `kind` is its only gain, and the description prefix gets most of it. |
| g | Native settings alone (`CLAUDE_CODE_SUBAGENT_MODEL`, `_EFFORT`, `MAX_CONCURRENT_SUBAGENTS`) | Used as backstop only | Static; no memory tiers; Ultracode exempt. A static default model would also lower quality silently when the mod is down, so only the concurrency ceiling is set. |
| h | Mod owned by agent-skills | Rejected now | Its roadmap keeps device rules, live measurement and dispatch out ("planners stay pure; no telemetry"; dispatch is R3 step 8 with separate review). |
| i | Mod `turn.step` hook to set effort per request | Deferred to S5 | Verified API, but it sits on every model request of the session for a mismatch that now remains only for workflow agents. Measured first (`effort_gap`). |
| j | Machine-wide agent pool across sessions (oh-my-claudecode's opt-in pool) | Deferred to S5 | No measured memory cost per subagent (slope +146 MB, r² 0.054); memory spikes come from tool calls, which `f8-heavy` and redline gate machine-wide already. The ledger records enough to compute cross-session concurrency offline. |
| k | B2 by rewriting the command to add `f8-heavy` | Rejected | Input rewrite (see b); waiting inside the command also eats the Bash timeout. |
| l | B2 by transparent admission in a mod `tool.call` hook (hold a slot, then run the unmodified command) | Deferred, sketched in 7.3 | Best semantics, Claude-only, several unverified API details and a nested-queue deadlock. About 35 denials a week do not yet earn it. |
| m | Q5 by intercepting reports (`agent.report` consume and re-deliver) | Rejected | A failure after consuming loses an agent's output; community reports of lost notifications on this path. |

## 4. Architecture and data flow

```
 main agent / subagent / workflow script
        │  Agent(subagent_type, description "kind[+N]: …", prompt)        (no model, no memory read)
        ▼
 redline PreToolUse (shared guard, Rust)         ── mem-floor < 1500 MB, mem-external, heavy-direct
        ▼
 mod f8-route  ·  agent.spawn hook (TypeScript, GPU-owned plugin)
        │  stdin JSON: type, description, first prompt line, call model, workflow, running[], pending[]
        ▼
 f8-route decide  (Python; imports f8_dispatch.py; reads f8_dispatch_params.json)
        │  reads /proc/meminfo, cpu thermal zones, /tmp/f8-heavy.lock*.info
        │  appends one row to ~/.local/share/f8-ledger/dispatch.jsonl
        ▼
 {"decision":"proceed","model":"sonnet",…}  → next({...e, model})      (only if the call named none)
 {"decision":"hold","hold":{…}}             → { deny: text }           (Agent error / agent() throws)
 error, timeout, bad JSON                   → next(e) unchanged, error row, toast

 task start:  model ── f8-route plan '<router task facts>' [--native on|off] ──► node <plugin>/router/cli.mjs
 any client:  f8-route            (caps, heavy jobs, core health; three lines)
 finish:      mod agent.report ── f8-route note finish ──► dispatch.jsonl
```

Division of authority:

| Decision | Decided by | Applied by |
|---|---|---|
| Model for a dispatch | `f8-route decide` (ladder, kind, `+N`) | mod, only when the call named none |
| Effort | `f8-route decide` (ladder), as an agent variant; explicit `effort` in the call wins | mod, by rewriting the agent type (section 5.4) |
| Agent count | caps in params × live memory, heavy jobs, temperature | mod refuses above the cap; native ceiling as backstop |
| Heavy command admission | `f8-heavy` (queue) and redline `heavy-direct` | shared guard |
| Skills, phases, checks, review requirement | agent-skills router | model (advisory), via `f8-route plan` |
| Task split, which agent type, how many pieces | model | — |
| Main session model and effort | user and the existing rule | not touched by this design |

## 5. Decision logic (`decide`)

### 5.1 Category

`kind` and `failed` are parsed with one anchored pattern, `^\s*([a-z][a-z-]{1,24})(\+([0-9]))?:\s`,
from `description`, then from the first line of the prompt (first 200 characters only).
`kind_source` is `description`, `prompt` or `none`. A token that is not in `kinds` gives `kind: null`
and is stored as `kind_raw` (so S5 can see what the model writes). The prompt is never rewritten.

Why this carrier: `description` is a required field of the Agent tool, is shown in the UI, and reaches
the hook unchanged **[V]**; for a workflow's `agent()` only `prompt` and `model` are rewritable and
whether `label` arrives as `description` is unknown **[U]**, hence the second place.

### 5.2 Model

```
if request.model is not null:            model = null (leave the call alone); model_source = "call"
elif kind is not null:                    level = min(kinds[kind].start + failed, top)
                                          model, effort_target = ladder[level-1]; model_source = "policy"
else:                                     model = null; model_source = "definition"   # agent file or inheritance
```

A kind whose agent type differs from the type in the call keeps the call's type and is recorded as
`type_mismatch`. `start + failed > top` picks the top level and sets the existing note ("hand the batch
to fable or report").

Not overriding an explicit model is deliberate. Lowering it would silently undo an escalation whose
marker the caller forgot (a quality loss); respecting it costs tokens, which is visible in the ledger
and correctable. Quality floor first. The review ledger already rejects an APPROVE from a model below
Opus, so the floor for reviews is held at the outcome.

### 5.3 Caps and holds

```
class   = agent_classes[type] or (kind is known: kinds[kind].writes) or agent_classes["*"]   # readonly | writer
#         a workflow agent without agentType arrives as `workflow-subagent` [P]; "*" is writer (the lower cap)
mem     = MemAvailable − ramp_reserved_mb                      # f8-heavy jobs younger than heavy.ramp_s
caps    = caps_explained(mem, browser, cpu_c)                  # existing function, unchanged
running = count(class of t for t in request.running + request.pending)
hold "mem_floor"     if caps[class] == 0 by memory
hold "thermal_hard"  if caps[class] == 0 by temperature
hold "cap"           if running[class] >= caps[class]           # workflow agents included (P4 passed)
```

Hold text (the Agent tool's error, or what a workflow's `agent()` throws):

```
f8-route HOLD cap: 3 writer agents running, cap 3 at MemAvailable 3421 MB. Not now.
Fallback: do this piece inline, or dispatch it after a running agent reports.
Retry no sooner than 120 s; after 7 tries report it as not done. [d-3f9a1c2b7e10]
```

It never contains a question, and there is no pass for it (caps are not a redline rule). `retry_after_s`
and `max_retries` are `hold.*` in params, borrowed from `f8-heavy` (120 s, 900 s total); S6 owns the
wait design. Resumes, forks and teammates are never sent to `decide`: refusing a resume strands work,
and a fork is usually the user's own `/subtask`. They still appear in `running` for later spawns.

Unreadable `/proc/meminfo`: proceed with the lowest non-zero tier, `limited_by: ["mem_unreadable"]`,
and an error row. The redline floor still stands on its own. Unreadable temperature: no thermal gate,
flagged (the tested behaviour today).

### 5.4 Effort

`agent.spawn` carries no effort field **[V]**, but `subagentType` is rewritable and the spawned agent then
runs with that definition's `effort` **[P]**: a call for a `low` agent, rewritten to its `high` twin, ran
at `high`. So `decide` returns `type` when the ladder's effort differs from the definition's:

- `effort_variants` in params maps `(type, effort)` to a variant. At `high` two are needed:
  `f8-implementer` (levels 3 and 5, `design`) and `f8-scout` (levels 3 and 5); reviewer and visual-qa are
  already `high`. At `xhigh` (level 6): all but the reviewer.
- The variants ship in the mod's plugin (`agents/`, addressed as `f8-route:<name>`). Each is its base file
  with only `name` and `effort` changed; a drift test enforces that.
- No rewrite when the call named a model (explicit values win), when the type has no variant, or for
  workflow agents (only `prompt` and `model` are rewritable there **[V]**). Those cases are recorded as
  `effort_gap` (`effort_target` against the effort that ran) for S5.
- An `effort` given in the call still wins over any definition (host precedence **[V]**).

**Effort range (user decision, 2026-12-10): `medium`, `high` and `xhigh` may all be used.** `low` and
`max` are never chosen by the core. Applied as follows:

- The ladder gains level 6, `opus`/`xhigh`, reached only after `opus`/`high` failed an acceptance; the
  fable-or-report note moves behind it. No kind starts at level 6: `xhigh` has no measured gain here yet.
- The caller may pass `effort: "xhigh"` itself for the hardest root-cause, security or design piece.
- `sonnet`/`xhigh` is not a rung: `sonnet`/`high` already has the weakest local figures (median wall
  time 2338 s, n=10).
- Variants at `xhigh` are added for `f8-implementer`, `f8-scout` and `f8-visual-qa`. **`f8-reviewer` is never
  rewritten**: the review ledger and its hook matcher accept only that exact type
  (`f8-review-record.py:31,173`, `claude-settings-hooks.json:67`), so a variant's APPROVE would not be
  recorded. A reviewer kind at level 6 keeps its type; the caller passes `effort: "xhigh"`, which the
  status line states.
- The global rule's ladder is updated in deployment step 4, together with the params.

### 5.5 Status line

At `session.start` the mod runs `f8-route status-line` and, if it exits 0, appends one session-scope
system prompt section (`id: "f8-route:status"`), for example:

```
F8-ROUTE on. Dispatch with Agent or Workflow; start description with <kind>: (after a failed acceptance <kind>+N:).
Kinds: find inventory log checklist counter-check read doc-compare git-trace explore implement test review
blind-test root-cause security ci research-lead design. Model, effort and caps are applied at spawn: do not pass
model or effort unless the user named one (effort xhigh: allowed for the hardest root-cause, security, design; required on f8-reviewer after +1). Do not read MemAvailable; a HOLD states the fallback.
```

Its presence is the in-context proof that the core is active; the rule line in section 8.4 tells the
model what to do when it is missing.

## 6. Resource contract

| Fact | Source, read at | Missing or stale | Used for |
|---|---|---|---|
| `MemAvailable` | `/proc/meminfo`, per call | lowest non-zero tier, flagged, error row | tiers `mem_tiers` |
| CPU temperature | hottest `cpu*` zone, per call | no gate, `status: "missing"` | `thermal.soft_c` 85, `hard_c` 95 |
| Heavy jobs | `/tmp/f8-heavy.lock{,.2}.info` (`epoch need`), read-only | unparsable: counted as a ramping browser job (can only lower caps) | `ramp_reserved_mb`, `browser` |
| Running agents | `$.agent.list()` in the spawning session: `kind == "local_agent"` and status `pending`, `running` or `waiting`; plus the mod's in-flight reservations | list call fails: `running: []`, flagged | caps |
| Workflow agents | not in the host list **[V]**; the mod keeps the `agentId` of each spawn result and drops it on that agent's `turn.complete` **[P]**, or when its run ends | an id older than `hold.total_s` without an event is dropped and logged | caps |
| Battery | last non-null `battery` row of `resources.jsonl` | `null` | reported only; no threshold has evidence |
| Model quota | not available | — | not handled (S6) |

Scope of the count is the session. Reason and limit: section 3, option j.

Numbers and their single home: everything in `scripts/f8_dispatch_params.json`. New top-level keys:
`agent_classes`, `type_effort`, `heavy` (`floor_mb`, `ramp_s`, `wait_s`, `slots`, `need_mb` per class
H1–H5), `external_min_mb`, `hold`, `decide.timeout_ms`, `router.timeout_s`, `targets` (section 10).
Existing keys are untouched because `advise` unpacks kind rows as a 3-tuple. Mirrors in live tools
(`f8-redline` constants `4100` and `1536000` kB, `f8-heavy` defaults, agent file `effort:`) are checked by
drift tests, not rewritten.

Native backstop: `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` = the largest `readonly + writer` in `mem_tiers`
(17 today). It holds when the mod is not loaded; it does not apply to Ultracode sessions or workflow
agents **[V]**, which is why the mod is the primary gate.

## 7. Rulings in detail

### 7.1 A — where decisions are applied

| Surface | Mechanism | Evidence |
|---|---|---|
| Main session's Agent calls, foreground or background | `agent.spawn` | **[V]** types and official docs; behaviour **[P]** |
| A subagent's own Agent calls | same, `parentAgentId` set | **[V]** types |
| Workflow agents, including Ultracode | same, `e.workflow` set; model and prompt rewritable, deny throws in the script | **[V]** types, changelog |
| Forks, resumes, teammates | passed through | **[V]** types |
| External CLIs (Hermes, AGY, `claude -p`) | redline `mem-external`, unchanged | existing |
| Heavy commands in any agent | redline `heavy-direct`, `f8-heavy` | section 7.3 |
| Main session's own model and effort | not in scope | — |

Ownership. GPU owns the mod and the CLI. The mod is small on purpose (about 100 lines): it moves JSON
between the host and the CLI and contains no numbers and no policy.

### 7.2 B — category: see 5.1. Absent category: see 5.2 (`model_source: "definition"`).

### 7.3 C — B2

Rule `heavy-direct` in `f8-redline` (Rust and the Python reference), class reroute, all four clients.

- Match on the first real word after the existing wrapper stripping, inherited into `bash -c`, not when
  an `f8-heavy` or `f8-shot` wrapper was stripped, not on-device (`adb shell …`), not `--help` or
  `--version`:
  H1 `playwright test`, bare or via `npx`, `pnpm exec`, `pnpm dlx`, `yarn` (need 3000);
  H2 `npm|pnpm|yarn [run] build|test|test:*` without 1–5 file operands (1500);
  H3 `tsc`, `eslint` (1500); H4 `vitest` without 1–5 file operands (1500);
  H5 `cargo build|test|check|clippy` (1500).
- Deny only if `MemAvailable` is readable and below `1500 + need + ramp`, where `ramp` is the sum of
  `need` in parsable `.info` files younger than 120 s. Unreadable memory allows.
- Message: `MemAvailable <m> MB < <thr> MB: run it as f8-heavy <cmd>. It waits for memory up to 900 s, so
  set the Bash timeout to 600000 or use run_in_background; exit 75 = retry later. [heavy-direct sha=…]`
- Log every match, allowed or denied, to `~/.local/state/f8-redline/heavy.jsonl`: `ts`, `client`, class
  (H1–H5), `need`, `mem_mb`, `ramp_mb`, `verdict`, 12 hex of the command hash. No command text. A write
  failure does not change the verdict.

Why not unconditional (v1): at most 437 such commands in 7 days ran outside the queue and
`MemAvailable` never went below 1500 MB; blocking 1.6% of Bash calls for a harm not observed conflicts
with "default allow". Why the ramp term: `f8-heavy` admitted 888 jobs, 97 of them after waiting for
memory, so jobs whose allocation is not yet visible are common.

Frozen trigger for the deferred transparent queue (option l): over 14 days, more than 70 `deny` rows a
week, or any `pass` row followed within 120 s by a `resources.jsonl` sample below 1500 MB. Sketch for
that stage: a mod `tool.call` hook on Bash asks `f8-redline` for the class, starts
`f8-heavy <holder>` with `$.process.spawn`, waits for its admission line, runs the unmodified command
with `next(e)`, then ends the holder. Open problems recorded now: a command that itself calls
`f8-heavy` can deadlock two slots; background commands release the slot early.

The related papers support gating at the tool call rather than by agent count: AgentCgroup reports
memory spikes driven by tool calls with a peak-to-average ratio up to 15.4 and memory, not CPU, as the
concurrency limit; ToolSched schedules commands against live host memory from declared demand. Our
`need` is declared per command class from our own measurements, not by the model.

### 7.4 D — running count and caps: see 5.3 and section 6

Measured today in `resources.jsonl`: 8 `SubagentStart` rows (4 distinct ids) against 27 `SubagentStop`
rows (23 distinct); 2 stops match a start; unmatched stops include typed agents (`f8-reviewer` 8, `Plan`
6), not only the internal ones the docs mention. The classic ledger therefore stays a sampling log.

Parallel calls in one message can reach the hook before any of them has started **[I]**; the mod keeps
an in-memory `pending` list, added before `decide` and removed when `next(e)` settles, and sends it with
the request (the reserve-then-commit idea from oh-my-claudecode's pool, without files or TTL).

### 7.5 E — router

`f8-route plan '<task facts JSON>' [--native on|off] [--json]`

- The JSON is the router's own task-fact schema, passed through unchanged; the router validates it.
- Added only when absent: `agentsAvailable = caps[class] > 0`, `reviewAvailable = caps.readonly > 0`
  (class is `writer` if the task writes, else `readonly`).
- `execution` is added only when `--native` is given. Then:
  `host = {delegation: <CLAUDECODE == "1">, perAgentModel: false, effortControl: false, speedControl: false, nativeState: <flag>}`;
  `currentModel: "main"`; `models: [{id: "main", available: true, authorized: true, roles: [all four], profiles: [{effort: "inherit", speed: "inherit", units: null}]}]`;
  `maxConcurrent = caps[class]`, `maxWorkers = caps.readonly`;
  `resources` with exactly `now`, `maxAgeSeconds`, `memAvailableMB {value, source, observedAt}`, `tiers`
  (one row per `mem_tiers` entry, caps taken by evaluating `caps_explained` at each floor).
  A caller-supplied `execution` is kept, with the measured keys laid over it.
- Without `--native`: no `execution`; output says `router.execution: "omitted: native state unverified"`.
  The router then behaves as it does for any caller without execution facts.
- The capability booleans are deliberately the weakest true statement. The router's model plan is not
  an authority here (the ladder is), so nothing is gained by claiming more.
- The echoed `maxConcurrent` is compared with the local cap on every call; on a difference the lower
  wins and `limited_by` gains `router_caps` (agent-skills #41 acceptance: the planner reproduces the
  device decision).
- Passed to the model: `mode`, `workflow`, `skills`, `phases`, `checks`, `blockers`,
  `independentReview`, the `resources` echo. Not passed: `assignments`, `estimatedUnits`, `plannedMode`.
- Router copy: `installPath` of `agent-skills@waydefu-agent-skills` in
  `~/.claude/plugins/installed_plugins.json`; `F8_ROUTER_CLI` overrides for tests. Timeout 5 s. Node
  missing, CLI missing, exit 2, timeout or non-JSON set `router.status`; exit code stays 0 and the caps
  line is still printed.
- `--native on`: a workflow is running or the session reports Ultracode on; `off`: neither. The value is
  recorded with `source: "caller"`. The mod API exposes no Ultracode state **[V]**, so this cannot be
  observed by a program today.

### 7.6 F — Q4 and Q5

**Q4, agent-skills PR.** In `router/route.mjs`: non-exhaustive `review`, `audit`, `feedback` and
`repository-scout` add the check `report-unchecked-scope`. One sentence in
`skills/review-work/SKILL.md` and `docs/dynamic-routing.md`: the report ends with what was not checked.
The PR must contain:

- Cited evidence: #153 comment of 2026-12-09 (Q4; "evaluate at full depth by default" was rejected by
  the user for quota reasons), 17 review verdicts with 6 BLOCK in 7 days, and the two
  merge → BLOCK → revert cycles of 12-09.
- Same-case comparison: `tests/fixtures/q4-unchecked-scope/cases.json` (frozen list: every kind with
  default facts, plus `exhaustiveAudit`, `deepReview`, each `reviewScope`, `writes:false` variants;
  at least 40 cases) and `before.json` (outputs at base `601d5e7`, generated by a committed script).
  A test recomputes the outputs and requires: identical to `before.json` except that `checks` gains
  exactly `report-unchecked-scope` in the listed cases. The table goes into the PR body.
- A line `Live model behaviour: NOT_RUN` (no `claude plugin eval` run; it spends quota and needs the
  user's go-ahead).

**Q4, F8 side.** `~/.claude/agents/f8-reviewer.md` (snapshot
`docs/local-context/subagent/agent-f8-reviewer.md`) requires a closing `Not checked:` list before the
verdict line. This reaches every review without a router call. Making `f8-review-record.py` reject an
APPROVE without that list is left to S6 (it is reworking that path), with the presence rate from S5.

**Q5.** Verified today: in desktop sessions a subagent other than `web-fetch` starts in the
background and Claude cannot wait for it while fork mode is on (default); each report arrives as a
notification in a later turn. So N parallel Agent calls are N wake-ups, and v1's remedy is not
available. Ruling:

- A batch (two or more independent pieces sent together) is one Workflow, whose result is one tool
  result; the status line and rule line say so. The mod covers its agents (model and all caps).
- A hold inside a workflow makes `agent()` throw **[P]**, so the piece is lost unless the script retries.
  For workflow agents the mod therefore first waits inside the hook for a free slot (bounded by
  `hold.workflow_wait_s`, through a `$.process.run` sleep, whose time does not count against the hook
  budget **[V, types]**), then holds. Slice B proves this first (P6); if it fails, plain hold.
- The Workflow tool runs only when the user has opted in. The rule line of 8.4, once the user approves it,
  is that opt-in for batches; until then batches go out as separate Agent calls.
- No enforcement yet. The ledger records, for each main-loop spawn, `tool_use_id`, time, `background`
  and `workflow_run`, and each finish time; S5 computes wake-ups per batch.
- Not done now: `CLAUDE_CODE_FORK_SUBAGENT=0` (lets Claude wait, but turns forks off; net effect
  unmeasured) and report interception (option m).

### 7.7 G — language and runtime

| Component | Fires | Untrusted input | Choice |
|---|---|---|---|
| `f8-route` (decide, plan, note, status) | about 80–200 a day | model-written description and first prompt line (bounded, anchored regex), own params, router stdout | **Python 3, standard library.** About 190 ms a call (start 60 ms with imports, thermal read 72–85 ms under PRoot) inside a spawn that runs minutes. Reuses the tested `f8_dispatch.py`; policy will change often in S5. Rust would need a JSON dependency and a build for no visible gain; shell cannot parse this input safely. |
| Mod `f8-route` | per spawn, per report, once per session | host event objects | **TypeScript**, the only language a hooks module can be. No policy, no numbers, no file parsing. |
| `heavy-direct` | per judged tool call | tool input JSON | **Rust plus the Python reference**, inside the existing `f8-redline` (3.9 ms). Memory and `.info` files are read only on a match. |
| Q4 | per router call | — | JavaScript in `router/route.mjs`. |

Both entries are added to `core-src/claude-hooks/HOOK-LANGUAGE.md` as that file requires.

### 7.8 H — what is measured (for S5)

`~/.local/share/f8-ledger/dispatch.jsonl`, written only by `f8-route`:

```json
{"v":1,"ev":"decide","ts":1796870000,"session":"…","id":"d-3f9a1c2b7e10","tool_use_id":"…","parent_agent":null,
 "type":"f8-scout","class":"readonly","kind":"explore","kind_raw":null,"kind_source":"description","failed":0,"level":2,
 "model_call":null,"model_applied":"sonnet","model_source":"policy","effort_target":"medium","type_mismatch":false,
 "background":true,"workflow_run":null,"workflow_index":null,"decision":"proceed","hold_reason":null,
 "caps":{"readonly":8,"writer":3},"running":{"readonly":1,"writer":0},"mem_available_mb":4281,"cpu_c":54.0,
 "heavy_jobs":0,"ramp_reserved_mb":0,"limited_by":[],"ms":182,"host_version":"2.1.335"}
{"v":1,"ev":"start","ts":…,"id":"d-…","agent_id":"…","model_resolved":"claude-sonnet-…"}
{"v":1,"ev":"finish","ts":…,"session":"…","agent_id":"…","type":"f8-scout","status":"completed","model":"…","effort":"medium","tokens":16266}
{"v":1,"ev":"plan","ts":…,"session":"…","task_kind":"feature","native":"unknown","router":"ok","skills":3}
{"v":1,"ev":"error","ts":…,"session":"…","where":"decide","kind":"timeout","detail":"…"}
```

No prompt text, no description text (only the parsed kind token). Derived by S5:

| Question | From |
|---|---|
| Does the override take effect? | `model_applied` against `model_resolved` |
| How often does the model mark the kind? | `kind_source` |
| Which rung fails acceptance? | `failed > 0` by `(kind, level)`: the escalation rate is the objective signal the ladder asks for |
| Quality per configuration | join `agent_id` with the `f8-ship` review ledger (BLOCK rate) |
| Cost per configuration | `tokens`, wall time from `start` to `finish` |
| Is an explicit model overused? | `model_source == "call"` without `+N` |
| Effort mismatch | `effort_target` against `finish.effort` |
| Do caps bind? | `hold_reason`, `limited_by` |
| Cross-session concurrency | overlapping `start`/`finish` across sessions |
| Wake-ups per batch | main-loop spawns sharing a time window against their finish times |
| Heavy commands | `heavy.jsonl` (7.3) |
| Core health | `error` rows; `decide` rows against `start` rows |

## 8. Interfaces

### 8.1 CLI

```
f8-route                                   caps now, heavy jobs, core health; at most 3 lines; --json one line
f8-route KIND[+N] [TYPE] [-n N]            advice for one dispatch (degraded path): model, effort, type, grant of N
f8-route decide                            stdin request JSON → stdout decision JSON
f8-route plan '<task facts>' [--native on|off] [--json]
f8-route note start|finish|error           stdin JSON → one ledger row
f8-route status-line                       text for the mod's system prompt section
f8-route --list                            kinds, start level, agent type
tests: --mem-kb --cpu-c --now --params; env F8_MEMINFO F8_THERMAL_DIR F8_LEDGER_DIR F8_HEAVY_LOCK F8_ROUTER_CLI F8_NODE
```

Exit codes: 0 proceed, 1 hold, 2 usage or bad parameters. Router trouble and ledger write failures
never change the exit code. Stderr keywords (prefix `f8-route:`): `bad parameters`, `unknown kind`,
`memory unreadable`, `router missing`, `node missing`, `router rejected`, `router timeout`,
`router bad output`, `caps mismatch`, `bad request`.

### 8.2 `decide` request and response

```json
{"schema":1,"session":"…","tool_use_id":"…","type":"f8-scout","description":"explore: map router callers",
 "prompt_head":"first line, at most 200 characters","model":null,"parent_model":"…","parent_agent":null,
 "background":true,"workflow":null,"running":["f8-reviewer"],"pending":[],"host_version":"2.1.335"}
```

```json
{"schema":1,"id":"d-3f9a1c2b7e10","decision":"proceed","model":"sonnet","type":null,"effort_target":"medium",
 "kind":"explore","kind_source":"description","failed":0,"level":2,"class":"readonly","model_source":"policy",
 "caps":{"readonly":8,"writer":3,"external":0},"running":{"readonly":1,"writer":0},"limited_by":[],
 "facts":{"mem_available_mb":4281,"cpu_c":54.0,"heavy_jobs":0,"ramp_reserved_mb":0,"browser":false},
 "note":null,"hold":null}
```

`hold` when set: `{"reason":"cap|mem_floor|thermal_hard","text":"…","retry_after_s":120,"max_retries":7}`.
`model: null` and `type: null` mean "do not set". Unknown request keys are ignored; an unknown `schema` is `bad request`.

### 8.3 Mod

Files: `.claude-plugin/plugin.json`, `hooks/hooks.json` (`{"modules":["./register.ts"]}`),
`hooks/register.ts`, `hooks/register.test.ts`, `README.md`. Hooks, each with a `.catch` that calls
`next(e)` and never refuses:

```ts
on('agent.spawn', async ($, e, next) => {
  if (e.resume || e.fork || e.isTeammate) return next(e)
  // pending.push(type) … finally remove
  // running = (await $.agent.list()) filtered as in section 6
  // r = await $.process.run([CLI, 'decide'], { stdin: JSON.stringify(req), timeoutMs })
  // exit 0/1 and valid JSON: hold → { deny: d.hold.text };
  //   else out = await next(e.model === undefined ? { ...e, ...(d.model && {model: d.model}),
  //     ...(d.type && !e.workflow && {subagentType: d.type}) } : e); note start; return out
  // anything else: note error, toast once per session, return next(e)
})
on('agent.report', async ($, e, next) => { const out = await next(e); /* note finish, not awaited */ return out })
on('turn.complete', …)    // drop a finished workflow agent's id
on('session.start', …)    // f8-route status-line → keep text
on('prompt.compose', …)   // append { id: 'f8-route:status', text, scope: 'session' } when text is set
```

A skeleton of exactly this shape passed `claude plugin validate` on the installed CLI 2.1.337 today
(hooks recognised, both gating hooks listed "with .catch", calls `$.agent.list`, `$.process.run`,
`$.session.id`) **[V, static only]**.

### 8.4 Rule text

Claude's global rules: the ladder table, the memory table and the `f8_dispatch.py` line are replaced by:

> 派工：直接用 Agent 或 Workflow，`description` 以 `<類別>:` 開頭（驗收沒過重派寫 `<類別>+N:`），不帶
> `model`（使用者指定模型時才帶）。模型、數量上限與記憶體由 f8-route 在派出當下套用，不要自己量記憶體；
> 回 `HOLD` 就照它寫的備案做。兩件以上同時派，用一個 Workflow 交一次結果。任務開始要選技能時跑
> `f8-route plan '<任務事實>'`。系統提示裡沒有 `F8-ROUTE on` 時，派工前先跑 `f8-route <類別>`，照它印的
> 模型與上限派。

Shared rules: `dispatch-limits` is split as v2 specified. A new block `dispatch-table` (sentence plus
table, rendered from params) goes to Codex, AGY, Hermes and the roster; Claude's file does not get it.
`f8-rules check` compares the rendered table with the deployed params.

## 9. Probe results (2026-12-10)

Run in a live desktop session (engine 2.1.335, auto mode) with a session-scoped throwaway mod that acted
only on prompts starting with `P1-PROBE`; removed afterwards. Models and efforts were read from the
subagent transcripts, not from the agents' replies. The terminal CLI was not signed in, so 2.1.337 is
**not tested**.

| # | Case | Observed | Verdict |
|---|---|---|---|
| P1a | `general-purpose`, no model, hook sets `sonnet` | ran on `claude-sonnet-5-5` | PASS |
| P1b | definition says `haiku`, hook sets `sonnet` | ran on `claude-sonnet-5-5`, definition's `low` effort kept | PASS |
| P1c | call says `haiku`, hook leaves it | ran on `claude-haiku-5-5` | PASS |
| P1d | workflow agent called with `haiku`, hook sets `sonnet` | ran on `claude-sonnet-5-5` | PASS |
| P1e | hook denies an Agent call | `Subagent spawn denied by a plugin: <text>`; text intact | PASS |
| P1f | hook denies a workflow agent | `agent()` throws with the text; the run continues | PASS |
| P1g | hook rewrites the type to a `high` twin | ran as that type at `high` effort | PASS |
| P2 | plugin loads in new sessions through the marketplace | not run; the agent-skills band already does | slice B |
| P3 | five Agent calls in one message | five hooks entered within 18 ms while `$.agent.list()` was still empty for each; the in-memory counter read 0–4 | reservation is required and works |
| P4 | finish signal for a workflow agent | `turn.complete` carries its `agentId` | PASS |
| P5 | `background: false` from the hook | not run (information only) | S5 |
| P6 | bounded wait inside the hook for a workflow agent | not run | first step of slice B; fallback is a plain hold |

Also seen: a workflow's `label` arrives as `description`, so the kind prefix works in labels too. No
permission dialog and no auto-mode denial occurred. Spawn overhead with the list call and one process
call was about 180–210 ms (94 ms for the workflow agent).

## 10. Failure behaviour

| Failure | Effect | Visible as |
|---|---|---|
| `decide` exits 2, times out (3 s), prints non-JSON | Spawn proceeds unchanged (definition model, native ceiling, redline floor) | `error` row; one toast per session; `f8-rules check` FAIL on any error row in 24 h |
| Mod hook throws or overruns its 10 s own-time budget | Host skips the hook; spawn proceeds **[V]** | Host's failure line; missing `decide` row for a `start` |
| Mod not loaded (plugin off, older engine) | Nothing applied | No `F8-ROUTE on` line → rule line sends the model to the CLI; `f8-rules check` FAIL |
| CLI missing | `status-line` fails → no status line → same as above | same |
| Ledger not writable | Decision unaffected | stderr `f8-route:` line; `f8-rules check` |
| Router missing or rejecting | `plan` prints caps and `router.status` | output |
| `heavy.jsonl` not writable | Verdict unaffected | `f8-rules check` |
| Params unreadable | `decide` exit 2 → pass-through | as first row |

No failure produces a question to the user, a weaker permission, or a stop of all dispatching. The
only refusals are the three holds, each with fallback and bounded retry.

Acceptance after 7 days live (thresholds frozen now, in `targets`): `decide` rows for at least 95% of
Agent-tool spawns; `kind_source != "none"` for at least 80% of main-loop spawns; manual `MemAvailable`
reads at most 86 a week (10% of 859); `error` rows at most 1% of `decide` rows. A miss is an S5 input
(wording of the status line first), not a reason to add a refusal.

## 11. Implementation slices

Files are disjoint. Each slice is one pull request through `f8-ship` with pre-merge review.

**A. Core CLI** — implementer `sonnet`/`medium` (specified implementation); reviewer `opus`/`high`.
Files: `scripts/f8_route.py` (new), `scripts/test_f8_route.py` (new), `scripts/f8_dispatch_params.json`
(new keys, and ladder level 6), `scripts/test_f8_dispatch.py` (ladder assertions), `core-src/f8-tools/install-f8-route.sh` (new), one row in `core-src/f8-tools/README.md`,
and the only edit to `.github/workflows/governance-check.yml`: run `scripts/test_f8_route.py`, then every
`core-src/claude-mods/test_*.py` that exists (a loop, so slice B adds its test without touching the workflow).
Frozen tests (RED = must fail closed or must be caught):

1. `implement: x`, type `f8-implementer`, 5000 MB, 50 °C, nothing running → proceed, `sonnet`, level 2, `effort_target` `medium`, class `writer`.
2. `implement+1:` → `sonnet`/`high`, level 3; `implement+4:` → `opus`/`xhigh`, level 6, no note; `+9` → level 6 with the note.
3. Call model `opus` with `find:` → response `model: null`, `model_source: "call"`, row has `model_call: "opus"`.
4. No prefix → `model: null`, `kind_source: "none"`. Prefix `fix:` → `kind: null`, `kind_raw: "fix"`.
5. Prefix only in `prompt_head` → `kind_source: "prompt"`.
6. RED: 3 writers running at 3500 MB, another writer → exit 1, `hold.reason: "cap"`, text contains `Fallback`, `retry_after_s == hold.retry_after_s`, integer `max_retries`; the text contains none of `ask`, `confirm`, `permission`, `?`.
7. RED: 2 running plus 1 pending writer at cap 3 → hold.
8. RED: 1400 MB → `mem_floor`. RED: 96 °C → `thermal_hard`.
9. Meminfo missing → exit 0, lowest non-zero tier caps, `limited_by` has `mem_unreadable`, one `error` row.
10. `.info` = `now-10 3000` at 5000 MB → caps (4, 1); `now-500 3000` → (8, 3) with `browser: true`; garbage → browser plus ramp.
11. RED: request with `workflow` set and 8 `running` readonly at cap 8 → hold. `workflow-subagent` with `explore:` counts as readonly, without a kind as writer.
12. `plan` with a stub router: without `--native` the captured argument has no `execution`; with `--native off` it has `nativeState: "off"`, `perAgentModel/effortControl/speedControl` false, `resources` with exactly four keys, `observedAt` ending in `Z`. RED: a test that fails if `nativeState` is ever emitted without the flag.
13. Router missing, no node, exit 2, sleeping past the timeout, garbage → five statuses, exit 0, caps line unchanged.
14. RED: stub echoes a lower `maxConcurrent` → lower value used, `router_caps` in `limited_by`.
15. RED on drift: params equal the redline constants (`4100`, `1536000 // 1024`), the `f8-heavy` defaults (1500, 120, 900, 3000, 2 slots), the H1–H5 needs in `f8-redline.py`, and `type_effort` equals the `effort:` of the four snapshot agent files. The H1–H5 comparison runs once `f8-redline.py` defines the table; slice C's acceptance requires it to run unskipped.
16. RED privacy: a sentinel string placed in `description` and `prompt_head` does not occur in the ledger file.
17. Bare `f8-route` prints at most 3 lines; `--json` one line; `status-line` at most 700 characters and names every kind.
18. `note finish` and `note error` each append exactly one valid row; unwritable ledger → exit 0 and a stderr line.
19. Live, skipped without plugin or node: the real router returns `ok` for `plan` with and without `--native off`.
20. `implement+1:` on `f8-implementer` → `type: "f8-route:f8-implementer-high"`; `implement:` → `type: null`; with a call model or `workflow` set → `type: null` and `effort_target` still reported. RED: no input ever yields a `type` for `f8-reviewer`.

PR acceptance outside the test file: `git diff main -- scripts/f8_dispatch.py`
is empty (`scripts/test_f8_dispatch.py` changes only where it asserts the five-level ladder); median of 15 `decide` runs on the device is recorded (expected under 400 ms).

**B. Mod** — implementer `opus`/`high` (spawn gate, host API); reviewer `opus`/`high`. Starts with probe P6.
Files: `core-src/claude-mods/f8-route/**` (the five files of 8.3 plus `agents/f8-{implementer,scout}-high.md`, `agents/f8-{implementer,scout,visual-qa}-xhigh.md`), `core-src/claude-mods/install-claude.sh`,
`core-src/claude-mods/README.md`, `.claude-plugin/marketplace.json` (repository root),
`core-src/claude-mods/test_f8_route_mod_static.py` (picked up by slice A's loop).
Tests in `hooks/register.test.ts` (`claude plugin test`, run on the device; output attached to the PR),
with `process.run` and `agent.spawn` hooked beneath the plugin:

1. Stub answers `proceed`, `model: "haiku"` → the hook beneath sees `e.model === "haiku"`.
2. Spawn with an explicit model → beneath sees the original model even if the stub names another.
3. RED: stub answers `hold` → result is `{ deny }` with the hold text; the hook beneath is not reached.
4. RED fail-open, four cases (stub rejects, exit 2, invalid JSON, never settles within the timeout) → spawn reaches beneath unchanged and a `note error` call is observed.
5. `resume`, `fork`, `isTeammate` inputs → `process.run` is not called.
6. `agent.report` returns exactly what `next(e)` answered; RED: with the note call throwing, the report is still delivered.
7. Two spawns started together with a stub that holds when `pending` is non-empty → one proceeds, one is refused.
8. `prompt.compose`: section `f8-route:status` is last and `session`; absent when `status-line` failed.
9. Stub answers `type` → beneath sees that `subagentType`; with an explicit model or `workflow` it does not.
10. RED: a workflow agent's id counts as running until its `turn.complete`, then no longer.

Static test (CI, Python): manifests parse; `register.ts` registers no `tool.call` or `turn.step` hook,
never spreads a changed `prompt`; each variant agent equals its snapshot base except `name` and `effort`; every `.catch` body is `next(e)`; `claude plugin validate`
output attached (run on the device).

**C. Redline `heavy-direct`** — implementer `opus`/`high` (guard); reviewer `opus`/`high`.
Files: `core-src/claude-hooks/f8-redline.py`, `f8-redline-rs/src/main.rs`, `f8-redline.cases.tsv`,
`README.md` (rule 17, log format, known limits).
Tests: every must-match command of v2's list twice (low memory denies, 5000 MB allows); boundaries
(`npx tsc --noEmit` denies at 2999 and allows at 3000; `npx playwright test` denies at 4499 and allows
at 4500); with a fresh `.info` of `need 1500`, `npx tsc --noEmit` denies at 4499 and allows at 4500;
unreadable meminfo allows; must-not-match rows allow at low memory (`f8-heavy pnpm build`,
`npx vitest run a.test.ts`, `pnpm install`, `tsc --version`, `git commit -m "pnpm build fails"`,
`echo pnpm build`, `adb -P 5038 shell 'npm test'`); one `heavy.jsonl` row per match with no command
text; unwritable log does not change the verdict; `diff.py` reports 0 differences between Rust and Python.

**D. Rules, checks, records** — main session `opus`/`medium`, edits by hand; reviewer `opus`/`high`.
After A and B are deployed. Files: `docs/local-context/subagent/{global-CLAUDE.md,dispatch-limits.md,agent-f8-reviewer.md}`,
`core-src/f8-tools/local-bin/f8-rules`, `core-src/claude-hooks/HOOK-LANGUAGE.md`,
`core-src/claude-hooks/claude-settings-hooks.json` and `install-wiring.py` (the one `env` key), a dated
note in `docs/F8-AGENT-SCHEDULER-PLAN-20261205.md`.
`f8-rules check` gains: plugin `f8-route` enabled at the deployed commit; deployed CLI files match
`DEPLOYED.sha256`; rule line present and both tables absent from Claude's file; rendered
`dispatch-table` equals params; `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` equals the params maximum; no
`error` row in 24 h; at least 90% of `start` rows have a `decide` row when there are 10 or more.
`selftest` gains one red case per new check.

**E. agent-skills Q4** — implementer `sonnet`/`medium`; reviewer `opus`/`high`; separate repository.
Files: `router/route.mjs`, `tests/router.test.mjs`, `tests/fixtures/q4-unchecked-scope/{cases.json,before.json}`,
`tests/q4-unchecked-scope.test.mjs`, `scripts/q4-before.mjs`, `package.json` (test list),
`skills/review-work/SKILL.md`, `docs/dynamic-routing.md`.
Tests: check present for the four kinds; absent for `feature`, `lookup` and `exhaustiveAudit: true`;
RED: the comparison test fails if any case differs from `before.json` other than by the one added check.

## 12. Deployment and rollback (after merging; each step needs the user's approval)

| Step | Action | Verify | Rollback |
|---|---|---|---|
| 1 | `bash core-src/f8-tools/install-f8-route.sh`: copies three files to `~/.local/share/f8-route/`, links `~/.local/bin/f8-route`, writes `DEPLOYED.sha256` | `f8-route`, `f8-route explore`, `f8-route plan '{"kind":"lookup","risk":"low","size":"single","budget":"normal"}'` | remove the directory and the link (nothing is replaced) |
| 2 | `bash core-src/claude-mods/install-claude.sh`: installs plugin `f8-route` pinned to a full commit, enables it | new session shows `F8-ROUTE on`; one dispatch produces `decide`, `start`, `finish` rows | disable the plugin (script `--off`); sessions fall back by themselves |
| 3 | `install-wiring.py`: adds `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` to the user settings `env` | `f8-rules check` | restore the settings backup it writes |
| 4 | Only after 2 is verified: back up `~/.claude/CLAUDE.md` and `shared-rules/dispatch-limits.md` as `.pre-route-<date>`, edit, `f8-rules sync`, `f8-rules check`; update `~/.claude/agents/f8-reviewer.md` | check passes | restore the backups, sync |
| 5 | `f8-redline-rs/install.sh` | cases and `diff.py` in its output | the `.pre-*` binary and `.py` |
| 6 | Update the agent-skills plugin pin after slice E merges | `f8-route plan '{"kind":"review",…}'` lists the new check | previous pin |

Steps 5 and 6 are independent of 1–4.

## 13. Community and open-source comparison

Input: the survey of 2026-12-10 (`community.md` in the session scratchpad). I opened the cited
oh-my-claudecode file (`scripts/pre-tool-enforcer.mjs` at `a1ae209`) and the two papers' abstract pages
myself; the rest is taken from the survey as reported.

| Source | Adopted | Rejected, and why |
|---|---|---|
| oh-my-claudecode | Fill the model only when the call named none (same rule, reached independently; confirmed in its code). Reserve a slot before the spawn is allowed (our in-memory `pending`). Fail open when the pool cannot be read. | Its carrier, `PreToolUse` `updatedInput` on Agent: outside the auto-mode exemption list, version-dependent by the survey's own account, and blind to workflow agents. Its machine-wide pool: deferred (option j). |
| claude-code-router | The idea of a marker written by the model at the start of the request (our prefix). | A proxy in front of the API; model only; depends on the marker with no fallback. Ours falls back to the agent definition and measures the marker rate. |
| ToolSched | Memory as the hard admission limit at the command level; demand declared per command class from measurements; correction from observed use (S5, from `heavy.jsonl` and the `f8-heavy` log). | Demand declared by the model; an MCP shell server replacing Bash; checkpoint recovery (needs Podman). |
| AgentCgroup, AgentLens | The finding that memory follows tool calls and agent type, not agent count: basis for options j and l and for keying the ledger by agent type and configuration. | The controllers (eBPF, cgroup v2): not available in PRoot without root. |
| GNU parallel `--memsuspend` | Passed to S6 as a watchdog idea (suspend the youngest heavy job instead of killing). | Not part of S3. |
| pueue | — | No memory awareness; `f8-heavy` already does slots plus memory. |
| Fowler "Orchestrator's Tax", wmedia.es cap | Waves of a few agents and no status polling match the batch ruling; "hooks hold, prompt text does not" matches item 1 of the ruling. | A per-session counter file at `PreToolUse`: the host list is more accurate and needs no file. |

Does anything there beat the ruling? No mechanism found sets the model for workflow agents or applies a
memory-aware cap to Claude Code subagents; the survey found no public use of `agent.spawn`. Upstream
closed the requests for memory-aware throttling and for routing through `SubagentStart` as not planned,
so waiting for a native feature is not an option. One correction taken from the survey: it reads the
docs as saying Bash rewrites by command hooks are supported in auto mode; the local record (148
denials in 7 days) and the 2.1.339 notice outweigh that, so B2 still avoids rewriting.

## 14. Check against the two visions

| Principle | GPU `VISION.md` / agent-skills roadmap | Status |
|---|---|---|
| Deterministic first | both | Met for model, caps, heavy admission, ledger. Not met for kind (model writes a prefix; default is safe; rate measured), effort of workflow agents, task facts for the router. |
| Minimum necessary | both | Two tables and one optional-tool line leave the context; one status section of about 90 tokens is added. Parts refused as not yet earned: `turn.step`, machine-wide pool, transparent queue, report interception, registered tool. |
| Global optimum | both | Removes up to 859 main-session calls a week; batches as one result. Context length itself is S6. |
| Hardware specialisation | GPU; agent-skills "device rules stay in GPU" | Device rules, measurement and enforcement are in GPU; agent-skills gets one device-neutral check. The `decide` contract is the provider seam for its R3 step 8. |
| Evidence | both | Every threshold is in params with provenance or `null`; unverified host facts are probes; Q4 carries a same-case comparison and NOT_RUN. |
| Adaptation | both (R6) | Not delivered here. The ledger of 7.8 is what S5 needs; policy changes stay reviewed PRs. |
| Quality floor | both | Explicit models never lowered; unmarked work never downgraded; review floor held at the review ledger; failure of the core inherits (costly, safe) and never defaults down. |
| Unattended, no prompts | GPU 8 | Outcomes are proceed or hold with fallback and bounded retry; nothing asks; no permission is weakened. Waiting policy and watchdog are S6. |
| agent-skills boundaries | pure planners, no telemetry, no automatic settings change, permission prompts preserved | Respected: no code there measures, logs or dispatches. |

Remaining gaps and stages:

| Gap | Stage |
|---|---|
| Policy tuned from outcomes; ladder rung L3 looks weak in the data (`sonnet`/`high` wall time 2338 s median, n=10) | S5, by PR with same-case comparison |
| Effort of workflow agents (`turn.step`), if `effort_gap` matters | S5 |
| Enforcing one-result batches; fork mode decision | S5, from wake-ups per batch |
| Machine-wide agent count (caps are per session; the global rule's table is per machine) | S5, from the ledger |
| Transparent heavy queue | when the trigger in 7.3 fires |
| Battery, quota, watchdog, wait design, reviewer `Not checked` enforcement | S6 |
| Codex, Hermes, AGY dispatch | out of scope by the 2026-12-09 decision |

## 15. Sources

- Mod API types and reference shipped with the desktop engine 2.1.335 (bundled `plugin-authoring`
  skill, `types/claude-code.d.ts`, `reference.md`): `agent.spawn` input, result, deny, workflow and
  resume rules; "a hook that fails is skipped"; `HookBudget` (10 s own time, `$` calls not counted);
  `AgentInfo`, `AgentStatus`, "a workflow's agents … carry ids no list names"; Agent tool input schema
  with `effort`; `agent.report`; `prompt.compose`; `$.process.run`.
- `claude plugin validate` on CLI 2.1.337 against a throwaway skeleton in the session scratchpad (static).
- Official docs fetched today: `code.claude.com/docs/en/sub-agents` ("If an installed mod sets a model
  in its `agent.spawn` hook, Claude Code uses that model in place of the per-invocation parameter";
  concurrency limit, Ultracode and workflow exemptions; background default and fork mode; effort
  precedence). Hooks and auto-mode pages as recorded in `docs-check.md` (same day).
- `/root/.claude/cache/changelog.md`: `agent.spawn` for workflow agents (refuse, then rewrite
  `prompt`/`model`), teammates, resume; `$.tool.register`; 2.1.339 notice on input-editing hooks;
  `CLAUDE_CODE_SUBAGENT_EFFORT`; `CLAUDE_CODE_FORK_SUBAGENT`.
- Repository: `VISION.md`, `AGENTS.md`, `scripts/f8_dispatch.py`, `scripts/f8_dispatch_params.json`
  (per-agent slope, thermal provenance, expected medians), `core-src/f8-tools/local-bin/f8-heavy`,
  `core-src/claude-hooks/{README.md,HOOK-LANGUAGE.md,f8-resource-sample.sh}`, `f8-rules` block list.
- agent-skills at `601d5e7`: `docs/ROADMAP.md`, `AGENTS.md`, `router/{route,model-plan,cli}.mjs`,
  `docs/model-orchestration.md`, `skills/agent-router/SKILL.md`, `hooks/band/register.tsx` (a mod
  already running daily with `tool.call`, `turn.complete`, `prompt.compose`, `$.process.run`).
- Read-only measurements today: Start/Stop pairing in `resources.jsonl`; environment of a Bash tool
  process (`CLAUDE_CODE_SESSION_ID`, engine path with version); `~/.claude/agents/f8-*.md` front matter.
- Issue #153 text and comments; drafts v1 and v2; the 7-day figures given with the task (not re-measured).
- arXiv 2602.09345 (AgentCgroup) and 2611.05269 (ToolSched): abstract pages, through a summarising fetch.
- oh-my-claudecode `scripts/pre-tool-enforcer.mjs` at `a1ae209` (pool and model-fill sections, through a
  summarising fetch); the rest of the community survey as reported by it.

## 16. Not checked

- The mod on the terminal CLI (2.1.337, not signed in) and on 2.1.339; P2, P5 and P6.
- Nested spawns (a subagent's own Agent call) in the live probe.
- Hook order between the redline `PreToolUse` and `agent.spawn` (assumed redline first; neither depends on it).
- Whether redline denials reach subagent tool calls reliably (a community report says exit 2 was once ignored there).
- The text of the 2.1.339 warning; that version is not installed.
- The last 13,775 characters of the sub-agents page beyond what was searched; the hooks page beyond `docs-check.md`.
- `f8-redline-rs/src/main.rs`, `f8-rules` internals beyond the block list, `install-wiring.py` details.
- The papers beyond their abstracts; the survey's secondhand issue numbers.
- How the 437 heavy-looking commands were launched; how many `vitest` runs exceed 5 files.
- Why typed `SubagentStop` rows lack a `SubagentStart`.
- Whether agent-skills will accept `report-unchecked-scope`.
- No test suite, build or model evaluation was run. Nothing was installed, deployed or committed.
