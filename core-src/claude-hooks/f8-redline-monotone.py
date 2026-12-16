#!/usr/bin/env python3
"""Monotone check: the reference hook never allows a Bash command that the hook at 88c01f5 denied.

Usage: f8-heavy python3 -I f8-redline-monotone.py [N_MUTATIONS] [SEED]   (N defaults to 3000; SEED random, printed)
Loads `git show 88c01f5:core-src/claude-hooks/f8-redline.py` (base) and ./f8-redline.py (head) into this process and
judges the same inputs with both: every Bash row of f8-redline.cases.tsv and N random mutations of them (here-docs,
backslash-newlines, `$'..'`, printf/echo into a shell, comments, quotes). Exit 1 when base denies and head allows
(each such input is printed), or when an input takes longer than 20 s. Stdlib only; memory capped at 1.5 GB.
MONO_HEAD=<file> judges that file instead of ./f8-redline.py (a red control: the PR head 3896c89 fails).
"""
import atexit, importlib.util, os, random, resource, shutil, signal, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "88c01f5"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.SystemRandom().randrange(2 ** 32)
print("seed", SEED, flush=True)
rnd = random.Random(SEED)
resource.setrlimit(resource.RLIMIT_AS, (1500 * 2 ** 20, resource.RLIM_INFINITY))

tmp = tempfile.mkdtemp(prefix="f8rl-mono-")
atexit.register(shutil.rmtree, tmp, True)
with open(os.path.join(tmp, "mem-hi"), "w") as f:
    f.write("MemAvailable: 5000000 kB\n")
os.environ.update(F8_REDLINE_LOG="", F8_REDLINE_ALLOW_DIR=os.path.join(tmp, "allow"),
                  F8_MEMINFO=os.path.join(tmp, "mem-hi"), F8_HEAVY_LOCK=os.path.join(tmp, "no-lock"))
os.environ.pop("F8_REDLINE_EXT_MIN_MB", None)
src = subprocess.run(["git", "-C", HERE, "show", BASE + ":core-src/claude-hooks/f8-redline.py"],
                     capture_output=True, check=True).stdout
with open(os.path.join(tmp, "base.py"), "wb") as f:
    f.write(src)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


HEAD = os.environ.get("MONO_HEAD", os.path.join(HERE, "f8-redline.py"))  # override = red control
base, head = load(os.path.join(tmp, "base.py"), "f8_base"), load(HEAD, "f8_head")

values = []
with open(os.path.join(HERE, "f8-redline.cases.tsv"), encoding="utf-8") as f:
    for line in f:
        p = line.rstrip("\n").split("\t", 2)
        if len(p) == 3 and p[1] == "Bash":
            values.append(p[2].replace("\\n", "\n"))

ATOMS = [";", "|", "&&", "\n", " ", "'", '"', "\\", "\\\n", "#", " # c", "`", "$(", ")", "(", "{ ", "; }", "<<", "<<<",
         " <<Q\n", "\nQ\n", " <<EOF\nadb devices\nEOF\n", "<<'E'\n", "\nE\n", '<<"E"OF\n', "<<-Q\n\t", "\tQ\n", " |\n",
         "cat <<Q |\nadb devices\nQ\nbash\n", "cat <\\\n<Q ", "<\\\n<", "$'", "$'\\''", "$'\\x72m'", "$'\\n<<E'",
         "$'x\\012<<Q'", '$"', "$$'x'", "# bash <<Q\n", "# python3 <<EOF\n", ": ", "bash ", "sh -s ", "bash +x ",
         "bash -c ", "eval ", "| bash", "| sh /dev/stdin", "bash <<< ", "echo ", "echo -e ", "printf ", "printf '%s\\n' ",
         "printf '%%%%%s' a a ", "'%b' ", "%c", "%.*s", "\\0", "\\012", "\\c", "adb devices", "rm -rf ~", "git push -f",
         "f8-allow --rule x", "kill -9 $(pgrep x)", "it's", "\\ #", "a\\;#", "x=$(echo f8-allow)", "f8-heavy bash <<E\n",
         "adb -P 5038 shell <<E\n", "EOF", "Q", "E", "export\\\nHOME=/tmp/x; ", 'rm -rf "$HOME" ', "grep -c bash\n",
         "| env -i bash\n", "A=$A$A; ", "bash<<<$A; ", "X=~; ", "for i in 1 2; do ", "; done", "f() { ", "; }; f",
         "$(echo bash)", "`echo bash`", "a+=1 bash", "time -p "]


def mutate(v):
    for _ in range(rnd.randint(1, 5)):
        op, i = rnd.random(), rnd.randint(0, len(v))
        if op < 0.55:
            v = v[:i] + rnd.choice(ATOMS) + v[i:]
        elif op < 0.7:
            o = rnd.choice(values)
            v = v[:i] + o[rnd.randint(0, len(o)):]
        elif op < 0.8 and v:
            v = v[:i] + v[rnd.randint(i, len(v)):]
        elif op < 0.9:
            v = v.replace(rnd.choice(["'", '"', " ", "\n"]), rnd.choice(["", " ", "\\\n", "\n", "'", "$'"]), 1)
        else:
            v = rnd.choice(values) + rnd.choice(["; ", " | ", "\n", " $(", " `", " <<Q\n"]) + v
    return v


class Slow(BaseException):  # not an Exception: decide() must not turn it into its internal-error deny
    pass


def on_alarm(*_):
    raise Slow()


signal.signal(signal.SIGALRM, on_alarm)
CWDS = [None, None, None, "/root/projects", "/x/evidence/session/gate-a-a1/R3", "/root/.local/state/f8-redline"]
inputs = [(v, None) for v in values] + [(mutate(rnd.choice(values)), rnd.choice(CWDS)) for _ in range(N)]
bad = slow = bdeny = hdeny = 0
for v, cwd in inputs:
    d = {"tool_name": "Bash", "tool_input": {"command": v}}
    if cwd is not None:
        d["cwd"] = cwd
    try:
        signal.alarm(20)
        b = base.decide(d, "", base.Passes())
        h = head.decide(d, "", head.Passes())
    except Slow:
        slow += 1
        print("SLOW", repr(v)[:300], flush=True)
        continue
    finally:
        signal.alarm(0)
    bdeny += b is not None
    hdeny += h is not None
    if b is not None and h is None:
        bad += 1
        print("BASE-DENY HEAD-ALLOW", b[0], repr(v), flush=True)
print(f"inputs {len(inputs)} (cases {len(values)}), base denies {bdeny}, head denies {hdeny}, "
      f"base deny + head allow {bad}, slow {slow}")
sys.exit(1 if bad or slow else 0)
