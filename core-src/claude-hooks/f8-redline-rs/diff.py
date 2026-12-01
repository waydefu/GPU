#!/usr/bin/env python3
"""Differential check: Python hook vs Rust port, byte-for-byte stdout + exit code.

Usage: f8-heavy python3 -I diff.py [N_MUTATIONS] [SEED]   (SEED defaults to a random one, printed)
Every hook run is capped at 1.5 GB of address space (lmkd kills all of Termux on OOM).
Inputs: every case of ../f8-redline.cases.tsv, N random mutations of them (splice, quote,
shell-operator/here-doc/non-ASCII insertion), other tools, non-string JSON values, malformed
and edge-case JSON, invalid UTF-8 under two locales, and Agent/Task with odd meminfo files.
"""
import atexit, json, os, random, resource, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PY = ['python3', '-I', os.path.join(HERE, '..', 'f8-redline.py')]
RS = os.environ.get('RS_HOOK', os.path.join(HERE, 'target', 'release', 'f8-redline')).split()  # override = red control
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.SystemRandom().randrange(2 ** 32)
print('seed', SEED, flush=True)
rnd = random.Random(SEED)

cases = []
with open(os.path.join(HERE, '..', 'f8-redline.cases.tsv'), encoding='utf-8') as f:
    for line in f:
        p = line.rstrip('\n').split('\t', 2)
        if len(p) == 3 and p[0]:
            cases.append((p[1], p[2].replace('\\n', '\n')))
values = [v for _, v in cases]

ATOMS = [';', '|', '||', '&&', '&', '|&', '(', ')', '$(', '`', '>', '>>', '2>&1', '<', '<(', '>(', '<<<', '\n',
         ' <<EOF\nadb devices\nEOF\n', ' <<-\'X\'\n\tpkill x\n\tX\n', '<<"E"\nrm -rf evidence/session/gate-a-a1\nE',
         '<<-\'Q', '<<- E\n E \n', '$((1<<2))', "'", '"', '\\', '\\\n', '#', ' # c', '\t', '\r', '\x1c', ' ',
         '　', '\u0085', '/root/projects/GPU加速', '加速', '²', '٣', '́', '‿', 'é', '\U0001F600',
         '${PREFIX}', '$PREFIX/bin/f8desk-x', '/usr/bin/f8-shard\n', '${X:-:1}', '${D-y}', '$ADB', 'ADB=adb ', 'x=$(pgrep a); kill $x',
         'pids=`ps ax`; kill ${pids}', 'kill -9 $(pidof y)', 'DISPLAY=:1 ', 'DISPLAY=:3 ', 'DISPLAY=:1.٣ ', 'xdotool key a',
         'com.termux.x11', 'com.termux.x11é', '_com.termux.x11', 'adb -P 5038 ', 'adb ', '-P5038', 'tcp:127.0.0.1:5038',
         '5037', '50375', 'gate-a-a1', 'gate-a-a1\n', 'evidence/session/gate-a-*', 'evidence/session/x{a,b}',
         'evidence/session\n', 'proot-fast/out8', 'proot-fast/shard2/', 'cd ', 'cd .. ', 'for f in gate-a-a1/*; do ', 'done',
         'if true; then ', 'fi', 'bash -c ', 'sh -xc ', 'su -c ', 'eval ', 'env -u X ', 'timeout -k 1 5 ', 'xargs -n1 ',
         'rtk bypass ', 'nice -n 5 ', 'sudo ', 'export ', 'unset X', 'find . -exec ', 'watch ', 'strace -f ', 'tee ',
         'sort -o ', 'sort --output=', 'git -C x ', 'git commit -m ', 'gh pr create --body=', 'cp -t ', 'mv ', 'rm -rf ',
         'ln -s ', 'install ', 'rsync ', 'sed -ni ', 'awk -i inplace ', 'xxd -r ', 'fuser -km ', 'kill -1', 'kill 0',
         'killall5', 'am kill-all', 'pm install ', 'cmd package install ', 'f8desk-x stop', 'termux-x11 :1.0',
         'adb shell ', 'adb exec-out ', 'adb -s x install ', 'printf "" > ', "> evidence/session/gate-a-a1/n ", 'X=1 > /usr/bin/f8desk ', 'export X=1 >> ', "kill '' ps", "kill '' ; ps", 'kill "" `pgrep x`', ')>evidence/session/gate-a-a1/x', ';>/usr/bin/f8desk', '\n>gate-a-a1/y', '>& evidence/session/gate-a-a1/z',
         '>&2', '>&-', ' &>f ', '2>&1|', 'sort --output gate-a-a1/s ', 'sort --output', 'A=x; ' + 'A=$A$A; ' * 13 + 'echo $A',
         'A=xy; ' + 'A=$A$A; ' * 14 + 'cat $A', 'A=x; ' + 'A=${A}$A; ' * 15 + 'kill ${A:-0}', '\ud800', '\udcff', "''", '""', '$', '{', '}', '*', '?', '[', ']']

def mutate(v):
    for _ in range(rnd.randint(1, 4)):
        op = rnd.random()
        i = rnd.randint(0, len(v))
        if op < 0.45:
            v = v[:i] + rnd.choice(ATOMS) + v[i:]
        elif op < 0.6:
            o = rnd.choice(values)
            v = v[:i] + o[rnd.randint(0, len(o)):]
        elif op < 0.7 and v:
            j = rnd.randint(i, len(v))
            v = v[:i] + v[j:]
        elif op < 0.8:
            w = v.split(' ')
            k = rnd.randrange(len(w))
            q = rnd.choice(["'", '"'])
            w[k] = q + w[k] + q
            v = ' '.join(w)
        elif op < 0.9:
            v = v.replace(rnd.choice(["'", '"', ' ', '/']), rnd.choice(['', ' ', '"', '\\ ', '\n']), 1)
        else:
            v = rnd.choice(values) + rnd.choice([' ; ', ' | ', ' && ', '\n', ' $(', ' `']) + v
    return v

CWDS = [None] * 6 + ['/x/evidence/session/gate-a-a1/R3', '/usr/local/bin', '/root/projects', '', 5, ['/gate-a-a1'],
                     '/h/proot-fast/out8', 'evidence/session/gate-a-*', '/root/projects/GPU加速', {'cwd': '/usr/bin'}, 0, True]

def js(obj):
    c = rnd.choice(CWDS)
    if c is not None and isinstance(obj, dict):
        obj = dict(obj, cwd=c)
    return json.dumps(obj, ensure_ascii=rnd.random() < 0.5).encode('utf-8', 'surrogatepass')

inputs = []  # (label, stdin bytes, extra env)
for tool, v in cases:
    key = 'command' if tool == 'Bash' else 'file_path'
    inputs.append(('case', js({'tool_name': tool, 'tool_input': {key: v}}), {}))
for _ in range(N):
    v = mutate(rnd.choice(values))
    tool = rnd.choice(['Bash'] * 8 + ['Write', 'Edit', 'MultiEdit', 'NotebookEdit'])
    key = 'command' if tool == 'Bash' else rnd.choice(['file_path', 'notebook_path'])
    try:
        b = js({'tool_name': tool, 'tool_input': {key: v}})
    except UnicodeEncodeError:
        continue
    inputs.append(('mut', b, {}))

# shell-special soup: stresses shlex states, here-doc/comment scanners and substs
SOUP = list(';&|()<>`\'"\\#$={}*?[]-:/. \t\r\n\x1c\u00a0é加²') + ['kill', 'adb', 'pgrep', 'ps', 'EOF', 'x', 'bash', '-c']
for _ in range(N // 3):
    v = ''.join(rnd.choice(SOUP + ATOMS[:40]) for _ in range(rnd.randint(1, 30)))
    inputs.append(('soup', js({'tool_name': 'Bash', 'tool_input': {'command': v}}), {}))

# non-string / odd-shaped JSON values that the hook str()s or ignores
odd_vals = [['/x/gate-a-a1/y'], {'a': 'adb devices'}, ['adb', 'devices'], 1, 0, -0.0, 1e16, 1.5e-7, float('nan'),
            True, False, None, [], {}, '', ["it's", 'q"', '\x01é​'], {'k': ['/usr/bin/f8-shard']}, 5037,
            ['com.termux.x11'], [1e300, -1e-5, 123456789012345678.0]]
for v in odd_vals:
    for tool, key in [('Bash', 'command'), ('Write', 'file_path'), ('NotebookEdit', 'notebook_path')]:
        inputs.append(('odd', json.dumps({'tool_name': tool, 'tool_input': {key: v}}).encode(), {}))
raw = [
    b'', b'not json', b'{}', b'[]', b'null', b'"x"', b'1', b'{"tool_name":"Bash"}', b'{"tool_name":"Bash","tool_input":null}',
    b'{"tool_name":"Bash","tool_input":"adb devices"}', b'{"tool_name":"Bash","tool_input":[]}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"}}', b'{"tool_name":"Bash","tool_input":{"command":"adb devices"}} x',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},}', b'\xef\xbb\xbf{"tool_name":"Bash","tool_input":{"command":"adb devices"}}',
    b' \t\r\n{"tool_name":"Bash","tool_input":{"command":"adb devices"}}\n\n',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"tool_input":{"command":"ls"}}',
    b'{"tool_name":"Bash","tool_input":{"command":"ls"},"tool_name":"Bash","tool_input":{"command":"adb devices"}}',
    b'{"tool_name":["Bash"],"tool_input":{"command":"adb devices"}}', b'{"tool_name":"Bash","tool_input":{"command":"adb\\u0020devices"}}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices \\ud800"}}', b'{"tool_name":"Bash","tool_input":{"command":"adb \\ud800\\udc00 devices"}}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices \\ud800\\u0041"}}', b'{"tool_name":"Bash","tool_input":{"command":"adb devices \\ud800\\uZZZZ"}}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb\tdevices"}}', b'{"tool_name":"Bash","tool_input":{"command":"adb devices\\x"}}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"n":NaN,"i":-Infinity}', b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"n":01}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"n":1.}', b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"n":-}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"n":1e5,"m":-0,"o":2E-3}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"n":' + b'9' * 4300 + b'}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"n":-' + b'9' * 4301 + b'}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"z":' + b'[' * 9996 + b']' * 9996 + b'}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices"},"z":' + b'[' * 9997 + b']' * 9997 + b'}',
    b'{"tool_name":"Bash","tool_input":{"command":' + b'[' * 9995 + b'"/gate-a-a1/"' + b']' * 9995 + b'}}',
    b'{"tool_name":"Bash","tool_input":{"command":"adb devices \xff\xfe"}}', b'{"tool_name":"Bash","tool_input":{"command":"adb \xed\xa0\x80"}}',
    b'{"tool_name":"Write","tool_input":{"file_path":"/x/gate-a-a1/\xc3"}}', b'{"tool_name":"Bash","tool_input":{"command":"ls \xe2\x82"}}',
]
for k in (300, 2000):
    raw.append(json.dumps({'tool_name': 'Bash', 'tool_input': {'command': '${a-' * k + 'echo x > gate-a-a1/q'}}).encode())
    raw.append(json.dumps({'tool_name': 'Bash', 'tool_input': {'command': 'cat <<X\n' * k + 'X\nadb devices'}}).encode())
    raw.append(json.dumps({'tool_name': 'Bash', 'tool_input': {'command': 'bash <<-Y\n\t ' * k + ' Y \npkill a'}}).encode())
for b in raw:
    inputs.append(('raw', b, {}))
    inputs.append(('raw-C', b, {'LC_ALL': 'C'}))
# Agent/Task memory gate with odd meminfo files
tmpd = tempfile.mkdtemp(prefix='f8rl-diff-')
atexit.register(shutil.rmtree, tmpd, True)
mems = {'lo': b'MemAvailable: 1000000 kB\n', 'hi': b'MemAvailable: 1600000 kB\n', 'edge': b'MemAvailable: 1535999 kB',
        'cr': b'x\rMemAvailable:\t\t42 kB', 'crlf': b'MemTotal: 1\r\nMemAvailable:  7\r\n', 'nl': b'MemAvailable:\n\n 300',
        'uni': 'MemAvailable: ١٢٣٤ kB'.encode(), 'nodig': b'MemAvailable: kB\nMemAvailable: 99', 'none': b'MemFree: 1',
        'bad': b'MemAvailable: 1\xff', 'huge': b'MemAvailable: ' + b'1' * 4301, 'big': b'MemAvailable: 0000000000000000000000000000012',
        'indent': b' MemAvailable: 5', 'fs': b'MemAvailable:\x1c5'}
for name, content in mems.items():
    p = os.path.join(tmpd, name)
    with open(p, 'wb') as f:
        f.write(content)
    for tool in ('Agent', 'Task'):
        inputs.append(('mem', json.dumps({'tool_name': tool, 'tool_input': {'prompt': 'x'}}).encode(), {'F8_MEMINFO': p}))
inputs.append(('mem', b'{"tool_name":"Agent","tool_input":{}}', {'F8_MEMINFO': os.path.join(tmpd, 'missing')}))
inputs.append(('mem', b'{"tool_name":"Agent","tool_input":"x"}', {'F8_MEMINFO': os.path.join(tmpd, 'lo')}))
inputs.append(('mem', b'{"tool_name":"Agent","tool_input":{}}', {'F8_MEMINFO': ''}))
inputs.append(('mem', b'{"tool_name":"Agent","tool_input":{}}', {'F8_MEMINFO': tmpd}))

def cap():
    resource.setrlimit(resource.RLIMIT_AS, (1500000 * 1024,) * 2)

def run(cmd, b, extra):
    env = dict(os.environ, **extra)
    r = subprocess.run(cmd, input=b, capture_output=True, env=env, timeout=60, preexec_fn=cap)
    return r.stdout, r.returncode

def check(item):
    label, b, extra = item
    return label, b, extra, run(PY, b, extra), run(RS, b, extra)

bad, counts, decisions = [], {}, {}
with ThreadPoolExecutor(3) as ex:
    for label, b, extra, p, r in ex.map(check, inputs):
        counts[label] = counts.get(label, 0) + 1
        dec = p[0].split(b'"permissionDecision": "')[1].split(b'"')[0].decode() if p[0] else 'allow'
        decisions[dec] = decisions.get(dec, 0) + 1
        if p != r:
            bad.append((label, b, extra, p, r))
for label, b, extra, p, r in bad[:20]:
    print('DIFF', label, extra, repr(b[:300]), '\n  py:', p, '\n  rs:', r)
print('seed', SEED, 'inputs', len(inputs), counts, 'python decisions', decisions, 'differences', len(bad))
sys.exit(1 if bad else 0)
