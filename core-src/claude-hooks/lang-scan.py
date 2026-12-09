#!/usr/bin/env python3
"""Measure how often Claude Code answered the user in English (the f8-lang-guard feedback loop).

    lang-scan.py [--since YYYY-MM-DD] [--hook BIN] [--show N]

Reads the main-session transcripts under ~/.claude/projects (subagents excluded). A turn's reply is the
last assistant text before the next user prompt; "after compaction" is the reply that follows a compact
summary. Each reply is classified exactly as f8-lang-guard-rs does (first match wins): japanese (MIN_KANA+
kana, not counting U+30FB/U+30FC), korean (MIN_HANGUL+ Hangul syllables), english (MIN_WORDS+ plain English
words and fewer Han characters than words), simplified (MIN_SIMPLIFIED+ distinct characters of SIMPLIFIED),
else ok. --hook BIN also runs every reply through the hook binary (Stop mode) and exits 1 if any decision
differs from this script's (parity check).
"""
import argparse, collections, glob, json, os, re, subprocess, sys, time

MIN_WORDS = 15
MIN_KANA = 5
MIN_HANGUL = 5
MIN_SIMPLIFIED = 3
SIMPLIFIED = set('们这时说对没为会过还进现开关问题发应该动实样经种间见长当学么机无与业东两从来个国将点门电话边让请认识读写钱给'
                 '习书车语变换显终结录设计护报检测试验证图库网页码输错误仅则须确类项')
CLASSES = ('ok', 'japanese', 'korean', 'english', 'simplified')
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


def classify(text):
    p = strip(text)
    han = sum(map(is_han, p))
    kana = sum(0x3040 <= ord(c) <= 0x30FF and c not in '・ー' for c in p)
    hangul = sum(0xAC00 <= ord(c) <= 0xD7AF for c in p)
    words = count_words(p)
    if kana >= MIN_KANA:
        return 'japanese'
    if hangul >= MIN_HANGUL:
        return 'korean'
    if words >= MIN_WORDS and han < words:
        return 'english'
    if len(SIMPLIFIED.intersection(p)) >= MIN_SIMPLIFIED:
        return 'simplified'
    return 'ok'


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
        cls = classify(text)
        if a.hook:
            rc = subprocess.run([a.hook], input=json.dumps({'last_assistant_message': text, 'stop_hook_active': False}),
                                text=True, capture_output=True).returncode
            if rc != (0 if cls == 'ok' else 2):
                mismatch += 1
                han, words = measure(text)
                print(f'MISMATCH hook={rc} script={cls} han={han} words={words} {sid} {ts}', file=sys.stderr)
        k = 'compact' if compact else 'normal'
        st[k] += 1
        st[k, cls] += 1
        if cls != 'ok':
            shown.append((ts, k, sid, cls, text[:90].replace('\n', ' ')))
    for k in ('normal', 'compact'):
        n = st[k]
        if not n:
            print(f'{k}: 0 replies')
            continue
        bad = n - st[k, 'ok']
        per = ', '.join(f'{c} {st[k, c]}' for c in CLASSES)
        print(f'{k}: {bad}/{n} flagged ({100 * bad / n:.1f}%) | {per}')
    for row in sorted(shown)[-a.show:]:
        print(*row, sep=' | ')
    if a.hook:
        print(f'hook parity: {mismatch} mismatches')
        return 1 if mismatch else 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
