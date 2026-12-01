#!/usr/bin/env python3
"""Fixture for the F8_PY_FIXTURE unit test: random patch texts -> patch_paths(), paths -> normpath(),
tool names -> CODE_TOOL, code -> CODE_SPAWN/CODE_WRITE/CODE_STR.findall."""
import importlib.util, json, posixpath, random, sys
spec = importlib.util.spec_from_file_location('hook', '/root/.claude/hooks/f8-redline.py')
hook = importlib.util.module_from_spec(spec); spec.loader.exec_module(hook)
r = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
A = ['***', '*** ', '**', ' ', '  ', '\t', '\n', '\n\n', '\r', '\x1c', ' ', '　', '\x85', 'Add', 'Update', 'Delete',
     'Move', 'add', 'File', 'file', 'to', 'To', ':', ': ', ' : ', 'a', 'b c', '/x/gate-a-a1/v', ' -> ', '->', '-> b', 'a ->',
     '*** Add File: ', '*** Move File: a -> b', '*** Update File:', '  *** Delete  File : x  ', 'Move to', 'x\n']
P = ['', '/', '//', '///', '.', '..', 'a', 'b', '..', '.', '', 'c d', '加']
for _ in range(150000):
    t = ''.join(r.choice(A) for _ in range(r.randint(0, 10)))
    print('patch', json.dumps(t), json.dumps('\0'.join(hook.patch_paths(t))), sep='\t')
for _ in range(50000):
    p = ''.join(r.choice(P) + r.choice(['/', '/', '//', '']) for _ in range(r.randint(0, 6)))
    print('norm', json.dumps(p), json.dumps(posixpath.normpath(p)), sep='\t')

N = ['repl', 'REPL', 'Repl_', 'replace', 'xrepl', '_repl', 'repl1', 'ſ', 'K', 'İ', 'ı', '__js', '__JS', '__js\n', '\n', 'java',
     'JavaScript', 'execute_code', 'EXECUTE_CODE', 'run_extension_code', 'execute_notebooK', 'execute_notebooK', 'cua', 'CUA',
     'computer_use', 'computer-use', 'computer_ſe', 'mcp__', 'node', '_', '-', 'é', '1', 'r', 'e', 'p', 'l']
for _ in range(60000):
    t = ''.join(r.choice(N) for _ in range(r.randint(0, 5)))
    print('ctool', json.dumps(t), json.dumps(str(bool(hook.CODE_TOOL.search(t))).lower()), sep='\t')
C = ['child_process', 'execSync', 'spawn(', 'xspawn(', 'é spawn(', '_fork(', 'fork(', 'Popen(', 'os.execv', 'os.execx', 'subprocess',
     'writeFile', 'rm(', 'arm(', 'rmSync(', 'cp(', '.cp(', 'cpSync(', 'shutil.', 'open(', 'xopen(', ' open(', 'é', ')', '(',
     "'", '"', '`', '\\', '\\\n', '\n', 'w', 'a', 'x', '+', 'r', 'b', 't', 'rb', "'w'", '"a+"', "'rbt+'", "'r'", 'f, ', 'mode=',
     '/x/gate-a-a1/f', '/usr/bin/f8desk', 'rel/p', '/tmp/x', ' ', 'q', '\\\'', '\\"', '\\`']
for _ in range(80000):
    t = ''.join(r.choice(C) for _ in range(r.randint(0, 12)))
    print('spawn', json.dumps(t), json.dumps(str(bool(hook.CODE_SPAWN.search(t))).lower()), sep='\t')
    print('write', json.dumps(t), json.dumps(str(bool(hook.CODE_WRITE.search(t))).lower()), sep='\t')
    print('strs', json.dumps(t), json.dumps('\0'.join(hook.CODE_STR.findall(t))), sep='\t')
