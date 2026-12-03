# Hermes Luna Subagent SOP

> Model choice across channels: see `dispatch-roster` (2026-11-28; it takes precedence over the model IDs below).

## Runtime identity (set by CLI, never by prompt)
- Standard scout/writer: `-m gpt-6-luna-900k --provider openai-codex --reasoning <level>`. Pick the level per task (see `dispatch-roster`); `max` only for the hardest diagnosis/design. Valid levels (`hermes chat --help`, 2026-12-02): `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`, `ultra`.
- Prompt text such as “think deeply” does not set reasoning.
- Use the existing authenticated session; report an authentication block without reading credentials or changing login.
- On the installed v0.23.4, `--format stream-json` rejects `--run-budget` before the model call even though the parser lists it. For a bounded run use classic `--cli --oneshot -Q`; the classic launch passes the budget to session creation. Check both accepted source and a real result. Do not change global config or security settings to make a probe pass.
- Re-run `hermes chat --help` after Hermes upgrades/profile changes; do not assume historical flags remain valid.
- Per-invocation flags are mandatory even if `agent.reasoning_effort=max` globally.

## Concurrency/session invariants
- Concurrency: limits live in `dispatch-roster` (synced block); do not restate numbers here. Excess runs in batches; start the next only after one exits and its result is confirmed. No new launch if MemAvailable is under the gate.
- Every subagent = fresh independent session + separate `${TMPDIR:?}/<task>.prompt` and report path; identify it by the `session_id` Hermes prints.
- `--source` must be a known value: use `--source tool`, which keeps the run out of user session lists. **Custom tags (e.g. `--source my-task`) make the gateway refuse session creation → `invalid_params` "Hermes 無法建立模型連線"** (bisected 2026-11-28; `tool` and `cli` work).
- Never `--resume`/`--continue`; never share parent mutable session/tool state.
- Parent carries context through explicit prompt/authority/evidence only.

## Standard read-only scout invocation
```bash
hermes chat \
  --cli --oneshot -Q \
  --query-file "${TMPDIR:?}/task.prompt" \
  -m gpt-6-luna-900k \
  --provider openai-codex \
  --reasoning <level> \
  --max-turns <bounded-turns> \
  --run-budget <bounded-seconds> \
  --source tool \
  --in <authority-worktree>
```
- Preload `-s serena-projects` only for symbol work that needs it; the former `spec-grounded-review` preload is archived. Hand off an independent deliverable and a decisive check rather than asking the child to repeat the parent query. Launch bounded jobs with `background=true, notify=true`; do not keep polling a live notifying job. If Hermes loses the process handle, verify the recorded OS PID before launching any replacement.
- Read-only scout prompt: exact branch+HEAD; authority files first; Serena-first bounded symbols; explicit no source/doc mutation, build/device/install/commit/push; concise output contract.
- Use registered Serena project names when available; avoid path activation that creates repo-local project state.
- Output only conclusion, minimum `path:line`/symbol evidence, relevant symbols, unknowns, architecture risk flag. Parent persists durable evidence.

## Writer isolation
- `ONE WRITER = ONE INDEPENDENT SESSION = ONE LINKED WORKTREE`; never concurrent writers in one worktree.
- Parent is the sole worktree creator. Before dispatch it synchronously creates the named linked worktree/branch, then verifies path exists, exact branch, exact base HEAD, `git status --short`, and `git diff --check`.
- Child agents never decide whether a worktree is needed and never run `-w/--worktree`. Writer invocation always uses `--in <parent-verified-linked-worktree>`; this removes the check-then-create race and prevents nested worktrees.
- Parent must complete creation+verification before any writer process is launched; near-simultaneous dispatch is forbidden.
- Before mutation: exact branch, HEAD, clean/approved status, `git diff --check`, explicit allowed/forbidden files and architecture scope.
- No `--yolo`; no reset-hard, checkout-discard, restore-discard, clean, force-push. Stop on scope expansion.
- Hermes / external-CLI writers only (Claude `f8-implementer` commits on its own branch per its agent file): Writer leaves changes uncommitted for parent review; runs only authorized checks and returns changed files/functions, diff, build/test output, deviations, risk, next qualification.

## Parent absorption/verification
- Child facts are advisory; architecture/ownership/fence/lifecycle authorization stays with parent authority.
- Verify child model/provider/reasoning from invocation; verify exact HEAD and report existence.
- After scout, run `git status --short` + `git diff --check`. Serena/clangd may leave `.cache/`/`.serena/`; inspect and remove only exact generated paths, then recheck.
- After writer, read actual diff and execute real build/tests; never accept claimed PASS from summary alone.
- External/device state changes require read-back verification. Stable/daily-driver redlines flow into every child prompt.
- **Crash/Failure verification**: When a scout investigates a runtime failure or crash, require verification of the faulting address against `/proc/$PID/maps` (Native ELF vs dynamic JIT/VM anon space) before declaring a native regression. If PC is outside native code (e.g. `dalvik-jit-code-cache`), classify as `OBSERVED / VM-JIT-CLASS` and stop; never task a child worker with writing speculative C/C++ fixes for unlocalizable JIT faults.

## Architecture-risk disposition
- `ARCHITECTURE RISK FLAG: NONE`: parent may absorb facts, but still performs normal source/diff verification.
- Any non-`NONE` flag freezes dependent writer/build/device dispatch. Parent routes ownership, fence, queue ABI, cross-thread lifecycle, teardown, generation/epoch, or completion-contract questions to the architecture authority for decisive source review.
- A scout never clears its own risk flag by recommendation. Dispatch resumes only after the parent records an explicit `AUTHORIZED`, `HOLD`, or `BLOCKED` verdict.
- Security, credential, Stable/daily-driver, destructive, or user-decision risks escalate to the human; architecture uncertainty alone remains with the architecture authority.

## Report archival and cleanup
- `${TMPDIR:?}/<task>.prompt` and `${TMPDIR:?}/<task>.txt` are per-session transport files, not durable authority.
- Parent first verifies report/session/HEAD consistency, then copies the concise packet to the project’s canonical `evidence/session/<area>/` location and updates an index containing task, session ID, model, provider, reasoning, source branch/HEAD, and durable report path.
- Large raw logs go under that gate’s bounded `raw/` evidence directory only when needed to re-derive the result; do not paste them into summaries.
- Never delete prompt/report/cache files while the child PID is alive. After durable archive and gate absorption, only exact transport files and confirmed Serena/clangd-generated caches may be removed; do not use broad cleanup.
- Rejected diffs/reports remain labeled read-only evidence and never become baseline authority by archival alone.

## Failure handling
- A wait-window timeout with `process_running=true` is not a child failure: do not retry; keep the slot occupied and wait/poll/inspect the recorded PID.
- `--run-budget` or `--max-turns` exit with a complete final packet is accepted as bounded completion; if only the report-file write was missed, parent may persist the captured final packet after checking it.
- Read-only scout exits without a usable packet: diagnose first. At most one fresh retry with new scratch paths if a different route can address the failure; do not retry a quota refusal. Otherwise take over the authorized work or record the specific external `BLOCKED` item; never loop.
- Writer timeout/kill/missing report is never auto-retried. First verify OS PID, worktree diff, and report path. If PID survives, keep the writer slot occupied. If it exited, freeze the worktree for parent review; a new writer requires a new explicit dispatch decision and a separately parent-prepared linked worktree.
- Lost background handle is not proof of exit: check OS PID/report/worktree first.
- Missing report with surviving PID: do not start a second writer.
- Preserve rejected diffs as read-only evidence; never promote them to baseline without parent verdict.
