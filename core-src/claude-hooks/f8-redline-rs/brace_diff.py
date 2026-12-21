#!/usr/bin/env python3
"""Differential check of the brace reading: Python brace_view vs the Rust port's, function by function.

Usage: f8-heavy python3 -I brace_diff.py [N] [SEED]   (SEED defaults to a random one, printed)
diff.py compares whole verdicts, where a slip in brace_view shows only when the input also reaches a rule (a review
found `]]` misspelt in the Rust port after 15000 such inputs had passed). This compares what brace_view writes, and
the budget it leaves (brace_left), on N command lines made from every construct it reads (brace forms, quotes,
substitutions, arithmetic, here-docs ending at `E)`, `[[ ]]`, assignments, comments, each redirection operator) in
every place it reads them, plus texts near the budgets, and runs of texts that share one budget as the texts of one
command do (a text starting with \x03 goes on with the budget the one before it left). Exit 1 on any difference. RS_HOOK overrides the binary (a
build with a known slip is the red control).
"""
import importlib.util, os, random, resource, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
RS = os.environ.get('RS_HOOK', os.path.join(HERE, 'target', 'release', 'f8-redline'))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.SystemRandom().randrange(2 ** 32)
print('seed', SEED, flush=True)
rnd = random.Random(SEED)
spec = importlib.util.spec_from_file_location('redline', os.path.join(HERE, '..', 'f8-redline.py'))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

BRACES = ['{a,b}', '{1..3}', 'x{a,}', '{,y}', '{a..c..2}', '{01..3}', '{a,{b,c}}', '{a,b}{c,d}', '{-XPUT,-fa=b}', '{pu,}sh',
          '{#,a}', '{a,#x}', "{'',a}", '{,}', '{x}', '{a,b', 'a,b}', '\\{a,b\\}', '${x}{a,b}', '{Z..a}', '{a..e}',
          '{1..10..3}', '{/usr/local/bin/f8-shard,}']
PLAIN = ['echo', 'gh', 'git', 'push', 'pr', 'merge', 'api', 'x', '-f', 'a=b', 'origin', 'main', '/tmp/f', '--jq',
         '"q"', "'s'", '$x', '${y:-z}', '1', 'E', ')', '#c']


def word():
    r = rnd.random()
    if r < 0.4:
        return rnd.choice(BRACES)
    if r < 0.55:
        return rnd.choice(PLAIN) + rnd.choice(BRACES)
    if r < 0.65:
        return rnd.choice(["'", '"']) + rnd.choice(BRACES) + rnd.choice(["'", '"'])
    if r < 0.75:
        return rnd.choice(['$(', '<(', '>(', '`']) + cmd(1) + rnd.choice([')', ')', '`'])
    if r < 0.8:
        return '$((' + rnd.choice(['1<<2', '1+{2}', '$(echo {a,b})', '(1)+(2)', '1 # x']) + '))'
    return rnd.choice(PLAIN)


def redir():
    op = rnd.choice(R.REDIR_OPS + ('2>', '2>&', '>&-', '<&-', '>-'))
    if op.startswith('<<') and op != '<<<':
        end = rnd.choice(['E', "'E'", '"E"', "$'E'", '\\E', 'E\\x'])
        return op + end, end
    return op + rnd.choice(['', ' ']) + word(), None


def heredoc_body(end, eof):
    e = {"'E'": 'E', '"E"': 'E', "$'E'": 'E', '\\E': 'E', 'E\\x': 'Ex'}.get(end, end)
    lines = [rnd.choice(['x', '{a,b}', 'gh {pr,merge} 5', e + 'x', '\t' + e])]
    last = rnd.choice([e, e + ')', e + ' )', e + '{git,push} x)', e + 'x)', e + '#)']) if eof else e
    return '\n'.join(lines) + '\n' + last


def cmd(depth=0):
    parts, docs = [], []
    if rnd.random() < 0.2:
        parts.append(rnd.choice(['x={a,b}', 'A=1', 'y=$(echo {a,b})']))
    if rnd.random() < 0.15:
        parts.append('[[ ' + word() + ' == ' + word() + ' ]]')
    elif rnd.random() < 0.1:
        parts.append('(( ' + rnd.choice(['x=1<<2', 'i++', '1 # c']) + ' ))')
    else:
        for _ in range(rnd.randint(1, 4)):
            parts.append(word())
    for _ in range(rnd.choice([0, 0, 1, 2])):
        w, end = redir()
        parts.append(w)
        if end:
            docs.append(end)
    if rnd.random() < 0.1:
        parts.append('# ' + word())
    text = ' '.join(parts)
    if depth < 2 and rnd.random() < 0.2:
        text = rnd.choice(['(', '{ ', '$(', 'x=$(']) + text + rnd.choice([')', '; }', ')', ')'])
    for end in docs:
        text += '\n' + heredoc_body(end, depth > 0 or rnd.random() < 0.3)
    return text


def line():
    out = cmd()
    for _ in range(rnd.randint(0, 3)):
        out += rnd.choice(['; ', ' && ', ' | ', '\n', ' & ', ' || ']) + cmd()
    return out


texts = [line() for _ in range(N)]
# near the budgets: unmatched braces (scan steps) and a nest of sequences (words made), stepped across the edge
texts += ['echo ' + '{' * k + '}' for k in range(2820, 2840)]
texts += ['echo ' + '{a,' * k + 'b' + '}{1..300}' * k for k in range(1, 12)]
texts += ['echo {a,b} ' + '$((' * k for k in range(8, 14)]
# one budget for the texts of a command: three texts each under it, together over it, stepped across the edge
for k in range(1300, 1460, 8):
    texts += ['echo ' + '{' * k + '}', '\x03bash -c "echo ' + '{' * k + '}"', '\x03eval "echo ' + '{' * k + '}"']
for _ in range(N // 10):
    texts += [line()] + ['\x03' + line() for _ in range(rnd.randint(1, 4))]

resource.setrlimit(resource.RLIMIT_AS, (1500 * 2 ** 20, 1500 * 2 ** 20))
env = dict(os.environ, F8_REDLINE_PY=os.path.join(HERE, '..', 'f8-redline.py'))
p = subprocess.run([RS, '--brace-view'], input='\0'.join(texts) + '\0', capture_output=True, text=True, env=env)
if p.returncode:
    sys.exit('rust exited %d: %s' % (p.returncode, p.stderr[:300]))
rs = p.stdout.split('\0')[:-1]
bad = 0
for t, r in zip(texts, rs):
    if t.startswith('\x03'):
        t = t[1:]
    else:
        R.brace_left[:] = [R.BRACE_STEPS, R.BRACE_MADE]
    v = R.brace_view(t, R.WORK_MAX)
    py = '%s\x01%d\x01%d' % ('\x02' if v is None else v, R.brace_left[0], R.brace_left[1])
    if py != r:
        bad += 1
        if bad <= 5:
            print('DIFF', repr(t)[:300], '\n  py', repr(py)[:300], '\n  rs', repr(r)[:300])
print('texts', len(texts), 'answers', len(rs), 'differences', bad + abs(len(texts) - len(rs)))
sys.exit(1 if bad or len(texts) != len(rs) else 0)
