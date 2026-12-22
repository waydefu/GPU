// f8-route: asks the `f8-route` CLI about every agent about to start and applies the answer (docs/F8-ROUTE-DESIGN-20261210.md,
// 5.3 to 5.8, 8.3 and 14.11). It moves JSON between the host and the CLI: no policy lives here. It fails open: whatever goes
// wrong, the agent starts exactly as the caller wrote it, unless FAULT_MAX_AGENTS agents it knows of already run. Only a valid
// `hold` answer, or that fixed ceiling while the CLI gives no answer, refuses one.
import type { AgentSpawnInput, EngineInterface, ProcessRunResult, Register, TurnCompleteReason } from 'claude-code'

// DECIDE_TIMEOUT_MS and WORKFLOW_WAIT_S mirror decide.timeout_ms and hold.workflow_wait_s in scripts/f8_dispatch_params.json;
// test_f8_route_mod_static.py compares them.
const DECIDE_TIMEOUT_MS = 6_000
// A workflow agent without a `turn.complete` for two hours: its event was missed, and it must not hold a slot for ever.
const WORKFLOW_STALE_MS = 7_200_000
// The same bound for an agent remembered in `live`: its end may have been missed while the host's list could not be read.
const LIVE_STALE_MS = WORKFLOW_STALE_MS
// Asked once per session. A slow start costs a few seconds; a lost status line costs the whole session.
const STATUS_TIMEOUT_MS = 5_000
const PROMPT_BYTES = 65_536
const LINE_PREFIX = '[f8-route] '
const LINE_MAX = 400
// Seconds a held workflow agent waits inside the hook for a free slot before it is refused: a refusal would lose its piece,
// because `agent()` throws. 90 s is what probe P6 tested; 0 turns the wait off, and a hold is then a plain hold.
const WORKFLOW_WAIT_S: number = 90
const WORKFLOW_WAIT_STEP_S = 15
// While `decide` gives no answer the memory protection is gone: then at most this many agents the mod knows of run at once.
const FAULT_MAX_AGENTS = 2
// How long the count of those agents may wait for the host's list before it takes the agents remembered.
const COUNT_TIMEOUT_MS = 1_000
const AGENTS_MAX = 500
// Spawns in a row that failed after this module set the same model, before it stops setting that model.
const MODEL_FAILS_MAX = 3

// kind: the kind word of the description, so that a spawn still waiting for its answer is classed as `decide` will class it.
type Slot = { type: string; class?: string; kind?: string; agentId?: string }
// isFinishOwed: a workflow agent raises no `agent.report`, so its finish is taken from its `turn.complete`.
// hint: the CLI's line for a description prefix that named no kind, put above the agent's first report and then dropped.
type Agent = Slot & { agentId: string; dispatch: string | null; at: number; isFinishOwed: boolean; hint?: string }
type Decision = {
  id: string | null
  class?: string
  hold?: string
  model?: string
  type?: string
  line?: string
  badLine: boolean
  hint?: string
  badHint: boolean
}

class Fault extends Error {
  constructor(readonly kind: string) {
    super(kind)
  }
}

const REPORT_STATUS: Record<TurnCompleteReason, string> = { answer: 'completed', aborted: 'stopped', refusal: 'failed', error: 'failed' }

const text = (v: unknown) => (typeof v === 'string' && v !== '' ? v : undefined)

/** The first 64 kB of the brief, in bytes. */
const head = (prompt: string) =>
  new TextDecoder().decode(new TextEncoder().encode(prompt.slice(0, PROMPT_BYTES)).subarray(0, PROMPT_BYTES))

// KIND_RE of scripts/f8_route.py: only this one word of the description leaves the module in a slot.
const KIND_RE = /^\s*([a-z][a-z-]{1,24})(\+[0-9])?(:\s|\uff1a)/i

/** Exit 0 with `proceed` or exit 1 with a `hold` that has a text; anything else is a fault (a crash of Python also exits 1). */
const parse = ({ exitCode, stdout }: ProcessRunResult): Decision => {
  if (exitCode !== 0 && exitCode !== 1) throw new Fault(`exit_${exitCode}`)
  let d
  try {
    d = JSON.parse(stdout)
  } catch {
    throw new Fault('bad_json')
  }
  const hold = exitCode === 1 && d?.decision === 'hold' ? text(d.hold?.text) : undefined
  if (d?.schema !== 2 || (hold === undefined && !(exitCode === 0 && d.decision === 'proceed'))) throw new Fault('bad_answer')
  const isOneLine = (v: string | undefined) => v === undefined || (v.startsWith(LINE_PREFIX) && v.length <= LINE_MAX && !v.includes('\n'))
  const line = text(d.skills_line)
  const hint = text(d.kind_hint)
  const badLine = !isOneLine(line)
  const badHint = !isOneLine(hint)
  return {
    id: text(d.id) ?? null,
    class: text(d.class),
    hold,
    model: text(d.model),
    type: text(d.type),
    line: badLine ? undefined : line,
    badLine,
    hint: badHint ? undefined : hint,
    badHint,
  }
}

// This module is loaded once a session, so its state is the session's. The host follows `$` only into top-level functions.
const pending = new Set<Slot>() // spawns on their way: five parallel calls reach the hook before any agent is listed (probe P3)
const agents = new Map<string, Agent>() // the last AGENTS_MAX agents this module saw start, also after their first finish
const workflow = new Map<string, Agent>() // running workflow agents: the host does not list them
// The host's last readable list, plus the starts and less the reports since. Counted only while the list cannot be read.
const live = new Map<string, Slot & { at: number }>()
let status: string | undefined
let staleBases: string[] = []
let isBaseKnown = false // status-line has compared the variants with the live base files
// The host settles a spawn once and does not say why one failed: a variant it does not know, a model it cannot use, but also
// its own agent limit, a worktree that cannot be made, a stop. So one failure never switches the policy off.
const refusedBases = new Set<string>() // a spawn sent as a variant of this base failed: that base gets no variant again
const modelFails = new Map<string, number>() // failures in a row of spawns sent with a model of ours
let isToasted = false
// The agent types this session can start. A spawn rewritten to a type it does not know is lost: the host refuses it and takes
// no second answer. So a variant is only named after the host has offered it (an older plugin or an allowlist may lack it).
const offered = new Set<string>()

const cli = async ($: EngineInterface, args: string[], input: unknown, timeoutMs: number) => {
  const home = await $.env.get('HOME')
  // cwd: the session's own directory may be a worktree that is gone, and then nothing would start.
  return $.process.run([`${home}/.local/bin/f8-route`, ...args], { stdin: JSON.stringify(input), timeoutMs, cwd: home })
}

/** One ledger row, never awaited by a hook: a lost row costs nothing but the row. */
const note = async ($: EngineInterface, what: 'start' | 'finish' | 'error', row: Record<string, unknown>) => {
  try {
    await cli($, ['note', what], { session: await $.session.id(), ...row }, DECIDE_TIMEOUT_MS)
  } catch {
    // the CLI is missing or stuck; the spawn and the report do not depend on it
  }
}

/** Only a fixed word is logged, never an error's own message: it could hold the brief. */
const kindOf = (err: unknown) => (err instanceof Fault ? err.kind : 'failed')

/** One toast a session, when an agent starts as the caller wrote it because of a fault. */
const toast = ($: EngineInterface, where: string, kind: string) => {
  if (isToasted) return
  isToasted = true
  $.ui.toast(`f8-route 出錯（${where}：${kind}），這次沒有套用；代理照原本的寫法啟動`)
}

/** An error row and the toast. */
const fault = ($: EngineInterface, where: string, err: unknown) => {
  const kind = kindOf(err)
  void note($, 'error', { where, kind })
  toast($, where, kind)
}

const faultText = (kind: string, n: number) =>
  `f8-route HOLD fault: f8-route gave no answer (${kind}), and ${n} agents are already running; without it at most ${FAULT_MAX_AGENTS} run at once. Nothing was started.\n`
  + 'Fallback: do this piece inline, or dispatch it after a running agent reports.'

/**
 * The agents that count against the caps now: the host's list, and the workflow agents it does not list. A list that cannot be
 * read is not an empty one: then the agents this module remembers are counted and the CLI is told that the count is a guess.
 */
const running = async ($: EngineInterface, now: number) => {
  const before = [...live.keys()] // an agent that starts while the list is on its way stays remembered
  let listed: (Slot & { agentId: string })[] | undefined
  try {
    // Also caught: a host that dropped or reshaped the call throws here at once instead of rejecting.
    listed = (await $.agent.list())
      .filter(a => a.kind === 'local_agent' && ['pending', 'running', 'waiting'].includes(a.status))
      .map(a => ({ type: a.type, class: agents.get(a.id)?.class, kind: agents.get(a.id)?.kind, agentId: a.id }))
  } catch {
    void note($, 'error', { where: 'agent.list', kind: 'failed' })
  }
  if (listed) {
    for (const id of before) live.delete(id)
    for (const a of listed) live.set(a.agentId, { ...a, at: now })
  } else {
    for (const [id, a] of live) if (now - a.at > LIVE_STALE_MS) live.delete(id)
  }
  for (const a of workflow.values()) {
    if (now - a.at <= WORKFLOW_STALE_MS) continue
    workflow.delete(a.agentId)
    void note($, 'error', { where: 'workflow', kind: 'stale_id' })
  }
  return { isKnown: listed !== undefined, slots: [...(listed ?? live.values()), ...workflow.values()] }
}

/** `slots` and the earlier spawns still on their way that are not among them. */
const counted = (slots: Slot[], earlier: Slot[]) => {
  const ids = new Set(slots.map(a => a.agentId))
  return slots.length + earlier.filter(s => pending.has(s) && (s.agentId === undefined || !ids.has(s.agentId))).length
}

/** The same count from what the module remembers alone: no host call, so none of the hook's budget. */
const remembered = (earlier: Slot[]) => counted([...live.values(), ...workflow.values()], earlier)

/** The agents the mod knows of besides this spawn: those `running` returns, and the earlier spawns still on their way. */
const known = async ($: EngineInterface, earlier: Slot[], now: number) => {
  const done = new AbortController()
  // A list that does not come within COUNT_TIMEOUT_MS: the agents remembered, as for a list that cannot be read.
  const late = $.clock.sleep(COUNT_TIMEOUT_MS, { signal: done.signal }).then(
    () => undefined,
    () => new Promise<never>(() => {}),
  )
  let slots: Slot[]
  try {
    slots = (await Promise.race([running($, now), late]))?.slots ?? [...live.values(), ...workflow.values()]
  } finally {
    done.abort()
  }
  return counted(slots, earlier)
}

/** The bases whose variants must not be used: those status-line found changed, and this one while nothing vouches for its variant. */
const stale = (e: AgentSpawnInput) => {
  // An offer is the main loop's: an agent with its own allowlist may not be able to dispatch what the session can.
  const isUsable = isBaseKnown && e.parentAgentId === undefined && !refusedBases.has(e.subagentType)
    && [...offered].some(t => t.startsWith(`f8-route:${e.subagentType}-`))
  return isUsable || e.workflow || staleBases.includes(e.subagentType) ? staleBases : [...staleBases, e.subagentType]
}

const ask = async ($: EngineInterface, e: AgentSpawnInput, earlier: Slot[], now: number) => {
  const ahead = earlier.filter(s => pending.has(s)) // a waiting spawn asks again: those that started since are in `run`
  const [session, version, { isKnown, slots: run }] = await Promise.all([$.session.id(), $.session.version().catch(() => undefined), running($, now)])
  const ids = new Set(run.map(a => a.agentId))
  const slot = ({ type, class: cls, kind }: Slot) => ({ type, class: cls, kind })
  return parse(
    await cli(
      $,
      ['decide'],
      {
        schema: 2,
        session,
        tool_use_id: e.tool_use_id,
        type: e.subagentType,
        description: e.description,
        prompt: head(e.prompt),
        model: e.model ?? null,
        effort: null, // the event does not carry the call's effort
        parent_model: e.parentModel,
        parent_agent: e.parentAgentId ?? null,
        background: e.background,
        workflow: e.workflow ? { run: e.workflow.runId, index: e.workflow.agentIndex } : null,
        running: run.map(slot),
        running_unknown: !isKnown,
        // One that started while the list was on its way is in one of the two, not in both and not in neither.
        pending: ahead.filter(s => (s.agentId === undefined ? pending.has(s) : !ids.has(s.agentId))).map(slot),
        stale_bases: stale(e),
        host_version: version?.version ?? null,
      },
      DECIDE_TIMEOUT_MS,
    ),
  )
}

/** `ask` within the limit of design 10 (DECIDE_TIMEOUT_MS), the host calls included. */
const decide = async ($: EngineInterface, e: AgentSpawnInput, earlier: Slot[], now: number) => {
  const done = new AbortController()
  const late = $.clock.sleep(DECIDE_TIMEOUT_MS, { signal: done.signal }).then(
    () => Promise.reject(new Fault('timeout')),
    () => new Promise<never>(() => {}), // ended early, or no clock: the timeout of $.process.run still stands
  )
  try {
    return await Promise.race([ask($, e, earlier, now), late])
  } finally {
    done.abort()
  }
}

// The brief could be read two ways, so the agent asked and did nothing: the first line with text is exactly this. The rule of
// f8-handoff-check.py, which reads the same reports.
const UNCLEAR_RE = /^(?:[ \t\r]*\n)*F8-BRIEF: UNCLEAR[ \t\r]*(?:\n|$)/

/**
 * Exactly one row per report: status, usage, whether it only asks about its brief, and the review verdict if the text ends with
 * one; nothing else of the text.
 */
const finish = async ($: EngineInterface, agentId: string, report: string, row: Record<string, unknown>) => {
  const verdict = /(?:^|\n)F8-REVIEW: (APPROVE|BLOCK) ([0-9a-f]{7,40})\s*$/.exec(report)
  const agent = agents.get(agentId) // a resumed agent keeps its id, so its second report has the dispatch of the first
  if (agent) agent.isFinishOwed = false
  await note($, 'finish', {
    agent_id: agentId,
    id: agent?.dispatch ?? null,
    type: agent?.type ?? null,
    ...row,
    verdict: verdict?.[1] ?? null,
    verdict_sha: verdict?.[2] ?? null,
    unclear: UNCLEAR_RE.test(report),
  })
}

export const register: Register = on => {
  on('agent.spawn', async ($, e, next) => {
    if (e.resume || e.fork || e.isTeammate) return next(e)
    // Before any await, so that of two spawns sent together the second one sees the first.
    const earlier = [...pending]
    const mine: Slot = { type: e.subagentType, kind: KIND_RE.exec(e.description)?.[1]?.toLowerCase() }
    pending.add(mine)
    try {
      const now = await $.clock.now().catch(() => Date.now())
      let d: Decision | undefined
      let lost: string | undefined // why the first question got no answer
      let n = 0 // the agents the mod knows of, counted while there is no answer
      try {
        try {
          d = await decide($, e, earlier, now)
          mine.class = d.class
        } catch (err) {
          lost = kindOf(err)
          void note($, 'error', { where: 'decide', kind: lost })
          n = await known($, earlier, now)
        }
        // While it waits it stays in `pending`, so a later spawn cannot take the slot it waits for; it never counts itself.
        // Without an answer it waits the same way for the count to fall below FAULT_MAX_AGENTS, or for an answer.
        for (let waited = 0; (d ? d.hold : n >= FAULT_MAX_AGENTS) && e.workflow && waited < WORKFLOW_WAIT_S; waited += WORKFLOW_WAIT_STEP_S) {
          // Not $.clock.sleep, which spends the hook's 10 s budget.
          const isSlept = await $.process.run(['sleep', String(WORKFLOW_WAIT_STEP_S)], { cwd: await $.env.get('HOME') }).then(() => true, () => false)
          if (!isSlept || next.signal.aborted) break // aborted: the run was stopped, nobody waits for this agent any more
          // The decide race waits on $.clock, which spends the hook's own budget: a question that could outrun it ends the wait
          // with the last hold instead of leaving the spawn to the host's overrun handling.
          const canAsk = next.budget.remainingMs >= DECIDE_TIMEOUT_MS + 1_000
          if (d && !canAsk) break
          const at = await $.clock.now().catch(() => Date.now())
          if (canAsk) {
            try {
              d = await decide($, e, earlier, at)
              mine.class = d.class
            } catch (err) {
              // The last answer was a hold, most likely for want of memory: a question without an answer does not lift it.
              // Without any answer the first question's row already says so: no row per step.
              if (d) void note($, 'error', { where: 'decide_again', kind: kindOf(err) })
            }
          }
          // Still no answer: count again. A first question that timed out has spent most of the budget, so the wait must not
          // depend on asking: when even the host's list could outrun it, the agents remembered are counted, which costs none.
          if (!d) n = next.budget.remainingMs >= COUNT_TIMEOUT_MS + 1_000 ? await known($, earlier, at) : remembered(earlier)
        }
      } catch (err) {
        // A fault of the wait itself lifts nothing: a hold already given stands, and without an answer the count stands,
        // never below the agents remembered.
        const kind = kindOf(err)
        if (d?.hold) void note($, 'error', { where: 'wait', kind })
        else {
          if (lost === undefined) void note($, 'error', { where: 'decide', kind })
          lost ??= kind
          d = undefined
          n = Math.max(n, remembered(earlier))
        }
      }
      if (d?.hold) return { deny: d.hold }
      if (!d && n >= FAULT_MAX_AGENTS) {
        void note($, 'error', { where: 'fault_ceiling', kind: lost! }) // the refusal itself, beside the row of the question
        return { deny: faultText(lost!, n) }
      }
      if (!d) toast($, 'decide', lost!)
      if (d?.badLine) void note($, 'error', { where: 'skills_line', kind: 'bad_line' })
      if (d?.badHint) void note($, 'error', { where: 'kind_hint', kind: 'bad_line' })
      const isOurs = e.model === undefined
      const model = isOurs && d?.model !== undefined && (modelFails.get(d.model) ?? 0) < MODEL_FAILS_MAX ? d.model : undefined
      const isVariantOk = isOurs && !e.workflow && d?.type !== undefined && !stale(e).includes(e.subagentType)
      const type = isVariantOk && offered.has(d!.type!) ? d!.type : undefined
      // The CLI was told this base has a variant, and named one the session does not offer: its row says more than was done.
      if (isVariantOk && type === undefined) void note($, 'error', { where: 'variant', kind: 'not_offered' })
      const line = d?.line
      const out = await next({
        ...e,
        ...(model !== undefined && { model }),
        ...(type !== undefined && { subagentType: type }),
        ...(line !== undefined && { prompt: e.prompt + '\n\n' + line }),
      }).catch(err => {
        // This spawn cannot be saved; the caller gets the host's refusal and may send it again. A stopped run is nobody's fault.
        if (next.signal.aborted) throw err
        if (type !== undefined) {
          refusedBases.add(e.subagentType)
          void note($, 'error', { where: 'spawn', kind: 'variant_failed' })
          $.ui.toast(`f8-route：${e.subagentType} 以較高思考程度的版本啟動失敗，請重派；這個會話之後對它不再換版本`)
        } else if (model !== undefined) {
          const fails = (modelFails.get(model) ?? 0) + 1
          modelFails.set(model, fails)
          if (fails === MODEL_FAILS_MAX) {
            void note($, 'error', { where: 'spawn', kind: 'model_failed' })
            $.ui.toast(`f8-route：指定 ${model} 的派工連續 ${fails} 次啟動失敗，這個會話之後不再指定它`)
          }
        }
        throw err
      })
      if (model !== undefined && out.agentId !== undefined) modelFails.delete(model)
      if (out.agentId !== undefined) {
        mine.agentId = out.agentId
        // A workflow agent raises no `agent.report`, so its hint has nowhere to go: the ledger row is all that says it.
        const hint = e.workflow ? undefined : d?.hint
        const agent = { ...mine, agentId: out.agentId, dispatch: d?.id ?? null, at: now, isFinishOwed: !!e.workflow, hint }
        agents.set(agent.agentId, agent)
        if (agents.size > AGENTS_MAX) agents.delete(agents.keys().next().value!)
        if (e.workflow) workflow.set(agent.agentId, agent)
        else live.set(agent.agentId, { type: e.subagentType, class: mine.class, kind: mine.kind, agentId: agent.agentId, at: now })
        void note($, 'start', { id: agent.dispatch, agent_id: agent.agentId, model_resolved: out.model })
      }
      return out
    } finally {
      pending.delete(mine)
    }
  }).catch(($, e, next) => next(e))

  on('agent.offer', async ($, e, next) => {
    const out = await next(e)
    if (out.isOffered) offered.add(e.agent)
    else offered.delete(e.agent)
    return out
  }).catch(($, e, next) => next(e))

  on('agent.report', async ($, e, next) => {
    live.delete(e.agentId)
    const out = await next(e)
    const row = async () => {
      const a = (await $.agent.list().catch(() => [])).find(a => a.id === e.agentId)
      const effort = a?.effort === undefined ? null : String(a.effort)
      await finish($, e.agentId, e.text, { type: e.subagentType, status: e.status, model: a?.model ?? null, effort, tokens: a?.tokenCount ?? null })
    }
    void row()
    // Above the report, where the caller reads it: the verdict line stays the last line. Once: a resumed agent keeps its id.
    const agent = agents.get(e.agentId)
    if (agent?.hint === undefined || out.consumed !== undefined) return out
    const hint = agent.hint
    agent.hint = undefined
    return { ...out, text: `${hint}\n\n${out.text}` }
  }).catch(($, e, next) => next(e))

  on('turn.complete', ($, e, next) => {
    const agent = e.agentId === undefined ? undefined : agents.get(e.agentId)
    if (e.agentId !== undefined) {
      workflow.delete(e.agentId)
      live.delete(e.agentId) // a list read just before this can have put an agent back that had already reported
    }
    if (agent?.isFinishOwed) {
      const u = e.usage
      // Each token that entered the context once, plus the output: close to what the host's list shows for other agents.
      const tokens = u ? u.input_tokens + u.cache_creation_input_tokens + u.output_tokens : null
      void finish($, agent.agentId, e.answer, { status: REPORT_STATUS[e.reason], model: u?.model ?? null, effort: null, tokens })
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('session.start', async ($, e, next) => {
    try {
      const run = await cli($, ['status-line', '--json', '--variants', `${$.plugin.root}/agents/variants.json`], null, STATUS_TIMEOUT_MS)
      if (run.exitCode !== 0) throw new Fault(`exit_${run.exitCode}`)
      const answer = JSON.parse(run.stdout)
      status = text(answer?.text)
      isBaseKnown = Array.isArray(answer?.stale_bases)
      staleBases = Array.isArray(answer?.stale_bases) ? answer.stale_bases.filter((b: unknown) => typeof b === 'string') : []
    } catch (err) {
      fault($, 'status-line', err)
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('prompt.compose', async ($, e, next) => {
    const out = await next(e)
    if (status === undefined) return out
    return { ...out, sections: [...out.sections, { id: 'f8-route:status', text: status, scope: 'session' as const }] }
  }).catch(($, e, next) => next(e))
}
