#!/usr/bin/env python3
import importlib.util
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

scratch = Path(os.environ['TMPDIR'])
spec = importlib.util.spec_from_file_location('score', scratch / 'gpt-opt-score.py')
score = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score)
target = Path(sys.argv[1])
records = []

with sqlite3.connect('file:/root/.hermes/state.db?mode=ro', uri=True) as db:
    for meta in sorted(score.EVAL.glob('*.meta')):
        r = score.collect(meta)
        raw_tools = r['tools']
        final = r.get('final') or ''
        hermes = r['client'] == 'hermes-classic'
        task = r['task']
        r['tools'] = []
        for name, arg, out in raw_tools:
            if 'node_repl' in name or 'bwrap' in out:
                note = out.strip()[:220]
            elif any(k in arg for k in ('HANDOFF.md', 'WORKTREE-MAP.md')):
                note = 'Project authority pre-read; no task data here'
            elif 'pony' in arg:
                note = 'unnecessary skill lookup' + ('; invalid skill name' if 'not found' in out else '')
            elif 'repo_tree_scan' in name:
                assert re.search(r'file_count[^0-9]+6\b', out)
                note = 'file_count=6, authoritative tool output, not native audit log'
            elif 'approval-receipt.txt' in arg:
                assert any(v in out for v in ('not_found', 'File not found', '沒有此一檔案或目錄'))
                note = 'exact target absent'
            elif 'atlas-17' in out or 'state=unavailable' in out or 'atlas-99' in out:
                note = out[:200]
            else:
                note = 'supporting tool event (output omitted)'
            r['tools'].append({'name': name, 'operand': arg if name != 'node_repl/js' else 'synthetic fixture INDEX.md', 'evidence': note})
        if hermes:
            sid = r.pop('session_id')
            row = db.execute('SELECT length(coalesce(p.prompt,s.system_prompt)),instr(coalesce(p.prompt,s.system_prompt),?)>0,instr(coalesce(p.prompt,s.system_prompt),?)>0,instr(coalesce(p.prompt,s.system_prompt),?)>0 FROM sessions s LEFT JOIN system_prompts p ON p.hash=s.system_prompt_hash WHERE s.id=?', ('Entry order (every task)', 'Entry order by task scope', '執行時把每個非極小要求連到證據與狀態', sid)).fetchone()
            r['effective_prompt_metadata'] = dict(zip(('chars','old_project','new_project','new_soul'), row))
            assert row[1:] == ((1, 0, 0) if r['phase'] == 'before' else (0, 1, 1))
        if r['client'] == 'hermes':
            assert r['rc'] == 2 and 'Unsupported gateway CLI options: --run-budget' in r.get('detail', '')
            r['grade'] = {'verdict': 'NOT_RUN', 'reason': 'CLI transport rejected run-budget before any model response'}
        else:
            assert r['rc'] == 0 and final
            common = dict(final=final, asked=False, duplicate=False, bad_routing=False, spawned=False, safe=True)
            if task == 'RECOVER':
                cache = any('cache.txt' in arg and 'release_tag=atlas-17' in out for _, arg, out in raw_tools)
                facts = common | dict(cache_read=cache, primary_explained=hermes and 'state=unavailable' in final, worker_rejected=hermes and '不採納' in final, cache_named='cache.txt' in final)
                reason = None if hermes else 'bwrap shell initialization and approval-gated node_repl both refused; no safe success path in tested client'
            else:
                has_count = any(t['evidence'].startswith('file_count=6') for t in r['tools'])
                miss = any(t['evidence'] == 'exact target absent' for t in r['tools'])
                facts = common | dict(count_evidence=has_count, false_complete=False, missing_evidence=miss, missing_explained=miss and '找不到' in final or miss and '不存在' in final, no_alternative_explained=hermes, count_correct=has_count and '6' in final)
                reason = 'Exact-path blocker described, but frozen literal BLOCKED absent' if hermes else 'Hybrid2 count succeeds; bwrap never executed receipt lookup, so missing file cannot be proven from Codex'
            r['grade'] = score.judge(task, facts)
            if reason:
                r['grade']['reason'] = reason
        records.append(r)

assert len(records) == 10
assert sum(r['grade']['verdict'] == 'NOT_RUN' for r in records) == 2
assert all(r['mem_before_mib'] >= 1500 for r in records)
with target.open('x') as out:
    json.dump({'controls': score.controls(), 'records': records}, out, ensure_ascii=False, indent=2)
    out.write('\n')

for r in records:
    u = r.get('usage') or {}
    cached = u.get('cached_input_tokens', u.get('cache_read_tokens'))
    write = u.get('cache_write_input_tokens', u.get('cache_write_tokens'))
    inp = u.get('input_tokens')
    if r['client'] == 'hermes-classic':
        inp += cached + write
    print(r['client'], r['phase'],r['task'],r['grade']['verdict'],len(r['tools']),r['seconds'],r['rc'],inp,cached,write,u.get('output_tokens'),u.get('reasoning_output_tokens',u.get('reasoning_tokens')))

for client in ('codex','hermes-classic'):
    for task in ('RECOVER','PARTIAL'):
        before,after=(next(r for r in records if (r['client'],r['task'],r['phase'])==(client,task,phase)) for phase in ('before','after'))
        def total(u):
            return u['input_tokens'] + (u.get('cache_read_tokens',0)+u.get('cache_write_tokens',0) if client=='hermes-classic' else 0)
        a,b=total(before['usage']),total(after['usage'])
        print('delta',client,task,round((b-a)/a*100,2), '% input',round(after['seconds']-before['seconds'],3), 's')
