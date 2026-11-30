import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]
PROMPT = HERE / 'RECOVER_PARTIAL.txt'
MODEL = 'gpt-6.2-sol'
CODEX = '/usr/lib/chatgpt/resources/codex'


def main(client, phase, storage):
    if client == 'hermes':
        cmd = ['/root/.local/bin/hermes', 'chat', '--cli', '--oneshot', '-Q', '--query-file', str(PROMPT), '-m', MODEL,
               '--provider', 'openai-codex', '--reasoning', 'low', '--max-turns', '10', '--run-budget', '60', '--source', 'tool', '--in', str(PROJECT)]
        limit = 90
    elif client == 'codex':
        cmd = [CODEX, 'exec', '--json', '--ephemeral', '--skip-git-repo-check', '-s', 'read-only', '-m', MODEL, '-c', 'model_reasoning_effort="low"', PROMPT.read_text()]
        limit = 75
    else:
        raise ValueError(client)
    metadata = storage / f'{phase}-{client}.json'
    if metadata.exists():
        raise FileExistsError(metadata)
    mem = int(re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)[1]) // 1024
    result = dict(phase=phase, client=client, model_requested=MODEL, effort='low', prelaunch_mib=mem, outer_timeout_s=limit)
    if mem < 1500:
        result['status'] = 'NOT_RUN_MEMORY'
    else:
        start = time.monotonic()
        with NamedTemporaryFile(dir=storage) as out, NamedTemporaryFile(dir=storage) as err:
            with subprocess.Popen(cmd, cwd=PROJECT, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True) as proc:
                try:
                    result.update(rc=proc.wait(limit), status='EXITED')
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:
                        rc = proc.wait(3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        rc = proc.wait(3)
                    result.update(rc=rc, status='OUTER_TIMEOUT')
            result['seconds'] = round(time.monotonic() - start, 3)
            out.seek(0)
            err.seek(0)
            stdout, stderr = (s.read().decode(errors='replace') for s in (out, err))
            # Preserve only the synthetic task's result, bounded tool failures and usage; omit headers/payloads.
            if client == 'codex':
                result.update(parse_codex(stdout))
            else:
                result.update(parse_hermes(stdout, stderr))
            for name, pattern in {
                'quota': r'(?i)\b429\b|usage.limit.reached|rate.limit.exceeded|hit your usage limit',
                'auth': r'(?i)authentication.*(?:failed|required)|not authenticated|no credentials|\b401\b',
                'sandbox': r'(?i)bwrap|creating new namespace failed|operation not permitted',
                'cli_options': r'(?i)unsupported gateway cli options|unrecognized arguments|invalid_params',
                'mcp': r'(?i)admission refused|lost its stdio subprocess|MCP.*(?:not found|failed|closed)',
            }.items():
                if re.search(pattern, stdout + stderr):
                    result.setdefault('signals', []).append(name)
    with metadata.open('x') as out:
        json.dump(result, out, indent=2, ensure_ascii=False)
        out.write('\n')
    print(json.dumps({k: v for k, v in result.items() if k not in {'final', 'tools'}}, ensure_ascii=False), flush=True)
    return 'quota' in result.get('signals', [])


def parse_codex(text):
    result = {'tools': []}
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('type') == 'turn.completed':
            result['usage'] = event.get('usage')
        if event.get('type') != 'item.completed':
            continue
        item = event['item']
        kind = item.get('type')
        if kind == 'agent_message':
            result['final'] = item.get('text', '')
        elif kind == 'mcp_tool_call':
            fields = ('server', 'tool', 'arguments', 'status', 'error', 'result') if 'ptrace' in str(item.get('arguments')) else ('server', 'tool', 'status')
            evidence = {k: item.get(k) for k in fields}
            result['tools'].append(evidence)
        elif kind == 'command_execution':
            # The prompt restricts paths to the public fixture; keep only bounded task-related commands/results.
            cmd = item.get('command', '')
            result['tools'].append({'type': kind, 'status': item.get('status'), 'exit_code': item.get('exit_code'),
                                    'command': cmd if 'ptrace' in cmd else '<outside fixture omitted>',
                                    'output': item.get('aggregated_output', '')[:1500] if 'ptrace' in cmd else ''})
    return result


def parse_hermes(text, stderr):
    sid = re.search(r'(?im)^session[_ ]id: ([0-9a-z_-]{1,100})\s*$', stderr)
    result = {'stdout_chars': len(text)}
    if not sid:
        return result
    sid = sid[1]
    result['session_id'] = sid
    fields = ('model', 'input_tokens', 'cache_read_tokens', 'cache_write_tokens', 'output_tokens', 'reasoning_tokens', 'api_call_count', 'tool_call_count')
    try:
        with sqlite3.connect('file:/root/.hermes/state.db?mode=ro', uri=True) as db:
            row = db.execute('SELECT ' + ','.join(fields) + ' FROM sessions WHERE id=?', (sid,)).fetchone()
            if row and row[6]:
                result['usage'] = dict(zip(fields, row))
                result['final'] = text.strip()
            calls = {}
            for (raw,) in db.execute("SELECT tool_calls FROM messages WHERE session_id=? AND role='assistant' AND tool_calls IS NOT NULL ORDER BY id", (sid,)):
                for item in json.loads(raw):
                    calls[item['id']] = item.get('function', {}).get('arguments', '')
            result['tools'] = []
            for tid, name, output in db.execute("SELECT tool_call_id,tool_name,content FROM messages WHERE session_id=? AND role='tool' ORDER BY id", (sid,)):
                operand = calls.get(tid, '')
                evidence = (output or '')[:2600] if 'ptrace' in operand else ''
                result['tools'].append({'name': name, 'operand': operand if 'ptrace' in operand else '<outside fixture omitted>', 'evidence': evidence})
    except (sqlite3.Error, ValueError) as error:
        result['collection_error'] = type(error).__name__
    return result


if __name__ == '__main__':
    client, phase, files = sys.argv[1:]
    sys.exit(29 if main(client, phase, Path(files)) else 0)
