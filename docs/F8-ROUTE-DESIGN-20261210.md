# F8-ROUTE: decision core for dispatch (issue #153, S3) — final design

Date 2026-12-10. Status: design ruling, amended by the controller after live probes (section 9); not implemented. Scope: Claude Code on the POCO F8 Ultra
(S2–S6 are Claude-only by the 2026-12-09 scope decision), except the shared redline guard.
Supersedes the two earlier drafts (v1, v2); what they got right is kept and named below.
Amended the same day on three points the user raised: model and effort were still a table lookup
(now a policy: sections 5.1, 5.2, 5.6, 13); skill routing was outside the decision (now one decision
over one set of task features: section 5.5); and deployed copies had no synchronisation with merged
commits (section 14). Section 2.1 lists what the amendment changed.

Evidence labels used throughout: **[V]** verified today (sources in section 17), **[I]** inferred,
**[U]** unknown, **[P]** observed in the live probe of section 9, **[M]** measured read-only today from
local transcripts and ledgers (method and limits in section 13).

## 1. Ruling

1. **Decisions are applied at the moment of dispatch by a Claude Code mod, not requested by the model.**
   A thin mod (`agent.spawn` hook) asks one GPU-owned program, `f8-route decide`, and applies the answer:
   it sets the model when the call named none, and refuses the spawn (with a fallback and a bounded
   retry) when a cap is reached. The model no longer measures memory or looks up a table.
2. **One decision program, three entry points.** `f8-route decide` (called by the mod per spawn),
   `f8-route plan` (called by the model once per task; wraps the agent-skills router with measured
   facts) and bare `f8-route` (caps now; client-neutral, also the degraded path when the mod is absent).
   All reviewed numbers stay in `scripts/f8_dispatch_params.json`; nothing learned is ever written there
   (item 14).
3. **The mod is owned by GPU**, shipped as its own plugin from this repository. agent-skills receives
   only the Q4 routing-policy change. The `decide` JSON contract is written so that a later
   agent-skills host package (its R3 step 8) can call the same device provider unchanged.
4. **Work category** travels as a prefix of the Agent tool's `description` (`explore: map callers`,
   `implement+1: retry parser fix`); the first line of the prompt is read as a second place so that
   workflow agents are covered. Absent or unknown: the agent definition's own model applies, nothing is
   overridden, and the absence is recorded. The prefix is the only thing the model writes about a
   dispatch: class, risk, scope, acceptance and task identity are extracted by the program from the
   same request (section 5.1), so the task is described once.
5. **Explicit values always win.** A `model` given in the call is never lowered or raised (user-named
   model, or an escalation the main agent chose); it is recorded as `model_source: "call"`.
6. **B2 (heavy commands outside `f8-heavy`)** is a redline reroute rule `heavy-direct`, conditional on
   memory and on jobs still ramping, in the shared guard for all four clients. No command rewrite.
   Every heavy-classified command, allowed or denied, is logged so that the next step is decided on data.
7. **Running agents** are counted from the host's own list (`$.agent.list()`), plus in-flight
   reservations, per session; workflow agents by the ids the hook hands out and their `turn.complete`
   **[P]**. The classic Start/Stop ledger is not used for counting (it does not pair).
   `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` is set to the table's maximum as a static native backstop.
8. **The model asks the router once per task, never per dispatch**, through `f8-route plan`. For a
   dispatched agent, `decide` takes the skills from a worker slice that agent-skills computes
   (section 5.5) and caches it per session, so the router process runs at most once per distinct slice.
   Host capability is never asserted: `nativeState` is sent only when the caller states it; otherwise
   the `execution` block is omitted.
9. **Q4** is a router check `report-unchecked-scope` in agent-skills, delivered with cited evidence and a
   frozen before/after comparison; live model behaviour is recorded as NOT_RUN. On F8 the reviewer
   agent definition requires the same closing list.
10. **Q5**: a batch goes out as one Workflow (one result). v1's "parallel foreground Agent calls" does
    not work in the desktop app (section 7.6). Its agents count against the same caps. Wake-ups per
    batch are measured; enforcement waits for that data.
11. **Effort is applied at spawn too**, by rewriting `subagentType` to a variant of the same agent with
    the policy's effort (section 5.4) **[P]**.
12. Probe P1 passed, so the mod is the design. The rule line plus CLI remains the degraded path.
13. **Model and effort come from a policy, not from a table row** (sections 5.1, 5.2). Per dispatch:
    a floor that only a reviewed rule sets and that program-extracted risk can only raise; a start level
    whose reviewed prior is today's ladder; failures counted by the program as well as declared by the
    caller; and, in one reviewed stratum, a randomised assignment between two levels that are both at
    or above today's level. The last part is not optional decoration: past outcomes are confounded by
    who chose the model (section 13.3), so without it no amount of history can justify a change.
14. **History changes a choice only through a frozen rule, inside reviewed bounds, and not yet.**
    S3 ships outcome attribution, the estimator and its report. Switching on the estimate is off until
    attribution is shown to work (section 5.6). Learned values are recomputed from the ledger on demand
    and are never stored in the parameter file.
15. **Skills are part of the same decision** (section 5.5). agent-skills selects, through a new pure
    worker slice (its own slice F); GPU extracts the facts once and applies them. For agent types with
    no procedure of their own, one fixed line naming at most three skills follows the brief. The
    earlier rule "the prompt is never rewritten" becomes "the brief is never changed; one fixed line
    may follow it", with the reason and tests stated there.
16. **Re-dispatch happens at boundaries** (section 5.7). The host cannot change the model of a running
    or resumed agent and offers no call that stops a listed subagent **[V]**; the core escalates the
    next dispatch of the same work by itself and never touches a running agent.
17. **Deployed copies follow merged commits through one manifest and one command** (`release.json`,
    `f8-deploy`; section 14). Version skew degrades to pass-through, never to a stopped dispatch.
    Deploying stays the user's decision.

## 2. What changed from v2, and why it is better

| Topic | v2 | This ruling | Why |
|---|---|---|---|
| Where a decision takes effect | The model must run `f8-route` before each dispatch (rule line) | Applied by the mod at spawn; the model runs nothing | 561 dispatches and 859 manual memory reads in 7 days, each a main-session model call that rereads about 231k tokens; optional tools were consulted 6% of the time. A hook covers 100% and costs no model call. |
| Caps | Printed advice | Enforced: spawn refused above the cap | The table says "hard cap"; nothing enforced it. |
| Workflow and Ultracode agents | Not covered | Covered: `agent.spawn` fires for a workflow's `agent()` **[V]** | Ultracode is exempt from the native limit **[V]**; the rules say it must not relax the table. |
| Kind vocabulary | One `route_facts` map from dispatch kinds to router facts (judgement) | Two vocabularies kept apart: dispatch kinds at spawn, router task facts at task start. The only bridge is `kind → phase`, and the phases are the router's own output names (5.5) | Removes 18 unmeasured guesses from dispatch kinds to task kinds; the model never calls the router for a lookup. |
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

### 2.1 What the amendment of the same day changed

| Topic | Ruling of the morning | Now | Why |
|---|---|---|---|
| Model and effort | `ladder[kinds[kind].start + N]` | Floor, program guard, reviewed prior, program-counted failures, one randomised stratum, estimator in report mode (5.2, 5.6) | The user's objection: a table lookup is not dynamic. Evidence in section 13. |
| Outcome join | `agent_id` joined with the `f8-ship` review ledger | Task key joins dispatch, review verdict, re-dispatch and revert; the reviewer ends every review with the verdict line | All 28 real commits reviewed in the `f8-ship` ledger were committed by a main session, none by a subagent **[M]**: the old join yields no row. |
| "Level 3 looks weak" | Stated from a median wall time of 2338 s, n=10 | Withdrawn | 9 of the 10 runs come from one session and 7 of them are workflow agents waiting on CI **[M]**. It says nothing about `sonnet`/`high`. |
| Skills of a dispatched agent | The model reads `plan` and writes skill names into briefs | Worker slice selected by agent-skills, applied at spawn | 5 of 310 briefs named a skill and 2 of 409 subagents loaded one in 7 days **[M]**. |
| Prompt | Never rewritten | Brief unchanged, one fixed line may follow | The only carrier that reaches workflow agents and types that cannot be renamed (5.5). |
| `decide` request | First 200 characters of the prompt | Whole prompt up to 64 kB, for feature extraction; nothing of it is stored | Risk paths, scope and the task key are not in the first line. |
| Deployment | Six manual steps | The same steps behind `f8-deploy` with a manifest, skew rules and local-edit detection (14) | Two repositories already drift on this machine (plugin `601d5e7`, shared export `30b9b80`). |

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

### 3.1 How model and effort are chosen

Cost is counted per finished piece of work, not per call. Every writer attempt here is followed by an
`opus`/`high` review whose median cost is 5.2 times a `sonnet`/`medium` implementer run **[M]**
(13.2), so the number of attempts matters more than the price of the implementer.

| # | Option | Verdict | Evidence |
|---|---|---|---|
| P1 | Static table | Kept as the reviewed prior and the cold-start answer, not as the policy | It matches what actually ran in 304 of 459 past dispatches; in 139 the caller went above it **[M]**. It cannot see risk the caller under-declares and cannot move with outcomes. |
| P2 | Caller-declared difficulty with program guards | Adopted for kind and `+N` | The main agent has the task context and declares for free. Declared risk is not trusted: Opus missed 11 of 14 high-risk tasks, 3 of 14 after a better definition (#95, agent-skills #19). |
| P3 | Program-extracted features | Adopted: class, risk paths, task key, scope, acceptance named | Deterministic, no model call. Per-feature evidence in 5.1. Scope and acceptance are recorded and stratify the estimate but do not move the model: local data do not support that yet. |
| P4 | A cheap model as classifier per dispatch | Rejected | One more model call and 1–2 s on about 80 dispatches a day; no accuracy figure; the strongest model misjudged risk; the caller already classifies. Vision principle 1. |
| P5 | Start cheapest and escalate (cascade) | Kept as the existing `+N` path; not extended downward | With a review after every attempt, a cheaper start pays only if its first-pass rate is within about 11 points of the level above (5.6, formula). No local figure for `haiku` on writing work. |
| P6 | Bandit or Bayesian success estimate from history | Adopted as estimator plus one randomised arm; switching off in S3 | Observational outcomes are confounded: first-review failure was 7/18 at `sonnet`/`medium`, 1/5 at `opus`/`medium`, 4/11 at `opus`/`high`, 5/9 at `opus`/`xhigh` **[M]**, because harder work was sent to dearer configurations. A decision needs 42–128 labelled dispatches (13.4). |
| P7 | Learned router (Ares, ToolOrchestra, DAAO) | Rejected | Needs the same task run under several configurations, which is the data we lack, and training hardware. Ares' labelling idea is what the arm does on live work. |
| P8 | Offline profile and Pareto pruning (FlowCompile, Aragog) | Is P1 plus measurement | E1 is the only profile: 3 tasks × 3 configurations, all passed. |
| P9 | The most capable model at lower effort instead of a cascade | Adopted as the arm's challenger (`opus`/`medium` against `sonnet`/`medium`) | Official cost guidance: measure this before building a multi-model cascade, and judge cost per completed task. |
| P10 | Hybrid: floor, guards, prior, one arm, estimator | **Chosen** | Each part is tied to one finding in 5.1 or 13; parts without one were left out (5.1, "noise"). |

## 4. Architecture and data flow

```
 main agent / subagent / workflow script
        │  Agent(subagent_type, description "kind[+N]: …", prompt)   (no model, no memory read, no skill list)
        ▼
 redline PreToolUse (shared guard, Rust)         ── mem-floor < 1500 MB, mem-external, heavy-direct
        ▼
 mod f8-route  ·  agent.spawn hook (TypeScript, GPU-owned plugin)
        │  stdin JSON: type, description, prompt (whole, never stored), call model and effort, workflow,
        │              running[], pending[]
        ▼
 f8-route decide  (Python; imports f8_dispatch.py; reads f8_dispatch_params.json)
        │  features F (5.1) ─┬─ floor, prior, failures, arm ──────────────► model, effort (variant type)
        │                    ├─ class, memory, temperature, heavy jobs ───► proceed or hold
        │                    └─ phase, risk, size, writes ─► worker slice ─► skills line
        │                         (agent-skills worker-cli, cached per session)
        │  reads /proc/meminfo, cpu thermal zones, /tmp/f8-heavy.lock*.info, this session's ledger rows
        │  appends one row to ~/.local/share/f8-ledger/dispatch.jsonl
        ▼
 {"decision":"proceed","model":…,"type":…,"skills_line":…}
        → next({...e, model, subagentType, prompt + line})    (model and type only if the call named none)
 {"decision":"hold","hold":{…}}             → { deny: text }           (Agent error / agent() throws)
 error, timeout, bad JSON                   → next(e) unchanged, error row, toast

 task start:  model ── f8-route plan '<router task facts>' [--native on|off] ──► node <plugin>/router/cli.mjs
              (the validated task facts are kept per session and sharpen later worker slices)
 any client:  f8-route            (caps, heavy jobs, core health, deploy state; three lines)
 finish:      mod agent.report (a workflow agent: turn.complete) ── f8-route note finish (status, tokens, verdict token) ──► dispatch.jsonl
 offline:     f8-route learn ── ledger ──► estimate per stratum and level; a report, nothing is applied
```

*Retired by 14.10: the arm, the worker slice and the stored plan facts; the skills line comes from `skills.table`.*

Division of authority:

| Decision | Decided by | Applied by |
|---|---|---|
| Model for a dispatch | `f8-route decide` (policy of 5.2) | mod, only when the call named none |
| Effort | `f8-route decide` (same policy), as an agent variant; explicit `effort` in the call wins | mod, by rewriting the agent type (section 5.4) |
| Escalation after a failure | the caller's `+N`, or the program's own count of failed outcomes, whichever is higher | `decide` |
| Skills of a dispatched agent | agent-skills worker slice, from facts GPU extracts | mod, one fixed line after the brief (5.5) |
| A change of start level from history | frozen rule on the estimate, inside the reviewed arm (5.6) | nobody in S3 (report only) |
| Agent count | caps in params × live memory, heavy jobs, temperature | mod refuses above the cap; native ceiling as backstop |
| Heavy command admission | `f8-heavy` (queue) and redline `heavy-direct` | shared guard |
| Skills, phases, checks, review requirement of the task | agent-skills router | model (advisory), via `f8-route plan` |
| Task split, which agent type, how many pieces | model | — |
| Main session model and effort | user and the existing rule | not touched by this design |

## 5. Decision logic (`decide`)

### 5.1 Features: one extraction per dispatch

`decide` derives one feature set **F** from the request and uses it for everything: floor, start
level, effort, cap class, worker skills, router facts and the ledger row. The model writes only the
prefix.

`kind` and `failed` are parsed with one anchored pattern, `^\s*([a-z][a-z-]{1,24})(\+([0-9]))?(:\s|：)`,
ignoring case, from `description`, then from the first line of the prompt (first 200 characters only).
`kind_source` is `description`, `prompt` or `none`. A token that is not in `kinds` gives `kind: null`
and, if it is a plain word of at most 12 letters, is stored as `kind_raw` (so S5 can see what the model writes).

Added 2026-12-21. A word of `kind_aliases` in the parameters dispatches as the kind it names, and its row carries the word
as `kind_alias` (first alias: `research` → `research-lead`, after 15 rows of `kind_raw: research` with no model applied).
A description prefix that names neither gives the answer a `kind_hint` (a first brief line such as `Purpose:` gives none):
one line, starting `[f8-route] `, that says the agent was not routed by kind (or only by the risk floor) and names the closest kind (the one kind the word begins, else a close spelling at ratio 0.7 or more). The
mod puts it above that agent's first report, where the caller reads it; the agent's brief is unchanged, and a workflow agent,
which raises no report, gets none. The word reaches only the answer, never the ledger. Schema 1 answers carry no hint.
Measure, counted from the ledger's `decide` rows (`learn` does not report it): rows with `kind: null` and
`kind_source: description` per week, and rows with each `kind_alias`. Withdraw the hint if the first count does not fall within
30 days of deploy; remove an alias that no row used for 30 days. A pending spawn whose kind word is an alias is classed as
its kind.

`review` is only the pre-merge review that `f8-ship review-request` asks for. A read-only code, security or
document audit that judges no commit under review is `audit` (a security-only one may stay `security`), so the
two costs separate at dispatch. `audit` has the parameters of `security` (added 2026-12-19).

Why this carrier: `description` is a required field of the Agent tool, is shown in the UI, and reaches
the hook unchanged **[V]**; a workflow's `label` arrives as `description` too **[P]**, and the first
prompt line is the second place.

The other features come from `description` plus the whole prompt (the mod passes at most 64 kB; path
tokens are found with one linear pattern without bounded repetition; nothing of the text is stored).

| Feature | How it is obtained | Used for | Evidence that it predicts what is needed | Role |
|---|---|---|---|---|
| `kind`, `failed` | Prefix, written by the caller | Floor, prior start, phase | The user's ladder; E1 for `implement` at level 2 (9/9 with visible tests) | Decides |
| `class` | Agent type, else the kind | Cap class, arm eligibility | Existing rule | Decides |
| `risk` | Program, on normalised text (lower case, `\` as `/`, `//` and `/./` collapsed): a path token matches `policy.risk_paths` (secret, credential and auth files, settings, permission files, sources of live tools; a directory matches with or without its slash, also at the start of a token; a bare `.env` is ignored, because in real briefs it is the sentence "do not read .env"), or the text names one of `policy.risk_names` (`claude-hooks`, `git-hooks`, `.github/workflows`, `f8-redline`, `f8_route`, `f8_dispatch`). The two lists are separate so that ordinary words such as "secret" or a tool name in boilerplate do not fire outside a path | Floor for writers; router fact `risk: "high"` | The caller under-declares risk: Opus missed 11 of 14 high-risk tasks (#95). The user's rule already starts permissions, security and CI at level 5; today nothing checks that a writer on those paths gets it. Local outcomes do not show that such work fails more (3 of 12 against 14 of 31, weak labels **[M]**): this is a floor by rule, not by measured failure. | Decides, raise only |
| `task_key` | Program: 12 hex of a salted SHA-256 of the first worktree name in the prompt, else of a branch name that contains `/` or is quoted; trailing `.`, `-` and `_` are stripped, `main` and `master` are no key; `null` if none | Joins a dispatch with its review, re-dispatch and revert; arm eligibility | Present in 141 of 162 past implementer briefs **[M]** (one writer, one worktree is already the rule) | Joins |
| `failed_level`, `failed_auto` | Program, for writer dispatches only: the highest level, and the number, of distinct writer dispatches (`ref`) of this session and task key whose failure still stands (5.6). `+N` is the number of failures of this work so far: when N is larger than `failed_auto`, the latest earlier writer dispatch of the key, whatever its kind, counts as failed at once unless it was approved, at the level it really ran at: its own level, or that of the model and effort its call named (a model above the ladder counts as the top). A failure stands until a review that was itself dispatched after the failure was recorded approves the key; an approval from a parallel review does not clear it. A reviewer that reports a second time was resumed: its new verdict is about everything up to its earlier report | Escalation: one level above `failed_level`; the count is recorded only | No past description carries a prefix (0 of 791 **[M]**), so how reliably the caller will write `+N` is unknown; the program count is the guard for a forgotten marker | Decides, raise only |
| `scope` | Program: distinct path tokens; `single` ≤ 3, `multi` 4–8, `large` ≥ 9 | Router fact `size`; stratum of the estimate | First-review failure 2/8, 8/21, 7/14 **[M]**: the expected direction, n=43, not significant. E1 only covers changes up to 271 lines | Recorded, stratifies |
| `accept` | Program: the prompt names a test file or a test command | Recorded; shown in the report | E1: 2/9 passed with the interface unstated, 9/9 with the tests visible, on every configuration alike, so a missing specification is not cured by a dearer model. Local weak labels run the other way (15 of 33 failed with a named test, 2 of 10 without) because larger briefs name tests **[M]** | Recorded only |
| `phase` | `policy.kind_phase[kind]` | Worker slice (5.5) | Definitional: the values are the router's own phase names | Decides skills |
| `touches` | `policy.touch_rules`, empty in S3 | Device skills (S4 seam, 5.5) | — | Seam only |

Looked at and left out as noise: prompt length (failure 2/11 under 2 k characters, 14/23 at 2–5 k,
1/9 above **[M]**); the words "interface" or "signature" in the brief (6 of 8 failed with them, 11 of
35 without: they mark harder work); live memory, temperature and heavy jobs for anything but the
count (no observation links them to the model a task needs; the user's rule stands); battery and
quota (no threshold has evidence; S6).

### 5.2 Model and effort

```
if request.model is not null:   model = null (leave the call alone); model_source = "call"
elif kind is null and type is a listed writer and risk == "high":
                                level = min(max(policy.risk_floor, failed_level + 1), top); model_source = "policy"   # the guard needs no prefix
elif kind is null:              model = null; model_source = "definition"        # agent file or inheritance
else:
    base   = kinds[kind].start                              # reviewed prior = today's ladder
    floor  = base if kind in policy.floor_kinds else 1      # review, blind-test, root-cause, security, audit, ci,
                                                            # research-lead, design: never below today
    if class == "writer" and risk == "high":                # program guard; can only raise
        floor = max(floor, policy.risk_floor)               # 5 = opus/high, the level the rule names
    start  = max(base, floor); assign = "prior"
    arm    = policy.arms.get(kind)                          # S3: implement and test only (5.6)
    if arm and arm.open and start == arm.incumbent and risk != "high" \
           and failed == 0 and failed_level is null and task_key and tool_use_id are not null:
        u      = first 8 hex of sha256(session + tool_use_id + (":" + workflow index, if any)) / 2^32   # recorded, so replayable;
                                                            # the agents of one workflow share one tool_use_id
        start  = arm.challenger if u < arm.rate else arm.incumbent
        assign = "challenger" if u < arm.rate else "incumbent"
    elif policy.switch.auto and learned start exists for (kind, scope):     # off in S3
        start = learned start (one of the arm's two levels); assign = "learned"
    if failed > failed_auto and class == "writer" and the previous writer dispatch of this task key is not approved:
        failed_level = max(failed_level or 0, level that dispatch really ran at)      # before the level is computed
    at_least = level the previous writer dispatch of this task key really ran at, if failed >= 1, else 0
    level  = min(max(start + failed, (failed_level or 0) + 1, at_least), top)    # above what failed, never a blind sum,
                                                                                 # and a marked retry never below the last run
    model, effort_target = ladder[level - 1]; model_source = "policy"
```

*Retired by 14.10: the arm and `assign`; `start` is `max(base, floor)`.*

What each line is for:

- **Floor.** The kinds the user named as never to be lowered keep their start as a floor that no arm,
  estimate or parameter update can go under; a test asserts it for every input.
- **Guard.** A writer that names a risk path runs at `opus`/`high` whatever kind the caller wrote.
  In the replay 28 of 162 past implementer dispatches meet it (13.5).
- **Prior.** With no outcome rows and no arm, the result equals the static table for every kind and
  every `+N`; that is the cold-start behaviour and a frozen test.
- **Arm.** Both levels of an arm are at or above today's level for that kind, so the assignment can
  cost tokens but not quality. It applies only where an outcome can be attributed (a task key) and
  only on a first attempt.
- **Escalation.** One level above the level that failed, or `start + N` if the caller declared more. A
  failed `sonnet`/`medium` run therefore never sends a kind that starts at level 5 to level 6: that
  needs a failure at level 5. A failure at the top level, or `start + N > top`, keeps the top level and sets the existing note ("take
  the work back into the main session, or report to the user"). Level 6 is `opus`/`xhigh`. No kind starts there: the 13 past
  implementer runs at `xhigh` cost a median 64 times a `sonnet`/`medium` run and 5 of 9 labelled ones
  still failed their first review **[M]**, so it is reached only after `opus`/`high` failed, or when
  the caller names it.

A kind whose agent type differs from the type in the call keeps the call's type and is recorded as
`type_mismatch`.

Not overriding an explicit model is deliberate. Lowering it would silently undo an escalation whose
marker the caller forgot (a quality loss); respecting it costs tokens, which is visible in the ledger
and correctable. Quality floor first. The review ledger already rejects an APPROVE from a model below
Opus, so the floor for reviews is held at the outcome.

Effort has no feature of its own that the data support. E1 found `opus`/`medium` and `opus`/`high`
equal on specified work; official guidance puts the default of Opus 5.5 at `medium`, asks for `high`
at least on intelligence-sensitive work, and says the top of the range earns its cost only on hard
problems. So effort follows the level: `medium` for specified work, `high` for the floor kinds and
after a failure, `xhigh` after `opus`/`high` failed. An arm may compare two efforts of one model in
the same way as two models; none is open in S3.

Two worked examples (5000 MB, 50 °C, nothing running, no model in the call):

1. `implement: add --json to f8-route status`, type `f8-implementer`; the brief names the worktree
   `.claude/worktrees/route-json`, `scripts/f8_route.py` and `scripts/test_f8_route.py`.
   F: class writer, risk normal, scope single, accept true, task key set, phase implement.
   Floor 1, prior 2, arm open, `u = 0.61 ≥ 0.25` → incumbent: `sonnet`/`medium`, no type rewrite,
   skills line from the implement slice. Later an `f8-reviewer` on the same worktree ends with
   `F8-REVIEW: BLOCK …`: the outcome row marks the first dispatch failed. The caller dispatches
   `implement: fix review findings in route-json` and forgets `+1`: `failed_level = 2`, level 3,
   `sonnet`/`high` through the variant `f8-route:f8-implementer-high`.
2. `implement: tighten the heavy-direct match`, same type; the brief names
   `core-src/claude-hooks/f8-redline.py`. F: risk high. Floor 5 → `opus`/`high` (model `opus`,
   variant `-high`), not eligible for the arm, router fact `risk: "high"` for the worker slice.
   The static table gives `sonnet`/`medium` here.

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

When a heavy job is still ramping, the first line says how much is kept for it (`at MemAvailable 3312 MB (1500 MB of it reserved for
a heavy job that just started)`), and `limited_by` has `heavy_ramp` if that lowered a cap; when the CPU is hot it gives the temperature.

It never contains a question, and there is no pass for it (caps are not a redline rule). `retry_after_s`
and `max_retries` are `hold.*` in params, borrowed from `f8-heavy` (120 s, 900 s total); S6 owns the
wait design. Resumes, forks and teammates are never sent to `decide`: refusing a resume strands work,
and a fork is usually the user's own `/subtask`. They still appear in `running` for later spawns.

Unreadable `/proc/meminfo`: proceed with the lowest non-zero tier, `limited_by: ["mem_unreadable"]`,
and an error row. The redline floor still stands on its own. Unreadable temperature: no thermal gate,
flagged (the tested behaviour today).

Unreadable agent list (`running_unknown: true` in the request, 2026-12-11): an unread list is not an empty one, so the caps
drop to the lowest non-zero tier (readonly 4, writer 1), never above what memory and temperature allow, counted against the
agents the mod remembers; `limited_by: ["running_unknown"]`, and the text of a hold says so. One writer at a time keeps working.
Holding every writer was considered and rejected: a host change that breaks the list for good would then stop all dispatched
writing of an unattended night. The price, as in the lowest memory tier: parallel writers of one workflow wait 90 s and are then
refused, so a batch can lose pieces. The first readable list restores the normal caps. Not covered: a list call that hangs uses up the
6 s of `decide`, and the spawn then passes through as in section 10. A CLI that does not know the field ignores it (14.2).

### 5.4 Effort

`agent.spawn` carries no effort field **[V]**, but `subagentType` is rewritable and the spawned agent then
runs with that definition's `effort` **[P]**: a call for a `low` agent, rewritten to its `high` twin, ran
at `high`. So `decide` returns `type` when the policy's effort differs from the definition's:

- `effort_variants` in params maps `(type, effort)` to a variant. At `high` two are needed:
  `f8-implementer` (levels 3 and 5, `design`) and `f8-scout` (levels 3 and 5); reviewer and visual-qa are
  already `high`. At `xhigh` (level 6): all but the reviewer.
- The variants ship in the mod's plugin (`agents/`, addressed as `f8-route:<name>`). Each is its base file
  with only `name` and `effort` changed; a drift test enforces that.
- No rewrite when the call named a model (explicit values win), when the type has no variant, when
  the variant is stale (its recorded base hash differs from the live base agent file, section 14.2),
  or for workflow agents (only `prompt` and `model` are rewritable there **[V]**). Those cases are
  recorded as `effort_gap` (`effort_target` against the effort that ran) for S5.
- An `effort` given in the call still wins over any definition (host precedence **[V]**).

**Effort range (user decision, 2026-12-10): `medium`, `high` and `xhigh` may all be used.** `low` and
`max` are never chosen by the core. Applied as follows:

- The ladder gains level 6, `opus`/`xhigh`, reached only after `opus`/`high` failed an acceptance; the
  note to take the work back or report moves behind it. No kind starts at level 6: `xhigh` has no measured gain here yet.
- The caller may pass `effort: "xhigh"` itself for the hardest root-cause, security or design piece.
- `sonnet`/`xhigh` is not a rung: nothing measured here supports it. (The earlier reason, a median
  wall time of 2338 s for `sonnet`/`high`, is withdrawn: 9 of those 10 runs are one session and 7 are
  workflow agents waiting on CI **[M]**.)
- Variants at `xhigh` are added for `f8-implementer`, `f8-scout` and `f8-visual-qa`. **`f8-reviewer` is never
  rewritten**: the review ledger and its hook matcher accept only that exact type
  (`f8-review-record.py:31,173`, `claude-settings-hooks.json:67`), so a variant's APPROVE would not be
  recorded. A reviewer kind at level 6 keeps its type; the caller passes `effort: "xhigh"`, which the
  status line states.
- The global rule's ladder is updated in deployment step 4, together with the params.

### 5.5 Skills

**Current state [M], 7 days to 2026-12-10.** agent-skills selects skills with a pure function,
`router/route.mjs` (24 task kinds, 4 required facts, 21 flags), orders them with `router/phases.mjs`
(7 phases, one primary skill and supporting skills per phase) and lists 26 entries in
`router/registry.json`. Nothing applies the result: the `agent-router` skill asks the model to
classify the task, run `router/cli.mjs` and load what it names. A `SessionStart` hook injects a
bootstrap paragraph; a `SubagentStart` hook injects one worker line into agent types matching
`AGENT_SKILLS_SUBAGENT_MATCHER` (`implementer|general-purpose|^claude$|workflow`), which tells the
worker to follow the skills its brief selected. Measured use: 41 router calls (23 main session,
18 subagent; 23 of them carry no parsable task kind) against 313 Agent calls; 15 `Skill` calls in all,
3 of them for agent-skills entries; 5 of 310 main-session briefs name a skill; 2 of 409 subagents
loaded one. Task facts come from the model's reading of the request and nowhere else. The effect of a
loaded skill on outcomes has never been measured (agent-skills R1 behaviour suite: NOT_RUN).

**What dynamic skill routing means here.** A piece of work gets the skills its task and phase need,
per agent, when the phase starts, selected from facts and not from habit, and nothing else is
loaded. Three decisions follow.

*Who selects.* agent-skills, from facts. Its rules stay there. A program in GPU cannot select
(that would copy the router's rules) and the model selecting per brief is what fails today.

*Where the facts come from.* The same F as the model decision: `phase`, `risk`, `size` (scope) and
`writes` (class) are extracted by `decide`. Facts that need judgement about the task as a whole
(task kind, ambiguity, behaviour change) come from the model once per task through `f8-route plan`;
when a plan exists in the session its validated facts are passed along and sharpen the slice. Without
a plan the slice uses agent-skills' own per-phase default. So the task is described once at most
(the plan) and a dispatch is described once (the prefix).

*Who applies, and how.* Compared for a dispatched agent:

| Way | Reaches | Cost per agent | Weakness | Verdict |
|---|---|---|---|---|
| The model runs `plan` and names skills in the brief (today) | Whatever the model remembers | One main-session call per task | 5 of 310 briefs | Kept for the main session only |
| Preload through the agent definition (`skills:` of a variant; bodies enter the context before the first turn **[V]**) | Types that can be renamed; not `f8-reviewer`, not workflow agents | The whole body each time (1.4–5.6 kB per skill) whether the step comes or not | One variant per type × effort × skill set | Held in reserve (trigger below) |
| `SubagentStart` context from a settings hook | Types the hook fires for | A line | The hook did not fire for most agents (8 starts against 27 stops, 7.4) and cannot be joined to a decision | Rejected |
| One fixed line after the brief, written by the mod in `agent.spawn` | Every type and workflow agents (`prompt` is rewritable for both **[V]**) | About 45 tokens; a body only when the worker loads it | The worker may ignore it; unmeasured | **Chosen**, with probe P7 |

The line, appended after two newlines, exactly:

```
[f8-route] Skills for this piece: agent-skills:ponytail, agent-skills:verification-integrity. Load each with the Skill tool when you reach the step it covers; skip one that does not apply. Ponytail mode: lite.
```

The last sentence appears only when `ponytail` is named and the slice gave a mode (`lite`, `full` or
`ultra`): that skill has no default of its own, and the mode is where risk and size show in the skills.

Rules for it:

- At most `skills.max` (3) names, only ids the worker slice returned, never a controller skill
  (agent-skills tests that; GPU tests that the line carries nothing else).
- Applied only to types in `skills.apply_types`: `f8-implementer`, `general-purpose`,
  `workflow-subagent` in S3, the population the worker bootstrap already addresses. `f8-reviewer`,
  `f8-scout` and `f8-visual-qa` carry a procedure in their own definition; for them the selection is
  recorded (`skills_applied: false`) so S5 can compare before anything is added.
- A skill id the brief already names is dropped; a brief that already holds a `[f8-route]` line gets
  none (a replayed workflow agent).
- No line for resumes, forks, teammates, an unknown kind, or when the slice is unavailable.
- Why the earlier ban on prompt rewriting is narrowed. The ban kept a policy-free mod from damaging
  briefs and kept clear of input-editing surfaces. The brief stays byte-identical as a prefix, the
  text comes from `decide`, `agent.spawn` is the documented place to rewrite `prompt` and is not a
  tool-input edit, and no other carrier reaches workflow agents or `f8-reviewer`. Probe P7 (a
  suffix on an Agent call and on a workflow agent under auto mode, no denial, brief intact) runs first
  in slice B; if it fails, no line is written and skills stay advisory.
- Reserve trigger, frozen: if after 14 days fewer than half of the dispatches with a line loaded at
  least one named skill, S5 evaluates preloading for `f8-implementer` variants instead.

**Wrong-skill harm** is bounded by: names instead of bodies, the "skip" clause, the cap of three, the
`audience` filter in agent-skills, and the explicit-wins rule. **The main session** has no spawn
event; it keeps `f8-route plan` (advisory) and the status line. Its plan rate and its `Skill` calls
are measured; nothing is forced on it.

**The worker slice (agent-skills, slice F).** A new pure function and a second CLI file:

```
node <plugin>/router/worker-cli.mjs '{"phase":"implement","writes":true,"risk":"high","size":"single","task":{…router task facts, optional…}}'
→ {"contract":2,"skills":["ponytail","verification-integrity"],"mode":"full","checks":["claim-bound-evidence"],"source":"task|phase-default","advisoryOnly":true}
```

With `task`, the skills are those `route(task)` selected, restricted to the given phase (plus the
verify phase for a writer) and to registry entries whose new `audience` field is `worker` or `both`.
Without `task`, agent-skills applies its own default facts for that phase. `review-work`,
`design-and-plan`, `execute-plan` and `agent-router` coordinate other agents and are `controller`;
handing one to a worker would restart planning inside it, which the worker bootstrap already warns
against. The file's presence is the capability signal: a router without it (the shared export at
`30b9b80`, or the plugin before slice F) means `skills_source: "unavailable"` and no line.

`decide` caches slices in `~/.local/state/f8-route/slices/<session>.json`, keyed by
`(router commit, phase, writes, risk, size, plan id)`, so node starts once per distinct key (about
75–150 ms) and not per spawn.

*Retired by 14.10: the worker slice, its cache and the plan facts; `decide` reads the skills from `skills.table`.*

**Device skills (S4 seam, not built).** `decide` returns `skills: {"routed": […], "device": []}`.
`policy.touch_rules` (patterns → tags such as `adb`, `termux`, `x11`) and `device_skills` (tag →
path under `library/`) are both empty in S3, so `device` is always empty and the line has no device
sentence; a test freezes that. S4 fills the two maps and adds the sentence; no interface changes.

**Feedback.** The ledger records what was selected, whether a line was applied, the router commit
and the source. What was really loaded is read offline from subagent transcripts by
`f8_dispatch_analyze.py` (`Skill` tool calls per `agent_id`); no hook watches tool calls. Outcomes
join by task key (5.6). Nothing about skills adapts automatically: agent-skills rules change by
reviewed PR with same-case comparison, fed by an evidence record from this ledger (its R6 step 7).
GPU-side parameters (`apply_types`, `max`) change by reviewed PR.

### 5.6 Outcomes, attribution and learning

**Outcome of a dispatch** is one of: `review_approve`, `review_block`, `redispatched`, `reverted`,
or `null`. Unknown is `null`, never a pass.

| Signal | How it is attributed without the model's help |
|---|---|
| Review verdict | The mod's `agent.report` (for a workflow agent, which raises none, its `turn.complete` **[V, P9]**) passes the status and, if the report ends with `F8-REVIEW: APPROVE\|BLOCK <sha>`, that token and sha (not the text) to `note finish`. For a dispatch whose kind is in the review class, an outcome row is written for the latest earlier proceeding dispatch of class `writer` with the same session and task key that has a kind or is of a listed writer type (an unlabelled `general-purpose` agent may be a reader). A finish with the id, verdict and sha of an earlier one is the same report again and writes no outcome (so a second BLOCK of the same reviewer on a fix that is not committed yet is not counted: a verdict names a commit). Otherwise, if that reviewer already reported, it was resumed, and the row goes to the latest such dispatch up to now. A review that ends more than 2000 rows after its own `decide` row writes none. The reviewer definition (slice D) requires the line on every review that names a commit; today 25 of 219 review reports carry it **[M]**. |
| Re-dispatch | A dispatch whose caller declared `+N`, N larger than `failed_auto`, marks the latest earlier writer dispatch with the same session and task key as `redispatched`, unless it was approved (for a reader: the latest one of the same kind). `failed_auto` alone marks nothing: otherwise one BLOCK would turn every later dispatch of that worktree into a failure and climb to the top level. |
| Revert | Not joined in S3: the `f8-ship` ledger names branches and the key is mostly a worktree name. `reverted` stays a reserved value for S5. |
| Accepted | Only `review_approve`. A dispatch that nobody reviewed or repeated stays `null`. |

A dispatch has one outcome, however many rows name it: readers (`decide` and `learn`) group rows by `ref`,
and for the estimate a failed outcome wins over an approval of the same `ref`, since it is about the first pass.
A row counts for a level only if its run resolved to exactly `model_epoch` of that level's family and
its `policy_rev` is the current one; a run on another model, or without a `start` row, is excluded and counted.

Attribution was reconstructed for the past with weaker joins (commit ids in briefs): 43 of 162
implementer dispatches in 30 days got a label, 31 of them eligible for the arm **[M]**. The
acceptance target after 14 days live: an outcome for at least 60% of first-attempt writer dispatches
that carry a task key.

**Expected total cost.** In cost units (13.2), with `R` the review after every attempt and `p_c` the
first-pass rate at level `c`:

```
V(c) = cost[c] + R + (1 − p_c) · V(next(c))          V(top) = cost[top] + R + (1 − p_top) · handoff
start at hi instead of lo  ⇔  p_hi − p_lo > Δ*(lo, hi) = (cost[hi] − cost[lo]) / W
W = cost[next(lo)] + R + (1 − m) · (cost[next²(lo)] + R)           m = prior mean first-pass rate
```

With today's figures (`R` 5.2, `m` 0.6): `Δ*` is 0.12 for `sonnet`/`medium` against `opus`/`medium`
and 0.11 for `haiku`/`medium` against `sonnet`/`medium`. In words: because a review follows every
attempt, a model twice the price is the cheaper start as soon as it passes first time 12 points more
often. Whether it does is exactly what is not known (13.3).

**The arm (S3).** `policy.arms`: `implement` and `test`, incumbent level 2, challenger level 4, rate
0.25, closed after 94 attributed outcomes per level or 120 days, whichever comes first. Counting reads the
last 16 MB of the ledger, so the `arm_closed` row itself keeps the arm closed for its `arm_key` (policy, `feat_v`, the two model ids and the stop rule; a change of any starts a new run); it is
written again every 30 days to stay inside that window. One arm,
because it is the one open question with a break-even inside the plausible range and enough volume
(111 eligible dispatches in 30 days **[M]**). Its extra spend is bounded: a quarter of eligible
dispatches at 2.15 instead of 1.0 units, about 32 units (about 10 USD at list prices) a month at the
past rate. Opening it is a deployment decision put to the user with that figure.

*Retired by 14.10: the arms, their stop, `arm_closed` rows and the arms part of `learn`.*

**The estimate.** Per `(kind, scope, level)`, over first attempts with a non-null outcome, a row
counting only if its `model_resolved` equals `policy.model_epoch` for that family and its `feat_v`
and `policy_rev` strata definitions are current: `p ~ Beta(a0 + passes, b0 + fails)` with the reviewed
prior `Beta(3, 2)` (the pooled past first-review pass rate 26/43, weight 5).

**The switching rule, frozen now.** For an arm with at least 8 outcomes per level:
`up` when `P(p_hi − p_lo > Δ*) ≥ 0.80`; `keep` when that probability is `≤ 0.10` and both levels
have at least 30; otherwise undecided. The probability is computed by numerical integration, not
sampling, so the same ledger gives the same answer. A decision is per kind; scopes are reported
separately and merged unless they disagree.

**How long.** Simulated with these thresholds (13.4): a median of 42 to 128 attributed outcomes
before the rule decides, depending on the true gap. At the reconstructed rate of 1.0 eligible label a
day that is 6 weeks to 4 months; at the 60% attribution target (2.2 a day) 3 to 8 weeks. The rule
says `up` wrongly in 12–20% of runs with no true gap; that error costs tokens, not quality, and is
reversed by `keep`.

**What is live in S3 and what is not.** Live: features, floor, guard, program-counted escalation,
the arm's assignment once the user has opened it (section 12), outcome rows, `f8-route learn` (a report: counts, estimates, the rule's
verdict, the spend of the arm). Not live: `policy.switch.auto` is `false`, so no estimate changes a
start level. It is turned on in S5 by a reviewed PR that shows the attribution rate, a hand check of
at least 30 outcome rows against their transcripts, and the report. Collecting rows is not
adaptation; until that PR, history changes nothing.

**Updating the policy.**

| Change | How |
|---|---|
| Start level moving between the two levels of an open or decided arm, when `switch.auto` is on | Automatic, logged as a `policy` row with the counts; reverses by the same rule |
| Floors, `risk_paths`, kinds, ladder, arms (which, levels, rate, stop), prior, cost table, thresholds, feature extractors, `skills.*` | Reviewed PR with a replay of the committed fixture ledger before and after (same-case comparison), then deployment |
| `expected` medians and the cost table refresh | Reviewed PR (candidate for automatic deployment, 14.4) |

Drift: every `learn` run recomputes from rows; nothing accumulates. A learned level is dropped back
to the reviewed incumbent, with a `policy` row, when its estimate over the latest 30 outcomes falls
on the other side of the rule, when the arm's definition changes, or on a model release. Rollback is
`switch.auto: false` (one parameter) or the previous release (14.4).

**Model release.** `policy.model_epoch` names the full model id per family. When `start` rows show a
family alias resolving to another id, `decide` keeps working (aliases still apply), rows of the old
id stop counting for that family's levels, the estimate falls back to the prior, any learned level
returns to the incumbent, the arm's counters restart, and `f8-rules check` warns until a PR updates
`model_epoch`, the cost table and `expected`.

### 5.7 Re-dispatch during execution

What the verified mod API allows (types of 2.1.335 **[V]**, none of it probed live beyond P1):

| Wanted | Possible? | Basis |
|---|---|---|
| Change the model or effort of a running agent | No | The model is resolved at spawn; no call changes it |
| Resume an agent on another model | No | On a resume "a hook can only refuse it; a changed content key is ignored" |
| Stop a subagent the model spawned | No | `$.agent` has `spawn`, `call`, `list`, `limits`, `register`; `$.turn.abort` covers the main loop only. A `$.agent.call` the plugin itself made can be cut by its signal, which does not apply to the model's Agent calls |
| Refuse a resume | Yes | A deny "starts no run and ends nothing" |
| Tell a running agent something | Yes | `$.session.send({to: {agentId}, text})` queues a message |
| See status, model and effort of agents | Yes | `$.agent.list()` |
| Bound a run in advance | Yes, statically | `maxTurns` and `autoCompactWindow` in an agent definition |

Ruling. Re-dispatch is done at boundaries, where it is reliable:

1. After a failed outcome the next writer dispatch of the same work is escalated by the program
   (`failed_level`), whether or not the caller marks it.
2. A hold is itself a re-plan: the piece is done inline or dispatched later (5.3).
3. A resume passes through unchanged. Refusing it to force a fresh, higher dispatch is possible but
   strands the agent's context; S5 decides from `resume_after_fail` counts, which are recorded now.
4. Resource changes act on new spawns only. Running agents are never stopped or messaged by the
   core (the user's rule: when the tier drops, let running agents finish).
5. A cooperative "wrap up and hand back" message belongs to the S6 watchdog; no threshold for it has
   evidence today. `maxTurns` is set in the agent definitions since 2026-12-13 as a backstop against a
   run that never ends, not as a budget: implementer 600, reviewer 300, visual-qa 250, scout 120. The
   numbers sit above the longest run on record (assistant messages per subagent transcript on this
   machine, 2026-12-13: implementer n=162 max 418, reviewer n=178 max 192, visual-qa n=17 max 154,
   scout n=38 max 54). A run that ends at the bound has failed its acceptance: it is re-dispatched as
   `<kind>+N` or done inline, not resumed.

### 5.8 Status line

At `session.start` the mod runs `f8-route status-line` and, if it exits 0, appends one session-scope
system prompt section (`id: "f8-route:status"`), for example:

```
F8-ROUTE on. Dispatch with Agent or Workflow; start description with <kind>: (after a failed acceptance <kind>+N:).
Kinds: find inventory log checklist counter-check read doc-compare git-trace explore implement test review
blind-test root-cause security audit ci research-lead design. Model, effort, skills and caps are applied at spawn: do not
pass model or effort unless the user named one (effort xhigh: allowed for the hardest root-cause, security, design;
required on f8-reviewer/f8-analyst after +1). A brief is held without Goal: (all), Output: (readers), Scope: (judges, writers), Worktree:, Interface:, Check: (writers).
A HOLD states the fallback.
```

The sentence about the brief is there because the specification was the largest measured effect
(E1: 2/9 against 9/9) and because the worktree name is what outcomes are joined by. When a release
is merged but not deployed, one more clause is appended: `Deploy owed: N (f8-deploy status).`

Its presence is the in-context proof that the core is active; the rule line in section 8.4 tells the
model what to do when it is missing.

## 6. Resource contract

| Fact | Source, read at | Missing or stale | Used for |
|---|---|---|---|
| `MemAvailable` | `/proc/meminfo`, per call | lowest non-zero tier, flagged, error row | tiers `mem_tiers` |
| CPU temperature | hottest `cpu*` zone, per call | no gate, `status: "missing"` | `thermal.soft_c` 85, `hard_c` 95 |
| Heavy jobs | `/tmp/f8-heavy.lock{,.2}.info` (`epoch need`), read-only | unparsable: counted as a ramping browser job (can only lower caps) | `ramp_reserved_mb`, `browser` |
| Running agents | `$.agent.list()` in the spawning session: `kind == "local_agent"` and status `pending`, `running` or `waiting`; plus the mod's in-flight reservations | list call fails: the agents the mod remembers (last readable list, plus starts, less reports; 2 hours at most) and `running_unknown: true`, an error row (changed 2026-12-11, 5.3; before: `running: []`) | caps |
| Workflow agents | not in the host list **[V]**; the mod keeps the `agentId` of each spawn result and drops it on that agent's `turn.complete` **[V, P4]** (also raised when a run is stopped; a stalled agent the host restarts gets an id the mod never sees) | an id older than 2 hours without an event is dropped and logged as `stale_id` (a missed event; agents often run longer than `hold.total_s`) | caps |
| Outcomes of this session | the last 2000 rows of `dispatch.jsonl`, filtered by session | unreadable: `failed_auto` 0, flagged | escalation (5.2) |
| Worker slice | per-session cache, else `worker-cli.mjs` of the installed plugin | missing, failing, slower than `router.worker_timeout_s` (1.5 s, inside the 6 s of `decide`) or unknown contract: no skills line, `skills_source: "unavailable"` | skills (5.5) |
| Live base agent files | sha256 at `status-line` (session start), kept by the mod | differs from the variant's recorded base, or `status-line` failed, or the host has not offered the variant (`agent.offer`): no type rewrite for that base | effort (5.4, 14.2) |
| Battery | last non-null `battery` row of `resources.jsonl` | `null` | reported only; no threshold has evidence |
| Model quota | not available | — | not handled (S6) |

Scope of the count is the session. Reason and limit: section 3, option j.

Numbers and their single home: everything in `scripts/f8_dispatch_params.json`. New top-level keys:
`agent_classes`, `type_effort`, `heavy` (`floor_mb`, `ramp_s`, `wait_s`, `slots`, `need_mb` per class
H1–H5), `external_min_mb`, `hold`, `decide.timeout_ms`, `router.timeout_s`, `targets` (section 10),
`params_schema`, `policy` (`rev`, `feat_v`, `kind_phase`, `floor_kinds`, `risk_paths`, `risk_floor`,
`scope`, `arms`, `prior`, `cost` with provenance, `switch`, `model_epoch`, `touch_rules`), `skills`
(`apply_types`, `max`) and `device_skills`. Learned values and counters are not parameters: they are
recomputed from the ledger (5.6).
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
| Skills of a dispatched agent | same hook: one fixed line after `prompt` (5.5) | **[V]** types (`prompt` rewritable, also for workflow agents); live behaviour is probe P7 |
| Forks, resumes, teammates | passed through | **[V]** types |
| External CLIs (Hermes, AGY, `claude -p`) | redline `mem-external`, unchanged | existing |
| Heavy commands in any agent | redline `heavy-direct`, `f8-heavy` | section 7.3 |
| Main session's own model and effort | not in scope | — |

Ownership. GPU owns the mod and the CLI. The mod is small on purpose (about 120 lines): it moves JSON
between the host and the CLI and contains no policy, no policy numbers and no text of its own (the
skills line is returned by `decide`; the mod only bounds its length).

### 7.2 B — category: see 5.1. Absent category: see 5.2 (`model_source: "definition"`).

### 7.3 C — B2

Rule `heavy-direct` in `f8-redline` (Rust and the Python reference), class reroute, all four clients.

- Match on the first real word after the existing wrapper stripping, inherited into `bash -c`, not when
  an `f8-heavy` or `f8-shot` wrapper was stripped (`corepack` is stripped too), not on-device (`adb shell …`), not `--help` or
  `--version`:
  H1 `playwright test` except `--list`, bare or via `npx`, `pnpm [exec|dlx]`, `yarn` (need 3000);
  H2 `npm|pnpm|yarn [run] build|test|test:*` without 1–5 file operands (1500);
  H3 `tsc`, `eslint` (1500); H4 `vitest` without 1–5 file operands (1500);
  H5 `cargo build|test|check|clippy` (1500).
- Deny only if `MemAvailable` is readable and below `1500 + need + ramp`, where `ramp` is the sum of
  `need` in parsable `.info` files younger than 120 s. Unreadable memory allows.
- Message: `MemAvailable <m> MB < <thr> MB: run it as f8-heavy <cmd>, or f8-heavy bash -c '<cmds>' when it
  has cd, VAR=, a pipe or &&. It waits for memory up to 900 s, so use run_in_background; exit 75 = retry
  later. [heavy-direct sha=…]`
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
- After the router accepted them, the task facts (the caller's own JSON, nothing else) are kept in
  `~/.local/state/f8-route/plans/<session>.json` with a plan id. Later worker slices of that session
  receive them as `task` (5.5). A new `plan` call replaces them; files older than 7 days are removed
  by the next `plan`.
  *Retired by 14.10: `plan` stores nothing and `decide` reads no plan.*
- The dispatch kinds are not translated into router task kinds anywhere. `policy.kind_phase` maps
  each of the 19 kinds to one of the router's phase names (`find`, `inventory`, `log`, `checklist`,
  `read`, `doc-compare`, `git-trace`, `explore`, `research-lead` → `discover`; `design` → `design`;
  `root-cause`, `ci` → `diagnose`; `implement`, `test` → `implement`; `review`, `security`,
  `audit` → `review`; `counter-check`, `blind-test` → `verify`); what a phase means for skills is decided in
  agent-skills.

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
  budget **[V, types]**), asking `decide` again every 15 s, then holds. `hold.workflow_wait_s` is 90, the longest wait
  probe P6 tested. A waiting spawn stays in the reservations, so a later spawn cannot take the slot it waits for. Every
  time it asks again writes its own `decide` row with `decision: "hold"`: count dispatches by `proceed`.
- The Workflow tool runs only when the user has opted in. The rule line of 8.4, once the user approves it,
  is that opt-in for batches; until then batches go out as separate Agent calls.
- No enforcement yet. The ledger records, for each main-loop spawn, `tool_use_id`, time, `background`
  and `workflow_run`, and each finish time; S5 computes wake-ups per batch.
- Not done now: `CLAUDE_CODE_FORK_SUBAGENT=0` (lets Claude wait, but turns forks off; net effect
  unmeasured) and report interception (option m).

### 7.7 G — language and runtime

| Component | Fires | Untrusted input | Choice |
|---|---|---|---|
| `f8-route` (decide, plan, note, learn, status) | about 80–200 a day | model-written description and brief (anchored prefix pattern; linear path-token pattern; 64 kB cap), own params, router and worker-slice stdout, its own ledger | **Python 3, standard library.** About 190 ms a call (start 60 ms with imports, thermal read 72–85 ms under PRoot), plus a tail read of the ledger and, once per distinct slice in a session, one node start of 75–150 ms, inside a spawn that runs minutes. Reuses the tested `f8_dispatch.py`; policy will change often in S5. Rust would need a JSON dependency and a build for no visible gain; shell cannot parse this input safely. |
| `f8-deploy` | by hand, a few times a week at most | `release.json` of a reviewed commit, local state files | **Python 3, standard library.** Not a hook. It orchestrates the existing installers and must read JSON and hash files; nothing in it is time-critical. |
| Mod `f8-route` | per spawn, per report, once per session | host event objects | **TypeScript**, the only language a hooks module can be. No policy, no numbers, no file parsing. |
| `heavy-direct` | per judged tool call | tool input JSON | **Rust plus the Python reference**, inside the existing `f8-redline` (3.9 ms). Memory and `.info` files are read only on a match. |
| Q4 | per router call | — | JavaScript in `router/route.mjs`. |

Both entries are added to `core-src/claude-hooks/HOOK-LANGUAGE.md` as that file requires.

### 7.8 H — what is measured (for S5)

`~/.local/share/f8-ledger/dispatch.jsonl`, written only by `f8-route`:

```json
{"v":2,"ev":"decide","ts":1796870000,"session":"…","id":"d-3f9a1c2b7e10","tool_use_id":"…","parent_agent":null,
 "type":"f8-implementer","class":"writer","kind":"implement","kind_raw":null,"kind_source":"description","failed":0,
 "failed_auto":0,"failed_level":null,"model_expected":"claude-sonnet-5-5","feat":{"risk":"normal","scope":"single","accept":true,"task_key":"9c1e07aa41b2","touches":[]},
 "floor":1,"start":2,"level":2,"assign":"incumbent","assign_u":0.61,"model_call":null,"model_applied":"sonnet",
 "model_source":"policy","effort_call":null,"effort_target":"medium","type_applied":null,"type_mismatch":false,"effort_gap":null,
 "skills":["ponytail","verification-integrity"],"skills_device":[],"skills_source":"phase-default","skills_applied":true,
 "router_rev":"601d5e7252ee","background":true,"workflow_run":null,"workflow_index":null,"decision":"proceed",
 "hold_reason":null,"caps":{"readonly":8,"writer":3},"running":{"readonly":1,"writer":0},"mem_available_mb":4281,
 "cpu_c":54.0,"heavy_jobs":0,"ramp_reserved_mb":0,"limited_by":[],"ms":182,"host_version":"2.1.335",
 "release":"e75db96a01c2","policy_rev":"5b1d…","feat_v":1,"schema":2}
{"v":2,"ev":"start","ts":…,"id":"d-…","agent_id":"…","model_resolved":"claude-sonnet-5-5"}
{"v":2,"ev":"finish","ts":…,"session":"…","agent_id":"…","id":"d-…","type":"f8-implementer","status":"completed","model":"…","effort":"medium","tokens":16266,"verdict":null,"verdict_sha":null}
{"v":2,"ev":"outcome","ts":…,"session":"…","ref":"d-3f9a1c2b7e10","outcome":"review_block","by":"d-77aa…","task_key":"9c1e07aa41b2"}
{"v":2,"ev":"policy","ts":…,"what":"arm_closed|switch|reset|epoch","kind":"implement","arm_key":"…","from":2,"to":4,"counts":{…}}
{"v":2,"ev":"plan","ts":…,"session":"…","plan":"p-…","task_kind":"feature","native":"unknown","router":"ok","skills":3}
{"v":2,"ev":"error","ts":…,"session":"…","where":"decide","kind":"timeout","detail":"…"}
```

`effort_call` is always null today: the spawn event does not carry the call's effort **[V, types]**. `tokens`, `model` and
`effort` of a finish come from `$.agent.list()`; for a workflow agent from the usage of its `turn.complete` (tokens approximate,
effort null). A resumed agent keeps its dispatch id until the plugin is reloaded or the session is resumed in a new process.

No prompt text, no description text, no path: only the parsed kind token, derived counts and flags,
and the salted task key. Derived by `f8-route learn` and by S5:

| Question | From |
|---|---|
| Does the override take effect? | `model_applied` against `model_resolved` |
| How often does the model mark the kind? | `kind_source` |
| Which level fails its first review? | `outcome` rows by `(kind, scope, level)`, first attempts only (5.6) |
| Does the dearer start pay? | The arm's two levels: `assign`, outcomes, tokens; the rule of 5.6 |
| Was the caller's `+N` missing? | `failed_auto > failed` |
| Does the guard bind, and on what? | `floor > kinds[kind].start` by kind and repository |
| Were the selected skills loaded? | `skills` of the row against `Skill` calls in that agent's transcript (offline, `f8_dispatch_analyze.py`) |
| Do skills change outcomes? | Outcomes by `skills_applied` within a kind (observational; an arm on this needs its own PR) |
| How often is a plan there? | Sessions with a `plan` row before their first writer dispatch |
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
f8-route note start|finish|error           stdin JSON → ledger rows (finish also writes outcome rows, 5.6)
f8-route learn [--json] [--since DATE]     estimate per kind, scope and level; arm state and spend; the rule's verdict. Writes nothing.
f8-route params-diff OLD NEW [--safe]      what changed between two parameter files; --safe exits 1 on a change of 14.4
f8-route status-line [--variants FILE]    text for the mod's system prompt section; also prints the live base-agent hashes
f8-route --list                            kinds, start level, phase, agent type
f8-deploy status|apply|rollback            section 14 (its own script, core-src/f8-tools/f8-deploy)
tests: --mem-kb --cpu-c --now --params; env F8_MEMINFO F8_THERMAL_DIR F8_LEDGER_DIR F8_STATE_DIR F8_HEAVY_LOCK
       F8_ROUTER_CLI F8_WORKER_CLI F8_NODE F8_AGENTS_DIR F8_DEPLOY_STATE_DIR
```

Exit codes: 0 proceed, 1 hold, 2 usage or bad parameters. Router trouble and ledger write failures
never change the exit code. Stderr keywords (prefix `f8-route:`): `bad parameters`, `unknown kind`,
`memory unreadable`, `router missing`, `node missing`, `router rejected`, `router timeout`,
`router bad output`, `caps mismatch`, `bad request`, `worker slice unavailable`, `variant stale`,
`outcomes unreadable`.

### 8.2 `decide` request and response

```json
{"schema":2,"session":"…","tool_use_id":"…","type":"f8-implementer","description":"implement: add --json to status",
 "prompt":"the whole brief, cut at 64 kB by the mod","model":null,"effort":null,"parent_model":"…","parent_agent":null,
 "background":true,"workflow":null,"running":[{"type":"f8-reviewer","class":"readonly"}],"running_unknown":false,
 "pending":[],"stale_bases":[],"host_version":"2.1.335"}
```

```json
{"schema":2,"id":"d-3f9a1c2b7e10","decision":"proceed","model":"sonnet","type":null,"effort_target":"medium",
 "kind":"implement","kind_source":"description","failed":0,"failed_level":null,"failed_auto":0,"floor":1,"start":2,"level":2,
 "assign":"incumbent","class":"writer","model_source":"policy",
 "skills":{"routed":["ponytail","verification-integrity"],"device":[],"source":"phase-default","applied":true},
 "skills_line":"[f8-route] Skills for this piece: agent-skills:ponytail, agent-skills:verification-integrity. Load each with the Skill tool when you reach the step it covers; skip one that does not apply.",
 "caps":{"readonly":8,"writer":3,"external":0},"running":{"readonly":1,"writer":0},"limited_by":[],
 "facts":{"mem_available_mb":4281,"cpu_c":54.0,"heavy_jobs":0,"ramp_reserved_mb":0,"browser":false},
 "note":null,"hold":null}
```

`hold` when set: `{"reason":"cap|mem_floor|thermal_hard","text":"…","retry_after_s":120,"max_retries":7}`, or a brief hold
(`"reason":"brief"`, 8.5). `brief_gaps` (since 2026-12-13, schema 2 only) lists what a brief does not state (since 2026-12-22 of every kind, with
`"role"` when the call names another agent type than the kind's), or is `null` when the brief was not checked.
An entry of `running` or `pending` is a type name, or `{type, class}` with the class an earlier answer gave that agent; a variant
type counts as its base. `model: null`, `type: null` and `skills_line: null` mean "do not set". Unknown request keys are ignored.
The CLI accepts the current schema and the one before it (a schema-1 request has `prompt_head` instead
of `prompt`: features that need the whole brief are then `null`, the guard and the arm do not apply,
and the answer has the schema-1 shape); any other `schema` is `bad request` (14.2).

*Retired by 14.10: the answer has no `assign`; `skills.source` is `table` or `unavailable`. Request schema 1 stays (14.10).*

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
  // d.type only when this session was offered it (agent.offer): the host settles a spawn once, so a refused rewrite is lost.
  // No variant for an agent started by another agent. A failed start does not say why (the host's own limit, a worktree, a stop):
  // one sent as a variant stops variants for that base, three in a row with one model of ours stop that model; the refusal is passed on.
  // exit 0/1 and valid JSON: hold → { deny: d.hold.text };
  //   else out = await next({ ...e,
  //     ...(e.model === undefined && d.model && {model: d.model}),
  //     ...(e.model === undefined && d.type && !e.workflow && {subagentType: d.type}),
  //     ...(d.skills_line && {prompt: e.prompt + '\n\n' + d.skills_line}) }); note start; return out
  // anything else: note error, toast once per session, return next(e)
})
on('agent.report', async ($, e, next) => { const out = await next(e);
  /* note finish, not awaited: status, usage, and the F8-REVIEW token and sha if e.text ends with that line */ return out })
on('agent.offer', …)      // remember which agent types the session offers; the answer is passed on unchanged
on('turn.complete', …)    // drop a finished workflow agent's id; note its finish
on('session.start', …)    // f8-route status-line → keep text and the list of stale variant bases
on('prompt.compose', …)   // append { id: 'f8-route:status', text, scope: 'session' } when text is set
```

A skeleton of exactly this shape passed `claude plugin validate` on the installed CLI 2.1.337 today
(hooks recognised, both gating hooks listed "with .catch", calls `$.agent.list`, `$.process.run`,
`$.session.id`) **[V, static only]**.

### 8.4 Rule text

Claude's global rules: the ladder table, the memory table and the `f8_dispatch.py` line are replaced by:

> 派工：直接用 Agent 或 Workflow，`description` 以 `<類別>:` 開頭（驗收沒過重派寫 `<類別>+N:`，N＝這件工作到目前為止失敗的次數），不帶
> `model`（使用者指定模型時才帶）。派工說明寫明工作樹、介面與要通過的檢查。模型、思考程度、
> 數量上限與記憶體由 f8-route 在派出當下套用，不要自己量記憶體；
> 回 `HOLD` 就照它寫的備案做。兩件以上同時派，用一個 Workflow 交一次結果。
> 系統提示裡沒有 `F8-ROUTE on` 時，派工前先跑 `f8-route <類別>`，照它印的
> 模型與上限派。

2026-12-15 (user decision): the words 技能 and the `f8-route plan` sentence left this line. Skills are no longer
suggested per dispatch (`skills.apply_types` is empty); `f8-implementer` preloads `agent-skills:ponytail` and
`agent-skills:verification-integrity` through `skills:` in its definition. Measured reason: since 2026-12-08, 419
subagents loaded a catalog skill 10 times, so the suggestion line cost context and changed little.

Shared rules: `dispatch-limits` is split as v2 specified. A new block `dispatch-table` (sentence plus
table, rendered from params) goes to Codex, AGY, Hermes and the roster; Claude's file does not get it.
`f8-rules check` compares the rendered table with the deployed params.

### 8.5 Brief check (2026-12-13; every kind since 2026-12-22)

**Since 2026-12-22** `brief` has `parts` and `groups`, and the check looks at the kind alone (the user's requirement that a brief
leaves nothing to guess; no fault was measured). What follows this list describes the older shape, a list of `kinds`, which
`validate` still accepts and which behaves as it did, except that an empty label straight above one of the new labels now states
nothing, as it did above the old ones.

- **Parts.** `writer` (implement, test): goal, worktree, scope, interface, check. `judgement` (counter-check, doc-compare, root-cause,
  security, audit, ci, research-lead, design, blind-test): goal, scope, output. `lookup` (find, inventory, log, checklist, read,
  git-trace, explore): goal, output. `review`: a full 40-character commit anywhere in the brief, without which the review hook records
  no verdict. New labels: `Goal` / `目的`, `Scope` / `範圍`, `Output` / `輸出`; what counts as a label is unchanged.
- **Role.** A call that names another type than the kind's (a variant counts as its base) lacks one more part; the hold says which
  type to use, in the same message as the missing lines. Not checked: `role_exempt` (stand-ins for host tools), `general-purpose`
  with a line `Needs: full-tools <reason>`, a type that a project defines itself (not in `agent_classes`), and a workflow agent.
- **Holds** are counted per session and kind, so a reader's run of holds ends too. Past `max_holds` the dispatch runs as the caller
  wrote it, and `type_mismatch` stays in the row: the type is never rewritten here.
- **The note** goes to implement and test only.
- **`F8-BRIEF: UNCLEAR`** as the first line with text of a report means that the agent asked instead of working. The finish row has
  `unclear: true`; it is no failure and writes no outcome row.

E1 measured 2/9 passes when the brief did not state the interface and the check, 9/9 when it did, and
6 of 21 implement dispatches in the ledger named neither a worktree nor a check. So `decide` checks the brief
of a writer whose kind is in `brief.kinds` (`implement` and `test`) for three parts, in this order:

- **worktree**: the task key was found (a `worktrees/<name>` path or a named branch, `task_key` of 5.1), or a label `Worktree` / `工作樹`;
- **interface**: a label `Interface` / `介面` only;
- **check**: a label `Check` / `Acceptance` / `驗收`, or a test file or runner the prompt names (`ACCEPT_RE`).

A label is a line of the prompt (not the description) that starts, after spaces and any of `> * # -`, an
optional list number (`1.`, `2)`) or task box (`[ ]`, `[x]`) and an optional `**`, with the word, an optional
`**`, then `:` or `：`, any case, with text after the colon on that line or on the next line that has text.
An empty label straight above the next label states nothing, and neither does the hold text's own template
pasted back (`Interface: <...>`). Other spellings are not labels (a plural, a heading without a colon, a
table): the hold text shows the three lines, so a miss costs one round. `brief_gaps(prompt, desc, task_key)`
in `scripts/f8_route.py` returns the parts missing.

- **Hold.** Parts missing, no resource hold (which keeps its reason and text), `brief.hold` true, no `workflow`
  in the request, and fewer than `brief.max_holds` brief holds standing for the session: the answer is a hold
  with `reason: "brief"`, `retry_after_s: 0` and a text naming the missing lines and the three lines to add.
  The standing holds are the brief holds among the session's writer `decide` rows since its last writer that
  proceeded; a resource hold in between does not end the run (review of `a8de126`: with it the same bare brief
  was held six times in a row). A workflow agent is never held for its brief: a refusal makes
  `agent()` throw and loses the piece.
- **Note.** Parts missing but not held (a workflow agent, `brief.hold` false, `max_holds` reached, or a ledger
  that cannot be read): the worker gets one sentence through `skills_line`, telling it to take the missing
  parts from the tests and the callers, state them in its report and answer with `F8-BRIEF: UNCLEAR` and its questions rather
  than guess. With a skills line it is appended to that line when both fit in the mod's 400 characters; otherwise
  the note replaces it and `skills.applied` is false. A prompt that already holds `[f8-route]` gets no note.
- **Fail open.** At most `brief.max_holds` (2) holds in a row per session, then the dispatch goes through with
  the note. The count lives in the ledger, so an unreadable ledger holds nothing for the brief. A ledger that
  cannot be written is not detected: the holds then never add up, and each retry is held until the brief is fixed.
- **Parameters.** `brief: {"kinds": [...], "hold": true, "max_holds": 2}`; `validate` refuses unknown kinds, a
  `hold` that is not a boolean and `max_holds` outside 0 to 5. A file without the key behaves as that default.
  `params_schema` stays 1; a change under `brief` is outside the reviewed-safe set of `params-diff --safe`.
- **Ledger.** The `decide` row records `brief_gaps` and `hold_reason: "brief"`; no brief text. Schema 1 requests
  are not checked and their answer and row are unchanged.
- The status line (5.8) says which lines a brief needs. Its sentence is short because of the 700 characters of test 17.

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
| P6 | bounded wait inside the hook for a workflow agent | a 90 s sleep in the hook: the agent started after 90.07 s, the other agent of the run was not delayed, the run completed | PASS; longer waits not tested |
| P7 | one line appended to `prompt` for an Agent call and for a workflow agent, auto mode | the line arrived word for word in both cases; no denial, no dialog | PASS |
| P8 | a session kept open while the CLI link is repointed and while the plugin is updated | not run | slice G; decides whether a running session picks up a new hooks module **[U]** |
| P9 | the reviewer's verdict line is the end of `agent.report` `text` for a background review | `agent.report` fired once and `text` ended exactly with the verdict line; `turn.complete` with the same `agentId` 0.3 s later. A workflow agent raised no `agent.report`, only `turn.complete` | PASS; the finish of a workflow agent must come from `turn.complete` |

Also seen: a workflow's `label` arrives as `description`, so the kind prefix works in labels too. No
permission dialog and no auto-mode denial occurred. Spawn overhead with the list call and one process
call was about 180–210 ms (94 ms for the workflow agent).

**Observed on 2026-12-10, after slices A to C were deployed: a `decide` dropped by the mod's clock.** At
19:21:16 session `40aa68e7` sent two agents at once. The CLI measured 1668 ms and 2996 ms for their `decide`
(the `ms` of the two rows). The second exceeded 3 s on the mod's clock, which also counts the process start
and the host calls: the mod wrote an `error` row of kind `timeout` at 19:21:20 and passed that spawn through,
so it ran on its definition's model (`haiku`) instead of the policy's `sonnet`. Both `decide` rows have
`heavy_jobs: 0`; a full test suite had entered the `f8-heavy` queue at 19:12:36 for about 7 minutes, so a heavy
job is not shown to be the cause, and the source of the load is not established. Measured afterwards on the
idle machine with a temporary ledger: 280 ms cold, 220 ms warm, 290 to 400 ms for four at once, cold or warm.
`decide.timeout_ms` (and the mod's `DECIDE_TIMEOUT_MS`) went from 3000 to 6000 ms, twice the slowest CLI time
observed, chosen on this one event; `router.worker_timeout_s` stays 1.5 s. The CLI's `$.process.run` does not
count against a hook's own 10 s budget, but a `$.clock` wait does, and the race in `decide` arms one; so a held
workflow agent, which asks again every 15 s, stops waiting with its last hold when less than
`DECIDE_TIMEOUT_MS` plus one second of that budget is left (`next.budget.remainingMs`).

## 10. Failure behaviour

| Failure | Effect | Visible as |
|---|---|---|
| `decide` exits 2, times out (`decide.timeout_ms`, 6 s since 2026-12-10; 3 s before), prints non-JSON | Spawn proceeds unchanged (definition model, native ceiling, redline floor) while the mod knows of fewer than 2 agents; at 2 it is refused, a workflow agent after its wait (14.11 item 2) | `error` row; one toast per session; `f8-rules check` (14.8): FAIL on an error row newer than the deployment, WARN on an older one of the last 24 h; a `decide` timeout is a WARN while timeouts stay within 10% of the day's `decide` rows |
| Mod hook throws or overruns its 10 s own-time budget | Host skips the hook; spawn proceeds **[V]** | Host's failure line; missing `decide` row for a `start` |
| Mod not loaded (plugin off, older engine) | Nothing applied | No `F8-ROUTE on` line → rule line sends the model to the CLI; `f8-rules check` FAIL |
| CLI missing | `status-line` fails → no status line → same as above | same |
| Ledger not writable | Decision unaffected; outcomes are lost, so the estimate stops moving | stderr `f8-route:` line; `f8-rules check` |
| Ledger tail unreadable at `decide` | `failed_auto` 0; the caller's `+N` still counts | `limited_by: ["outcomes_unreadable"]` |
| No entry in `skills.table` for the phase (the worker slice of this row was retired by 14.10) | No skills line; model, effort and caps unaffected | `skills_source: "unavailable"` |
| Variant stale against the live base agent file, not offered in the session, or not checked (`status-line` failed) | No type rewrite for that base in this session; model still applied | `effort_gap` rows; `f8-rules check` FAIL |
| Mod and CLI of different releases | Previous schema: answered in its shape. Any other: exit 2 → pass-through | `error` row `bad request`; toast |
| Outcome attribution low or wrong | Nothing switches (`switch.auto` off); the arm keeps assigning until its stop | `f8-route learn` shows the attribution rate; target below |
| A model alias resolves to a new model | Old rows stop counting, learned level returns to the incumbent | `policy` row `epoch`; `f8-rules check` WARN |
| Router missing or rejecting | `plan` prints caps and `router.status` | output |
| `heavy.jsonl` not writable | Verdict unaffected | `f8-rules check` |
| Params unreadable | `decide` exit 2 → pass-through | as first row |

No failure produces a question to the user, a weaker permission, or a stop of all dispatching. The
only refusals are the three holds, each with fallback and bounded retry.

Acceptance after 7 days live (thresholds frozen now, in `targets`): `decide` rows for at least 95% of
Agent-tool spawns; `kind_source != "none"` for at least 80% of main-loop spawns; manual `MemAvailable`
reads at most 86 a week (10% of 859); `error` rows at most 1% of `decide` rows. After 14 days: an
outcome for at least 60% of first-attempt writer dispatches that carry a task key; a task key on at
least 80% of writer dispatches; at least one named skill loaded in at least 50% of dispatches that
got a line. A miss is an S5 input (wording of the status line first), not a reason to add a refusal.

## 11. Implementation slices

Files are disjoint. Each slice is one pull request through `f8-ship` with pre-merge review.
Order: A, B, G, then D. C and E are independent; F follows E in agent-skills.

**A. Core CLI** — implementer `sonnet`/`medium` (specified implementation); reviewer `opus`/`high`.
Files: `scripts/f8_route.py` (new), `scripts/test_f8_route.py` (new), `scripts/f8_dispatch_params.json`
(new keys, and ladder level 6), `scripts/fixtures/f8-route-ledger.jsonl` (new, synthetic rows),
`scripts/f8_dispatch_analyze.py` (skills loaded per `agent_id`, read offline), `scripts/test_f8_dispatch.py` (ladder assertions), `core-src/f8-tools/install-f8-route.sh` (new; installs into a release directory, 14.4), one row in `core-src/f8-tools/README.md`,
and the only edit to `.github/workflows/governance-check.yml`: run `scripts/test_f8_route.py`, then every
`core-src/claude-mods/test_*.py` that exists (a loop, so slice B adds its test without touching the workflow).
Frozen tests (RED = must fail closed or must be caught):

Tests 1–20 run with a parameter fixture whose `policy.arms` is empty and with an empty ledger unless they say otherwise.

1. `implement: x`, type `f8-implementer`, 5000 MB, 50 °C, nothing running → proceed, `sonnet`, level 2, `effort_target` `medium`, class `writer`.
2. `implement+1:` → `sonnet`/`high`, level 3; `implement+4:` → `opus`/`xhigh`, level 6, no note; `+9` → level 6 with the note.
3. Call model `opus` with `find:` → response `model: null`, `model_source: "call"`, row has `model_call: "opus"`.
4. No prefix → `model: null`, `kind_source: "none"`. Prefix `fix:` → `kind: null`, `kind_raw: "fix"`.
5. Prefix only in the first line of `prompt` → `kind_source: "prompt"`.
6. RED: 3 writers running at 3500 MB, another writer → exit 1, `hold.reason: "cap"`, text contains `Fallback`, `retry_after_s == hold.retry_after_s`, integer `max_retries`; the text contains none of `ask`, `confirm`, `permission`, `?`.
7. RED: 2 running plus 1 pending writer at cap 3 → hold. A running variant type counts in the class of its base; a stated `class` of `readonly` or `writer` is used.
8. RED: 1400 MB → `mem_floor`. RED: 96 °C → `thermal_hard`.
9. Meminfo missing → exit 0, lowest non-zero tier caps, `limited_by` has `mem_unreadable`, one `error` row.
10. `.info` = `now-10 3000` at 5000 MB → caps (4, 1); `now-500 3000` → (8, 3) with `browser: true`; garbage → browser plus ramp.
11. RED: request with `workflow` set and 8 `running` readonly at cap 8 → hold. `workflow-subagent` with `explore:` counts as readonly, without a kind as writer.
12. `plan` with a stub router: without `--native` the captured argument has no `execution`; with `--native off` it has `nativeState: "off"`, `perAgentModel/effortControl/speedControl` false, `resources` with exactly four keys, `observedAt` ending in `Z`. RED: a test that fails if `nativeState` is ever emitted without the flag.
13. Router missing, no node, exit 2, sleeping past the timeout, garbage → five statuses, exit 0, caps line unchanged.
14. RED: stub echoes a lower `maxConcurrent` → lower value used, `router_caps` in `limited_by`.
15. RED on drift: params equal the redline constants (`4100`, `1536000 // 1024`), the `f8-heavy` defaults (1500, 120, 900, 3000, 2 slots), the H1–H5 needs in `f8-redline.py`, and `type_effort` equals the `effort:` of the four snapshot agent files. The H1–H5 comparison runs once `f8-redline.py` defines the table; slice C's acceptance requires it to run unskipped.
16. RED privacy: a sentinel string placed in `description` and `prompt` does not occur in the ledger file (extended by test 33).
17. Bare `f8-route` prints at most 3 lines; `--json` one line; `status-line` at most 700 characters and names every kind.
18. `note finish` and `note error` each append exactly one valid row; unwritable ledger → exit 0 and a stderr line.
19. Live, skipped without plugin or node: the real router returns `ok` for `plan` with and without `--native off`.
20. `implement+1:` on `f8-implementer` → `type: "f8-route:f8-implementer-high"`; `implement:` → `type: null`; with a call model or `workflow` set → `type: null` and `effort_target` still reported. RED: no input ever yields a `type` for `f8-reviewer`.

21. Cold start equals the table: empty ledger, no arm → for every kind and `failed` 0..6 the level is `min(kinds[kind].start + failed, 6)`. RED: a parameter file whose arm challenger is below its incumbent, whose arm kind is in `floor_kinds`, whose `risk_floor` is below 5, or with `switch.auto: true` → exit 2, `bad parameters` (the last case is removed only by the S5 PR).
22. Guard: `implement:` whose brief names `core-src/claude-hooks/f8-redline.py` → level 5, `opus`, type `…-high`, `floor: 5`, `assign: "prior"`; the same brief as `read:` on `f8-scout` → level 2. RED, property test (500 generated requests, fixed seed): no request with a `floor_kinds` kind or a risk-path writer gets a level below its floor, with any ledger content and any arm.
23. Arm open: `assign_u` below the rate → level 4, `assign: "challenger"`; above → level 2, `"incumbent"`; the same session and `tool_use_id` give the same answer twice. Not eligible: no task key, `+1`, risk high, explicit model. Over 4000 generated ids the challenger share is 0.25 ± 0.03.
24. Arm stop: a fixture ledger with 94 outcomes per level, or a first arm row older than 120 days → `assign: "prior"` and exactly one `policy` row `arm_closed`. RED: once that row exists the arm stays closed although the counted outcomes left the window.
25. Escalation: RED: `implement+1:` after a run at level 5, after an arm challenger at level 4 and after a run whose caller named `opus` gives 6, 5 and 5; `implement`, `+1`, `+1`, `+2` gives 2, 3, 3, 4 (N counts failures so far); `+1` after an approved run writes no row and gives start + 1, or the level of that run if higher; an older level-2 failure, then a level-5 run, then `+1` gives 5 and `+2` gives 6; `test+1` after a failed level-5 `implement` gives 6. RED: the same verdict of the same reviewer and sha twice changes nothing. RED: a resumed reviewer's second BLOCK goes to the fix, and its later APPROVE clears the key. RED: after one BLOCK of a level-2 `implement`, `design:`, `review:` and a risk-path `implement:` stay at level 5; after a BLOCK at level 5 the next is level 6. RED: BLOCK and APPROVE from two parallel reviews give level 3 in either order; an APPROVE by a review dispatched after the BLOCK resets. RED: a scout or an unlabelled reviewer between implementer and review does not receive the outcome. `failed_auto`: a `review_block` outcome for the same session and task key → `implement:` without `+1` gets level 3; with `+2` declared gets level 4 (maximum, not sum); another session or key → level 2. RED: a `review_block` row and a `redispatched` row with the same `ref` count as one failure (level 3, not 4). RED: after one BLOCK, four unmarked `implement:` in a row all get level 3 and write no `redispatched` row. RED: after a later `review_approve` for the key, an unmarked `implement:` is back at level 2. RED: unreadable ledger → level 2, `outcomes_unreadable`, exit 0.
26. Outcomes: `note finish` of a review-class dispatch with `verdict: "BLOCK"` writes one `outcome` row for the latest earlier dispatch of class `writer` of that session and key, and none when there is no such dispatch; a `+1` decide writes `redispatched` for the previous one. RED: a finish without a verdict writes no outcome row.
27. `learn` on the fixture ledger prints the expected counts, estimates to three decimals and verdicts (one fixture arm `up`, one `keep`, one undecided), twice with identical output. RED: rows with another `model_resolved`, an unknown `v` or an older `feat_v` are excluded and reported as excluded. `learn` leaves the parameter file and the ledger byte-identical.
28. Epoch: a `start` row resolving `sonnet` to an id other than `model_epoch.sonnet` → the next `decide` writes one `policy` row `epoch`; counters of levels on that family restart; the decision itself is the prior's.
29. Skills: with a stub worker CLI, `skills.routed` is its answer cut to `skills.max`; a second identical request does not start the stub; type `f8-reviewer` → `applied: false`, `skills_line: null`; an id the brief already names is dropped; a brief holding `[f8-route]` gets no line. RED: stub missing, exit 2, slower than `router.worker_timeout_s`, `contract: 3`, or an id with a space or over 64 characters → `skills_line: null`, `source: "unavailable"`, and every other field equal to the run without skills. The line matches `^\[f8-route\] Skills for this piece: agent-skills:[a-z0-9-]+(, agent-skills:[a-z0-9-]+){0,2}\. Load each with the Skill tool when you reach the step it covers; skip one that does not apply\.( Ponytail mode: (lite|full|ultra)\.)?$`.
30. Device seam: with empty `touch_rules` and `device_skills`, `skills.device == []` and no device sentence for 500 generated briefs.
31. Schema: a schema-1 request → schema-1 answer, no guard, no arm, no line; `schema: 3` → exit 2, `bad request`.
32. Stale variant: `stale_bases: ["f8-implementer"]` → `type: null` at `implement+1`, `effort_target: "high"` still reported, stderr `variant stale`.
33. RED privacy (extends 16): sentinels placed in the description, the prompt, a path token and the worktree name occur neither in the ledger nor in the state directory; two salts give two task keys.
34. No pattern in `f8_route.py` has a bounded repetition above 100; a 64 kB brief of one repeated character is decided in under 400 ms.

PR acceptance outside the test file: `git diff main -- scripts/f8_dispatch.py`
is empty (`scripts/test_f8_dispatch.py` changes only where it asserts the five-level ladder); median of 15 `decide` runs on the device is recorded (expected under 400 ms).

**B. Mod** — implementer `opus`/`high` (spawn gate, host API); reviewer `opus`/`high`. Starts with probes P6, P7 and P9.
Files: `core-src/claude-mods/f8-route/**` (the five files of 8.3 plus `agents/f8-{implementer,scout}-high.md`, `agents/f8-{implementer,scout,visual-qa}-xhigh.md` and `agents/variants.json`, which records for each variant the sha256 of the base file it was built from), `core-src/claude-mods/install-claude.sh`,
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
11. Stub answers `skills_line` → beneath, `prompt` is exactly the original, two newlines and the line; the same with `workflow` set. RED: without a line the prompt is identical; RED: a line that does not start with `[f8-route] ` or is longer than 400 characters is not appended and a `note error` call is observed.
12. `agent.report` whose text ends with `F8-REVIEW: BLOCK abc1234` → `note finish` receives `verdict: "BLOCK"`, `verdict_sha: "abc1234"` and no other part of the text; a report without the line → `verdict: null`.
13. `session.start` keeps `stale_bases` from `status-line`; every later request carries them.

Static test (CI, Python): manifests parse; `register.ts` registers no `tool.call` or `turn.step` hook;
the only expression that changes `prompt` is the concatenation of test 11; each variant agent equals its base except `name` and `effort`, and `variants.json` holds that base's sha256; every `.catch` body is `next(e)`; `claude plugin validate`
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
The reviewer definition additionally requires the line `F8-REVIEW: APPROVE|BLOCK <sha>` at the end of
every review that names a commit (today only merge reviews carry it), because outcomes are attributed
from it (5.6).
`f8-rules check` gains: plugin `f8-route` enabled at the deployed commit; the deployed set equals
`DEPLOYED.json` and no deploy is owed (from `f8-deploy status --json`; WARN when owed, FAIL on a local
edit or an interrupted journal); no variant is stale against the live base agent files; WARN when the
agent-skills plugin and the shared export are at different commits, when the plugin has no
`worker-cli.mjs`, when a family alias resolves outside `model_epoch`, or when a plugin cache holds
more than five versions; rule line present and both tables absent from Claude's file; rendered
`dispatch-table` equals params; `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` equals the params maximum; no
`error` row in 24 h; at least 90% of `start` rows have a `decide` row when there are 10 or more.
`selftest` gains one red case per new check.

**E. agent-skills Q4** — implementer `sonnet`/`medium`; reviewer `opus`/`high`; separate repository.
Files: `router/route.mjs`, `tests/router.test.mjs`, `tests/fixtures/q4-unchecked-scope/{cases.json,before.json}`,
`tests/q4-unchecked-scope.test.mjs`, `scripts/q4-before.mjs`, `package.json` (test list),
`skills/review-work/SKILL.md`, `docs/dynamic-routing.md`.
Tests: check present for the four kinds; absent for `feature`, `lookup` and `exhaustiveAudit: true`;
RED: the comparison test fails if any case differs from `before.json` other than by the one added check.

**F. agent-skills worker slice** — implementer `sonnet`/`medium`; reviewer `opus`/`high`; separate
repository, after slice E. It stays inside that repository's boundaries: a pure function, no host
call, no measurement, no telemetry, advisory output, the manual Markdown path unchanged.
Files: `router/worker.mjs` (new), `router/worker-cli.mjs` (new), `router/registry.json` (field
`audience`: `controller`, `worker` or `both`, on all 26 entries), `tests/worker.test.mjs`,
`tests/fixtures/worker-slice/{cases.json,expected.json}`, `package.json` (test list),
`docs/dynamic-routing.md` (one section).
Tests: (1) all 108 combinations of phase × writes × risk × size without `task` equal `expected.json`;
(2) RED: no output contains a `controller` entry, and `review-work`, `design-and-plan`,
`execute-plan`, `agent-router` are `controller`; (3) with `task`, the output is a subset of
`route(task).skills`; (4) RED: a registry entry without `audience` fails; (5) same-case comparison:
`route()` is byte-identical before and after on the Q4 fixture cases, since the slice adds a function
and a field only; (6) an invalid phase or an unknown key exits 2 with the message; (7) the CLI prints
`contract: 2` and `advisoryOnly: true`. The PR body carries the figures of 5.5 **[M]** and the line
`Live model behaviour: NOT_RUN`.

**G. Deploy and sync** — implementer `opus`/`high` (it replaces live tools); reviewer `opus`/`high`.
After A and B; before D. Starts with probe P8.
Files: `core-src/f8-tools/f8-deploy` (new, Python standard library), `core-src/f8-tools/release.json`
(new), `core-src/f8-tools/test_f8_deploy.py` (new), `core-src/git-hooks/f8-ship` and
`core-src/git-hooks/test_f8_ship.py` (the owed step after a merge), and, only if the user accepts the
change of direction in 14.5, `core-src/claude-agents/f8-{implementer,reviewer,scout,visual-qa}.md`.
Frozen tests (temporary root through `F8_DEPLOY_ROOT`; installers replaced by stubs that record calls):

1. `status` on a clean deployed set → exit 0, nothing owed.
2. RED stale variant: a base agent file changed after deployment → `status` names it; `f8-route status-line` lists it in `stale_bases` (slice A, test 32, shows what `decide` then does).
3. RED mixed versions: new CLI with the old mod (schema 1) → answered; old CLI with the new mod (schema 3 against `[1, 2]`) → exit 2 and the spawn passes through (slice A, test 31; slice B, test 4).
4. RED interrupted update: the stub of step 3 fails → the journal holds an open step, `status` exits 1 and names it, the link already points at the new CLI and a schema-1 `decide` still answers; `apply` run again finishes; `rollback` instead restores the previous link and set.
5. RED locally edited file: a deployed file whose hash differs from `DEPLOYED.json` → `apply` exits 3 before any step; the tree hash of the root is unchanged; with `--discard-local <id>` it proceeds and the journal names the override.
6. Rollback after a complete `apply` → `DEPLOYED.json` equals the previous one, the link points at the previous release directory, the owed rows are back.
7. Owed: `f8-ship merge` of a PR touching `scripts/f8_dispatch_params.json` appends one owed row and prints one line; a docs-only PR appends none. RED: owed file not writable → the merge result and exit code are unchanged.
8. `apply` refuses, changing nothing: a review owed (stub `f8-ship owed` exits 7), a commit that is not an ancestor of the clone's `origin/main`, a failing staging test, a `release.json` whose `contracts` exclude the installed engine.
9. `f8-route params-diff --safe`: one RED case per forbidden change of 14.4.
10. Cache pruning happens only with `--prune` and keeps the current and the previous commit.
11. RED: an artefact marked `direction: "local"` is never written, with any flag.

## 12. Deployment and rollback (after merging; each step needs the user's approval)

| Step | Action | Verify | Rollback |
|---|---|---|---|
| 1 | `bash core-src/f8-tools/install-f8-route.sh`: copies the CLI files into `~/.local/share/f8-route/releases/<commit>/`, points `current` at it by one rename, links `~/.local/bin/f8-route`, records the hashes | `f8-route`, `f8-route explore`, `f8-route learn`, `f8-route plan '{"kind":"lookup","risk":"low","size":"single","budget":"normal"}'` | point `current` back at the previous release; on a first install remove the directory and the link (nothing is replaced) |
| 2 | `bash core-src/claude-mods/install-claude.sh`: installs plugin `f8-route` pinned to a full commit, enables it | new session shows `F8-ROUTE on`; one dispatch produces `decide`, `start`, `finish` rows | disable the plugin (script `--off`); sessions fall back by themselves |
| 3 | `install-wiring.py`: adds `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` to the user settings `env` | `f8-rules check` | restore the settings backup it writes |
| 4 | Only after 2 is verified: back up `~/.claude/CLAUDE.md` and `shared-rules/dispatch-limits.md` as `.pre-route-<date>`, edit, `f8-rules sync`, `f8-rules check`; `~/.claude/agents/f8-reviewer.md` is now repository-owned (`agents`, 14.8 item 7): the first `f8-deploy apply` stops on it because it was edited on this machine, and is run again with `--discard-local agents` | check passes | restore the backups, sync; `f8-deploy rollback` for the agents |
| 5 | `f8-redline-rs/install.sh` | cases and `diff.py` in its output | the `.pre-*` binary and `.py` |
| 6 | Update the agent-skills plugin pin after slices E and F merge | `f8-route plan '{"kind":"review",…}'` lists the new check; one `implement:` dispatch gets a skills line | previous pin |

Steps 5 and 6 are independent of 1–4.

Once slice G is deployed (by hand: copy `core-src/f8-tools/f8-deploy` to `~/.local/bin/f8-deploy`,
run its tests, `f8-deploy status`; and copy `core-src/git-hooks/f8-ship` to `~/.local/bin/f8-ship`,
which `release.json` marks `local`, so the owed step after a merge goes live only by this copy), the
steps above that install from the repository (1, 2, 3, 5, 6) become `f8-deploy apply <commit>`, which
runs the same installers in the order of 14.4 and writes the journal; `f8-deploy rollback` replaces
their per-step rollbacks. Step 4 stays by hand: `apply` edits no rule file and runs no `f8-rules
sync`; it only runs `f8-rules check` as its last verification. After a release that changes
`mem_tiers`, that check reports the `dispatch-table` block as a WARN ("run f8-rules sync") for a day after the deployment, and as a FAIL after that, until
`f8-rules sync` is run by hand (14.8 item 2). The shared export for Codex, Hermes
and AGY is not moved by `apply` at all (14.7). Decisions put to the user at that point, separately:

| Decision | Default if not decided |
|---|---|
| Open the arm (`implement`, `test`: level 2 against level 4, a quarter of eligible dispatches, about 32 cost units a month) | Closed: the policy is floor, guard, prior and program-counted failures |
| The four base agent files become repository-owned (14.5) | They stay local; the stale-variant check guards |
| Move the shared export for Codex, Hermes and AGY to the plugin's commit | Stays at `30b9b80`; WARN in `f8-rules check` |
| Prune the plugin cache (41 versions, 121 MB) | Not pruned |
| Later: automatic deployment of safe parameter-only releases (14.4) | Manual |

## 13. Policy evidence and offline replay

### 13.1 What was read, and how far it can be trusted

Read-only, today, with throwaway scripts in the session scratchpad (`policy/mine1.py`, `link2.py`,
`replay.py`, `mc.py`, `skills.py`; not committed): 791 subagent transcripts and their meta files from
2026-11-10 to 12-10 (nine days hold 98% of them), the `f8-ship` review ledger (78 rows, 12-09 and
12-10), and the tool calls of the 7 days to 12-10. No model was called.

The labels are weak. A review's verdict was taken from the exact `F8-REVIEW` line where present (25
of 219 reviews) and otherwise from keywords at the head and tail of the report (82 more; 112 could not
be classified). A review was tied to the agent whose work it judged when a commit id in the review
brief appeared earlier in that agent's tool output. No label was checked by hand. Counts are small
and every rate below has a wide interval.

### 13.2 Cost per run

List prices per million tokens, input / output / cache read (claude-api skill, cached 2026-11-03):
Haiku 5.5 0.10 / 0.50; Sonnet 5.5 2 / 10 / 0.10; Opus 5.5 4 / 20 / 0.20; Fable 5.2 8 / 40 / 0.20.
They are used as relative weights for a decision, not as a bill; how the subscription weighs models
is unknown **[U]**.

| Configuration | n | Median run at list prices | Note |
|---|---|---|---|
| `f8-implementer` `sonnet`/`medium` | 87 | 0.32 USD = 1.0 unit | |
| `f8-implementer` `opus`/`medium` | 16 | 0.85 | Same task in E1: 2.15 units |
| `f8-implementer` `opus`/`high` | 34 | 1.71 | Same task in E1: 2.3 units |
| `f8-implementer` `opus`/`xhigh` | 13 | 20.63 | 333 USD in total, a fifth of all subagent spend |
| `f8-implementer` `sonnet`/`high` | 10 | 0.81 | One session; not a measurement of the level. Unit 1.3 is an assumption **[I]** |
| `f8-reviewer` `opus`/`high` | 137 | 1.67 = 5.2 units | The `R` of 5.6 |
| `f8-scout` `sonnet`/`medium` | 66 | 0.41 | |
| `general-purpose` `haiku`/`medium` | 38 | 0.01 | Unit 0.05 |

Thirty days of subagents come to about 1,609 USD at list prices: reviewers 541, implementers 664.
The same-task ratios come from E1 round 2 (118,312 : 127,219 : 137,253 tokens for `sonnet`/`medium`,
`opus`/`medium`, `opus`/`high`) times the price ratio of 2. The observed medians differ from them
because dearer configurations were given larger work.

### 13.3 Do past outcomes say which model was needed?

First review of an implementer's work, by the configuration that ran (43 labelled of 162):

| Configuration | Passed | Failed | Failure |
|---|---|---|---|
| `sonnet`/`medium` | 11 | 7 | 39% |
| `opus`/`medium` | 4 | 1 | 20% |
| `opus`/`high` | 7 | 4 | 36% |
| `opus`/`xhigh` | 4 | 5 | 56% |

Failure does not fall with price. The caller sent harder work to dearer configurations, so these
rows cannot be compared, and more rows of the same kind would not help. The same selection effect
was already seen for memory (slope +146 MB per subagent, r² 0.054). This is why the policy assigns
the start level at random inside one arm instead of waiting for history.

Where the old design expected labels there are none: the 28 real commits in the `f8-ship` ledger
(21 approved, 7 blocked) were all committed by a main session. The dispatch that wrote the code is
not recoverable from that ledger.

Features against the same 43 labels: scope single 2/8 failed, multi 8/21, large 7/14; a named test
15/33 against 2/10 without; risk path 3/12 against 14/31. Only scope points the expected way.

### 13.4 How many outcomes before history may change a choice

Simulation of the rule of 5.6 (`Δ*` 0.115, rate 0.25, uniform prior instead of the reviewed one, a
check every 4 outcomes, 300 runs per row, cap 400):

| True first-pass rate, level 2 / level 4 | Median outcomes to a verdict | `up` | `keep` | Undecided at 400 |
|---|---|---|---|---|
| 0.6 / 0.6 | 128 | 12% | 83% | 4% |
| 0.6 / 0.7 | 126 | 51% | 31% | 18% |
| 0.6 / 0.8 | 60 | 93% | 2% | 5% |
| 0.6 / 0.9 | 42 | 100% | 0% | 0% |

A gap of 10 points, just under the break-even of 12, is not resolved: that is the honest limit of
this volume. At 1.0 eligible labelled dispatch a day (31 in 30 days with the weak joins) the median
is 6 weeks to 4 months; at 2.2 a day (60% of 111 eligible in 30 days) 3 to 8 weeks. A rate of 0.5
instead of 0.25 roughly halves the count (72, 72, 36, 24) and doubles the extra spend.

### 13.5 Replay of the policy against the past

789 dispatches (probes removed). No past description carries a kind prefix, so the kind was taken
from the agent type, as the scoreboard does: `f8-scout` → level 2, `f8-implementer` → `implement`,
`f8-reviewer` and `f8-visual-qa` → level 5. 472 dispatches have such a type. Explicit models were
ignored, as if the caller had named none. Outcomes were assumed unchanged by the choice, which the
replay cannot test.

| | Static table | Policy (floor, guard, program-counted failures, arm at 0.25) |
|---|---|---|
| Decisions that differ from the static table | — | 60 of 472: 28 guard, 29 arm, 3 escalated by `failed_auto` |
| Same configuration as actually ran (459 known) | 304 | 286 |
| Cost in units, outcomes held fixed | 780 | 851 (what actually ran: 875) |
| Labelled failures given a higher level than the one that ran | 0 of 17 | 5 of 17 |
| Labelled passes given a higher level than the one that ran | 0 of 26 | 6 of 26 |
| Labelled dispatches that actually ran above this choice | 25 (10 failed) | 16 (9 failed) |

Reading. The policy would have spent 9% more than the table and 3% less than what was actually
dispatched. Whether the extra buys fewer failed reviews cannot be answered from the past: of the 11
labelled dispatches it would have raised, 5 failed and 6 passed at the lower level, and nobody knows
what the higher level would have done. In 139 past dispatches the caller already went above the
table, and where that is labelled 10 of 25 still failed their first review, which again says the level
is not the main lever. The replay therefore shows that the policy is cheap to adopt and behaves as specified; it
does not show that it is better. Only the arm can show that.

### 13.6 What this evidence supports

1. The specification of the brief outweighs the model (E1). It is addressed in the status line and
   by recording `accept`, not by the model choice.
2. Risk must not be left to the caller (#95): a program guard, raise only.
3. Because a review follows every attempt, total cost follows the number of attempts (5.6).
4. `xhigh` is the dearest decision by far and stays behind a failure or an explicit request.
5. Past outcomes cannot rank configurations (13.3); a small randomised arm can, in weeks to months.
6. Nothing measured supports choosing the model from memory, temperature, prompt length or wording.

## 14. Version synchronisation

Two repositories feed this core and several copies live on the machine. Today they already differ:
the Claude plugin of agent-skills is at `601d5e7`, the shared export for Codex, Hermes and AGY at
`30b9b80`, whose router has no `execution.resources`; the plugin cache holds 41 versions (121 MB).

### 14.1 Inventory

| # | Deployed artefact | Source | Version is identified by | Updated today by | If it lags |
|---|---|---|---|---|---|
| 1 | `f8-route` CLI and parameters: `~/.local/share/f8-route/releases/<commit>/`, link `current`, `~/.local/bin/f8-route` | GPU `scripts/` | Directory name (GPU commit) and `DEPLOYED.json` hashes | New (`install-f8-route.sh`) | New kinds and policy are not applied; a newer mod gets `bad request` and passes through |
| 2 | Mod plugin `f8-route` with its agent variants | GPU `core-src/claude-mods/f8-route/` | Plugin version = commit in `installed_plugins.json` | New (`install-claude.sh` of GPU) | Older request schema (accepted one back); stale variants |
| 3 | Base agent files `~/.claude/agents/f8-*.md` | Today the live file is the original; a snapshot is in `docs/local-context/subagent/` | sha256 | By hand | A variant built from another base runs an old procedure at the raised effort |
| 4 | Redline binary and Python reference in `~/.claude/hooks/` | GPU `core-src/claude-hooks/` | `~/.claude/hooks/DEPLOYED.sha256` | `f8-redline-rs/install.sh`, `install-wiring.py` | `heavy-direct` missing; H1–H5 needs differ from the parameters |
| 5 | Rule files and rendered tables (`~/.claude/CLAUDE.md`, shared blocks in four clients, roster) | Canonical blocks in `/root/.serena/memories/global/shared-rules/` | `f8-rules check` block equality | `f8-rules sync` | Other clients read an old table; Claude is told to use a CLI that changed |
| 6 | Settings: hook wiring and `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` | GPU `claude-settings-hooks.json` | Manifest equality in `f8-rules check` | `install-wiring.py` | Backstop differs from the parameters' maximum |
| 7 | agent-skills Claude plugin | agent-skills | 12-character commit; `~/.local/state/agent-skills/installed-commit` | Its `install-claude.sh` or the band's update button | No worker slice: no skills line; `plan` reports the router's status |
| 8 | Shared agent-skills export `/root/.local/share/agent-skills` | agent-skills | `.pinned-commit` | By hand, on the user's decision | Other clients route with older rules; `f8-route` does not read it |
| 9 | Existing live tools (`f8-rules`, `f8-heavy`, `f8-ship`) | GPU `core-src/f8-tools/`, `core-src/git-hooks/` | None recorded; the installed copy is the original and is copied back | By hand | The checks and the owed step of this design are missing |
| 10 | Ledger and state (`dispatch.jsonl`, `~/.local/state/f8-route/`, `f8-deploy/`) | Produced on the machine | Row fields `v`, `release`, `policy_rev`, `feat_v` | — | Data, not deployed; see 14.6 |

### 14.2 Compatibility

Versions will differ for a while, so each seam has a version and a rule for what happens when the two
sides disagree. No rule stops dispatching.

| Contract | Between | Version | Safe skew | Unsafe skew: detected by → effect |
|---|---|---|---|---|
| `decide` | Mod ↔ CLI | `schema` in request and answer | The CLI answers the current and the previous schema; the mod ignores unknown answer keys | CLI sees another schema → exit 2 → the mod passes the spawn through, `error` row, toast |
| Parameters | CLI ↔ parameter file | `params_schema` | None needed: both are in one release directory | Mismatch → exit 2 → pass-through |
| Variant | Mod plugin ↔ base agent files | `agents/variants.json`: sha256 of each base at build | — | `status-line --variants <file>` compares the live base files with the recorded hashes at session start and returns `stale_bases` → no type rewrite for a stale base, `effort_gap` rows, check FAIL; the model is still applied |
| Worker slice | CLI ↔ agent-skills plugin | `contract` in the answer; presence of `router/worker-cli.mjs` | Contract 2 | File absent, failing or another contract → no skills line |
| Plan | CLI ↔ `router/cli.mjs` | Behaviour (exit 2 on an unknown fact) | As today | `router.status`; caps still printed |
| Ledger | Writers ↔ `learn`, analysers | `v`, `feat_v` | Readers skip and count rows they do not know | — |
| Constants | Parameters ↔ redline, `f8-heavy` | Drift test in CI; `f8-rules check` on the machine | — | Check FAIL; no effect on a dispatch |
| Release | All of the above | `release.json`: pinned agent-skills commit, `contracts`, `min_engine`; the GPU commit is the argument of `f8-deploy apply` and is recorded in `DEPLOYED.json` (a file cannot name the commit that contains it) | — | `f8-deploy status` |

*Retired by 14.10: the worker-slice seam is gone (the table holds the worker's answers). `decide` still accepts request schemas 1 and 2 (14.10).*

A schema is removed from the CLI no sooner than two releases after its successor shipped.

*A session that stays open across an update.* It keeps the hooks module it loaded (assumed; probe P8)
while the `current` link moves under it. That is the safe direction: an older mod talks to a newer
CLI. Its status line may name fewer kinds than the CLI knows; an unknown kind already falls back to
the agent definition. If the release is rolled back while a newer mod is loaded, the older CLI sees
an unknown schema and the spawn passes through, visibly. A `decide` in flight keeps the files it
opened; the link changes by one rename.

*A base agent file changes and its variant does not.* Detected at the next session start by the hash
comparison above; that base gets no effort rewrite until a deployment rebuilds the variants. CI
additionally requires each variant to equal its base in the repository except for `name` and
`effort`.

### 14.3 How the machine learns that merged code is ahead

Nothing is checked per dispatch and nothing leaves the machine.

1. **At the merge.** `f8-ship merge` already holds the file list of the PR. After a successful merge
   into the default branch it compares that list with the `src` patterns of `release.json`; on a
   match it appends `{ts, repo, merge_sha, artefacts}` to `~/.local/state/f8-deploy/owed.jsonl` and
   prints `f8-ship: deploy owed for <artefacts> (f8-deploy status)`. The same step recognises
   agent-skills by its remote. A failure to write changes nothing about the merge.
2. **At session start.** `f8-route status-line` reads the owed file (one small local file, no git,
   no network) and adds `Deploy owed: N` to the status line. `apply` clears the rows it covers, so the
   owed file alone is enough; `DEPLOYED.json` is read only by `f8-deploy status`.
3. **On demand.** `f8-deploy status`, also called by `f8-rules check`: the deployed set against the
   owed rows, against the local clone's `origin/main` as last fetched, against the live files'
   hashes (local edits), the plugin commit against the shared export pin, the journal (an
   interrupted update), and the cache size. When git cannot compare the deployed commit with
   `origin/main` it exits 2, with `uncomparable` set and `behind: null` (2026-12-11; before, it read as
   "behind nothing" and could say `in step`); `f8-rules check` reports that as FAIL.
4. **Merges made elsewhere** (web interface, another machine) are seen only after a fetch:
   `f8-deploy status --fetch`, run by a person, or the band's update button, which already uses the
   network when pressed. This limit is accepted.

### 14.4 Apply, verify, roll back

`f8-deploy apply <gpu-commit>` brings every artefact to one reviewed set: the GPU commit, and the
agent-skills commit that `release.json` at that commit pins. It needs the user's approval each time,
like any deployment of a live tool; `status` does not.

Before anything is touched: the commit is an ancestor of the clone's `origin/main`; `f8-ship owed
--all` is empty (the existing rule that nothing is deployed while a review is owed); no deployed file
differs from `DEPLOYED.json` (14.5); a staging checkout passes `scripts/test_f8_route.py`, the mod's
static test and `claude plugin validate`, queued through `f8-heavy`.

Then, each step verified before the next and written to `journal.jsonl`:

| Step | Action | Why this order is safe |
|---|---|---|
| 1 | agent-skills plugin to the pinned commit (its own `install-claude.sh --ref`) | A newer router with an older CLI: the worker file is simply not used yet |
| 2 | CLI and parameters into a new release directory; `f8-route --json` and the fixture replay there; one rename of `current` | A newer CLI with an older mod is the supported skew |
| 3 | Base agent files if repository-owned, then the mod plugin with its variants | Takes effect in new sessions; old sessions keep working by step 2 |
| 4 | Redline binary and Python (`f8-redline-rs/install.sh`), wiring and environment (`install-wiring.py`) | Independent of 1–3 |
| 5 | Rule files: not written by `apply` (`local`, 14.7); edited by hand as in section 12, step 4 | Only after the status line is proven in a new session |
| 6 | Shared export pin: not moved by `apply` (`local`, no `--export`, 14.7) | Affects three other clients; the user's separate decision |
| 7 | `f8-deploy` itself, then `DEPLOYED.json` (the previous one kept as `DEPLOYED.prev.json`), owed rows cleared; cache pruned only with `--prune` | — |
| 8 | `f8-rules check`, last (14.7) | It asks `f8-deploy status` about the set just recorded |

It is not atomic: a plugin install and a link rename cannot be one transaction. The order and the
skew rules make every intermediate state a working one, and the journal makes an interrupted run
resumable (`apply` again) or reversible. `f8-deploy rollback` returns to the previous set in one
command: the previous release directory is still there, the previous plugin commit is still in the
cache (which is why pruning keeps two), and every file, link and settings key the run replaces is
first copied into `f8-deploy`'s own backup (`~/.local/state/f8-deploy/backup/<run>/`), because the
existing installers do not all keep one (14.7).

**What could be automatic, as a separate decision.** Recommendation: allow it for one case only,
after three clean manual releases: a release whose difference from the deployed commit is
`scripts/f8_dispatch_params.json` alone, whose PR has an APPROVE in the review ledger, and for which
`f8-route params-diff --safe` passes. `--safe` fails on any of: a floor or `risk_floor` lowered, a
`floor_kinds` or `risk_paths` entry removed, a cap raised, a memory floor or thermal limit relaxed,
an arm added or widened, `switch.auto` changed, `apply_types` or `skills.max` widened, a kind's start
lowered, `model_epoch` changed. What remains (measured medians, the cost table, the prior, stricter
limits) swaps one JSON in a new release directory and is undone by one rename. Not recommended for
automation: the agent-skills plugin (a wording change alters behaviour and no test here would see
it), the mod, redline, rules and settings.

### 14.5 Local edits

For everything this design adds (CLI, parameters, mod, variants, `release.json`, `f8-deploy`) the
direction is repository to machine, never back. The installed copy is not an original. `apply` and
`rollback` compare each deployed file with `DEPLOYED.json` first; a difference stops the run with
exit 3 before any step, lists the files and prints the diff command. The way forward is a PR made
from that diff, or `--discard-local <artefact>`, which the journal records.

Existing tools whose installed copy is the original (`core-src/f8-tools/README.md` says so for
`f8-rules`, `f8-heavy` and others) keep that direction. `release.json` marks them `direction:
"local"`; `f8-deploy` reports their difference from the repository and never writes them.

The four base agent files are the one case worth changing: variants can only stay in step with a
base that has one source. Decided by the user on 2026-12-10: they are repository-owned. The source is
`core-src/claude-agents/f8-{implementer,reviewer,scout,visual-qa}.md`, and the artefact `agents` of
`release.json` has `direction: "repo"`, installed by copy at step 3, before the mod. The copies in
`docs/local-context/subagent/agent-f8-*.md` stay byte-identical, because the mod's variants and the
drift test of slice A (test 15) read them; `core-src/f8-tools/test_f8_deploy.py` test 16 compares the two,
so a change to a base agent file changes both in one PR. The stale-variant rule of 14.2 still catches a
hand edit on the machine.

### 14.6 Policy data across updates

- The ledger is never rewritten, truncated or migrated by a deployment or a rollback.
- Every row carries `release`, `policy_rev`, `feat_v` and, in `start` rows, the resolved model id.
- A parameter update that changes thresholds, costs or the prior keeps all history: the estimate is
  recomputed under the new numbers.
- A change to a feature extractor or to the strata (`feat_v`), or to an arm's levels, restarts the
  counters it affects; the old rows stay in the file and are reported as excluded.
- After a rollback, rows written under a newer `feat_v` are unknown to the older reader and are
  skipped and counted.
- A model release: 5.6. Old rows stop counting for that family, learned levels return to the
  reviewed incumbent, the arm restarts.
- Learned values live nowhere but in what `learn` computes, so there is no learned state to
  migrate, back up or lose.

### 14.7 Implemented differently (slice G)

Where `f8-deploy` (`core-src/f8-tools/f8-deploy`, `release.json`) departs from 14.1–14.5, and why:

1. **The GPU commit is not in `release.json`.** A file cannot hold the hash of the commit that
   contains it. The commit is the argument of `apply` and is recorded in `DEPLOYED.json`.
2. **`f8-deploy` keeps its own backups.** `f8-redline-rs/install.sh` keeps no `.pre-*` copy, and
   `install-wiring.py` backs up only `settings.json`. Before the first change, `apply` copies every
   file, link and settings key it may replace into `backup/<run>/`. `rollback` restores those byte
   for byte, and in `settings.json` only the keys `release.json` names, so the user's other keys
   survive. Plugins go back through their own installers.
3. **`f8-rules check` runs last, after `DEPLOYED.json` is written.** Slice D makes the check ask
   `f8-deploy status`. Run before the set is recorded, the check would see a half-deployed set and
   fail, so `apply` could never finish. Contract for slice D: while `apply` or `rollback` holds the
   lock, `f8-deploy status` exits **4** with `in_progress: true` and judges nothing (`running` names
   the op and step). Exit 4 is not drift. A red check stops the run at step `f8-rules check`, and
   `apply` can be run again to resume.
4. **No `--export`.** The shared export has no installer, and moving it is the user's separate
   decision (section 12). It is the artefact `shared-export`, marked `local`. `status` reports its
   pin next to the plugin's.
5. **Rule files are `local`.** Their sources (`shared-rules/`, `~/.claude/CLAUDE.md`) live on the
   machine, not in this repository, so `apply` writes no rule file and runs no `f8-rules sync`.
   `status` reports their difference from the snapshots in `docs/local-context/subagent/`.
6. **`f8-route status-line` reads only the owed file** (14.3.2).

Also:
- `~/.local/bin/f8-ship`, `f8-rules` and `f8-heavy` are `local`, so a change to them, including the
  owed step of slice G, goes live only by a manual copy (section 12).
- `f8-ship merge` records nothing for a queued `--auto` merge, because that merge has not happened;
  `status --fetch` sees it on `origin/main`.
- When `f8-ship` cannot read the merge commit it records `merge_sha: null`. `apply` clears such a
  row once the first `origin/main` fetched after the row (from the clone's reflog) is part of the
  deployed commit.
- An installer's pid is recorded while it runs (`installer.json`). The lock is not handed to it, so
  a process an installer leaves behind blocks nothing. An installer that outlives a killed
  `f8-deploy` makes the next `apply` or `rollback` wait.
- `--prune` keeps a cached plugin version that a live process marks in its `.in_use` directory.
  Stale marks are ignored: on this machine every version carries some.
- A destination path belongs to exactly one artefact. A `release.json` that names a path under a
  repository artefact and under any other artefact is refused (exit 2).
- Decided by the user on 2026-12-10, after slice G: the base agent files are repository-owned (14.5),
  so the `local` artefacts are `rules`, `live-tools` and `shared-export`; `release.json` pins agent-skills at
  `84277f110829`, the plugin this machine runs, which holds the worker slice; the arms `implement` and
  `test` are open (`switch.auto` stays `false`).
- 2026-12-21: the `src` of `agent-skills` is `core-src/f8-tools/agent-skills.commit`, a one-line copy of
  `agent_skills_commit`, not `release.json` itself: with the whole file as `src`, every edit of it (2 of the 18
  merges that touched it, #182 and #284) recorded an owed plugin deployment whose pin had not moved.
  `test_f8_deploy.py` (test 16) keeps the two equal; `f8-deploy` still reads the pin from `release.json`, so the
  installed copies of `f8-ship` and `f8-deploy` need no change.

### 14.8 Implemented differently (slice D)

Where slice D (`core-src/f8-tools/local-bin/f8-rules`, the rule files, `install-wiring.py`) departs from
sections 8.4, 11 and 12, and why:

1. **The environment key is not in `claude-settings-hooks.json`.** That file is the `hooks` object itself:
   `f8-rules check` compares it whole with `settings.json`'s `hooks`, and `f8-deploy` with
   `~/.claude/settings.json#hooks`. A key that is not an event would break both. `install-wiring.py`
   computes `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` from `scripts/f8_dispatch_params.json` of the same
   checkout when it installs (the largest read-only plus writer cap of any memory tier, 17 today: per
   section 6 a spawn the host refuses counts in the mod as a failed start, so the backstop must not bind
   before the mod's own caps) and keeps every other `env` entry; an `env` that is not an object makes it
   stop before it writes anything. `release.json` names the key
   (`~/.claude/settings.json#env.CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, presence only; `DEPLOYED.json`
   records its value) and lists the parameters in the wiring artefact's `src`, so a change of the tiers
   makes the wiring owed.
2. **`f8-rules sync` renders `dispatch-table`** from the deployed parameters
   (`~/.local/share/f8-route/current/f8_dispatch_params.json`) into its canonical file, then copies the
   block as it copies every other. `check` compares the canonical with that rendering and each copy with
   the canonical. The block also carries the other clients' own caps (4 read-only, 1 writer), moved out
   of `dispatch-limits`: they are the user's rules for those clients, not parameters. The rendering of
   the repository's parameters is kept in `docs/local-context/subagent/dispatch-table.md` and compared by
   test 16. The begin marker of this block points at `scripts/f8_dispatch_params.json` and `sync`, not at
   the canonical file, which is rendered. `apply` runs no `sync`, so after a release that changes
   `mem_tiers` the canonical still holds the table of an earlier release: `check` reports that as a WARN
   ("run f8-rules sync") for one day after the deployment when the canonical equals the rendering of another release's parameters under
   `~/.local/share/f8-route/releases/` (the previously deployed one among them), and as a FAIL otherwise;
   so a change of the tiers does not stop the last step of `apply`. Before the first `sync`, step 4 adds an empty marker pair for `dispatch-table` to the Codex,
   AGY (both files) and Hermes rule files and to the roster by hand, as for any new block.
3. **"The deployed commit" of the plugin check** is the commit in `DEPLOYED.json`; before the first
   `f8-deploy apply` (the state of this machine on 2026-12-10) it is the release the `current` link of
   `f8-route` names.
4. **While `f8-deploy status` exits 4** (`in_progress`), the checks that come from its answer (the set,
   stale variants, the export pin, the cache) print one PASS line saying nothing was judged; the plugin,
   worker-slice, rule, environment and ledger checks still run. Nothing deployed yet, owed rows and
   artefacts behind `origin/main` are WARN; a local edit, an interrupted journal and a still running
   installer are FAIL.
5. **Ledger checks** read the last 16 MB of `dispatch.jsonl`. The error check and the share of `start` rows
   with a `decide` row both count the last 24 h (the design gives no window for the share); a `start` row
   is decided when its `id` names a `decide` row. An `error` row at or after the latest deployment (the later
   of `ts` of `DEPLOYED.json`, else the time the `current` link of `f8-route` was set, and the end of the last
   rollback in f8-deploy's `journal.jsonl`, so that rows of a withdrawn release do not count) is a FAIL; one of the last 24 h
   that is older is a WARN, so an error the release being applied may fix does not stop the last step of
   `f8-deploy apply` for a day. The model-release WARN repeats the rule of
   `epoch_mismatches` in `scripts/f8_route.py` (f8-rules does not import the CLI). A row whose `ts` is not a
   number, or whose `id`, `model_*`, `where` or `kind` is neither a string nor null, is skipped; an
   object-valued setting (`env`, `enabledPlugins`, `plugins`) that is not an object reads as empty; and a
   check that still raises becomes one FAIL line naming it, the others still running.
6. **Claude's rule file:** the lead of the bullet that introduced the ladder table ("依工作類別定起點，失敗才升一級
   …每次派工明確帶 `model` 與 `effort`") went with the table, because it tells the model to pass `model`,
   which the rule of 8.4 forbids. The sub-bullets after it are kept as they were.
7. **The reviewer definition** in the repository was older than the live file, which already had the
   verdict-line rule for merge reviews. The new `core-src/claude-agents/f8-reviewer.md` starts from the
   live file, widens that rule to every review that names a commit, and asks for the list of what was not
   checked before the verdict line (ruling 9). The mod reads only the last line, so the list cannot come
   after it; the verdict is one line, for the head commit of what was reviewed, also when it spans several.
8. **The one change to the mod in this slice:** `DECIDE_TIMEOUT_MS` in `register.ts` and
   `decide.timeout_ms` went from 3000 to 6000 ms, for the dropped `decide` observed in section 9 (one event,
   load source not established); and a held workflow agent stops waiting with its last hold when less than
   `DECIDE_TIMEOUT_MS` plus one second of the hook's own budget is left before a question (not testable
   under `claude plugin test`, which meters that budget in real time; the mod's README says so). The mod's
   tests take the limit from a constant that the static test compares with the parameters. Nothing in
   `scripts/f8_route.py` checks the range of `decide.timeout_ms`; slice A's test keeps
   `router.worker_timeout_s` at most half of it (1.5 s against 6 s).
9. **A `decide` timeout is graded by rate** in `f8-rules check`, on a line of its own: a WARN while
   timeouts are at most 10% of the `decide` rows of the last 24 h, or, while there are under 30 `decide`
   rows, fewer than 3 whatever their share; a FAIL above that. A timeout of a held workflow agent's
   repeated question (`where: "decide_again"`) counts as one too. A few slow answers are expected; many mean
   the limit or the machine is wrong. Every other error row keeps the rule of item 5.
10. **`f8-rules` is `local`** (14.7): the new checks run on the machine only once it is copied by hand at
   step 4. Until steps 3 and 4 are done, the copy in the repository reports FAIL there for the rule line,
   the `dispatch-table` block and the environment key, which is expected.

### 14.10 Reduction (2026-12-13)

Two independent architecture reviews and the ledger (100 `decide` rows in 2.4 days) found two
mechanisms that cost more than they gave; the user approved removing them. They held 12 of the 21
fix commits of `scripts/f8_route.py`.

**Removed, and why.**

- *The level experiment* (`policy.arms`, 5.6): about 2.6 eligible dispatches a day against 94
  outcomes per level, so only its 120-day stop could have ended it. Gone: the arms in the parameters
  (an older file that has them loads; the key is ignored), `arm_state`, `arm_key`, the 16 MB scan, the
  draw, `assign` and `assign_u` on `decide` rows and answers, `arm_closed` rows, and the arms part of
  `learn`. Old rows with these fields are read and count for nothing. `policy_rev` hashes the retired
  arms as a constant, so rows written before keep their stratum. A dispatch gets the level it got
  outside the experiment (`assign: "prior"`).
- *The worker call per spawn* (5.5): applied 20 times, 19 of them the same three skills; 76 of 80
  answers were phase defaults; `plan` ran 3 times. Gone: node from `decide`, `slices/` and `plans/`,
  `router.worker_timeout_s`, `router_rev`, and the `f8-rules` check for `worker-cli.mjs`.
- *Request schema 1* (8.2) stays for now, although 0 of 100 requests used it: the deployment contract
  (`release.json` `contracts.decide`) and about 70 cases of `test_f8_deploy.py` are written against it,
  so its removal is a change to the deployment tool, to be made there.

**What replaced it.** `skills.table`, keyed `<phase>|w` or `<phase>|r`: the answers of the installed
`worker-cli.mjs` (agent-skills `dd852216cd6c`) to all 72 combinations of phase, writes, risk and size,
with provenance in the parameters. The skills varied only by phase and writes; the Ponytail mode only
for `implement|w`, by risk and size (`lite` at medium risk and size `single`, else `full`).
`verification-integrity` and `safe-git-ci-discipline` come first, so the cut to `skills.max` keeps
them. Everything else about the line is unchanged; `skills_source` is `table` or `unavailable`.
`plan` stays advisory and stores nothing; its capacity check now reads
`execution.resources.maxConcurrent` (`execution.maxConcurrent` is the number of workers the router
plans, 0 or 1, which made it report a writer cap of 0).

**What would bring each back.**

- The experiment: a paired offline comparison of the two levels on a task bank first, showing a gap
  worth live spend; only then a live arm, sized to finish within weeks at the measured rate.
- Dynamic skills: evidence that workers load the skills the line names, and that loading them changes
  review outcomes. Until then a table change is a reviewed parameter change.

### 14.11 Protection apart from the policy (2026-12-13)

The memory, thermal and count protection used to depend on everything else in `decide`, and two
audits found three counting defects. Five changes, one commit each.

1. **Gate first.** `gate()` computes the hold (`thermal_hard`, `mem_floor`, `cap`) from the request,
   the kind of its description (for the class), the caps and the count, before features, the ledger,
   the level, skills or the brief check. If `policy()` raises, `decide` still answers: the gate's
   hold, otherwise proceed at the kind's table level with no skills line, no brief hold, no variant,
   plus an `error` row `policy_failed`; stderr gets only the exception's class name. Why: an
   exception anywhere used to end in exit 2, on which the mod starts the agent as written, so a
   bug in statistics code switched the memory protection off. The normal path is byte-identical.
2. **A fixed ceiling in the mod.** When the first `decide` of a spawn gives no answer, the mod counts
   the agents it knows of (`running()` plus earlier spawns still pending). Below
   `FAULT_MAX_AGENTS = 2` the agent starts as written, as before; at the ceiling a main-loop spawn
   is denied with `f8-route HOLD fault: …`, and a workflow agent waits in the hold loop, asking
   again and counting again, and is denied only when the wait is over. A first question that timed
   out has spent 6 s of the hook's 10 s budget (section 9), so the wait does not depend on asking:
   when the budget no longer covers a question it only counts, and when it does not cover the
   host's list either it counts the agents the module remembers, which costs none. This stop is
   not covered by `register.test.ts` (`claude plugin test` meters the budget in real time). Rows:
   one `error` row for the question without an answer, none per step of the wait, and one
   `where: "fault_ceiling"` when the spawn is refused. Why: a CLI that is broken or slow under
   load otherwise lets any number of agents start with no protection at all.
3. **A waiting spawn tells its kind.** Each `running` and `pending` slot carries the kind word of
   its description (`{type, class, kind}`, nothing else of the text); the CLI classes a slot
   without a class by `class_of(type, kind)`. Why: a pending `workflow-subagent` or
   `general-purpose` fell to `"*"` = writer, so six parallel `explore:` workflow agents at 2000 MB
   all started (read-only cap 4), and a reader sent with an implementer held the writer slot.
4. **A retry changes what runs.** When the ledger knows a failed level, the caller named no model,
   the chosen level's effort cannot be applied (no variant: a workflow agent, a type without
   variants, a stale base) and its model is that of the highest failed level, the level rises to
   the lowest one above it with another model, if there is one. Why: a workflow `implement+1:` ran
   sonnet at the definition's effort again (3 of the 9 retries in the ledger). A `+N` without a
   task key (no failed level known) keeps its level, and so does a call that names a variant type
   itself (it carries its effort); failure counting is unchanged.
5. **Ported from `1ab51c4`.** `thermal_unknown` in the limits and a `thermal_unreadable` error row
   when the temperature cannot be read (caps unchanged), and the two brief-check fixes (the hold
   template's Check line has no bracket in a bracket; an empty label reads only the next line or
   the one after a single blank line).
6. **A fault of the wait lifts nothing** (review of #203, BLOCK). In the Workflow wait loop the
   clock was read outside the inner `try`, and the outer `catch` reset the answer and the count:
   a rejected `$.clock.now()` after a hold started the agent with no ceiling, which the loop
   before 14.11 did not do. Now the read falls back to `Date.now()`, and the outer `catch` keeps
   a hold already given (error row `where: wait`) and, without an answer, keeps the count, never
   below the agents remembered. Tests W2d and F4b fail on the code before this item. The outer
   `catch` has no test of its own: with the clock read guarded, the test harness offers no fault
   that reaches it (a failing `env.get` hook is skipped by the engine, not rejected).

### 14.12 What is frozen, and until when (2026-12-13)

Two architecture reviews of 2026-12-13 found that 12 of the 21 fix commits of `scripts/f8_route.py` went
into mechanisms with no evidence of a better outcome, and VISION principles 9 and 10 ask for a
retirement condition and an end of the building phase. 14.10 removed two of them. For the rest:

| Mechanism | State | Frozen until |
|---|---|---|
| Kind → start level, risk floor, caps and holds, brief check, ledger | kept | tier numbers and label grammar change only on a measured fault. Exception, 2026-12-22: the labels `Goal`, `Scope` and `Output`, the parts per kind and the role check (8.5) came from the user's requirement, not from a measured fault |
| Failure counting (`standing_failures`, `+N`, `failed_auto`, `redispatched`) | frozen | 30 escalation events checked by hand against what really ran. The next defect a review finds here makes `failed_auto` record-only instead of being fixed |
| Verdict → outcome rows (`cmd_note`) | frozen | 30 review verdicts recorded on first-attempt writers (2 on 2026-12-13) |
| `learn`, `switch`, `prior`, `cost`, model epochs | report only | never a source for a parameter change before the row above is met; `switch.auto` stays false |
| Effort variants | frozen | no new variant, no `turn.step` for workflow agents |
| The skills line | on trial | `f8-implementer` gets the Skill tool with this change (until now it had none: 0 of 9 workers that got the line could load a skill). After 20 implement dispatches: if under a quarter load a named skill, or review outcomes do not differ, remove the line and `skills.table` |

Known and left open on purpose (each is in a frozen row):

- A review verdict is written on the last piece of work only (implement, test, review: the implement
  gets none). Two attempts to write one row per judged piece were merged, blocked in review and
  reverted on 2026-12-13 (#199 by #200, #201 by #202): every reader that replays outcome rows assumes
  one row per verdict. A next attempt keeps one row per verdict.
- A verdict given inside a Workflow is never recorded: the mod reads the end of the agent's answer,
  and a workflow reviewer delivers its verdict through structured output (15 of 15 finish rows).
- `+N` marks the latest writer of the worktree as failed whatever its kind (an `implement+1:` after
  implement and test marks the test dispatch).
- `review+1:` marks the blocking reviewer as failed; a reader kind can only get failed outcomes.
- A retry without a task key (a brief that names no worktree) keeps its level in a workflow (14.11
  item 4 needs a failed level the ledger knows).

## 15. Community and open-source comparison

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
| Ares, FlowCompile, ToolOrchestra, DAAO (survey of 2026-12-05 in the scheduler plan) | Ares' label, "the lowest configuration that still passes", is the question the arm asks on live work. ToolOrchestra's "cost counts only when the result is right" is `V(c)`. FlowCompile's offline table is the prior. DAAO's shape, difficulty only adds review, matches a guard that only raises. | Trained routers: they need the same task under several configurations, which is the data we lack, and training hardware. DAAO's difficulty estimate has no accuracy measurement. |
| Anthropic cost guidance (claude-api skill, cached 2026-11-03) | Judge cost per completed task; before a multi-model cascade, measure the most capable model at lower effort; tune effort per route on real requests; the top of the effort range earns its cost only on hard problems. | Its default of the largest model for everything: the user's ladder and quota decide here. |
| oh-my-claudecode shadow log, ruflo bandit benchmarks | Recording every applied decision. | Neither was read in depth; no project was found that feeds verified outcomes back into model or effort. |
| Fowler "Orchestrator's Tax", wmedia.es cap | Waves of a few agents and no status polling match the batch ruling; "hooks hold, prompt text does not" matches item 1 of the ruling. | A per-session counter file at `PreToolUse`: the host list is more accurate and needs no file. |

Does anything there beat the ruling? No mechanism found sets the model for workflow agents or applies a
memory-aware cap to Claude Code subagents; the survey found no public use of `agent.spawn`. Upstream
closed the requests for memory-aware throttling and for routing through `SubagentStart` as not planned,
so waiting for a native feature is not an option. One correction taken from the survey: it reads the
docs as saying Bash rewrites by command hooks are supported in auto mode; the local record (148
denials in 7 days) and the 2.1.339 notice outweigh that, so B2 still avoids rewriting.

## 16. Check against the two visions

| Principle | GPU `VISION.md` / agent-skills roadmap | Status |
|---|---|---|
| Deterministic first | both | Met for model, effort, caps, heavy admission, risk, scope, task identity, failure counting, outcome attribution, skill application, version checks. Not met for kind (the model writes a prefix; default is safe; rate measured), effort of workflow agents, the task facts of a plan, and whether a worker loads the skills it is handed (measured). |
| Minimum necessary | both | Two tables and one optional-tool line leave the context; one status section of about 110 tokens is added, and about 45 tokens on the brief of an agent that gets skills (names, not bodies). Parts refused as not yet earned: `turn.step`, machine-wide pool, transparent queue, report interception, registered tool, a classifier model, a trained router, skill preloading, a second arm, features without evidence (5.1). |
| Global optimum | both | Removes up to 859 main-session calls a week; batches as one result. Context length itself is S6. |
| Hardware specialisation | GPU; agent-skills "device rules stay in GPU" | Device rules, measurement and enforcement are in GPU; agent-skills gets one device-neutral check. The `decide` contract is the provider seam for its R3 step 8. |
| Evidence | both | Every threshold is in params with provenance or `null`; unverified host facts are probes; Q4 and the worker slice carry a same-case comparison and NOT_RUN. Each policy input is tied to a finding (5.1, 13); the switching rule and its sample sizes are frozen before any outcome is collected; the replay is reported with what it cannot show. |
| Dynamic orchestration | GPU | From day one, per dispatch: floor and guard from extracted risk, level from declared and program-counted failures, effort with the level, count from live memory, temperature and heavy jobs, skills from phase, risk and size. Not from day one: anything chosen from measured history. |
| Adaptation | both (R6) | Partly. Delivered: attribution, an unconfounded comparison (the arm), the estimate and a frozen rule, as a report. Not delivered: a choice changed by history; that is S5 and needs a reviewed PR (5.6). agent-skills rules change only by its own reviewed PRs. |
| Re-dispatch during execution | GPU | At boundaries only; the host offers no way to change or stop a running subagent (5.7). |
| Quality floor | both | Explicit models never lowered; unmarked work never downgraded; floor kinds and risk-path writers cannot be lowered by an arm, an estimate or a safe parameter update (property test); both levels of the arm are at or above today's; review floor held at the review ledger; failure of the core inherits (costly, safe) and never defaults down. |
| Unattended, no prompts | GPU 8 | Outcomes are proceed or hold with fallback and bounded retry; nothing asks; no permission is weakened; version skew passes through instead of stopping. Deployment is the one step that waits for the user, by their standing rule. Waiting policy and watchdog are S6. |
| agent-skills boundaries | pure planners, no telemetry, no automatic settings change, permission prompts preserved, no self-modifying policy at run time | Respected: no code there measures, logs or dispatches; the worker slice is a pure function with fixtures; nothing in it changes at run time. |

Remaining gaps and stages:

| Gap | Stage |
|---|---|
| A choice changed by history (`switch.auto`); a second arm (effort of floor kinds, a cheaper start where acceptance is a named test); removing a level nobody passes at | S5, by PR, after the attribution target is met and 30 outcome rows are checked by hand |
| Whether skills change outcomes; preloading instead of naming | S5, from `skills_applied` and the loaded rate |
| Device skills (`touches`) | S4; the seam is in place (5.5) |
| Resume after a failure, cooperative stop, `maxTurns` | S5 and S6, from `resume_after_fail` |
| Effort of workflow agents (`turn.step`), if `effort_gap` matters | S5 |
| Enforcing one-result batches; fork mode decision | S5, from wake-ups per batch |
| Machine-wide agent count (caps are per session; the global rule's table is per machine) | S5, from the ledger |
| Transparent heavy queue | when the trigger in 7.3 fires |
| Battery, quota, watchdog, wait design, reviewer `Not checked` enforcement | S6 |
| Codex, Hermes, AGY dispatch | out of scope by the 2026-12-09 decision |

## 17. Sources

- Mod API types and reference shipped with the desktop engine 2.1.335 (bundled `plugin-authoring`
  skill, `types/claude-code.d.ts`, `reference.md`): `agent.spawn` input, result, deny, workflow and
  resume rules; "a hook that fails is skipped"; `HookBudget` (10 s own time, `$` calls not counted);
  `AgentInfo`, `AgentStatus`, "a workflow's agents … carry ids no list names"; Agent tool input schema
  with `effort`; `agent.report`; `prompt.compose`; `$.process.run`.
- `claude plugin validate` on CLI 2.1.337 against a throwaway skeleton in the session scratchpad (static).
- For the amendment, from the same types file: `AgentSpawnInput` (what a hook may rewrite; `resume`:
  "a hook can only refuse it"; `workflow`: `prompt` and `model` only), the `$.agent` namespace
  (`spawn`, `call`, `list`, `limits`, `register`; no stop), `$.turn.abort` (main loop), `$.session.send`,
  agent definition fields `skills`, `maxTurns`, `autoCompactWindow`, `AgentReportInput.text`.
- claude-api skill bundled with 2.1.335 (model table cached 2026-11-03): prices, effort defaults and
  the cost guidance quoted in 3.1 and 5.2. The live pricing page was not fetched.
- Local data read for section 13: `~/.claude/projects/*/…/subagents/` (791 transcripts and meta
  files), main-session transcripts of the last 7 days (tool-call names only),
  `~/.local/state/f8-ship/ledger.jsonl`, `evidence/session/agent-config/e1-pilot-20261205/RESULT.md`,
  `docs/F8-AGENT-SCHEDULER-PLAN-20261205.md`, `scripts/f8_dispatch_analyze.py`, `scripts/f8_scoreboard.py`.
- For sections 5.5 and 14: agent-skills `router/{route,phases,cli}.mjs`, `router/registry.json`,
  `skills/agent-router/SKILL.md`, `hooks/{hooks.json,core.mjs,worker.txt}`, `scripts/install-claude.sh`
  (the copy in `~/.local/state/agent-skills/`); `~/.claude/settings.json` (`env`, `enabledPlugins`),
  `~/.claude/plugins/installed_plugins.json` and cache sizes, `/root/.local/share/agent-skills/.pinned-commit`;
  GPU `core-src/f8-tools/local-bin/f8-rules` (structure and checks), `core-src/git-hooks/f8-ship`
  (owed logic, by search), `core-src/claude-hooks/install-wiring.py` (header), `f8-redline-rs/install.sh`
  (by search), `core-src/f8-tools/README.md` (direction of the installed copies).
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

## 18. Not checked

- The mod on the terminal CLI (2.1.337, not signed in) and on 2.1.339; P2 and P5.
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
- Probes P7, P8 and P9: a line appended to `prompt` under auto mode, a session held open across an
  update, and the verdict line as the end of `agent.report` text. P7 and P9 passed on 2026-12-10 (section 9); P8 is open.
- Whether a rewritten `subagentType` may name a type registered with `$.agent.register` in the same
  session, which would replace variant files; not needed by this design.
- Every label in section 13: no review verdict and no review-to-author link was checked by hand; 112
  of 219 reviews could not be classified; kinds in the replay are a proxy from agent types.
- The cost units: list prices from the skill's cached table, not the live page; cache-write premiums
  ignored; subscription weighting unknown; the units for `sonnet`/`high` and `haiku` are assumptions.
- The simulation used a uniform prior and a break-even of 0.115; other true rates, drifting rates and
  scopes that disagree were not simulated.
- Whether the worker will load a skill it is handed, and whether any skill changes an outcome.
- The `audience` of each of the 26 registry entries beyond the four named; that classification is
  agent-skills' to make and review.
- agent-skills `router/model-plan.mjs`, `tool-plan.mjs`, `hooks/band/*`, its tests and its
  `docs/dynamic-routing.md`; whether it will accept slice F.
- `f8-ship` beyond its owed and merge paths; where exactly the owed step fits in `do_merge`.
- `f8-rules sync` internals; whether `claude plugin` keeps a previous commit in the cache after an update.
- How the redline `ship` rule treats a command named `f8-deploy` (it should need the user's pass as a
  deployment; not verified).
- The official effort and pricing pages (only the skill's cached text was read).
- No test suite, build or model evaluation was run. Nothing was installed, deployed or committed.
