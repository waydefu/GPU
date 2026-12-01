#!/usr/bin/env python3
"""Fixture for the F8_PY_FIXTURE unit test: random patch texts -> patch_paths(), paths -> normpath()."""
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
