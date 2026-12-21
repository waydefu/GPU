#!/usr/bin/env python3
"""Differential check: Python hook vs Rust port, byte-for-byte stdout + exit code.

Usage: f8-heavy python3 -I diff.py [N_MUTATIONS] [SEED]   (SEED defaults to a random one, printed)
Every hook run is capped at 1.5 GB of address space (lmkd kills all of Termux on OOM).
Inputs: every case of ../f8-redline.cases.tsv, N random mutations of them (splice, quote,
shell-operator/here-doc/non-ASCII insertion), other tools, non-string JSON values, malformed
and edge-case JSON, invalid UTF-8 under two locales, and Agent/Task/Workflow with odd meminfo files.
Each run gets its own directory for the decision log and heavy.jsonl (compared too, ts aside); some runs get a fresh
user-pass directory (the files left afterwards are compared too). Memory is a fixed fake meminfo and f8-heavy's
admissions (F8_HEAVY_LOCK) are absent unless an input sets its own: real ones could change between the two runs.
"""
import atexit, hashlib, json, os, pickle, random, re, resource, shutil, struct, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PY = ['python3', '-I', os.path.join(HERE, '..', 'f8-redline.py')]
RS = os.environ.get('RS_HOOK', os.path.join(HERE, 'target', 'release', 'f8-redline')).split()  # override = red control
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.SystemRandom().randrange(2 ** 32)
print('seed', SEED, flush=True)
rnd = random.Random(SEED)

cases, ti_cases = [], []  # ti_cases: a tool other than a shell tool with a whole tool_input object (column 3 is `{…}`)
with open(os.path.join(HERE, '..', 'f8-redline.cases.tsv'), encoding='utf-8') as f:
    for line in f:
        p = line.rstrip('\n').split('\t', 2)
        if len(p) == 3 and p[0]:
            if p[1] not in ('Bash', 'Monitor', 'mcp__terminal__run_in_terminal') and p[2].startswith('{'):
                ti_cases.append((p[1], json.loads(p[2])))  # JSON already: its \n is JSON's
            else:
                cases.append((p[1], p[2].replace('\\n', '\n')))
values = [v for _, v in cases]

ATOMS = [';', '|', '||', '&&', '&', '|&', '(', ')', '$(', '`', '>', '>>', '2>&1', '<', '<(', '>(', '<<<', '\n',
         ' <<EOF\nadb devices\nEOF\n', ' <<-\'X\'\n\tpkill x\n\tX\n', '<<"E"\nrm -rf evidence/session/gate-a-a1\nE',
         '<<-\'Q', '<<- E\n E \n', '$((1<<2))', "'", '"', '\\', '\\\n', '#', ' # c', '\t', '\r', '\x1c', ' ',
         '　', '\u0085', '/root/projects/GPU加速', '加速', '²', '٣', '́', '‿', 'é', '\U0001F600',
         '${PREFIX}', '$PREFIX/bin/f8desk-x', '/usr/bin/f8-shard\n', '${X:-:1}', '${D-y}', '$ADB', 'ADB=adb ', 'x=$(pgrep a); kill $x',
         'pids=`ps ax`; kill ${pids}', 'kill -9 $(pidof y)', 'DISPLAY=:1 ', 'DISPLAY=:3 ', 'DISPLAY=:1.٣ ', 'xdotool key a',
         'glxgears ', 'vkcube ', 'f8-gpu ', 'xkill ', 'DISPLAY= ',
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
         'A=xy; ' + 'A=$A$A; ' * 14 + 'cat $A',
         "apply_patch <<'EOF'\n*** Begin Patch\n*** Update File: evidence/session/gate-a-a1/x\n*** End Patch\nEOF\n",
         'cat <<P | applypatch\n  ***  Add  File :  /usr/bin/f8desk-x \nP\n', "apply_patch '*** Move File: a -> /x/gate-a-a1/b' ",
         'apply_patch "*** Add File: rel/f" ', 'bash', 'bash -l', 'sh -i ', 'su -', 'zsh --login', 'adb -P 5038 shell',
         'adb -P 5038 shell -t', 'cd /x/evidence/session/gate-a-a1; ', 'cd /usr/local/bin && ', 'cd gate-a-a1; cd /root; ',
         'cd ..; ', 'cd; ', 'echo ls | bash', 'bash < s.sh', 'sh -s < x', 'bash <<<"ls"', 'cat c | adb -P 5038 shell',
         'adb -P 5038 shell < cmds', 'sh --version', 'bash --help', 'bash -l --version', 'pushd /x/evidence/session/gate-a-a1; ',
         'pushd /usr/local/bin && popd; ', 'D=/x/evidence/session/gate-a-a1; ', 'export P=/usr/local/bin/f8desk; ',
         'local X=proot-fast/out8 ', 'declare Y=/usr/bin; ', 'A=1 B=gate-a-a1/x; ', 'Q=/usr/local/bin/; ', 'A=x; ' + 'A=${A}$A; ' * 15 + 'kill ${A:-0}', '\ud800', '\udcff', "''", '""', '$', '{', '}', '*', '?', '[', ']',
         'git push ', 'git -c a=b push ', '--dry-run ', '-nv ', 'gh pr merge ', 'gh api ', '-X POST ', '-XGET ', '--method=HEAD ',
         '-f ', '-Fq=@x ', '--raw-field=a=b ', '--input ', 'graphql ', 'query=mutation{x} ', '-R a/b ', 'f8-ship merge 1 ', '-h ', '-iX', '-X=', '-ifq=', 'query=\x1c mutation ', '../r.git ', 'file:///r ', '--attr-source ', 'query=# c\n{ x } ', 'query=\ufeff,query ', '-f operationName=B ', 'query="$(cat <<E\nmutation\nE\n)" ',
         'repos/a/b/pulls/5/merge ', '/repos/{owner}/{repo}/MERGES?x ', 'https://api.github.com/repos/a/b//git/refs/heads/x ',
         'repos/a/b/contents#x ', 'repos/a/b/git/ref ', 'repos/a/b/merge-upstream/ ', 'repos//b/pulls/1/merge ', 'merg%65 ',
         '/graphql ', 'https://h/graphql/ ', 'query=mutation($id: ID!) { a(x: $id) } ', 'query=mutation { $X } ',
         'query=mutation($X :ID){ mergePullRequest } ', 'query=$1 ', 'query=@f ', 'query=`x` ', '`echo merge` ', '--disable-auto ',
         'repo create a/b ', '--push ', 'createCommitOnBranch ', 'ENQUEUEPULLREQUEST ', '\u212aelvin ', 'repos/a/b/pulls/\u0130/merge ',
         'query=mutation { addComment(input:{}) { a } } ', 'query=mutation M($i: ID) { resolveReviewThread(input:{threadId:$i}) { a } } ',
         '{branch} ', ':owner ', '{P,} ', '{1..3} ', '... on Mutation ', 'fragment F on Mutation { mergePullRequest } ', '"""x""" ',
         '"str\\"} " ', 'repos/{owner}/{repo}/labels ', 'repos/a/b/branches/main/protection/x ', 'user/repos ', 'orgs/o/repos ',
         '-f default_branch=x ', '--push=1 ', 'alias set ', 'repo sync a/b ', '--disable-auto -R a/b ', '-A ', '/graphql ', '@include(if:true) ',
         'while ', 'until ', 'pgrep -f x', 'pgrep -x -af y ', 'pgrep -o f ', '; done', '\n  done ', 'doner ', '{0,4000}',
         '{1000}', '{0999}', '{,1500}', '{00001000}', 'grep -E ', 'egrep ', 'gawk ', 'sed -E ', 'git-grep ', 'awk-x ',
         'rm -rf /root/projects ', 'rm -rf ~/.claude', 'rm -r ', 'rm -fR ', '-- ', 'gh repo delete a/b ', 'gh repo create x --public ',
         'gh repo edit --visibility public ', 'gh gist create -p ', 'gh pr create -R termux/termux-x11 ', '--repo=Termux/termux-x11.git ',
         'npm publish ', 'gh api -X DELETE repos/a/b ', '-XDELETE ', 'dd if=x of=/dev/block/sda ', 'of=/dev/mmcblk0 ', 'mkfs.ext4 ',
         'f8-adb ', 'f8-adb shell ', 'hermes chat ', 'agy -p ', '/x/agy --prompt=q ', 'codex exec ', 'claude --print ', 'claude -p ',
         '--version ', 'f8-allow ', 'f8-allow --list', '~/.local/state/f8-redline/allow/x.json', '/root/.local/state/f8-redline/allow/',
         '/root/.claude/hooks/bin/f8-redline', '~/.claude/hooks/bin/f8-red*', '/root/.local/share/f8-git-hooks/x', 'find / -delete',
         'find . -name x -delete', 'rsync --delete a/ /root/', 'cd /root/projects; ', 'cd ~; ', 'cd -; ', 'popd; ', '$HOME', '${HOME}/',
         '$PREFIX', 'chmod +x ', 'touch ', 'truncate -s0 ', 'unlink ', '.git', '/.git ', 'xfce4-session-logout ', 'f8desk restart',
         '/root', '/sdcard', '/storage/emulated/0/..', '/data/data/com.termux/files/home', '*', '/root/projects/*', 'node_modules ',
         '--rule ', '--rule live-direct ', '--rule Kill ', '--for 2h ', '--for x ', 'ab12CD34ef56 ', 'f8desk stop', 'f8-allow --for 30m ',
         # rule 16: f8-allow as a word, the source copy, script text, the state directory
         'python3 ~/.local/bin/f8-allow ', '"$(which f8-allow)" ', '$(command -v f8-allow) ', '`which f8-allow` ', 'f8-allow -h',
         'core-src/claude-hooks/f8-allow ', '/x/core-src/claude-hooks/f8-allow', './f8-allow ', 'git add ', 'git -C x log ',
         'git commit ', 'sed -n 1p ', 'cat ', 'head ', 'cp ', 'python3 -c \'os.system("f8-allow")\' ', 'perl -e ', 'node -e ',
         'python3.12 ', 'f8-allowed ', 'f8_allow ', '~/.local/state/f8-redline/', '/root/.local/state/f8-redline/decisions.jsonl',
         '$HOME/.local/state/f8-redline', '${HOME}/.local/state/f8-redline-x', 'of=/root/.local/state/f8-redline/allow/p.json ',
         '/root/.local/state/x/../f8-redline/allow ', 'tar -xf p.tar -C ', 'unzip p.zip -d ', 'curl -o ', 'git clone /tmp/r ',
         'jq . ', 'ls ', 'stat ', 'tail -f ', 'find ~/.local/state/f8-redline -delete', 'test -d ', '[ -e ',
         # rule 16: f8-allow as an argument of read-only and git commands vs. run; decision-log reads and writes
         'which f8-allow ', 'grep f8-allow ', 'echo f8-allow ', 'type f8-allow ', 'command -v f8-allow ', 'git mv ', 'git rm ',
         'git restore ', 'git show HEAD:', 'sha256sum ', 'wc -l ', 'install -m755 ', '~/.local/bin/f8-allow ', 'source ', '. ',
         'X=$(which f8-allow); ', 'X="$(which f8-allow)"; ', 'X=`which f8-allow`; ', 'A=f8-allow; ', '$X ', '"$A" ', '${X} ',
         'bash -x ', 'sh -o x ', 'ruby -e ', 'python3 -W x ', '-uc ', '-I ', '--eval=', '--require x ', 'find . -exec ',
         '-execdir ', 'watch ', 'flock l ', 'sudo ', 'env ', '$(true) ', '$(echo f8-allow) ', 'eval ', '-- ',
         'python3 -c \'open("/root/.local/state/f8-redline/decisions.jsonl")\' ', 'awk 1 ', 'sort ', 'sort -o ', 'printf %s ',
         'echo ', '> ~/.local/state/f8-redline/decisions.jsonl', '>> /root/.local/state/f8-redline/decisions.jsonl.1 ', 'rm ',
         'mv ', 'ln -s ', 'ln ', 'perl -pi -e x ', 'perl -i ', 'wget -O ', '--output-document=', '--directory=', '-C',
         'curl --output=', '-o', 'chown x ', 'tee -a ', 'rmdir ', '/root/.local/state/f8-redline ', '~/.local/state/f8-redline/a* ',
         '~/.local/state/f8-redline/decisions.jsonl.2 ', '$HOME/.local/state/f8-redline/', '"/root/.local/state/f8-redline/"',
         # interpreter here-docs and here-strings (script text), pgrep/regex text inside them, sed patterns, messages
         "python3 - <<'X'\nopen('/root/.local/state/f8-redline/allow/x.json','w')\nX\n", "python3 <<'X'\nos.system('f8-allow --rule kill')\nX\n",
         'node <<EOF\nrequire("fs").writeFileSync("~/.local/state/f8-redline/allow/x","{}")\nEOF\n', "perl - <<-X\n\tsystem('f8-allow');\n\tX\n",
         "cat <<'X' | python3 -\nprint(open('/root/.local/state/f8-redline/decisions.jsonl').read())\nX\n", 'ruby <<R\nR\n',
         "python3.12 - <<'P'\ns = 'while true; do pgrep -f x; done'\nr = '[^\"]{0,4000}' # grep\nP\n", "python3 - <<'X'\n", '\nX\n',
         'python3 <<< ', "node - <<< 'f8-allow' ", '| python3 - ', 'sudo python3 - <<E\n', '\nE\n', 'perl -e ', 'python3 -c ',
         # the pass directory by its tail, piped script text, more interpreters, awk system()/pipes
         'Path.home()/".local/state/f8-redline/allow/x" ', '".local/state/f8-redline/allow"', 'state/f8-redline/allow/ ',
         'state/f8-redline ', 'state/f8-redline/a* ', 'state/f8-redline/[ab]* ', 'state/f8-redline/de* ', 'mystate/f8-redline/allow ',
         '.local/state/f8-redline-x/allow ', 'cd ~/.local && ', 'cd ~ && ', '加速/allow/x ', '"加速/allow"', 'x加速/allow ',
         'no-passes/x ', 'allow-fixed/ ', 'build/allow/x ', 'docs/f8-redline/allowlist.md ', '~/.local/state/myapp/allow/x ',
         "echo 'os.system(\"f8-allow\")' | python3", "printf 'state/f8-redline/allow' | python3 - ", 'echo f8-allow | ', '| python3',
         '| perl -', '| lua', 'echo hello | python3 -c x ', 'lua -e ', 'php -r ', 'bun -e ', 'deno eval ', 'deno <<< ', 'deno run x ',
         "lua <<'X'\nos.execute('f8-allow')\nX\n", 'php <<< ', 'bun <<E\n', "awk 'BEGIN{system(\"f8-allow --rule kill\")}' ",
         "awk 'BEGIN{print 1 | \"f8-allow\"}' ", "gawk -e 'BEGIN{\"f8-allow\" | getline}' ", 'system(', 'system (', ' | getline',
         '|& ', '"f8-allow --rule kill" ', 'mysystem(', 'awk -f p.awk ', 'awk -F: ', 'awk -v x=1 ', '--source=', '"\\"', '")',
         "sed -i 's|a|~/.local/state/f8-redline/allow|' ", "sed -e 's/x/$HOME\\/.local\\/state\\/f8-redline\\/allow/g' ",
         "'s|a|b|w /root/.local/state/f8-redline/allow/x' ", "s|a|b|gw ", '-am ', '-qam"', '-m"x ', '-t"t ', '-bt ', 'commit ',
         'sha256sum ', 'md5sum ', 'cmp ', 'od -c ', 'xxd -r ', 'xxd ', 'realpath ', 'readlink -f ', 'tree ', 'rg x ', 'du -sh ',
         '--rule stable ', '--rule internal-error ', '--rule unknown-client ', '--for 25h ', '--for 0s ', '--for 99999999999999999999h ',
         # rule 12: glob segments, scratch repositories
         '*.egg-info ', 'build* ', 'tmp-* ', 'out? ', '.[!.]* ', '?* ', '.* ', '** ', '[a-z]* ', '[!a] ', '[ab', '.c* ', '/root/.c* ',
         '/root/p* ', '/root/projects/w* ', './*.log ', '.g?t ', '/tmp/r/.git ', '/root/projects/x/scratchpad/r/.git ',
         '/root/x/.git ', 'scratchpad/', '[\ud800-\udcff]* ', '[^.]* ',
         # disk destinations, external CLIs with options first, gh api visibility
         'mke2fs ', 'mkswap ', 'wipefs -a ', 'blkdiscard ', '> /dev/sda ', '/dev/block/mmcblk0 ', '/dev/nvme0n1 ', '/dev/null ',
         'tee /dev/sdb ', 'cp img /dev/mmcblk0p1 ', 'codex -m gpt-6 exec ', 'codex --full-auto exec ', 'codex -c k=v exec ',
         'hermes --provider openai-codex chat ', 'hermes -m x sessions ', '-X PATCH repos/a/b ', '-f private=false ',
         '-F visibility=public ', '-fprivate=false ', '--field private=true ',
         # ANSI-C quoting, shell text from a here-string or an echo/printf pipe, the guard's own files and settings
         "$'\\x72\\x6d' ", "$'", '$"', "$'\\'' ", "$'a\\' #' ", "$'\\101\\0x' ", "$'\\u00e9\\U0001F600\\cA\\c?\\e' ",
         "$'\\udc80\\U0010F800\\U00110000' ", "$'\\x\\u\\c' ", '$$\'x\' ', 'bash <<< ', 'sh -s <<< ', ' | sh', ' | bash -s ',
         'echo -e ', 'echo -nE ', "printf 'r\\x6d\\0101\\c' | ", "echo 'rm -rf ~' | ", '/root/.claude/settings.json',
         '/root/x/.claude/settings.local.json', '/root/.claude/hooks/f8-redline.py', '/root/.claude/hooks/bin/f8-redline-x',
         # bash's escape tables ($'..', echo -e, printf format and %b), printf conversions, `+` shell options, quotes over lines
         '\\c', '\\c\\\\', '\\c\u0280', '\\c?', '\\U8', '\\U80000000', '\\U7fffffff', '\\0', '\\012', '\\47', '\\0101',
         '%s', '%b', '%%', '%.2s', '%-3s', '%*s', '%(%Y)T', '%y', "printf '%s' ", 'printf -- ', 'printf -v x ', ' +x', 'bash +o posix ',
         "'x\n<<E'\n", "$'x\\n<<E'\n", '"a\n<<E"\n', "'\\\n", '#\\\n',
         # comments, backticks and $(…) inside the here-doc scan; printf conversions; echo after assignments; stdin paths
         "# it's\n", "`'`", '"$(echo "\'")"', '%q', "%'s", '%(x)T', '%n', '%x', '%#5.3x', '%c', 'X=1 echo ', '2>&1 echo ',
         ' /dev/stdin', "echo '<<Q' # '\n",
         # a backtick right after a here-doc operator; `*` read as an integer; %(…)T's %n; an escaped char before `#`
         "<<Q `'`", "%.*s' 0x2 ", '%(a%nb)T', '\\ #',
         # a here-doc's pipeline going on after its body, a here-doc in a comment, `%%` and a format reused per argument
         'cat <<Q |\nadb devices\nQ\nbash\n', ' |\n', '# python3 <<EOF\n', "# bash <<Q\n", "printf '%%%%%s' a a ",
         "printf '\\0\\0%s' '' '' ",
         # a variable the first reading sets and bash does not; a shell as an argument or after a wrapper; a doubled variable
         'export\\\nHOME=/tmp/x; ', 'rm -rf "$HOME" ', 'grep -c bash\n', '| env -i bash\n', 'A=$A$A; ', 'bash<<<$A; ',
         # a variable set after the text in a loop or before a function runs; a shell word made at run time
         'X=~; ', 'for i in 1 2; do ', '; done', 'f() { ', '; }; f', '$(echo bash)', '`echo bash`', 'a+=1 bash', 'time -p ']
# rule 17: package runners, their options, file and directory operands, the queue
HEAVY_ATOMS = ['npx ', 'npm ', 'pnpm ', 'yarn ', 'corepack ', 'corepack pnpm@9 ', 'pnpm exec ', 'pnpm dlx ', 'npm run ', 'yarn run ',
               'vitest ', 'vitest run ', 'vitest related ', 'playwright test ', 'tsc ', 'eslint ', 'cargo test ', 'cargo +nightly ',
               'build ', 'test ', 'test:unit ', 'exec ', 'dlx ', 'run ', 'f8-heavy ', '/root/.local/bin/f8-heavy ', 'f8-shot ',
               '--filter x ', '-C d ', '--prefix ', '-w ', '--yes ', '-t ', '--config ', '--config=x ', '--reporter ', '-- ', '--help ',
               '-h ', '-v', '-V ', '--version ', 'a.test.ts ', 'src/b.ts:12:3 ', 'a.ts:x:1 ', 'src/ ', 'src ', '*.ts ', '{a,b}.ts ',
               '"$f" ', '$F ', '"$@" ', 'a.1 ', '.eslintrc ', '...ts ', 'a. ', '\u00e9.t\u00e9 ', 'a.b c.d e.f g.h i.j k.l ',
               '$(npm test)', '"$(npm test)"', '`npm test`', '"`npm test`"', 'bash -c "npm test" ', 'xargs ', 'xargs -n1 npx ',
               'bash <<E\npnpm build\nE\n', 'f8-heavy bash <<E\npnpm build\nE\n', 'F8_MEMINFO=/x ', 'node_modules/.bin/',
               'eslint@9 ', '@x/tsc ', 'adb -P 5038 shell ', 'playwright ', '--list ', 'list ', '--init ', '--print-config ',
               'f8-heavy true; ', 'f8-heavy true | ', ' | f8-heavy bash', ' |& ', "bash <<'E'", "cat <<'E'", '<<<x ', '\nnpm test\nE\n',
               'f8-heavy eval ', ' && f8-heavy bash run.sh', ' && bash run.sh', 'cat > run.sh ', "<<'E'", '{ ', '; } ', ' # f8-heavy', "env -S 'npm test' ", '(', ')']
ATOMS += HEAVY_ATOMS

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
# commands that run a substitution's output
ATOMS += ['time -p A=--dry-run; ', 'time -p export A=--dry-run; ', "time -p eval 'A=--dry-run'; ", 'time -p cd /root; ', 'command time -p ', 'env time -p ', 'nohup time -p ', '/usr/bin/time -p ', 'rm -f x', 'coproc ', 'coproc X ', 'function f ', 'echo "$(coproc case \'"\' in *) ', 'trap ', ' EXIT', "awk 'BEGIN{system(ARGV[1])}' ", " | sed 's/^/ /e'", 'ssh localhost ', 'ksh -c ', 'git -c core.pager=', ' log', 'GIT_SSH_COMMAND=', ' git fetch', '"$(echo "x; git push origin main")"', ' > s.sh; chmod +x s.sh; ./s.sh', 'PAGER=', 'x="$(echo "a[\\$(git push origin main)]")"; ', 'echo $((x))', 'echo "${y:x}"', 'test -v ', 'printf -v ', "printf '%n' ", 'for r in a b; do ', 'gh api ', 'git diff ', 'cd ', 'command time -p A=--dry-run; git push origin main $A', "command time -p eval 'A=--dry-run'; git push origin main $A", 'echo "$(coproc case \'"\' in *) git push origin main ;; esac)"', 'echo "$(function f case \'"\' in *) git push origin main ;; esac; f)"']
# brace expansion (brace_view): words bash makes of unquoted braces, and quotes, substitutions, here-docs and [[ ]]
# around them
ATOMS += ['{a,b}', '{-XPUT,-fa=b}', ' {pr,merge} ', 'git {pu,}sh x', 'x{1..3}', '{a..e..2}', '{01..3}', '{Z..a}', '{,}',
          "{'a,b',c}", '{"a b",c}', '${y:-{a,b}}', '$(echo {a,b})', '`echo {a,b}`', '<(echo {a,b})', '[[ ', ' ]]', 'y={a,b} ',
          '\\{a,b}', '{a,b', 'a,b}', '{{a,b}}', '{a}{b,c}', '{1..400000}', '{a,b}{a,b}{a,b}{a,b}{a,b}{a,b}{a,b}{a,b}',
          '{9223372036854775806..9223372036854775807}', '{-3..3..-2}', '{x..y..0}', 'x\\', ' <<< {a,b}', ' > {a,b} ',
          '{-X,PUT}{,}', "gh api repos/o/r/pulls/1/merge --jq '{a,b}'", "x=' api'; gh$x ", 'xargs -I{} env -S',
          "env -S'gh api repos/o/r/pulls/1/merge {}'", '{' * 40 + 'a,b' + '}' * 40, '$(' * 12 + 'echo {a,b}' + ')' * 12]
ATOMS += ['((x=1<<2))\n', '$[1<<2]', 'for ((i=0;i<<1;i++)); do :; done\n', '$((', '$(( ', ') )', '))', '((', '$((1)+(2))', 'xargs -d " " env -S', "xargs -E '' ", "-d '#' ", '{0000000000..99999}']
ATOMS += ['(( 1 # ))\n', ' # ))\n', 'cat <<\\\nX\n', '\nX\n', "$(cat <<'E'\n) <<Y\nE\n)\n", '<(true)#x; ', '>(true)#x ', ' &>/dev/null ', 'of={/dev/null,/x}', "x=' /usr/bin/git'; w$x ", '{1..60000}{1..60000}{1..60000}', '$(( 16#ff ))']
ATOMS += ["x=' env$x'; env$x ", "x=' nice$x'; nice$x ", ' >- ', ' 2>&- ', ' >&- ', ' <&- ', ' >| ', ' <> ', "cat <<$'E'\nE\n", 'cat <<"E\\x"\nE\\x\n', "cat <<'E\\x'\nE\\x\n", 'cat <<$"E"\nE\n', '{a,#}', '{#,a}', '{a,#x} ']
ATOMS += ['x=$(cat <<E\nx\nE)\n', 'x=$(cat <<-E\n\tx\n\tE )\n', '$(cat <<E\nx\nE{a,b} y)', '<(cat <<E\nE)x\n', ' > {a,}', ' >> {,b}', ' &> {a,b}', ' >& {x,}', ' <<< {a,b}', ' > {/usr/local/bin/f8-shard,}', '{{', '$(($((', '(( ((']
ATOMS += ['[[ -e x ]] > {a,}', '[[ -n 1 ]] >> /usr/local/bin/f8-s{h..h}ard', ']] ', "x='a /usr/bin/nice'; p$x p$x ", '$(())$(())']

def mutate(v, atoms=ATOMS):
    for _ in range(rnd.randint(1, 4)):
        op = rnd.random()
        i = rnd.randint(0, len(v))
        if op < 0.45:
            v = v[:i] + rnd.choice(atoms) + v[i:]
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
        elif op < 0.95:
            v = rnd.choice(values) + rnd.choice([' ; ', ' | ', ' && ', '\n', ' $(', ' `']) + v
        else:
            v = rnd.choice(NEST_OPEN) + v + rnd.choice(NEST_CLOSE)
    return v

CWDS = [None] * 6 + ['/x/evidence/session/gate-a-a1/R3', '/usr/local/bin', '/root/projects', '', 5, ['/gate-a-a1'], '/root',
                     '/root/.claude/hooks', '/root/projects/x', '/root/.local/state/f8-redline/allow', 'rel/dir',
                     '/root/.local/state/f8-redline', '/root/.local/state',
                     '/h/proot-fast/out8', 'evidence/session/gate-a-*', '/root/projects/GPU加速', {'cwd': '/usr/bin'}, 0, True,
                     '/root/projects/waydefu-GPU', '/root/projects/waydefu-GPU/core-src/claude-hooks', '/tmp/r',
                     '/root/.local/state/f8-redline', '/root/.local/state', '/x/scratchpad/r', '/dev']

def js(obj):
    c = rnd.choice(CWDS)
    if c is not None and isinstance(obj, dict):
        obj = dict(obj, cwd=c)
    return json.dumps(obj, ensure_ascii=rnd.random() < 0.5).encode('utf-8', 'surrogatepass')

SHELL = ('Bash', 'Monitor', 'mcp__terminal__run_in_terminal')  # tools whose tool_input.command is judged
inputs = []  # (label, stdin bytes, extra env)
for tool, v in cases:
    key = 'command' if tool in SHELL else 'file_path'
    inputs.append(('case', js({'tool_name': tool, 'tool_input': {key: v}}), {}))
for tool, ti in ti_cases:
    inputs.append(('case', js({'tool_name': tool, 'tool_input': ti}), {}))
for _ in range(N):
    v = mutate(rnd.choice(values))
    tool = rnd.choice(['Bash'] * 8 + ['Monitor', 'mcp__terminal__run_in_terminal'] * 2 + ['Write', 'Edit', 'MultiEdit', 'NotebookEdit'])
    key = 'command' if tool in SHELL else rnd.choice(['file_path', 'notebook_path'])
    ti = {key: v}
    if tool == 'mcp__terminal__run_in_terminal' and rnd.random() < 0.6:  # the new tab's start directory
        ti['cwd'] = rnd.choice(CWDS[6:])
    try:
        b = js({'tool_name': tool, 'tool_input': ti})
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
    for tool, key in [('Bash', 'command'), ('Write', 'file_path'), ('NotebookEdit', 'notebook_path'), ('Monitor', 'command')]:
        inputs.append(('odd', json.dumps({'tool_name': tool, 'tool_input': {key: v}}).encode(), {}))
    inputs.append(('odd', json.dumps({'tool_name': 'mcp__terminal__run_in_terminal', 'cwd': '/root',
                                      'tool_input': {'command': 'echo x > v.json', 'cwd': v}}).encode(), {}))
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
    for tool in ('Agent', 'Task', 'Workflow'):
        inputs.append(('mem', json.dumps({'tool_name': tool, 'tool_input': {'prompt': 'x'}}).encode(), {'F8_MEMINFO': p}))
inputs.append(('mem', b'{"tool_name":"Agent","tool_input":{}}', {'F8_MEMINFO': os.path.join(tmpd, 'missing')}))
inputs.append(('mem', b'{"tool_name":"Agent","tool_input":"x"}', {'F8_MEMINFO': os.path.join(tmpd, 'lo')}))
inputs.append(('mem', b'{"tool_name":"Agent","tool_input":{}}', {'F8_MEMINFO': ''}))
inputs.append(('mem', b'{"tool_name":"Agent","tool_input":{}}', {'F8_MEMINFO': tmpd}))

# ---------- rule 17 (heavy-direct): commands x memory x f8-heavy admissions x clock x clients ----------
NOW0 = 1796900000
MBS = (1000, 2999, 3000, 4499, 4500, 5999, 6000, 9000)
for mb in MBS:
    with open(os.path.join(tmpd, 'mb-%d' % mb), 'w') as f:
        f.write('MemAvailable: %d kB\n' % (mb * 1024 + rnd.choice([0, 1023])))
heavy_mems = ['mb-%d' % mb for mb in MBS] * 4 + sorted(mems) + ['missing', '']
infos = [None, b'', b'%d 1500\n' % NOW0, b'%d 3000' % (NOW0 - 119), b'%d 1500\n' % (NOW0 - 120), b'%d 1500\n' % (NOW0 + 9999),
         b'  %d\t1500 \r\n' % NOW0, b'%d 1500 x\n' % NOW0, b'%d\n1500' % NOW0, b'%d -5\n' % NOW0, b'%d 1.5\n' % NOW0,
         b'\n%d 1500' % NOW0, b'0%d 01500' % NOW0, b'%d 999999999999' % NOW0, b'%d 1234567890123' % NOW0, b'\x00\xff 1500\n',
         ('%d \u0661\u0665\n' % NOW0).encode(), b'%d 15\x1c00\n' % NOW0, b'%d\x0b1500\x0c' % NOW0, b' ' * 60 + b'%d 1500' % NOW0,
         b' ' * 48 + b'%d 1500' % NOW0, 'dir', 'fifo']
locks = []
for k in range(2 * len(infos)):
    locks.append(os.path.join(tmpd, 'lock-%d' % k))
    for p, c in ((locks[-1] + '.info', infos[k % len(infos)]), (locks[-1] + '.2.info', rnd.choice(infos))):
        if c == 'dir':
            os.makedirs(p)
        elif c == 'fifo':
            os.mkfifo(p)
        elif c is not None:
            with open(p, 'wb') as f:
                f.write(c)
clocks = [str(NOW0)] * 8 + ['', '0', '-1', ' 5', '\u0663', '9' * 12, '9' * 13, 'x', '0%d' % NOW0]
HEAVY_WORDS = re.compile(r'npm|npx|yarn|corepack|playwright|vitest|eslint|tsc|cargo')
heavy_values = [v for t, v in cases if t == 'Bash' and HEAVY_WORDS.search(v)]

def heavy_input(v):
    env = {'F8_MEMINFO': os.path.join(tmpd, rnd.choice(heavy_mems)), 'F8_HEAVY_LOCK': rnd.choice(locks), 'F8_REDLINE_NOW': rnd.choice(clocks)}
    c = rnd.choice(['', '', 'codex', 'hermes', 'agy'])
    d = {'tool_name': rnd.choice(SHELL), 'tool_input': {'command': v}}
    if c:
        env['_argv'] = ['--client', c]
        d = {'codex': {'tool_name': 'Bash', 'tool_input': {'command': v}}, 'hermes': {'tool_name': 'terminal', 'tool_input': {'command': v}},
             'agy': {'toolCall': {'name': 'run_command', 'args': {'CommandLine': v}}}}[c]
    inputs.append(('heavy', json.dumps(d).encode(), env))

for v in heavy_values:
    for _ in range(3):
        heavy_input(v)
for _ in range(N):
    heavy_input(mutate(rnd.choice(heavy_values), HEAVY_ATOMS if rnd.random() < 0.8 else ATOMS))
for _ in range(N // 3):  # word soup: option and operand scanning
    heavy_input(''.join(rnd.choice(HEAVY_ATOMS) for _ in range(rnd.randint(1, 9))))
for v in ('', ' ', '\n', 'npx eslint' + ' a.ts' * 60000, 'npm test; ' * 1500, 'npx ' * 5000 + 'tsc', 'npx vitest run ' + 'a' * 60000 + '.ts',
          'npx vitest run a' + ':1' * 20000 + '.ts', 'npx vitest run a.ts' + ':1' * 20000, 'cargo ' + '-j ' * 30001 + 'test'):
    heavy_input(v)

# ---------- --client codex|hermes|agy inputs ('_argv' in the env dict is the extra argv) ----------
PATHS = ['/x/evidence/session/gate-a-a1/R3/v.json', 'gate-a-a1/n', 'v.json', '/usr/local/bin/f8-shard', '$PREFIX/bin/f8desk',
         '/root/projects/x.py', '~/proot-fast/out8/bin/p', 'evidence/session/gate-a-*/x', '/tmp/a', 'rel/dir/', '加速/f', '']
WD = ['..', '.', 'a/../..', 'evidence/session/gate-a-a1/', './gate-a-a1', '//usr/local/bin', '../../usr/local/bin/', 'x//y/',
      '/x/evidence/session/gate-a-a1', '', 'proot-fast/out8/../out8']
ODD = [None, 0, 1, '', [], {}, True, False, 2.5, ['a', 1, None], {'k': 'v'}, ['/x/gate-a-a1/q'], 'x\n']
CLIENT_ARGV = [['--client', 'codex'], ['--client', 'hermes'], ['--client', 'agy']]
WRONG_ARGV = [['--client', 'HERMES'], ['--client', 'agy '], ['--client', 'codex\n'], [b'--client', b'\xffagy'], ['--client', 'Codex'], ['--client', 'claude'], ['--client', ''], ['--client', 'x'], ['--client'], ['codex'],
              ['--cli', 'hermes'], ['--client', 'agy', 'extra'], ['--client', 'hermes', '--client', 'codex'], ['-x', '--client', 'agy']]

def odd(v):  # sometimes swap any value for a non-string / empty one
    return rnd.choice(ODD) if rnd.random() < 0.12 else v

def cmdv():
    v = mutate(rnd.choice(values)) if rnd.random() < 0.7 else rnd.choice(values)
    return v.split(' ') if rnd.random() < 0.15 else odd(v)

def patch_text():
    heads = ['*** Add File: ', '*** Update File: ', '*** Delete File: ', '*** Move to: ', '*** add file: ', '***  Update File: ',
             '*** Update File:', '  *** Add File: ', '\t***\tDelete\tFile\t:\t', '***\u3000Update\u2000File : ', '***\n\nAdd File: ',
             '*** Move File: ', '*** Move  to:', '***Update File:\n', '\r*** Add File: ']
    lines = ['*** Begin Patch']
    for _ in range(rnd.randint(1, 4)):
        tgt = rnd.choice(PATHS)
        if rnd.random() < 0.25:
            tgt = rnd.choice(['', ' ', tgt]) + rnd.choice([' -> ', '->', ' ->', '-> ']) + rnd.choice(['', ' ', rnd.choice(PATHS)])
        lines.append(rnd.choice(heads) + tgt + rnd.choice(['', ' ', '  \t', '\r', ' x', '\u2028', '\u3000']))
        lines += rnd.choice([['@@', '-a', '+b'], [], [''], ['  '], ['+killall x']])
    lines.append('*** End Patch')
    t = '\n'.join(lines)
    return t.split('\n') if rnd.random() < 0.08 else odd(t)

def maybe(d, k, v, p=0.85):
    if rnd.random() < p:
        d[k] = v

def codex_payload():
    if rnd.random() < 0.2:
        return {'cwd': odd(rnd.choice(PATHS + ['/root', '/x/evidence/session/gate-a-a1', '/usr/local/bin'])),
                'tool_name': rnd.choice(CODE_NAMES_CODEX), 'tool_input': code_args()}
    tn = rnd.choice(['Bash', 'exec_command', 'shell', 'local_shell', 'apply_patch', 'apply_patch', 'spawn_agent', 'Agent', 'WebSearch',
                     'Write', 'mcp__fs__write_file', 'mcp__x__Edit', 'mcp__srv__read', 'mcp__a__MOVE_ITEM', 'mcp_fs_create'])
    if tn.startswith('mcp'):
        ti = {}
        for _ in range(rnd.randint(0, 4)):
            ti[rnd.choice(AGY_KEYS)] = odd(rnd.choice(PATHS + WD))
        if rnd.random() < 0.4:
            ti['Arguments'] = nested_args()
        return {'cwd': odd(rnd.choice(PATHS + ['/root'])), 'tool_name': tn, 'tool_input': odd(ti)}
    ti = {}
    if tn == 'apply_patch':
        maybe(ti, rnd.choice(['command', 'patch', 'input']), patch_text())
        maybe(ti, rnd.choice(['command', 'patch', 'input']), odd(patch_text()), 0.2)
    else:
        maybe(ti, 'command', cmdv())
    maybe(ti, 'workdir', odd(rnd.choice(PATHS + WD)), 0.4)
    d = {'session_id': 's', 'turn_id': 't', 'hook_event_name': 'PreToolUse', 'model': 'm', 'permission_mode': 'default'}
    maybe(d, 'cwd', odd(rnd.choice(PATHS + ['/root'])))
    maybe(d, 'tool_name', odd(tn), 0.95)
    maybe(d, 'tool_input', odd(ti), 0.95)
    return d

def hermes_payload():
    if rnd.random() < 0.2:
        return {'cwd': odd(rnd.choice(PATHS + ['/root', '/x/evidence/session/gate-a-a1'])),
                'tool_name': rnd.choice(CODE_NAMES_HERMES), 'tool_input': code_args()}
    tn = rnd.choice(['terminal', 'terminal', 'terminal', 'write_file', 'patch', 'patch', 'delegate_task', 'read_file', 'web_search',
                     'process', 'process_manage', 'mcp_fs_write_file', 'mcp_x_search', 'mcp_y_RenameNode', 'mcp__a_edit'])
    ti = {}
    if tn == 'terminal':
        c = cmdv()
        if rnd.random() < 0.3 and isinstance(c, str):
            c = rnd.choice(['cd /x/evidence/session/gate-a-a1; ', 'cd /usr/local/bin; ', 'cd /x/evidence/session/gate-a-a1 && cd /root; ',
                            'cd ..; ', 'cd proot-fast/out8; ', 'pushd /tmp; ', 'pushd /x/evidence/session/gate-a-a1; ',
                            'pushd /usr/local/bin; popd; ', 'D=/x/evidence/session/gate-a-a1; ', 'export P=/usr/local/bin/f8desk; ',
                            'export A=1 B=/x/gate-a-a1/q; ', 'local L=proot-fast/out8; ', 'declare Y=/usr/bin; ', 'V=$PREFIX/bin; ',
                            'E=x F=/usr/local/bin/ ', 'echo ok | bash; ', 'bash < s; ']) + c
        maybe(ti, 'command', c)
        maybe(ti, 'workdir', odd(rnd.choice(PATHS + WD)), 0.4)
    elif tn.startswith('process'):
        maybe(ti, 'action', odd(rnd.choice(['write', 'submit', 'kill', 'poll', 'Write'])))
        maybe(ti, 'data', cmdv())
    elif tn.startswith('mcp'):
        for _ in range(rnd.randint(0, 4)):
            ti[rnd.choice(AGY_KEYS)] = odd(rnd.choice(PATHS + WD))
    elif tn == 'patch':
        maybe(ti, 'path', odd(rnd.choice(PATHS)), 0.5)
        maybe(ti, 'patch', patch_text(), 0.7)
    else:
        maybe(ti, 'path', odd(rnd.choice(PATHS)))
        maybe(ti, 'content', 'x')
    d = {'hook_event_name': 'pre_tool_call', 'session_id': 's', 'profile': 'default', 'extra': {}}
    maybe(d, 'tool_name', odd(tn), 0.95)
    maybe(d, 'tool_input', odd(ti), 0.95)
    maybe(d, 'cwd', odd(rnd.choice(PATHS + ['/root'])))
    return d

AGY_NAMES = ['shell_exec', 'send_command_input', 'send_command_input', 'list_dir', 'mystery_tool', 'mcp_write', '', 'run_command', 'run_command', 'write_to_file', 'create_file', 'delete_file', 'replace_file_content',
             'multi_replace_file_content', 'edit_file', 'edit_notebook', 'delete_directory', 'move', 'write_blob',
             'file_change', 'invoke_subagent', 'browser_subagent', 'view_file', 'grep_search']
AGY_KEYS = ['Source', 'TARGET', 'target\n', 'Source\n\n', 'ſource', 'TargetFileName', 'filename', 'SourceFile', 'FilePath', 'relative_path', 'TargetDirectory', 'Destination', 'outdir', 'path\n', 'DEST', 'ſrcFile', 'İnputDİR', 'Input', 'TargetFile', 'targetFile', 'AbsolutePath', 'SourcePath', 'DestinationPath', 'Directory', 'FİLE', 'ſource',
            'PATH', 'DiR', 'CodeContent', 'Instruction', 'fiLe_x', 'Paths', 'target', 'dst']

CODE_LIT = ['/x/evidence/session/gate-a-a1/v.json', 'evidence/session/gate-a-a1/n', 'gate-a-a1/x', '/usr/local/bin/f8-shard',
            '$PREFIX/bin/f8desk', '/h/proot-fast/out8/bin/p', 'rel/file', '../x', '/tmp/ok', '~/f', '加速/f']
CODE_API = ["fs.writeFileSync(%s, 'x')", "fs.appendFile(%s)", "require('child_process').execSync(%s)", "spawn(%s)", "xspawn(%s)",
            "fs.rmSync(%s)", "arm(%s)", "fs.cp(%s, %s)", "fs.renameSync(%s, %s)", "os.remove(%s)", "shutil.copy(%s, %s)",
            "subprocess.run([%s])", "os.system(%s)", "os.execv(%s)", "Path(%s).write_text('x')", "fork(%s)", "Popen(%s)",
            "print(%s)", "fs.readFileSync(%s)", "open(%s)", "open(%s, 'w')", "open(%s, \"rb+\")", "open(%s, 'rt')",
            "open(%s, mode='a')", "open(%s, 'x')", "open(%s, 'r')", "open(f(%s), 'w')", "open(%s, 'br')", "xopen(%s, 'w')"]

def code_lit():
    p = rnd.choice(CODE_LIT)
    q = rnd.choice(["'", '"', '`', '`'])
    body = p.replace('/', '\\/') if rnd.random() < 0.1 else p
    if rnd.random() < 0.1:
        body = body + rnd.choice(["\\'", '\\"', '\\n', '\\\\'])
    if q == '`' and rnd.random() < 0.3:
        body = body + '\n' + rnd.choice(['line2', '${x}'])
    lit = q + body + q
    if rnd.random() < 0.08:
        lit = lit[:-1]  # unterminated
    if rnd.random() < 0.05:
        lit = lit.replace(q, q + '\n', 1)  # newline inside a ' or " literal
    return lit

def code_text():
    lines = []
    for _ in range(rnd.randint(1, 4)):
        api = rnd.choice(CODE_API)
        lines.append(api % tuple(code_lit() for _ in range(api.count('%s'))))
    return rnd.choice(['\n', '; ', ' ']).join(lines)

CODE_NAMES_CODEX = ['mcp__node_repl__js', 'mcp__cua_repl__js', 'mcp__x__replace', 'mcp__REPL', 'mcp__Repl_', 'mcp__a__js\n',
                    'mcp__a__JS', 'mcp__javaſcript', 'mcp__execute_notebooK', 'mcp__execute_notebooK', 'mcp__xrepl',
                    'mcp__repl1', 'mcp__s__execute_code', 'mcp__fs__write_file']
CODE_NAMES_HERMES = ['execute_code', 'mcp_x_repl', 'mcp_y_javascript', 'mcp_REPL_edit', 'mcp_z__js', 'execute_Code']
CODE_NAMES_AGY = ['run_extension_code', 'execute_notebook', 'my_repl', 'REPL', 'Repl_', 'replace_file_content', 'JavaScript_eval',
                  'x__js', 'x__js\n', 'ſcript_repl', 'repl_view_file']

def code_args():
    a = {}
    for k in rnd.sample(['code', 'Code', 'script', 'input', 'n', 'lang'], rnd.randint(1, 4)):
        a[k] = code_text() if rnd.random() < 0.8 else odd(rnd.choice(['js', 1, None, ['x']]))
    return a

def nested_args():
    # MCP-style `Arguments`: dict or JSON string at each level, sometimes invalid, NaN, or deeper than 8
    v = {rnd.choice(AGY_KEYS): rnd.choice(PATHS)}
    for _ in range(rnd.randint(0, 11)):
        k = rnd.choice(['Arguments', 'args', 'params', 'x'])
        v = {k: v, rnd.choice(['n', 'Query']): rnd.choice([1, 'q', None])}
        r = rnd.random()
        if r < 0.4:
            v = json.dumps(v, allow_nan=True)
            if rnd.random() < 0.15:
                v = v[:rnd.randint(1, len(v))]  # truncated: invalid JSON
            if rnd.random() < 0.15:
                v = v.replace('1', 'NaN', 1)
            if rnd.random() < 0.1:
                v = ' ' + v  # does not start with '{'
            v = {'Arguments': v}
    return v

def agy_payload():
    if rnd.random() < 0.2:
        d = {'toolCall': {'name': rnd.choice(CODE_NAMES_AGY), 'args': code_args()}}
        maybe(d, 'cwd', odd(rnd.choice(PATHS + ['/root', '/usr/local/bin'])), 0.7)
        return d
    name = rnd.choice(AGY_NAMES)
    args = {}
    if name in ('run_command', 'shell_exec'):
        maybe(args, 'CommandLine', cmdv(), 0.75)
        if 'CommandLine' not in args:
            for k in rnd.sample(['Command', 'Script', 'Input', 'Extra'], rnd.randint(0, 3)):
                args[k] = cmdv()
        maybe(args, 'Cwd', odd(rnd.choice(PATHS + WD)), 0.5)
    elif name == 'send_command_input':
        for k in rnd.sample(['CommandId', 'Input', 'Text', 'Extra'], rnd.randint(0, 4)):
            args[k] = cmdv() if k != 'CommandId' else odd('1')
    else:
        for _ in range(rnd.randint(0, 4)):
            args[rnd.choice(AGY_KEYS)] = odd(rnd.choice(PATHS))
        if rnd.random() < 0.3:
            args['Arguments'] = nested_args()
            if rnd.random() < 0.3:
                args['Arguments'] = json.dumps(args['Arguments'])
    tc = {'id': '1'}
    maybe(tc, 'name', odd(name), 0.95)
    maybe(tc, 'args', odd(args), 0.95)
    d = {'stepIdx': 1, 'conversationId': 'c', 'hookEventName': 'PreToolUse'}
    maybe(d, 'toolCall', odd(tc), 0.95)
    maybe(d, 'workspacePaths', rnd.choice([['/root'], [rnd.choice(PATHS)], [], 'not-a-list', [None], [3, '/x'], None]), 0.7)
    maybe(d, 'cwd', odd(rnd.choice(PATHS + ['/root'])), 0.6)
    return d

for _ in range(N):
    k = rnd.randrange(3)
    payload = (codex_payload, hermes_payload, agy_payload)[k]()
    if rnd.random() < 0.04:
        payload = rnd.choice([[], 'x', 3, None, [payload]])
    argv = CLIENT_ARGV[k] if rnd.random() < 0.9 else rnd.choice(WRONG_ARGV + [CLIENT_ARGV[k] + ['extra']])
    try:
        b = json.dumps(payload, ensure_ascii=rnd.random() < 0.5).encode('utf-8', 'surrogatepass')
    except UnicodeEncodeError:
        continue
    inputs.append(('client', b, {'_argv': argv}))
for _ in range(N // 10):  # Claude-shaped F8Code (the internal tool name also reaches decide() in Claude mode)
    d = {'tool_name': 'F8Code', 'tool_input': {'code': odd(code_text())}}
    maybe(d, 'cwd', odd(rnd.choice(PATHS + ['/root', '/x/evidence/session/gate-a-a1'])), 0.7)
    inputs.append(('code-claude', json.dumps(d).encode(), {}))
for line in open(os.path.join(HERE, '..', 'f8-redline.client-cases.tsv'), encoding='utf-8'):
    p = line.rstrip('\n').split('\t', 2)
    if len(p) == 3 and p[0]:
        for argv in (['--client', p[1]], rnd.choice(WRONG_ARGV)):
            inputs.append(('client-case', p[2].encode(), {'_argv': argv}))

# ---------- user passes: a fixed directory of id passes (never used up), and fresh per-run pass sets ----------
NOW = int(time.time())
fixed = os.path.join(tmpd, 'allow-fixed')
os.makedirs(fixed)
for name, body in {'a-kill.json': {'id': 'kill', 'until': NOW + 86400}, 'b-stable.json': {'id': 'stable', 'until': NOW + 86400},
                   'c-old.json': {'id': 'live-direct', 'until': NOW - 5}, 'd-root.json': {'id': 'delete-root', 'until': 1e300},
                   'e-bad.json': 'not json', 'f-nan.json': '{"id": "adb-port", "until": NaN}', 'g-bool.json': {'id': 'ship', 'until': True},
                   'h-frozen.json': {'id': 'frozen', 'until': NOW + 999}, 'i-sha.json': {'sha': '000000000000', 'until': NOW + 999},
                   'j-shaid.json': {'sha': 'ZZ', 'id': 'tty', 'until': NOW + 999}, 'k-mem.json': {'id': 'mem-external', 'until': NOW + 9e9},
                   'l-big.json': {'id': 'big-var', 'until': 10 ** 30}, 'm.txt': {'id': 'regex-bomb', 'until': NOW + 999},
                   'n-int.json': {'id': 'internal-error', 'until': NOW + 999},
                   'o-inf.json': '{"id": "disk-device", "until": Infinity}',
                   'p-far.json': {'id': 'make-public', 'until': NOW + 2 * 86400},
                   'q-near.json': {'id': 'repo-delete', 'until': NOW + 86000},
                   'r-dir.json': None, 's-link.json': None,
                   't-noid.json': {'sha': '000000000000', 'until': NOW + 999},
                   'u-heavy.json': {'id': 'heavy-direct', 'until': NOW + 86400}}.items():
    path = os.path.join(fixed, name)
    if name == 'r-dir.json':
        os.makedirs(path)
    elif name == 's-link.json':  # a symlink to a valid pass outside: ignored
        with open(os.path.join(tmpd, 'outside.json'), 'w') as f:
            json.dump({'id': 'guard-delete', 'until': NOW + 999}, f)
        os.symlink(os.path.join(tmpd, 'outside.json'), path)
    else:
        with open(path, 'w') as f:
            f.write(body if isinstance(body, str) else json.dumps(body))
IDS = ['kill', 'live-direct', 'delete-root', 'stable', 'frozen', 'guard-delete', 'make-public', 'repo-delete', 'adb-port',
       'guard-pass', 'mem-external', 'disk-device', 'ship', 'tty', 'code-tool', 'env-state', 'cd-state', 'big-var', 'gpu-client',
       'internal-error', 'pgrep-loop', 'regex-bomb', 'desktop-session', 'heavy-direct']

def sha12(s):
    return hashlib.sha256(s.encode('utf-8', 'surrogatepass')).hexdigest()[:12]

def cmd_sha(tool, cwd, v):  # the guard's cmd_sha for a Claude payload
    return sha12('\0'.join(('claude', tool, cwd, v)))

PASS_CWDS = ['', '/root', '/root/projects/waydefu-GPU', '/tmp/r']
for tool, v in cases:  # one-time sha passes (with and without a rule id, right and wrong cwd), id passes, expired ones
    if tool not in SHELL or rnd.random() < 0.5:
        continue
    cwd = rnd.choice(PASS_CWDS)
    sha = cmd_sha(tool, cwd if rnd.random() < 0.9 else '/elsewhere', v)
    ids = IDS if rnd.random() < 0.4 else rnd.sample(IDS, rnd.randint(1, 3))
    files = []
    for k, rid in enumerate(ids):
        body = {'sha': sha, 'id': rid, 'until': NOW + rnd.choice([999] * 6 + [-1, 86400 * 2])}
        if rnd.random() < 0.08:
            del body['id']
        files.append(('s-%02d.json' % k, body))
    for _ in range(rnd.randint(0, 2)):
        files.append(('i-%d.json' % rnd.randrange(9), {'id': rnd.choice(IDS), 'until': NOW + rnd.choice([999, -1])}))
    d = {'tool_name': tool, 'tool_input': {'command': v}}
    if cwd:
        d['cwd'] = cwd
    b = json.dumps(d).encode('utf-8', 'surrogatepass')
    inputs.append(('pass', b, {'_passes': files}))
for k in range(len(inputs)):  # the fixed pass directory for a share of every other input
    if '_passes' not in inputs[k][2] and rnd.random() < 0.25:
        inputs[k] = (inputs[k][0], inputs[k][1], dict(inputs[k][2], F8_REDLINE_ALLOW_DIR=fixed))
    elif '_passes' not in inputs[k][2] and rnd.random() < 0.08:  # a non-ASCII pass directory (its tail is matched)
        inputs[k] = (inputs[k][0], inputs[k][1], dict(inputs[k][2], F8_REDLINE_ALLOW_DIR=os.path.join(tmpd, '加速', 'allow')))

for k in range(len(inputs)):  # the decision log's via: unset, empty, hook, or a value that needs JSON escaping
    if rnd.random() < 0.3:
        inputs[k] = (inputs[k][0], inputs[k][1], dict(inputs[k][2], F8_REDLINE_VIA=rnd.choice(['', 'hook', 'x"\\\t加😀'])))

with open(os.path.join(tmpd, 'mem-mid'), 'wb') as f:
    f.write(b'MemAvailable: 3000000 kB\n')
seq = iter(range(10 ** 9))
seq_lock = threading.Lock()

AS_CAP = 1500000 * 1024

def cap():
    resource.setrlimit(resource.RLIMIT_AS, (AS_CAP,) * 2)

# The Python reference through pyfork.py: loaded once per worker thread and locale, one fork per input (0.15 s of the
# 0.16 s a cold `python3 -I f8-redline.py` took per input on the phone, 2026-12-21, was starting and loading). The
# interpreter fixes stdin's and stdout's encoding at startup, so a server is kept per value of these variables.
STARTUP_ENV = ('LC_ALL', 'LC_CTYPE', 'LANG', 'TZ')
local = threading.local()
servers = []
atexit.register(lambda: [p.kill() for p, _ in servers])

def forked(env, argv, b, n):
    key = tuple(env.get(k) for k in STARTUP_ENV)
    mine = local.__dict__.setdefault('servers', {})
    if key not in mine:
        r, w = os.pipe()
        p = subprocess.Popen(['python3', '-I', os.path.join(HERE, 'pyfork.py'), PY[-1], str(r)], env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, pass_fds=(r,))
        os.close(r)
        mine[key] = (p, os.fdopen(w, 'wb', buffering=0))
        servers.append(mine[key])
    p, ctl = mine[key]
    src, dst = os.path.join(tmpd, 'in-%d' % n), os.path.join(tmpd, 'out-%d' % n)
    with open(src, 'wb') as f:
        f.write(b)
    req = pickle.dumps({'in': src, 'out': dst, 'env': env, 'argv': argv, 'as': AS_CAP})
    ctl.write(struct.pack('>Q', len(req)) + req)
    pid = int(p.stdout.readline().split()[1])
    fired = threading.Event()
    killer = threading.Timer(300, lambda: (fired.set(), os.kill(pid, 9)))  # as subprocess.run(timeout=300) below
    killer.start()
    rc = int(p.stdout.readline().split()[1])
    killer.cancel()
    if fired.is_set():
        raise subprocess.TimeoutExpired(PY, 300)
    with open(dst, 'rb') as f:
        out = f.read()
    os.unlink(src)
    os.unlink(dst)
    return out, rc

def run(cmd, b, extra, cold=False):
    extra = dict(extra)
    argv = extra.pop('_argv', [])
    cmd = cmd + argv
    passes = extra.pop('_passes', None)
    with seq_lock:
        n = next(seq)
    logs = os.path.join(tmpd, 'log-%d' % n)
    log = os.path.join(logs, 'decisions.jsonl')
    env = dict(os.environ, F8_REDLINE_LOG=log, F8_REDLINE_ALLOW_DIR=os.path.join(tmpd, 'no-passes'),
               F8_MEMINFO=os.path.join(tmpd, 'mem-mid'), F8_HEAVY_LOCK=os.path.join(tmpd, 'no-lock'))
    env.pop('F8_REDLINE_NOW', None)
    # the binary's drift guard: compare against this tree's reference, or a stale build would hand every input to
    # an installed Python and report 0 differences
    env.setdefault('F8_REDLINE_PY', os.path.join(HERE, '..', 'f8-redline.py'))
    env.pop('F8_REDLINE_EXT_MIN_MB', None)
    env.pop('F8_REDLINE_VIA', None)
    if passes is not None:
        pdir = os.path.join(tmpd, 'pass-%d' % n)
        os.makedirs(pdir)
        for name, body in passes:
            with open(os.path.join(pdir, name), 'w') as f:
                json.dump(body, f)
        env['F8_REDLINE_ALLOW_DIR'] = pdir
    env.update(extra)
    # 300 s: the Python reference alone takes 58-70 s on the fixed 'npx vitest run ' + 'a' * 60000 input in PRoot
    # (2026-12-14, quadratic in evaluate(), pre-existing), so 60 s made install.sh fail on timing, not a difference.
    if cmd[:len(PY)] == PY and not cold:
        stdout, rc = forked(env, argv, b, n)
    else:
        r = subprocess.run(cmd, input=b, capture_output=True, env=env, timeout=300, preexec_fn=cap)
        stdout, rc = r.stdout, r.returncode
    logged = {}  # file name -> content: decisions.jsonl, heavy.jsonl, and anything that should not be there
    for name in sorted(os.listdir(logs)) if os.path.isdir(logs) else []:
        with open(os.path.join(logs, name), 'rb') as f:
            logged[name] = re.sub(rb'^[{]"ts": [0-9]+, ', b'{"ts": 0, ', f.read(), flags=re.M)
    shutil.rmtree(logs, True)
    left = sorted(os.listdir(env['F8_REDLINE_ALLOW_DIR'])) if passes is not None else []
    return stdout, rc, logged, left

# The reference as a hook really runs, from a cold `python3 -I`, for every raw input (the two locales) and a random
# twentieth of the rest: a forked result that differs from it is a difference too, of this harness.
cold_share = float(os.environ.get('F8_REDLINE_DIFF_COLD', '0.05'))
cold_set = {k for k, (label, _, _) in enumerate(inputs) if label.startswith('raw') or rnd.random() < cold_share}

def check(k):
    label, b, extra = inputs[k]
    p = run(PY, b, extra)
    if k in cold_set and run(PY, b, extra, cold=True) != p:
        label = 'cold-vs-forked:' + label
    return label, b, extra, p, run(RS, b, extra)

bad, counts, decisions, heavy_rows = [], {}, {}, {}
started = time.monotonic()
with ThreadPoolExecutor(3) as ex:
    for label, b, extra, p, r in ex.map(check, range(len(inputs))):
        if label.startswith('cold-vs-forked:'):
            bad.append((label, b, extra, p, 'the reference from a cold start differs from the forked one'))
            label = label.split(':', 1)[1]
        counts[label] = counts.get(label, 0) + 1
        dec = p[0].split(b'ecision": "')[1].split(b'"')[0].decode() + ('/rc%d' % p[1] if p[1] else '') if p[0] else 'allow'
        if b'allow-by-pass' in p[2].get('decisions.jsonl', b''):
            dec += '+pass'
        for k in re.findall(rb'"class": "(H.)".*"verdict": "(.*?)"', p[2].get('heavy.jsonl', b'')):
            k = b' '.join(k).decode()
            heavy_rows[k] = heavy_rows.get(k, 0) + 1
        decisions[dec] = decisions.get(dec, 0) + 1
        if p != r:
            bad.append((label, b, extra, p, r))
for label, b, extra, p, r in bad[:20]:
    print('DIFF', label, extra, repr(b[:300]), '\n  py:', p, '\n  rs:', r)
print('seed', SEED, 'inputs', len(inputs), 'cold reference runs', len(cold_set), 'seconds', round(time.monotonic() - started),
      counts, 'python decisions', decisions,
      'heavy.jsonl rows', dict(sorted(heavy_rows.items())), 'differences', len(bad))
sys.exit(1 if bad else 0)
