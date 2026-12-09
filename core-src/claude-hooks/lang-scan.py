#!/usr/bin/env python3
"""Measure how often Claude Code answered the user in English (the f8-lang-guard feedback loop).

    lang-scan.py [--since YYYY-MM-DD] [--hook BIN] [--show N]

Reads the main-session transcripts under ~/.claude/projects (subagents excluded). A turn's reply is the
last assistant text before the next user prompt; "after compaction" is the reply that follows a compact
summary; a user entry is a prompt when it is not isMeta and its content is a string or a block list with no
tool_result (the same turn boundary as the hook's --batch). Each reply is classified exactly as
f8-lang-guard-rs does (first match wins): japanese (MIN_KANA+ kana incl. halfwidth, not counting
U+30FB/U+30FC), korean (MIN_HANGUL+ Hangul syllables), foreign (MIN_FOREIGN+ letters of other non-ASCII
scripts and more of them than Han), english (MIN_WORDS+ plain English words and fewer Han characters than
words), simplified (MIN_SIMPLIFIED+ distinct characters of SIMPLIFIED), else ok. Text outside `>` quotes is
classified, unless it has no Han and the quotes hold MIN_WORDS+ words: then the quoted text is. --hook BIN also runs every reply through the hook binary (Stop mode) and exits 1 if any decision
differs from this script's (parity check).
"""
import argparse, collections, glob, json, os, re, subprocess, sys, time

MIN_WORDS = 15
MIN_KANA = 5
MIN_HANGUL = 5
MIN_SIMPLIFIED = 3
MIN_FOREIGN = 20
SIMPLIFIED = set('们这时说对没为会过还进现开关问题发应该动实样经种间见长当学么机无与业东两从来个国将点门电话边让请认识读写钱给'
                 '习书车语变换显终结录设计护报检测试验证图库网页码输错误仅则须确类项')
CLASSES = ('ok', 'japanese', 'korean', 'foreign', 'english', 'simplified')
WS_PIECE = re.compile(r'\S*\s|\S+$')
LINK_TARGET = re.compile(r'\(https?://[^\s)]*\)?|<https?://[^\s>]*>?')
QUOTE_MARKS = re.compile(r'^[>\s]*')
NOT_FOREIGN = ((0x1100, 0x11FF), (0x3130, 0x318F), (0xA960, 0xA97F), (0xAC00, 0xD7FF), (0x3100, 0x312F),
               (0x31A0, 0x31BF), (0x31F0, 0x31FF), (0xFF00, 0xFFEF), (0x3000, 0x303F), (0x2E80, 0x2FDF),
               (0x2160, 0x218F), (0x30000, 0x3FFFF))


def is_han(c):
    o = ord(c)
    return 0x3400 <= o <= 0x4DBF or 0x4E00 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0x20000 <= o <= 0x2FA1F


def is_kana(c):
    o = ord(c)
    return 0x3040 <= o <= 0x30FF or 0xFF66 <= o <= 0xFF9F


def is_foreign(c):
    o = ord(c)
    return o > 0x7F and c.isalpha() and not is_han(c) and not is_kana(c) and \
        not any(lo <= o <= hi for lo, hi in NOT_FOREIGN)


def inline(line, out):
    parts = line.split('`')
    n = len(parts)
    for i, part in enumerate(parts):
        if i % 2 == 0 or (n % 2 == 0 and i == n - 1):
            part = LINK_TARGET.sub('', part)
            out.append(''.join(w for w in WS_PIECE.findall(part) if not w.startswith(('http://', 'https://'))))
        out.append(' ')
    out.append('\n')


def strip(text):
    """(own prose, quoted prose); an unclosed fence drops only its own line."""
    own, quoted = [], []
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i]
        t = line.lstrip()
        i += 1
        if t.startswith('```') or t.startswith('~~~'):
            f = t[:3]
            for k in range(i, len(lines)):
                if lines[k].lstrip().startswith(f):
                    i = k + 1
                    break
            continue
        if t.startswith('>'):
            inline(QUOTE_MARKS.sub('', t), quoted)
        else:
            inline(line, own)
    return ''.join(own), ''.join(quoted)


def count_words(s):
    hard = lambda ch: ch.isalnum() or ch in '_/'
    n = i = 0
    while i < len(s):
        if not (s[i].isascii() and s[i].isalpha()):
            i += 1
            continue
        a = i
        while i < len(s) and s[i].isascii() and s[i].isalpha():
            i += 1
        before = a > 0 and (hard(s[a - 1]) or s[a - 1] in '.-' and a > 1 and s[a - 2].isalnum())
        after = i < len(s) and (hard(s[i]) or s[i] in '.-' and i + 1 < len(s) and s[i + 1].isalnum())
        if i - a >= 2 and not before and not after:
            n += 1
    return n


def prose(text):
    own, quoted = strip(text)
    if not any(map(is_han, own)) and count_words(quoted) >= MIN_WORDS:
        return quoted
    return own


def measure(text):
    p = prose(text)
    return sum(map(is_han, p)), count_words(p)


def classify(text):
    p = prose(text)
    han = sum(map(is_han, p))
    kana = sum(is_kana(c) and c not in '・ー' for c in p)
    hangul = sum(0xAC00 <= ord(c) <= 0xD7AF for c in p)
    foreign = sum(map(is_foreign, p))
    words = count_words(p)
    if kana >= MIN_KANA:
        return 'japanese'
    if hangul >= MIN_HANGUL:
        return 'korean'
    if foreign >= MIN_FOREIGN and foreign > han:
        return 'foreign'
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
                    prompt = not d.get('isMeta') and (isinstance(c, str) or isinstance(c, list) and not any(
                        isinstance(x, dict) and x.get('type') == 'tool_result' for x in c))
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
