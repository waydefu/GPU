// Frozen tests of slice B (docs/F8-ROUTE-DESIGN-20261210.md, section 11), run by `claude plugin test`. The numbers are those of
// the document; W1 to W5 cover what the probes of 2026-12-10 added (the bounded wait, and the finish of workflow agents).
import type { AgentInfo, AgentSpawnInput, On, TurnCompleteInput } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'

type Json = Record<string, any>
type Reply = { exitCode: number; stdout: string } | Promise<{ exitCode: number; stdout: string }>

const LINE = '[f8-route] Skills for this piece: agent-skills:ponytail. Load each with the Skill tool when you reach the step it covers; skip one that does not apply.'
const HOLD = 'f8-route HOLD cap: 3 writer agents running, cap 3 at MemAvailable 3421 MB. Not now.'
const origin = { plugin: 'engine', tier: 'core' } as const
// Mirrors DECIDE_TIMEOUT_MS of register.ts and decide.timeout_ms of the parameters; test_f8_route_mod_static.py compares the three.
const DECIDE_TIMEOUT_MS = 6_000

const proceed = (over: Json = {}): Reply => ({
  exitCode: 0,
  stdout: JSON.stringify({ schema: 2, id: 'd-3f9a1c2b7e10', decision: 'proceed', class: 'writer', model: null, type: null, skills_line: null, hold: null, ...over }),
})
const held = (over: Json = {}): Reply => ({
  exitCode: 1,
  stdout: JSON.stringify({ schema: 2, id: 'd-aaaaaaaaaaaa', decision: 'hold', class: 'writer', model: 'sonnet', type: null, skills_line: LINE, hold: { reason: 'cap', text: HOLD }, ...over }),
})

const input = (over: Partial<AgentSpawnInput> = {}): AgentSpawnInput => ({
  tool_use_id: 'toolu_1',
  prompt: 'Work in .claude/worktrees/x. 驗收：scripts/test_x.py',
  description: 'implement: add a flag',
  subagentType: 'f8-implementer',
  provider: origin,
  parentModel: 'claude-opus-5-5',
  background: true,
  fork: false,
  ...over,
})
const inWorkflow = (agentIndex: number, over: Partial<AgentSpawnInput> = {}) =>
  input({ subagentType: 'workflow-subagent', workflow: { runId: 'wf_1', agentIndex }, ...over })

const listed = (id: string, over: Partial<AgentInfo> = {}) =>
  ({ id, type: 'f8-implementer', description: 'x', status: 'running', kind: 'local_agent', taskStatus: 'running', label: 'x', startTime: 0, cwd: '/', tokenCount: 7, tokenSamples: [], ...over }) as AgentInfo

const ended = (agentId: string, answer = 'done', over: Json = {}) =>
  ({ answer, durationMs: 1, isAborted: false, turnId: 't', agentId, reason: 'answer', ...over }) as TurnCompleteInput

/** The world beneath the plugin: the CLI (`decide` answers each request), the host's agents and the engine's own spawn. */
const world = (on: On, decide: (req: Json, n: number) => Reply = () => proceed(), over: { status?: () => Reply; notes?: () => Reply; list?: () => AgentInfo[] | Promise<AgentInfo[]>; version?: () => any; spawn?: (e: AgentSpawnInput) => any; sleepFails?: number; fails?: () => string | undefined } = {}) => {
  // `fails` names a call of the clock (clock.now) that rejects from then on: the mock is registered through this wrapper.
  const faulty = ((name: string, handler: (...a: any[]) => any) =>
    on(name as any, (async (...a: any[]) => {
      if (over.fails?.() === name) throw new Error(`${name} failed`)
      return handler(...a)
    }) as any)) as On
  const clock = mock.clock(faulty)
  mock.env(on, { HOME: '/home/u' })
  const seen = { asked: [] as Json[], notes: [] as { what: string; row: Json }[], spawned: [] as AgentSpawnInput[], slept: 0, argv: [] as string[][], inits: [] as Json[], toasts: 0 }
  on('session.id', () => ({ value: 's-1' }) as any)
  on('session.version', () => (over.version ?? (() => ({ value: { version: '2.1.335' } })))() as any)
  on('agent.list', async () => ({ value: await (over.list ?? (() => []))() }) as any)
  on('ui.toast', () => {
    seen.toasts++
    return { value: undefined } as any
  })
  on('process.run', async (_$, e: any) => {
    const argv = e.argv as string[]
    const stdin = e.init?.stdin
    seen.argv.push([...argv])
    seen.inits.push({ cwd: e.init?.cwd, timeoutMs: e.init?.timeoutMs })
    if (argv[0] === 'sleep') {
      seen.slept += Number(argv[1])
      if (over.sleepFails) {
        await clock.sleep(over.sleepFails)
        throw new Error('aborted')
      }
      await clock.sleep(Number(argv[1]) * 1000)
      return { value: { exitCode: 0, stdout: '', stderr: '' } } as any
    }
    const base = { stderr: '', isStdoutTruncated: false, isStderrTruncated: false }
    if (argv[1] === 'note') {
      seen.notes.push({ what: argv[2]!, row: JSON.parse(stdin) })
      return { value: { ...base, ...(await (over.notes ?? (() => ({ exitCode: 0, stdout: '' })))()) } } as any
    }
    if (argv[1] === 'status-line') return { value: { ...base, ...(await (over.status ?? (() => ({ exitCode: 0, stdout: JSON.stringify({ text: 'F8-ROUTE on.', stale_bases: [] }) })))()) } } as any
    seen.asked.push(JSON.parse(stdin))
    return { value: { ...base, ...(await decide(seen.asked.at(-1)!, seen.asked.length)) } } as any
  })
  on('agent.spawn', (_$, e) => {
    seen.spawned.push(e as AgentSpawnInput)
    return over.spawn?.(e as AgentSpawnInput) ?? { model: 'claude-sonnet-5-5', agentId: `a${seen.spawned.length}` }
  })
  on('agent.offer', (_$, e) => ({ isOffered: e.description !== 'hidden' }))
  on('agent.report', (_$, e) => ({ text: e.text }))
  on('turn.complete', (_$, e) => ({ text: e.answer }))
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'x', scope: 'shared' }, { id: 'memory', text: 'y', scope: 'session' }] }) as any)
  const noted = (what: string) => seen.notes.filter(n => n.what === what).map(n => n.row)
  return { ...seen, seen, clock, noted }
}
const start = { cwd: '/', surface: null, isInteractive: false }
const HIGH = 'f8-route:f8-implementer-high'
const offer = (agent: string) => ({ agent, description: 'x', source: 'plugin', provider: origin })
/** A session as it is at the first spawn: status-line has answered, and the host has offered the variant. */
const ready = async ($: any) => {
  await $.session.start(start)
  await $.agent.offer(offer(HIGH))
}

test('1 the model of the answer reaches the host, and a start row follows', async ($, on) => {
  const w = world(on, () => proceed({ model: 'haiku' }))
  const out = await $.agent.spawn(input())
  await w.clock.settle()
  expect(w.spawned[0]!.model).toBe('haiku')
  expect(out.agentId).toBe('a1')
  expect(w.argv[0]).toEqual(['/home/u/.local/bin/f8-route', 'decide'])
  expect(w.noted('start')).toEqual([{ session: 's-1', id: 'd-3f9a1c2b7e10', agent_id: 'a1', model_resolved: 'claude-sonnet-5-5' }])
})

test('1b the request is the one of section 8.2, with the brief cut at 64 kB and on stdin only', async ($, on) => {
  const w = world(on, () => proceed(), { list: () => [listed('b1', { type: 'f8-reviewer' }), listed('b2', { status: 'completed' }), listed('b3', { kind: 'in_process_teammate' })] })
  await $.agent.spawn(inWorkflow(3, { prompt: '字'.repeat(70_000), parentAgentId: 'p1' }))
  const { prompt, ...rest } = w.asked[0]!
  expect(rest).toEqual({
    schema: 2, session: 's-1', tool_use_id: 'toolu_1', type: 'workflow-subagent', description: 'implement: add a flag', model: null, effort: null,
    parent_model: 'claude-opus-5-5', parent_agent: 'p1', background: true, workflow: { run: 'wf_1', index: 3 }, running: [{ type: 'f8-reviewer' }],
    running_unknown: false, pending: [], stale_bases: [], host_version: '2.1.335',
  })
  expect(new TextEncoder().encode(prompt).length).toBeLessThanOrEqual(65_538) // a character cut in half reads as U+FFFD, 3 bytes
  expect(prompt.length).toBeGreaterThan(21_000)
  expect(JSON.stringify(w.argv)).not.toContain('字')
})

test('2 an explicit model is left alone', async ($, on) => {
  const w = world(on, () => proceed({ model: 'haiku', type: HIGH }))
  await ready($)
  await $.agent.spawn(input({ model: 'opus' }))
  expect(w.spawned[0]!.model).toBe('opus')
  expect(w.spawned[0]!.subagentType).toBe('f8-implementer')
  expect(w.asked[0]!.model).toBe('opus')
})

test('3 RED a hold refuses the spawn with its text', async ($, on) => {
  const w = world(on, () => held())
  expect(await $.agent.spawn(input())).toEqual({ deny: HOLD })
  expect(w.spawned).toHaveLength(0)
  expect(w.seen.slept).toBe(0)
})

const faults: [string, () => Reply, string][] = [
  ['the CLI is missing', () => Promise.reject(new Error('ENOENT')), 'failed'],
  ['exit 2', () => ({ exitCode: 2, stdout: '' }), 'exit_2'],
  ['not JSON', () => ({ exitCode: 0, stdout: 'Traceback' }), 'bad_json'],
  ['a crash that exits 1', () => ({ exitCode: 1, stdout: '' }), 'bad_json'],
  ['a hold with exit 0', () => ({ exitCode: 0, stdout: (held() as Json).stdout }), 'bad_answer'],
  ['a hold without a text', () => held({ hold: { reason: 'cap' } }), 'bad_answer'],
  ['another schema', () => proceed({ schema: 3 }), 'bad_answer'],
]
for (const [name, reply, kind] of faults)
  test(`4 RED fail-open: ${name}`, async ($, on) => {
    const w = world(on, reply)
    const e = input()
    expect((await $.agent.spawn(e)).agentId).toBe('a1')
    await w.clock.settle()
    expect(w.spawned).toEqual([e])
    expect(w.noted('error')).toEqual([{ session: 's-1', where: 'decide', kind }])
    expect(w.seen.toasts).toBe(1)
  })

test('4 RED fail-open: no answer within DECIDE_TIMEOUT_MS', async ($, on) => {
  const w = world(on, () => new Promise<never>(() => {}))
  const e = input()
  const out = $.agent.spawn(e)
  await w.clock.advance(DECIDE_TIMEOUT_MS - 1)
  expect(w.spawned).toHaveLength(0)
  await w.clock.advance(1)
  expect((await out).agentId).toBe('a1')
  await w.clock.settle()
  expect(w.spawned).toEqual([e])
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'decide', kind: 'timeout' }])
})

// Design 14.11 item 2: without an answer at most FAULT_MAX_AGENTS (2) agents the mod knows of run at once.
const never = () => new Promise<never>(() => {})
const two = () => [listed('b1'), listed('b2')]

for (const n of [0, 1])
  test(`F1 no answer with ${n} agent(s) running: the agent starts as written`, async ($, on) => {
    const w = world(on, never, { list: () => two().slice(0, n) })
    const e = input()
    const out = $.agent.spawn(e)
    await w.clock.advance(DECIDE_TIMEOUT_MS)
    expect((await out).agentId).toBe('a1')
    await w.clock.settle()
    expect(w.spawned).toEqual([e])
    expect([w.noted('error'), w.seen.toasts]).toEqual([[{ session: 's-1', where: 'decide', kind: 'timeout' }], 1])
  })

test('F2 RED no answer with 2 running: a main-loop spawn is refused at once', async ($, on) => {
  const w = world(on, never, { list: two })
  const out = $.agent.spawn(input())
  await w.clock.advance(DECIDE_TIMEOUT_MS)
  const { deny } = await out
  expect(deny).toBe(
    'f8-route HOLD fault: f8-route gave no answer (timeout), and 2 agents are already running; without it at most 2 run at once. Nothing was started.\n'
    + 'Fallback: do this piece inline, or dispatch it after a running agent reports.',
  )
  await w.clock.settle()
  expect([w.spawned.length, w.seen.slept, w.seen.toasts]).toEqual([0, 0, 0])
  // The question's row, and the refusal's own.
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'decide', kind: 'timeout' }, { session: 's-1', where: 'fault_ceiling', kind: 'timeout' }])
})

test('F2b RED an earlier spawn still on its way counts', async ($, on) => {
  const w = world(on, (_req, n) => (n === 1 ? never() : { exitCode: 2, stdout: '' }), { list: () => two().slice(0, 1) })
  const first = $.agent.spawn(input())
  const second = await $.agent.spawn(input({ tool_use_id: 'toolu_2' }))
  expect(second.deny).toStartWith('f8-route HOLD fault: f8-route gave no answer (exit_2), and 2 agents')
  await w.clock.advance(DECIDE_TIMEOUT_MS)
  expect((await first).agentId).toBe('a1')
})

test('F3 RED no answer with 2 running in a workflow: it waits, and starts as written when one ends', async ($, on) => {
  let list = two()
  const w = world(on, never, { list: () => list })
  const out = $.agent.spawn(inWorkflow(1))
  await w.clock.advance(DECIDE_TIMEOUT_MS)
  expect(w.spawned).toHaveLength(0)
  list = two().slice(0, 1)
  await w.clock.advance(15_000)
  await w.clock.advance(DECIDE_TIMEOUT_MS) // the second question has no answer either
  expect((await out).agentId).toBe('a1')
  await w.clock.settle()
  expect(w.spawned).toEqual([inWorkflow(1)])
  // One row for the question that got no answer: the questions of the wait add none.
  expect(w.noted('error').map(r => [r.where, r.kind])).toEqual([['decide', 'timeout']])
  expect(w.seen.toasts).toBe(1)
})

test('F3b an answer during the wait is followed as usual', async ($, on) => {
  const w = world(on, (_req, n) => (n === 1 ? { exitCode: 2, stdout: '' } : proceed({ model: 'haiku' })), { list: two })
  const out = $.agent.spawn(inWorkflow(1))
  await w.clock.advance(15_000)
  expect((await out).agentId).toBe('a1')
  await w.clock.settle()
  expect([w.spawned[0]!.model, w.seen.toasts, w.noted('error').length]).toEqual(['haiku', 0, 1])
})

test('F4 RED no answer with 2 running throughout: a workflow agent is refused after the wait, never before', async ($, on) => {
  const w = world(on, () => ({ exitCode: 2, stdout: '' }), { list: two })
  let isSettled = false
  const out = $.agent.spawn(inWorkflow(1))
  void out.then(() => (isSettled = true))
  for (let i = 0; i < 5; i++) await w.clock.advance(15_000)
  expect(isSettled).toBe(false)
  await w.clock.advance(15_000)
  expect((await out).deny).toStartWith('f8-route HOLD fault: f8-route gave no answer (exit_2), and 2 agents are already running;')
  await w.clock.settle()
  expect([w.seen.slept, w.asked.length, w.spawned.length, w.seen.toasts]).toEqual([90, 7, 0, 0])
  expect(w.noted('error').filter(r => r.where === 'decide')).toHaveLength(1)
})

const tried = ($: any, e = input()) => $.agent.spawn(e).then(() => 'started', () => 'refused')

test('F4b RED no answer with 2 running, and the clock cannot be read during the wait: refused at the ceiling, not started', async ($, on) => {
  let fails: string | undefined
  const w = world(on, () => ({ exitCode: 2, stdout: '' }), { list: two, fails: () => fails })
  const out = $.agent.spawn(inWorkflow(1))
  await w.clock.advance(1)
  fails = 'clock.now'
  for (let i = 0; i < 6; i++) await w.clock.advance(15_000)
  expect((await out).deny).toStartWith('f8-route HOLD fault: f8-route gave no answer (exit_2), and 2 agents are already running;')
  await w.clock.settle()
  expect([w.seen.slept, w.spawned.length, w.seen.toasts]).toEqual([90, 0, 0])
  expect(w.noted('error').map(r => [r.where, r.kind])).toEqual([['decide', 'exit_2'], ['fault_ceiling', 'exit_2']])
})

test('4b RED a spawn sent as a variant that fails is lost once, is said, and that base gets no variant again', async ($, on) => {
  const w = world(on, () => proceed({ model: 'sonnet', type: HIGH, skills_line: LINE }), {
    spawn: e => (e.subagentType === HIGH ? Promise.reject(new Error('names no agent')) : undefined),
  })
  await ready($)
  // The test host reports a failed hook beneath in its own words; what counts is that the spawn is refused and not sent twice.
  expect(await tried($)).toBe('refused')
  expect(w.spawned).toHaveLength(1)
  await w.clock.settle()
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'spawn', kind: 'variant_failed' }])
  expect(w.seen.toasts).toBe(1)
  expect(await tried($)).toBe('started')
  expect(w.asked[1]!.stale_bases).toEqual(['f8-implementer'])
  expect(w.spawned.at(-1)).toEqual(input({ model: 'sonnet', prompt: `${input().prompt}\n\n${LINE}` }))
})

test('4g RED one failed start does not turn the policy off; three in a row with our model stop that model', async ($, on) => {
  let isBroken = true
  const w = world(on, req => proceed({ model: req.description.startsWith('find') ? 'haiku' : 'sonnet' }), {
    spawn: e => (isBroken && e.model === 'sonnet' ? Promise.reject(new Error('Agent worktree could not be created')) : undefined),
  })
  expect([await tried($), await tried($)]).toEqual(['refused', 'refused'])
  isBroken = false
  expect(await tried($)).toBe('started') // a start in between: the count begins again
  isBroken = true
  expect([await tried($), await tried($)]).toEqual(['refused', 'refused'])
  await w.clock.settle()
  expect([w.spawned.every(e => e.model === 'sonnet'), w.notes.filter(n => n.what === 'error').length, w.seen.toasts]).toEqual([true, 0, 0])
  expect(await tried($)).toBe('refused')
  await w.clock.settle()
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'spawn', kind: 'model_failed' }])
  expect(w.seen.toasts).toBe(1)
  expect(await tried($)).toBe('started')
  expect(w.spawned.at(-1)!.model).toBeUndefined()
  await $.agent.spawn(input({ description: 'find: x' }))
  expect(w.spawned.at(-1)!.model).toBe('haiku') // another model is still set
})

test('4h RED an agent started by another agent gets the model, not a variant', async ($, on) => {
  const w = world(on, () => proceed({ model: 'sonnet', type: HIGH }))
  await ready($)
  await $.agent.spawn(input({ parentAgentId: 'p1' }))
  expect(w.asked[0]!.stale_bases).toEqual(['f8-implementer'])
  expect(w.spawned).toEqual([input({ parentAgentId: 'p1', model: 'sonnet' })])
})

test('4j RED a variant other than the one offered is not named, and that is logged', async ($, on) => {
  const w = world(on, () => proceed({ model: 'sonnet', type: HIGH }))
  await $.session.start(start)
  await $.agent.offer(offer('f8-route:f8-implementer-xhigh'))
  await $.agent.spawn(input())
  await w.clock.settle()
  expect(w.spawned).toEqual([input({ model: 'sonnet' })])
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'variant', kind: 'not_offered' }])
})

test('4c RED a variant is not named unless the session offers it and its base is known to be unchanged', async ($, on) => {
  let status: Reply = { exitCode: 2, stdout: '' }
  const w = world(on, () => proceed({ model: 'sonnet', type: HIGH }), { status: () => status })
  await ready($)
  await $.agent.spawn(input()) // offered, but status-line failed
  status = { exitCode: 0, stdout: JSON.stringify({ text: null, stale_bases: [] }) }
  await $.session.start(start)
  await $.agent.spawn(input())
  expect(w.asked.map(r => r.stale_bases)).toEqual([['f8-implementer'], []])
  expect(w.spawned[1]!.subagentType).toBe(HIGH)
})

test('4d RED a variant the session does not offer is not named, and the CLI is told', async ($, on) => {
  const w = world(on, () => proceed({ model: 'sonnet', type: HIGH }))
  await $.session.start(start)
  await $.agent.offer(offer('f8-route:f8-scout-high'))
  await $.agent.spawn(input())
  expect(w.asked[0]!.stale_bases).toEqual(['f8-implementer'])
  expect(w.spawned).toEqual([input({ model: 'sonnet' })])
})

test('4f RED a variant that is taken back is not named any more', async ($, on) => {
  const w = world(on, () => proceed({ model: 'sonnet', type: HIGH }))
  await ready($)
  expect(await $.agent.offer({ ...offer(HIGH), description: 'hidden' })).toEqual({ isOffered: false })
  await $.agent.spawn(input())
  expect(w.spawned).toEqual([input({ model: 'sonnet' })])
})

test('4e a refusal by a hook beneath is passed on as it is', async ($, on) => {
  const w = world(on, () => proceed({ model: 'sonnet' }), { spawn: () => ({ deny: 'not today' }) })
  expect(await $.agent.spawn(input())).toEqual({ deny: 'not today' })
  await w.clock.settle()
  expect([w.spawned.length, w.notes.length, w.seen.toasts]).toEqual([1, 0, 0])
})

test('5 a resume, a fork and a teammate are not sent to the CLI', async ($, on) => {
  const w = world(on, () => held())
  for (const over of [{ resume: { agentId: 'a9' } }, { fork: true }, { isTeammate: true as const }]) await $.agent.spawn(input(over))
  await w.clock.settle()
  expect(w.argv).toHaveLength(0)
  expect(w.spawned).toHaveLength(3)
})

const report = (over: Json = {}) => ({ agentId: 'a1', subagentType: 'f8-reviewer', provider: origin, status: 'completed' as const, text: 'the report', ...over })

test('6 RED a report is delivered unchanged, also when the note fails', async ($, on) => {
  const w = world(on, () => proceed(), { notes: () => Promise.reject(new Error('gone')) })
  expect(await $.agent.report(report())).toEqual({ text: 'the report' })
  await w.clock.settle()
  expect(w.noted('finish')).toHaveLength(1)
})

test('6 RED a report does not wait for a note that hangs', async ($, on) => {
  let release = () => {}
  const w = world(on, () => proceed(), { notes: () => new Promise(r => (release = () => r({ exitCode: 0, stdout: '' }))) })
  expect(await $.agent.report(report())).toEqual({ text: 'the report' })
  await w.clock.settle()
  release() // the runner would wait for it
})

test('7 RED of two spawns sent together the second sees the first', async ($, on) => {
  const w = world(on, req => (req.pending.length ? held() : proceed()))
  const [a, b] = await Promise.all([$.agent.spawn(input()), $.agent.spawn(input({ tool_use_id: 'toolu_2' }))])
  expect([a.deny, b.deny]).toEqual([undefined, HOLD])
  expect(w.spawned).toHaveLength(1)
  expect((await $.agent.spawn(input())).deny).toBeUndefined() // both reservations are gone
})

test('7b RED a spawn still waiting for its answer sends the kind word of its description, and nothing else of it', async ($, on) => {
  const w = world(on, async req => {
    await w.clock.sleep(100) // both questions are open at the same time
    return proceed({ class: req.pending.length ? 'writer' : 'readonly' })
  })
  const first = $.agent.spawn(inWorkflow(1, { description: 'Explore+1： the callers of parse' }))
  const second = $.agent.spawn(inWorkflow(2, { description: 'no kind here' }))
  const third = $.agent.spawn(input({ tool_use_id: 'toolu_3' }))
  await w.clock.advance(100)
  await Promise.all([first, second, third])
  expect(w.asked[1]!.pending).toEqual([{ type: 'workflow-subagent', kind: 'explore' }])
  expect(w.asked[2]!.pending).toEqual([{ type: 'workflow-subagent', kind: 'explore' }, { type: 'workflow-subagent' }])
  expect(JSON.stringify(w.asked[2]!.pending)).not.toContain('callers')
})

test('8 the status section is last and session-scoped, and absent when status-line failed', async ($, on) => {
  let isBroken = false
  const w = world(on, () => proceed(), { status: () => (isBroken ? { exitCode: 2, stdout: '' } : { exitCode: 0, stdout: JSON.stringify({ text: 'F8-ROUTE on.', stale_bases: null }) }) })
  const facts = { model: 'm', promptModel: 'm', surfaces: [], tools: [], outputStyle: null, traits: [] }
  expect((await $.prompt.compose(facts)).sections).toHaveLength(2)
  await $.session.start(start)
  expect((await $.prompt.compose(facts)).sections.at(-1)).toEqual({ id: 'f8-route:status', text: 'F8-ROUTE on.', scope: 'session' })
  expect(w.argv[0]!.slice(0, 4)).toEqual(['/home/u/.local/bin/f8-route', 'status-line', '--json', '--variants'])
  expect(w.argv[0]![4]).toEndWith('/agents/variants.json')
})

test('8b no status section when status-line failed', async ($, on) => {
  const w = world(on, () => proceed(), { status: () => ({ exitCode: 2, stdout: '' }) })
  expect(await $.session.start(start)).toEqual({ cwd: '/' })
  expect((await $.prompt.compose({ model: 'm', promptModel: 'm', surfaces: [], tools: [], outputStyle: null, traits: [] })).sections).toHaveLength(2)
  await w.clock.settle()
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'status-line', kind: 'exit_2' }])
})

test('9 the variant of the answer is applied, but not to a workflow agent', async ($, on) => {
  const w = world(on, () => proceed({ model: 'sonnet', type: HIGH }))
  await ready($)
  await $.agent.spawn(input())
  await $.agent.spawn(inWorkflow(1))
  expect(w.spawned.map(e => [e.subagentType, e.model])).toEqual([['f8-route:f8-implementer-high', 'sonnet'], ['workflow-subagent', 'sonnet']])
})

test('10 RED a workflow agent counts as running, with its class, until its turn.complete', async ($, on) => {
  const w = world(on, () => proceed({ class: 'readonly' }))
  await $.agent.spawn(inWorkflow(1))
  await $.agent.spawn(input())
  await $.turn.complete(ended('a1'))
  await $.agent.spawn(input())
  expect(w.asked.map(r => r.running)).toEqual([[], [{ type: 'workflow-subagent', class: 'readonly', kind: 'implement' }], []])
})

test('10b a workflow agent without an event for two hours is dropped and logged', async ($, on) => {
  const w = world(on)
  await $.agent.spawn(inWorkflow(1))
  await w.clock.advance(7_200_000)
  await $.agent.spawn(input())
  await w.clock.advance(1)
  await $.agent.spawn(input())
  await w.clock.settle()
  expect(w.asked.map(r => r.running.length)).toEqual([0, 1, 0])
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'workflow', kind: 'stale_id' }])
})

test('11 the line follows the brief after one empty line, for a workflow agent too', async ($, on) => {
  const w = world(on, () => proceed({ skills_line: LINE }))
  await $.agent.spawn(input())
  await $.agent.spawn(inWorkflow(1))
  for (const e of w.spawned) expect(e.prompt).toBe(`${input().prompt}\n\n${LINE}`)
})

for (const [name, line] of [['no line', null], ['a line of another form', 'Skills: x'], ['a line over 400 characters', '[f8-route] '.padEnd(401, 'x')]] as const)
  test(`11 RED ${name}: the brief is untouched`, async ($, on) => {
    const w = world(on, () => proceed({ skills_line: line, model: 'sonnet' }))
    await $.agent.spawn(input())
    await w.clock.settle()
    expect(w.spawned).toEqual([input({ model: 'sonnet' })])
    expect(w.noted('error')).toEqual(line === null ? [] : [{ session: 's-1', where: 'skills_line', kind: 'bad_line' }])
  })

test('12 only the verdict, its sha and the usage of a report are noted', async ($, on) => {
  const w = world(on, () => proceed(), { list: () => [listed('a1', { type: 'f8-reviewer', status: 'completed', model: 'claude-opus-5-5', effort: 'high' })] })
  await $.agent.spawn(input({ subagentType: 'f8-reviewer' }))
  await $.agent.report(report({ text: 'SECRET finding\nF8-REVIEW: BLOCK abc1234' }))
  await $.agent.report(report({ text: 'F8-REVIEW: BLOCK abc1234\nnot the end', status: 'failed' }))
  await w.clock.settle()
  const row = { session: 's-1', agent_id: 'a1', id: 'd-3f9a1c2b7e10', type: 'f8-reviewer', model: 'claude-opus-5-5', effort: 'high', tokens: 7 }
  expect(w.noted('finish')).toEqual([
    { ...row, status: 'completed', verdict: 'BLOCK', verdict_sha: 'abc1234', unclear: false },
    { ...row, status: 'failed', verdict: null, verdict_sha: null, unclear: false },
  ])
  expect(JSON.stringify(w.notes)).not.toContain('SECRET')
})

test('12b a report whose first line with text is F8-BRIEF: UNCLEAR is noted as unclear, its questions are not', async ($, on) => {
  const w = world(on)
  const yes = ['F8-BRIEF: UNCLEAR', 'F8-BRIEF: UNCLEAR\n1. SECRET?', '\n  \nF8-BRIEF: UNCLEAR \r\n1. SECRET?']
  const no = ['F8-BRIEF: UNCLEAR about SECRET', 'Done.\nF8-BRIEF: UNCLEAR', ' F8-BRIEF: UNCLEAR', '> F8-BRIEF: UNCLEAR', '']
  for (const text of [...yes, ...no]) {
    await $.agent.spawn(input())
    await $.agent.report(report({ text }))
    await w.clock.settle()
  }
  await $.agent.spawn(inWorkflow(1))
  await $.turn.complete(ended(`a${yes.length + no.length + 1}`, yes[1]))
  await w.clock.settle()
  expect(w.noted('finish').map(r => r.unclear)).toEqual([...yes.map(() => true), ...no.map(() => false), true])
  expect(JSON.stringify(w.notes)).not.toContain('SECRET')
})

test('13 stale_bases of status-line go with every later request', async ($, on) => {
  const w = world(on, () => proceed(), { status: () => ({ exitCode: 0, stdout: JSON.stringify({ text: 'F8-ROUTE on.', stale_bases: ['f8-scout'] }) }) })
  await ready($)
  await $.agent.spawn(input())
  await $.agent.spawn(input())
  expect(w.asked.map(r => r.stale_bases)).toEqual([['f8-scout'], ['f8-scout']])
})

test('W1 a held workflow agent asks again every 15 s, never counts itself, and starts when a slot is free', async ($, on) => {
  const w = world(on, (_req, n) => (n < 3 ? held() : proceed()))
  const out = $.agent.spawn(inWorkflow(1))
  await w.clock.advance(15_000)
  expect(w.spawned).toHaveLength(0)
  await w.clock.advance(15_000)
  expect((await out).agentId).toBe('a1')
  expect(w.asked.map(r => r.pending)).toEqual([[], [], []])
  expect(w.asked.map(r => r.running)).toEqual([[], [], []])
})

test('W2 the wait is bounded at 90 s and then a plain hold', async ($, on) => {
  const w = world(on, () => held())
  const out = $.agent.spawn(inWorkflow(1))
  for (let i = 0; i < 6; i++) await w.clock.advance(15_000)
  expect(await out).toEqual({ deny: HOLD })
  expect([w.seen.slept, w.asked.length, w.spawned.length]).toEqual([90, 7, 0])
})

test('W2b RED a question without an answer keeps the last hold', async ($, on) => {
  const w = world(on, (_req, n) => (n === 2 ? Promise.reject(new Error('no memory')) : n === 3 ? new Promise<never>(() => {}) : n < 5 ? held() : proceed()))
  const out = $.agent.spawn(inWorkflow(1))
  await w.clock.advance(15_000)
  expect(w.spawned).toHaveLength(0)
  for (const ms of [15_000, DECIDE_TIMEOUT_MS, 15_000, 15_000]) await w.clock.advance(ms)
  expect((await out).agentId).toBe('a1')
  await w.clock.settle()
  expect(w.noted('error').map(r => [r.where, r.kind])).toEqual([['decide_again', 'failed'], ['decide_again', 'timeout']])
})

test('W2d RED a clock that cannot be read during the wait does not lift the hold', async ($, on) => {
  let fails: string | undefined
  const w = world(on, () => held(), { fails: () => fails })
  const out = $.agent.spawn(inWorkflow(1))
  await w.clock.advance(1)
  fails = 'clock.now'
  for (let i = 0; i < 6; i++) await w.clock.advance(15_000)
  expect(await out).toEqual({ deny: HOLD })
  expect([w.seen.slept, w.spawned.length]).toEqual([90, 0])
})

test('W2c RED a sleep that cannot start ends the wait with the hold', async ($, on) => {
  const w = world(on, () => held(), { sleepFails: 1 })
  const out = $.agent.spawn(inWorkflow(1))
  await w.clock.advance(1)
  expect(await out).toEqual({ deny: HOLD })
  expect([w.asked.length, w.spawned.length]).toEqual([1, 0])
})

test('W3 RED two waiting spawns do not both take the last slot', async ($, on) => {
  let isFull = true
  const w = world(on, async req => {
    await w.clock.sleep(200) // both questions are open at the same time
    return isFull || req.pending.length + req.running.length > 0 ? held({ class: 'readonly' }) : proceed({ class: 'readonly' })
  })
  const first = $.agent.spawn(inWorkflow(1))
  const second = $.agent.spawn(inWorkflow(2))
  await w.clock.advance(200)
  isFull = false
  await w.clock.advance(15_200)
  expect((await first).agentId).toBe('a1')
  expect(w.spawned).toHaveLength(1)
  const last = () => w.asked.filter(r => r.workflow.index === 2).at(-1)!
  expect([...last().pending, ...last().running]).toEqual([{ type: 'workflow-subagent', class: 'readonly', kind: 'implement' }])
  await $.turn.complete(ended('a1'))
  await w.clock.advance(15_200)
  expect((await second).agentId).toBe('a2')
})

for (const sleepFails of [0, 6_000])
  test(
    `W4 a wait whose run is stopped starts nothing and frees its place${sleepFails ? ', also when its sleep is cut' : ''}`,
    {
      plugins: [
        {
          name: 'stopper',
          tier: 'prepend',
          register(on) {
            // A hook above that answers while the one beneath is still at work aborts it, as a stopped run does.
            on('agent.spawn', { description: 'stop: me' }, async ($, e, next) => {
              void next(e).catch(() => {})
              await $.clock.sleep(5_000)
              return { deny: 'stopped' }
            })
          },
        },
      ],
    },
    async ($, on) => {
      const w = world(on, req => (req.workflow ? held() : proceed()), { sleepFails })
      const out = $.agent.spawn(inWorkflow(1, { description: 'stop: me' }))
      await w.clock.advance(5_000)
      expect(await out).toEqual({ deny: 'stopped' })
      for (let i = 0; i < 7; i++) await w.clock.advance(15_000)
      expect([w.asked.length, w.spawned.length, w.noted('error').length]).toEqual([1, 0, 0])
      await $.agent.spawn(input())
      expect(w.asked.at(-1)!.pending).toEqual([])
    },
  )

test('W5 RED exactly one finish per review: from turn.complete in a workflow, from agent.report elsewhere', async ($, on) => {
  const w = world(on)
  const answer = 'fine\nF8-REVIEW: APPROVE abc1234'
  const usage = { input_tokens: 1, output_tokens: 20, cache_read_input_tokens: 4_000, cache_creation_input_tokens: 300, model: 'claude-opus-5-5' }
  await $.agent.spawn(inWorkflow(1))
  await $.turn.complete(ended('a1', answer, { usage }))
  await $.agent.spawn(input({ subagentType: 'f8-reviewer' }))
  await $.agent.report(report({ agentId: 'a2', text: answer }))
  await $.turn.complete(ended('a2', answer, { usage }))
  await $.turn.complete({ ...ended('x'), agentId: undefined } as TurnCompleteInput)
  await w.clock.settle()
  expect(w.noted('finish').map(r => [r.agent_id, r.status, r.verdict, r.verdict_sha])).toEqual([
    ['a1', 'completed', 'APPROVE', 'abc1234'],
    ['a2', 'completed', 'APPROVE', 'abc1234'],
  ])
  expect(w.noted('finish')[0]).toMatchObject({ id: 'd-3f9a1c2b7e10', type: 'workflow-subagent', model: 'claude-opus-5-5', tokens: 321 })
})

test('W6 a resumed reviewer keeps its dispatch id; the table is bounded', async ($, on) => {
  const w = world(on, (_req, n) => proceed({ id: `d-${String(n).padStart(12, '0')}` }))
  await $.agent.spawn(input({ subagentType: 'f8-reviewer' }))
  await $.agent.report(report({ text: 'F8-REVIEW: BLOCK abc1234' }))
  await $.agent.spawn(input({ subagentType: 'f8-reviewer', resume: { agentId: 'a1' } }))
  await $.agent.report(report({ text: 'F8-REVIEW: APPROVE abc1235' }))
  await w.clock.settle()
  expect(w.noted('finish').map(r => [r.id, r.verdict])).toEqual([['d-000000000001', 'BLOCK'], ['d-000000000001', 'APPROVE']])
  for (let i = 0; i < 500; i++) await $.agent.spawn(input())
  await $.agent.report(report())
  await $.agent.report(report({ agentId: 'a3' })) // a2 was the resume
  await w.clock.settle()
  expect(w.noted('finish').slice(2).map(r => r.id)).toEqual([null, 'd-000000000002'])
})

test('C1 every call of the CLI runs in HOME and within its time', async ($, on) => {
  const w = world(on, (_req, n) => (n === 1 ? held() : proceed()))
  await $.session.start(start)
  const out = $.agent.spawn(inWorkflow(1))
  await w.clock.advance(15_000)
  await out
  await w.clock.settle()
  expect(w.argv.map((a, i) => [a[1], w.inits[i]!.cwd, w.inits[i]!.timeoutMs])).toEqual([
    ['status-line', '/home/u', 5_000], ['decide', '/home/u', DECIDE_TIMEOUT_MS], ['15', '/home/u', undefined], ['decide', '/home/u', DECIDE_TIMEOUT_MS],
    ['note', '/home/u', DECIDE_TIMEOUT_MS],
  ])
})

test('C2 pending, running and waiting agents count, with the class of their own decision', async ($, on) => {
  let list: AgentInfo[] = []
  const w = world(on, () => proceed({ class: 'readonly' }), { list: () => list })
  await $.agent.spawn(input())
  list = [listed('a1'), listed('b1', { status: 'pending' }), listed('b2', { status: 'waiting' }), listed('b3', { status: 'failed' })]
  await $.agent.spawn(input())
  expect(w.asked[1]!.running).toEqual([{ type: 'f8-implementer', class: 'readonly', kind: 'implement' }, { type: 'f8-implementer' }, { type: 'f8-implementer' }])
})

for (const isListed of [true, false])
  test(`C3 RED an agent that starts while the list is on its way counts once (${isListed ? 'listed' : 'not listed yet'})`, async ($, on) => {
    let calls = 0
    const w = world(on, () => proceed({ class: 'writer' }), {
      list: async () => {
        if (++calls === 1) return []
        await w.clock.sleep(500)
        return isListed ? [listed('a1')] : []
      },
      spawn: async () => {
        const agentId = `a${w.spawned.length}`
        if (agentId === 'a1') await w.clock.sleep(200)
        return { model: 'claude-sonnet-5-5', agentId }
      },
    })
    const first = $.agent.spawn(input())
    const second = $.agent.spawn(input({ tool_use_id: 'toolu_2' }))
    for (let i = 0; i < 10; i++) await w.clock.advance(100)
    await Promise.all([first, second])
    expect([...w.asked[1]!.running, ...w.asked[1]!.pending]).toHaveLength(1)
  })

test('C4 RED without the list or the version the question is still asked', async ($, on) => {
  const w = world(on, () => proceed({ model: 'haiku' }), { list: () => Promise.reject(new Error('x')), version: () => Promise.reject(new Error('x')) })
  await $.agent.spawn(input())
  await w.clock.settle()
  expect([w.asked[0]!.running, w.asked[0]!.host_version, w.spawned[0]!.model]).toEqual([[], null, 'haiku'])
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'agent.list', kind: 'failed' }])
  await $.agent.report(report())
  await w.clock.settle()
  expect(w.noted('finish')).toHaveLength(1)
})

test('C4b RED an unreadable list is said to be unknown, and the agents remembered from before still count', async ($, on) => {
  let list: () => AgentInfo[] | Promise<AgentInfo[]> = () => [listed('b1', { type: 'f8-scout' })]
  const broken = () => Promise.reject(new Error('x'))
  const w = world(on, () => proceed({ class: 'writer' }), { list: () => list() })
  const scout = { type: 'f8-scout' }
  const writer = { type: 'f8-implementer', class: 'writer', kind: 'implement' }
  await $.agent.spawn(input()) // a1; the list holds b1
  list = broken
  await $.agent.spawn(input()) // a2
  await $.agent.spawn(input()) // a3
  await $.agent.report(report()) // a1 ended
  await $.agent.spawn(input()) // a4
  list = () => []
  await $.agent.spawn(input()) // a5: readable again, so nothing remembered counts
  list = broken
  await $.agent.spawn(input())
  await w.clock.settle()
  expect(w.asked.map(r => [r.running_unknown, r.running])).toEqual([
    [false, [scout]],
    [true, [scout, writer]],
    [true, [scout, writer, writer]],
    [true, [scout, writer, writer]],
    [false, []],
    [true, [writer]],
  ])
})

// Stands in for a host that dropped the call too: both throw outside the promise, which `.catch` on it would miss.
test('C4d RED a host whose list has another shape is an unknown count too, and its answer is obeyed', async ($, on) => {
  const w = world(on, () => held(), { list: () => ({}) as any })
  expect(await $.agent.spawn(input())).toEqual({ deny: HOLD })
  await w.clock.settle()
  expect(w.asked.map(r => r.running_unknown)).toEqual([true])
  expect(w.noted('error')).toEqual([{ session: 's-1', where: 'agent.list', kind: 'failed' }])
})

test('C4e RED an agent the list still shows between its report and its turn.complete is forgotten at the latter', async ($, on) => {
  let list: () => AgentInfo[] | Promise<AgentInfo[]> = () => []
  const w = world(on, () => proceed({ class: 'writer' }), { list: () => list() })
  await $.agent.spawn(input()) // a1
  await $.agent.report(report())
  list = () => [listed('a1')]
  await $.agent.spawn(input({ subagentType: 'f8-scout' })) // a2
  await $.agent.report(report({ agentId: 'a2' }))
  await $.turn.complete(ended('a1'))
  list = () => Promise.reject(new Error('x'))
  await $.agent.spawn(input())
  expect(w.asked[2]!.running).toEqual([])
})

test('C4c an agent remembered for over two hours without a readable list is dropped', async ($, on) => {
  const w = world(on, () => proceed({ class: 'writer' }), { list: () => Promise.reject(new Error('x')) })
  await $.agent.spawn(input())
  await w.clock.advance(7_200_001)
  await $.agent.spawn(input())
  expect(w.asked.map(r => r.running.length)).toEqual([0, 0])
})

test('C5 RED a spawn does not wait for its start row', async ($, on) => {
  let release = () => {}
  const w = world(on, () => proceed(), { notes: () => new Promise(r => (release = () => r({ exitCode: 0, stdout: '' }))) })
  expect((await $.agent.spawn(input())).agentId).toBe('a1')
  await w.clock.settle()
  release()
})

test('C6 a workflow agent has one finish, with the status its turn ended with', async ($, on) => {
  const w = world(on)
  const reasons = ['answer', 'aborted', 'refusal', 'error'] as const
  for (const [i, reason] of reasons.entries()) {
    await $.agent.spawn(inWorkflow(i))
    for (let n = 0; n < 2; n++) await $.turn.complete(ended(`a${i + 1}`, 'x', { reason }))
  }
  await w.clock.settle()
  expect(w.noted('finish').map(r => [r.agent_id, r.status])).toEqual([['a1', 'completed'], ['a2', 'stopped'], ['a3', 'failed'], ['a4', 'failed']])
})

test('C7 many faults, one toast', async ($, on) => {
  const w = world(on, () => ({ exitCode: 2, stdout: '' }))
  await $.agent.spawn(input())
  await $.agent.spawn(input())
  await w.clock.settle()
  expect([w.noted('error').length, w.seen.toasts]).toEqual([2, 1])
})

test('C8 RED a skills line of two lines is not appended', async ($, on) => {
  const w = world(on, () => proceed({ skills_line: `${LINE}\nAlso do this` }))
  await $.agent.spawn(input())
  expect(w.spawned).toEqual([input()])
})

test(
  'C9 RED a spawn that fails because its run was stopped counts against nothing',
  {
    plugins: [
      {
        name: 'stopper',
        tier: 'prepend',
        register(on) {
          on('agent.spawn', { description: 'stop: me' }, async ($, e, next) => {
            void next(e).catch(() => {})
            await $.clock.sleep(1_000)
            return { deny: 'stopped' }
          })
        },
      },
    ],
  },
  async ($, on) => {
    const w = world(on, () => proceed({ model: 'sonnet', type: HIGH }), {
      spawn: async e => {
        if (e.description !== 'stop: me') return { model: 'claude-sonnet-5-5', agentId: 'a9' }
        await w.clock.sleep(2_000)
        throw new Error('stopped while this spawn started')
      },
    })
    await ready($)
    const out = $.agent.spawn(input({ description: 'stop: me' }))
    await w.clock.advance(1_000)
    expect(await out).toEqual({ deny: 'stopped' })
    await w.clock.advance(2_000)
    await w.clock.settle()
    expect([w.notes.filter(n => n.what === 'error').length, w.seen.toasts]).toEqual([0, 0])
    await $.agent.spawn(input())
    expect([w.spawned.at(-1)!.subagentType, w.spawned.at(-1)!.model]).toEqual([HIGH, 'sonnet'])
  },
)

const HINT = '[f8-route] The description prefix "researc:" is not a dispatch kind, so this agent was not routed by kind: f8-route set no model, effort or skills. Closest kind: research-lead. Use a kind from the F8-ROUTE line of the system prompt.'

test('K1 the hint of an unknown kind goes above the first report of that agent, and the verdict is still read', async ($, on) => {
  const w = world(on, () => proceed({ kind_hint: HINT }))
  await $.agent.spawn(input({ description: 'researc: look', subagentType: 'f8-reviewer' }))
  expect(w.spawned[0]!.prompt).toBe(input().prompt) // the agent itself is not told
  expect(await $.agent.report(report({ text: 'found\nF8-REVIEW: BLOCK abc1234' }))).toEqual({ text: `${HINT}\n\nfound\nF8-REVIEW: BLOCK abc1234` })
  expect(await $.agent.report(report())).toEqual({ text: 'the report' }) // a resumed agent's next report: once is enough
  await w.clock.settle()
  expect(w.noted('finish').map(r => r.verdict)).toEqual(['BLOCK', null])
  expect(w.noted('error')).toEqual([])
})

for (const [name, hint] of [['a hint of another form', 'Use research-lead'], ['a hint of two lines', `${HINT}\nmore`], ['a hint over 400 characters', '[f8-route] '.padEnd(401, 'x')]] as const)
  test(`K1 RED ${name}: the report is unchanged`, async ($, on) => {
    const w = world(on, () => proceed({ kind_hint: hint }))
    await $.agent.spawn(input())
    expect(await $.agent.report(report())).toEqual({ text: 'the report' })
    await w.clock.settle()
    expect(w.noted('error')).toEqual([{ session: 's-1', where: 'kind_hint', kind: 'bad_line' }])
  })

test('K2 RED no hint without one in the answer, or for a workflow agent', async ($, on) => {
  let n = 0
  const w = world(on, () => proceed(n++ === 0 ? {} : { kind_hint: HINT }))
  await $.agent.spawn(input())
  expect(await $.agent.report(report())).toEqual({ text: 'the report' })
  await $.agent.spawn(inWorkflow(1))
  expect(await $.agent.report(report({ agentId: 'a2' }))).toEqual({ text: 'the report' })
  await w.clock.settle()
  expect(w.noted('error')).toEqual([])
})
