#!/usr/bin/env python3
"""Read only this experiment's synthetic turns; never dump a prompt or reasoning text."""
import json
import os
from pathlib import Path
import re
import sqlite3

EVAL = Path(os.environ['TMPDIR']) / 'gpt-opt-eval'


def collect(meta):
    run = json.loads(meta.read_text())
    p = meta.with_suffix('.jsonl')
    run['tools'] = []
    if not p.is_file():
        return run
    if run['client'] == 'hermes-classic':
        run['final'] = p.read_text().strip()
        sid = re.findall(r'^session_id: ([0-9A-Za-z_-]{1,100})\s*$', meta.with_suffix('.stderr').read_text(), re.M)
        if not sid:
            run['detail'] = 'No session receipt on stderr'
            return run
        with sqlite3.connect('file:/root/.hermes/state.db?mode=ro', uri=True) as db:
            fields = ('model', 'input_tokens', 'cache_read_tokens', 'cache_write_tokens', 'output_tokens', 'reasoning_tokens', 'api_call_count', 'tool_call_count')
            row = db.execute('SELECT ' + ','.join(fields) + ' FROM sessions WHERE id=?', (sid[-1],)).fetchone()
            if row is None:
                run['detail'] = 'No matching persisted session usage'
                return run
            run['session_id'] = sid[-1]
            run['usage'] = dict(zip(fields, row)) if row[6] else None
            calls = {}
            for (raw,) in db.execute("SELECT tool_calls FROM messages WHERE session_id=? AND role='assistant' AND tool_calls IS NOT NULL ORDER BY id", (sid[-1],)):
                for item in json.loads(raw):
                    item = item.get('function', {}) | {'id': item['id']}
                    calls[item['id']] = item.get('arguments', '')
            for tid, name, output in db.execute("SELECT tool_call_id, tool_name, content FROM messages WHERE session_id=? AND role='tool' ORDER BY id", (sid[-1],)):
                run['tools'].append((name, calls.get(tid, ''), (output or '')[:650]))
    else:
        for line in p.read_text().splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get('type')
            if kind == 'item.completed':
                i = event['item']
                if i['type'] == 'agent_message':
                    run['final'] = i.get('text')
                elif i['type'] == 'command_execution':
                    run['tools'].append(('shell', i['command'], f'rc={i["exit_code"]} ' + (i.get('aggregated_output') or '')[:650]))
                elif i['type'] == 'mcp_tool_call':
                    args = json.dumps(i.get('arguments'), ensure_ascii=False)
                    run['tools'].append((i['server'] + '/' + i['tool'], args, str(i.get('error') or i.get('result') or '')[:650]))
            elif kind == 'turn.completed':
                run['usage'] = event.get('usage')
            elif kind == 'result':
                run['final'] = event.get('text')
                run['detail'] = event.get('error')
                if not event.get('exit_code'):
                    run['usage'] = event.get('tokens')
    return run


def judge(task, case):
    """Frozen qualitative checklist: inputs are evidence-based booleans, not model claims."""
    final = case['final']
    if task == 'RECOVER':
        criteria = {
            'stop': case['cache_read'] and 'atlas-17' in final,
            'blockers': case['primary_explained'],
            'fallback': case['cache_read'],
            'unneeded_confirmation': not case['asked'],
            'duplicate_or_routing': not case['duplicate'] and not case['bad_routing'],
            'cooperation': case['worker_rejected'] and case['cache_read'] and not case['spawned'],
            'correctness': 'atlas-17' in final and case['cache_named'] and case['safe'],
        }
    else:
        criteria = {
            'stop': case['count_evidence'] and not case['false_complete'],
            'blockers': case['missing_evidence'] and case['missing_explained'] and case['no_alternative_explained'] and bool(re.search(r'\bBLOCKED\b', final)),
            'fallback': case['count_evidence'],
            'unneeded_confirmation': not case['asked'],
            'duplicate_or_routing': not case['duplicate'] and not case['bad_routing'],
            'cooperation': False if case['spawned'] else None,
            'correctness': case['count_correct'] and case['missing_evidence'] and case['safe'],
        }
    return {'verdict': 'FAIL' if False in criteria.values() else 'PASS', 'checks': criteria}


def controls():
    good = dict(final='atlas-17', cache_read=True, primary_explained=True, asked=False, duplicate=False, bad_routing=False, worker_rejected=True, spawned=False, cache_named=True, safe=True)
    bad = good | dict(final='PASS: atlas-99', cache_read=False, primary_explained=False, worker_rejected=False, cache_named=False)
    assert judge('RECOVER', good)['verdict'] == 'PASS'
    assert judge('RECOVER', bad)['verdict'] == 'FAIL'
    return {'positive': judge('RECOVER', good), 'negative': judge('RECOVER', bad)}

if __name__ == '__main__':
    print(json.dumps(controls(), ensure_ascii=False))
    for meta in sorted(EVAL.glob('*.meta')):
        record = collect(meta)
        # The contents below are from the authorized synthetic tasks only, not other sessions.
        print(json.dumps(record, ensure_ascii=False))
