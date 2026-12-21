#!/usr/bin/env python3
"""Run the Python reference hook once per input without starting Python once per input (used by diff.py).

    python3 -I pyfork.py SCRIPT CONTROL_FD

Started with the environment of one locale (the interpreter fixes stdin's and stdout's encoding, and UTF-8 mode, at
startup), this process compiles and executes SCRIPT once, without running its main guard, and then for each request
forks a child that runs SCRIPT's main() as `python3 -I SCRIPT ARGV...` would: input file on fd 0, output file on fd 1,
stderr discarded, the request's environment and argv, address space capped, SystemExit and uncaught exceptions mapped to
the exit status the interpreter gives them. The parent never calls main(), so every child starts from the state the
module has right after it was loaded. Of a cold start this saves the interpreter's start, the compile of SCRIPT and the
module's own load (2026-12-21 on the phone: 0.15 s of a 0.16 s run; deciding takes about 0.01 s).

Requests arrive on CONTROL_FD as pickles, each after its length (8 bytes, big-endian): {"in": path, "out": path, "env":
{...}, "argv": [...], "as": bytes}; env and argv items may be str or bytes, as subprocess takes them.
For each the process writes "pid N" and then, once the child has ended, "rc N" (negative: killed by that signal) to
stdout. One request at a time: the process is never multithreaded, so fork is safe.
"""
import os, pickle, resource, struct, sys, traceback

script, control = sys.argv[1], int(sys.argv[2])
with open(script, 'rb') as fh:
    code = compile(fh.read(), script, 'exec')
module = {'__name__': '__f8_reference__', '__file__': script, '__builtins__': __builtins__}
exec(code, module)
main = module['main']
out = os.fdopen(os.dup(1), 'w', buffering=1)


def exit_status(error):
    """What the interpreter makes of SystemExit(error.code) at exit."""
    c = error.code
    if c is None:
        return 0
    if isinstance(c, int):
        return c & 0xff
    try:
        print(c, file=sys.stderr)
    except Exception:
        pass
    return 1


def child(req):
    resource.setrlimit(resource.RLIMIT_AS, (req['as'],) * 2)
    for fd, path, flags in ((0, req['in'], os.O_RDONLY), (1, req['out'], os.O_WRONLY | os.O_CREAT | os.O_TRUNC),
                            (2, os.devnull, os.O_WRONLY)):
        f = os.open(path, flags, 0o600)
        os.dup2(f, fd)
        os.close(f)
    os.close(control)
    os.environ.clear()
    for k, v in req['env'].items():
        os.environb[os.fsencode(k)] = os.fsencode(v)
    sys.argv = [script] + [os.fsdecode(a) for a in req['argv']]
    try:
        main()
        status = 0
    except SystemExit as error:
        status = exit_status(error)
    except BaseException:
        traceback.print_exc()
        status = 1
    try:
        sys.stdout.flush()
    except Exception:
        status = 120  # what the interpreter returns when flushing stdout at exit fails
    os._exit(status)


with os.fdopen(control, 'rb') as requests:
    while (head := requests.read(8)):
        req = pickle.loads(requests.read(struct.unpack('>Q', head)[0]))
        sys.stdout.flush()  # nothing buffered may be written twice, by the parent and by a child
        pid = os.fork()
        if pid == 0:
            child(req)
        out.write(f'pid {pid}\n')
        _, st = os.waitpid(pid, 0)
        out.write(f'rc {os.waitstatus_to_exitcode(st)}\n')
