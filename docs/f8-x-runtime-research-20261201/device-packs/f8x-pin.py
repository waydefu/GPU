#!/usr/bin/env python3
"""f8x-pin.py <cpulist> <cmd> [args...] — set this process's CPU affinity, then exec cmd.

Used by DP-01 so the PRoot tracer (and, through inheritance, its tracees) start
pinned without depending on util-linux `taskset`. <cpulist> is like "2", "2,3"
or "0-5". Affinity is inherited across fork/exec; a guest-side second
f8x-pin/taskset can give the tracee a different mask than its tracer.
Exit 64 on a bad cpulist, 65 if the kernel refuses the mask (e.g. the cpuset
of this app does not include the CPU: then the cell is INVALID, not FAIL).
"""
import os
import sys


def parse(spec):
    cpus = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            cpus.update(range(int(a), int(b) + 1))
        elif part:
            cpus.add(int(part))
    return cpus


def main():
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 64
    try:
        cpus = parse(sys.argv[1])
    except ValueError:
        return 64
    try:
        os.sched_setaffinity(0, cpus)
    except OSError as e:
        print(f"f8x-pin: sched_setaffinity({sorted(cpus)}) refused: {e}", file=sys.stderr)
        return 65
    got = os.sched_getaffinity(0)
    if got != cpus:
        print(f"f8x-pin: asked {sorted(cpus)} got {sorted(got)}", file=sys.stderr)
        return 65
    os.execvp(sys.argv[2], sys.argv[2:])
    return 127


if __name__ == "__main__":
    sys.exit(main())
