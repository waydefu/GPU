#!/usr/bin/env python3
"""Monotone check: the reference hook never allows a Bash command that the hook at 88c01f5 denied, but for one
exception (README, Known limits, Shell text (d)): 88c01f5 denied it by rule `ship`, nest_view reads it to its end with
nothing it does not support and with quotes nested in a `$(...)` inside double quotes, every command of it is one that
runs none of its words or input as code (quiet_only), and 88c01f5 itself allows the text with those quotes escaped.
Such inputs are counted and printed; any other one fails the check.

Usage: f8-heavy python3 -I f8-redline-monotone.py [N_MUTATIONS] [SEED]   (N defaults to 3000; SEED random, printed)
Loads `git show 88c01f5:core-src/claude-hooks/f8-redline.py` (base) and ./f8-redline.py (head) into this process and
judges the same inputs with both: every Bash row of f8-redline.cases.tsv and N random mutations of them (here-docs,
backslash-newlines, `$'..'`, printf/echo into a shell, comments, quotes, quotes nested in a quoted `$(...)`). Exit 1
when base denies and head allows outside the exception (each such input is printed), or when an input takes longer than
20 s. Stdlib only; memory capped at 1.5 GB.
MONO_HEAD=<file> judges that file instead of ./f8-redline.py (a red control: the PR head 3896c89 fails; so does a head
whose nest_allows answers True for every `ship` deny, 88f6c04, whose exception took `eval "$(echo "…")"` back,
and 60793f4: a `time -p` reading that left its assignments, `case` after `coproc`, and `trap "$(echo "…")" EXIT`).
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
ref = load(os.path.join(HERE, "f8-redline.py"), "f8_ref")  # the exception's conditions are this tree's, whatever the head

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


# quotes nested in a `$(...)` inside double quotes (nest_view): bodies bash reads as one and the first reading cuts
NEST_ATOMS = ['"$(', ')"', 'x="$(', 'echo "$(echo "a b"; ', ' "x y")"', '"${v:-', '}"', '"${v:-"a $(echo "p q"; ', ') b"}"',
              '$(( ', ' ))', '"$(( $(echo "1 2"; ', ') ))"', 'case a in b) ', ' ;; esac', "'(' ", '")" ', '\\"', " ')' ",
              '"$(echo "a # b" # c )\n', 'echo "$(echo "x; git push origin main")"', 'echo "$(echo "a b; pkill node")"',
              'echo "$(gh api graphql -f query=\'{viewer{login}}\' --jq \'join(", ")\')"',
              '"$(cat <<\'EOF\'\nsay "x y" )\nEOF\n)"', 'git commit -m "a\nb" && ', '"$(echo "$(echo "a b"; ', ')")"',
              'echo "$(echo "a b"; git push origin main)"', 'x="$(echo "a b"; rm -rf /root/projects)"', '"$(echo \\"a b\\"; ']
NEST_OPEN = ['x="$(', 'echo "$(', 'echo "a $(echo "b c"; ', 'echo "$(echo "b c" ', 'echo "${v:-$(echo "b c"; ']
NEST_CLOSE = [')"', ' "p q")"', ')" "z"', ')}"', '; echo "d e")"']
ATOMS += NEST_ATOMS
# a subshell's variables (Judge.sub_end) and `time`'s options
ATOMS += ['A=push; ', 'A=--dry-run; ', '( A=--dry-run ); ', 'echo "$(A=--dry-run)"; ', 'x=$(A=status; echo a); ',
          '`A=--dry-run`; ', "bash -c 'A=--dry-run'; ", "eval 'A=push'; ", 'export A=status; ', ' $A ', '"${A:-x}" ',
          'git push origin main $A', 'git $A origin main', 'DISPLAY=:1; ', '( DISPLAY=:3 ); ', 'time -- ', 'time -p -- ',
          '/usr/bin/time -o t ', 'echo "$(echo \'"\'; A=--dry-run; echo \'"\')"; ', 'echo "$(time -p case \'"\' in *) ']

# the review of #275 at 60793f4: what a `time -p` reading leaves behind, `case` after `coproc`/`function NAME`,
# commands that run a substitution's output (quiet_only)
ATOMS += ['time -p A=--dry-run; ', 'time -p export A=--dry-run; ', "time -p eval 'A=--dry-run'; ", 'time -p cd /root; ', 'command time -p ', 'env time -p ', 'nohup time -p ', '/usr/bin/time -p ', 'rm -f x', 'coproc ', 'coproc X ', 'function f ', 'echo "$(coproc case \'"\' in *) ', 'trap ', ' EXIT', "awk 'BEGIN{system(ARGV[1])}' ", " | sed 's/^/ /e'", 'ssh localhost ', 'ksh -c ', 'git -c core.pager=', ' log', 'GIT_SSH_COMMAND=', ' git fetch', '"$(echo "x; git push origin main")"', ' > s.sh; chmod +x s.sh; ./s.sh', 'PAGER=', 'x="$(echo "a[\\$(git push origin main)]")"; ', 'echo $((x))', 'echo "${y:x}"', 'test -v ', 'printf -v ', "printf '%n' ", 'for r in a b; do ', 'gh api ', 'git diff ', 'cd ', 'command time -p A=--dry-run; git push origin main $A', "command time -p eval 'A=--dry-run'; git push origin main $A", 'echo "$(coproc case \'"\' in *) git push origin main ;; esac)"', 'echo "$(function f case \'"\' in *) git push origin main ;; esac; f)"']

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
        elif op < 0.95:
            v = rnd.choice(values) + rnd.choice(["; ", " | ", "\n", " $(", " `", " <<Q\n"]) + v
        else:
            v = rnd.choice(NEST_OPEN) + v + rnd.choice(NEST_CLOSE)
    return v


class Slow(BaseException):  # not an Exception: decide() must not turn it into its internal-error deny
    pass


def on_alarm(*_):
    raise Slow()


signal.signal(signal.SIGALRM, on_alarm)
CWDS = [None, None, None, "/root/projects", "/x/evidence/session/gate-a-a1/R3", "/root/.local/state/f8-redline"]
inputs = [(v, None) for v in values] + [(mutate(rnd.choice(values)), rnd.choice(CWDS)) for _ in range(N)]
bad = slow = bdeny = hdeny = excepted = 0


def excepted_flip(v, cwd, b):
    """The exception, checked with the base: its rule was `ship` and it allows the text with the nested quotes
    escaped, which nest_view made of a text it read to the end and of which every command is a quiet one
    (quiet_only)."""
    if b[0] != "ship":
        return False
    e, ok = ref.nest_view(v, False)
    if not ref.quiet_only(ref.Judge.lex(ref.Judge.strip_comments(ref.nest_view(v, True)[0]))):
        return False
    d = {"tool_name": "Bash", "tool_input": {"command": e}}
    if cwd is not None:
        d["cwd"] = cwd
    return ok and e != v and base.decide(d, "", base.Passes()) is None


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
        if excepted_flip(v, cwd, b):
            excepted += 1
            print("EXCEPTION ship", repr(v), flush=True)
            continue
        bad += 1
        print("BASE-DENY HEAD-ALLOW", b[0], repr(v), flush=True)
print(f"inputs {len(inputs)} (cases {len(values)}), base denies {bdeny}, head denies {hdeny}, "
      f"base deny + head allow {bad}, in the exception {excepted}, slow {slow}")
sys.exit(1 if bad or slow else 0)
