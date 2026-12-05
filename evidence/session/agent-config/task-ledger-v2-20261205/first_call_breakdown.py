#!/usr/bin/env python3
"""First-API-call input breakdown for Claude Code transcripts (read-only, streaming).
usage: first_call_breakdown.py <session-or-agent .jsonl> [...]   -> JSON lines to stdout
Method: first `api-request` row -> shapeHash row (system + tools) + `tail` blobs (messages).
Actual tokens: first `assistant` row with requestRef == that api-request id (input+cache_creation+cache_read).
Per-category sizes are CHARACTERS (json for tools, text for system/messages); tokens are an
ESTIMATE = chars/total_chars * actual_total (uniform chars-per-token assumption)."""
import json, re, sys, collections

MARK = [  # (regex, category) ; scanned per text block, span runs to the next marker
    (r'(?m)^SessionStart:[^\n]*hook success', 'hook注入(SessionStart等)'),
    (r'(?m)^# Environment$', '環境資訊'),
    (r'(?m)^# Output Style', '輸出風格'),
    (r'(?m)^# gitStatus', '環境資訊'),
    (r'(?m)^# currentDate', '環境資訊'),
    (r"Today's date is", '環境資訊'),
    (r'(?m)^You are operating in a git worktree', '環境資訊'),
    (r'The following deferred tools are now available', '延遲工具名稱清單'),
    (r'The following MCP servers are still connecting', '其他(MCP連線中提示)'),
    (r'(?m)^# MCP Server Instructions', 'MCP instructions'),
    (r'(?m)^## [\w\-\.]+$', 'MCP instructions'),
    (r'The following skills are available', '技能清單'),
    (r'Available agent types for the Agent tool', '子代理類型清單'),
    (r'(?m)^Attribution for git commits', '其他(commit署名提醒)'),
    (r'<tools-used-before-summary>', '其他'),
    (r'(?m)^Contents of [^\n]*\(', 'CLAUDE'),
    (r'(?m)^<system-reminder>\n(?=Codebase and user instructions)', '其他(wrapper)'),
]
MARK = [(re.compile(p), c) for p, c in MARK]

def claude_cat(line):
    m = re.match(r'Contents of (\S+)', line); p = m.group(1) if m else ''
    if '/memory/' in p or p.endswith('MEMORY.md'): return '記憶'
    if '/.claude/rules/' in p: return '專案規則(.claude/rules)'
    if p.startswith('/root/.claude/') and p.endswith('RTK.md'): return '全域CLAUDE.md(含@RTK.md)'
    if p.startswith('/root/.claude/'): return '全域CLAUDE.md(含@RTK.md)'
    if p.endswith('CLAUDE.local.md'): return '專案CLAUDE/AGENTS.md'
    return '專案CLAUDE/AGENTS.md'

def segment(text, default, reset=False):
    """split text into (category, nchars); marker categories persist until the next marker."""
    pos = []
    for rx, cat in MARK:
        for m in rx.finditer(text):
            c = cat
            if cat == 'CLAUDE':
                c = claude_cat(text[m.start():m.start() + 200])
            elif cat == 'MCP instructions':
                c = 'MCP instructions:' + text[m.start():m.start() + 60].split('\n')[0].lstrip('# ').strip()[:40]
            pos.append((m.start(), c))
    if reset:  # system prompt: any other top-level '# ' header ends a marker span
        pos += [(m.start(), default) for m in re.finditer(r'(?m)^# (?!Environment$)', text)]
    pos.sort()
    out = []; last = 0; cur = default
    for s, c in pos:
        if s > last: out.append((cur, text[last:s]))
        # a bare '## name' only counts as MCP when already inside MCP instructions
        if c.startswith('MCP instructions:') and not c.endswith('MCP Server Instructions') and not cur.startswith('MCP instructions'): c = cur
        last, cur = s, c
    out.append((cur, text[last:]))
    return out

def main_files(f):
    blobs = {}; shape = None; req = None; usage = None; shapes = {}
    for l in open(f):
        if req is None:
            if not l.startswith('{"type":"api-request'): continue
        elif '"requestRef"' not in l: continue
        d = json.loads(l); t = d.get('type')
        if req is None:
            if t == 'api-request-blob': blobs[d['hash']] = d['message']
            elif t == 'api-request-shape': shapes[d['shapeHash']] = d['shape']
            elif t == 'api-request': req = d; shape = shapes[d['shapeHash']]
        elif t == 'assistant' and d.get('requestRef') == req['id']:
            usage = d['message']['usage']; break
    return req, shape, [blobs[h] for h in req['tail']], usage

def analyze(f):
    req, shape, msgs, u = main_files(f)
    cats = collections.OrderedDict()
    def add(k, x):  # x: text slice -> cats[k] = [chars, cjk_chars]
        v = cats.setdefault(k, [0, 0]); v[0] += len(x); v[1] += sum(1 for ch in x if ord(ch) >= 0x2E80)
    for b in shape['system']:
        for c, x in segment(b['text'], '系統提示(內建)', True): add(c, x)
    tools = shape['tools']; nm = collections.Counter(); nb = nm.copy()
    srv = collections.Counter(); srvn = collections.Counter(); big = {}
    for t in tools:
        x = json.dumps(t, separators=(',', ':'), ensure_ascii=False); n = len(x)
        if t['name'].startswith('mcp__'):
            add('工具定義:MCP', x); nm['mcp'] += 1; sv = t['name'].split('__')[1][:13]; srv[sv] += n; srvn[sv] += 1
        else:
            add('工具定義:內建', x); nb['b'] += 1; big[t['name']] = n
    dn = collections.Counter(); nskill = 0
    for m in msgs:
        cont = m['content']
        cont = [{'type': 'text', 'text': cont}] if isinstance(cont, str) else cont
        for c in cont:
            txt = c.get('text') if c.get('type') == 'text' else json.dumps(c, ensure_ascii=False)
            default = '使用者提示/任務' if m['role'] == 'user' else '其他(%s訊息)' % m['role']
            if txt.startswith('<system-reminder>') or m['role'] == 'system': default = '其他(system-reminder)'
            for cat, x in segment(txt, default):
                add(cat, x)
                if cat == '延遲工具名稱清單': dn.update(re.findall(r'(?m)^mcp__([^_\n]+(?:_[^_\n]+)*?)__', x))
                if cat == '技能清單': nskill += len(re.findall(r'(?m)^- ', x))
    chars = sum(v[0] for v in cats.values()); cjk = sum(v[1] for v in cats.values())
    tot = (u['input_tokens'] + u['cache_creation_input_tokens'] + u['cache_read_input_tokens']) if u else None
    return dict(file=f, model=req['params']['model'], n_tools=len(tools), n_mcp_tools=nm['mcp'],
                n_system_blocks=len(shape['system']), n_msgs=len(msgs), chars=chars, cjk=cjk, deferred_by_server=dict(dn), deferred_total=sum(dn.values()), n_skills=nskill, actual_input_tokens=tot,
                chars_per_token=(chars / tot if tot else None), cats=cats,
                thread=req.get('thread', {}).get('type'), has_base='base' in req,
                mcp_tools_by_server={k: [srvn[k], v] for k, v in srv.most_common()},
                builtin_top=sorted(big.items(), key=lambda x: -x[1])[:6], n_builtin=len(big))

if __name__ == '__main__':
    for f in (sys.argv[1:] if sys.argv[1:2] != ['--table'] else []):
        print(json.dumps(analyze(f), ensure_ascii=False))

# ---- table mode: python3 first_call_breakdown.py --table all.jsonl  (fits chars->token on the samples themselves)
GROUPS = [('系統提示(內建)', ['系統提示(內建)']), ('工具定義:內建', ['工具定義:內建']), ('工具定義:MCP(已載入)', ['工具定義:MCP']),
          ('延遲工具名稱清單', ['延遲工具名稱清單']), ('MCP instructions', ['MCP instructions']), ('技能清單', ['技能清單']),
          ('子代理類型清單', ['子代理類型清單']), ('全域CLAUDE.md', ['全域CLAUDE.md']), ('專案AGENTS.md', ['專案CLAUDE']),
          ('專案rules', ['專案規則']), ('記憶', ['記憶']), ('hook注入', ['hook注入']), ('輸出風格', ['輸出風格']),
          ('環境/git', ['環境資訊']), ('其他', ['其他', '使用者提示'])]

def table(path):
    D = [json.loads(l) for l in open(path)]
    sa = sb = sab = sy = syb = 0
    for d in D:
        a = d['chars'] - d['cjk']; b = d['cjk']; y = d['actual_input_tokens']
        sa += a*a; sab += a*b; sb += b*b; sy += a*y; syb += b*y
    det = sa*sb - sab*sab; u = (sy*sb - syb*sab)/det; v = (syb*sa - sy*sab)/det
    print('fit: ascii %.2f chars/token, CJK %.2f chars/token (estimate)' % (1/u, 1/v))
    for d in D:
        est = {}
        for g, pre in GROUPS:
            c = sum(x[0] - x[1] for k, x in d['cats'].items() if any(k.startswith(p) for p in pre))
            j = sum(x[1] for k, x in d['cats'].items() if any(k.startswith(p) for p in pre))
            est[g] = (c + j, round(c*u + j*v))
        tot = sum(e[1] for e in est.values()); act = d['actual_input_tokens']
        print('\n%s model=%s actual=%d est_sum=%d (%.1f%%) chars=%d tools=%d(mcp %d)' % (d['file'][-26:], d['model'], act, tot, 100*tot/act, d['chars'], d['n_tools'], d['n_mcp_tools']))
        print('  ' + ' | '.join('%s %dk(%d%%)' % (g, round(e[1]/1000), round(100*e[1]/act)) for g, e in est.items() if e[1]))

if __name__ == '__main__' and len(sys.argv) > 2 and sys.argv[1] == '--table':
    table(sys.argv[2])
