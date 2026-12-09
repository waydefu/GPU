#!/usr/bin/env python3
"""Measure how often Claude Code answered the user in English (the f8-lang-guard feedback loop).

    lang-scan.py [--since YYYY-MM-DD] [--hook BIN] [--show N]

Reads the main-session transcripts under ~/.claude/projects (subagents excluded). A turn's reply is the
last assistant text before the next user prompt; "after compaction" is the reply that follows a compact
summary. A reply is English when it has MIN_WORDS+ plain English words and no Han character, measured
exactly as f8-lang-guard-rs does. --hook BIN also runs every reply through the hook binary and exits 1
if any decision differs from this script's (parity check).
"""
import argparse, collections, glob, json, os, re, subprocess, sys, time

MIN_WORDS = 15
WS_PIECE = re.compile(r'\S*\s|\S+$')


def is_han(c):
    o = ord(c)
    return 0x3400 <= o <= 0x4DBF or 0x4E00 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0x20000 <= o <= 0x2FA1F


def strip(text):
    out, fence = [], None
    for line in text.split('\n'):
        t = line.lstrip()
        if fence:
            if t.startswith(fence):
                fence = None
            continue
        if t.startswith('```') or t.startswith('~~~'):
            fence = t[:3]
            continue
        if t.startswith('>'):
            continue
        for i, part in enumerate(line.split('`')):
            if i % 2 == 0:
                out.append(''.join(w for w in WS_PIECE.findall(part) if not w.startswith(('http://', 'https://'))))
            out.append(' ')
        out.append('\n')
    return ''.join(out)


def count_words(s):
    glue = lambda ch: ch.isalnum() or ch in '_/.-'
    n = i = 0
    while i < len(s):
        if not (s[i].isascii() and s[i].isalpha()):
            i += 1
            continue
        a = i
        while i < len(s) and s[i].isascii() and s[i].isalpha():
            i += 1
        if i - a >= 2 and not (a > 0 and glue(s[a - 1])) and not (i < len(s) and glue(s[i])):
            n += 1
    return n


def measure(text):
    p = strip(text)
    return sum(map(is_han, p)), count_words(p)


def replies(since):
    cutoff = time.mktime(time.strptime(since, '%Y-%m-%d'))
    for f in glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl')):
        if os.path.getmtime(f) < cutoff:
            continue
        last, ts, compact = None, '', False
        with open(f, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get('isSidechain') or d.get('timestamp', '9')[:10] < since:
                    continue
                if d.get('type') == 'user':
                    c = d.get('message', {}).get('content')
                    prompt = isinstance(c, str) and not c.startswith('<') or \
                        isinstance(c, list) and any(isinstance(x, dict) and x.get('type') == 'text' for x in c)
                    if d.get('isCompactSummary') or prompt:
                        if last is not None:
                            yield ts, compact, os.path.basename(f)[:8], last
                        last, compact = None, bool(d.get('isCompactSummary'))
                elif d.get('type') == 'assistant':
                    for x in d.get('message', {}).get('content') or []:
                        if isinstance(x, dict) and x.get('type') == 'text' and x.get('text', '').strip():
                            last, ts = x['text'], d.get('timestamp', '')[:16]
        if last is not None:
            yield ts, compact, os.path.basename(f)[:8], last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--since', default='2026-11-01')
    ap.add_argument('--hook')
    ap.add_argument('--show', type=int, default=10)
    a = ap.parse_args()
    st, shown, mismatch = collections.Counter(), [], 0
    for ts, compact, sid, text in replies(a.since):
        han, words = measure(text)
        english = han == 0 and words >= MIN_WORDS
        if a.hook:
            rc = subprocess.run([a.hook], input=json.dumps({'last_assistant_message': text, 'stop_hook_active': False}),
                                text=True, capture_output=True).returncode
            if rc != (2 if english else 0):
                mismatch += 1
                print(f'MISMATCH hook={rc} script={english} han={han} words={words} {sid} {ts}', file=sys.stderr)
        if words < MIN_WORDS:
            continue
        k = 'compact' if compact else 'normal'
        st[k] += 1
        st[k + '_english'] += english
        if english:
            shown.append((ts, k, sid, text[:90].replace('\n', ' ')))
    for k in ('normal', 'compact'):
        n, e = st[k], st[k + '_english']
        print(f'{k}: {e}/{n} English ({100 * e / n:.1f}%)' if n else f'{k}: 0 replies')
    for row in sorted(shown)[-a.show:]:
        print(*row, sep=' | ')
    if a.hook:
        print(f'hook parity: {mismatch} mismatches')
        return 1 if mismatch else 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
