# Extract real Claude Code Bash-tool commands for the P2 W1 replay (read-only subset).
import json, glob, os, re, sys, time, collections
cut = time.time() - 21 * 86400
RO_HEAD = re.compile(r'^(git (status|log|diff|show|grep|ls-files|blame|rev-parse|branch|ls-tree)|rg|grep|find|ls|wc|cat|head|tail|sed -n|stat|du|file|sort|uniq|python3 -c|tree)\b')
BAD = re.compile(r'(>|>>|\btee\b|\brm\b|\bmv\b|\bcp\b|\bmkdir\b|\btouch\b|\bchmod\b|\bkill|\bsleep\b|\bgh\b|\bcurl\b|\bwget\b|\badb\b|f8-|termux|\bnpm\b|\bpnpm\b|\bpip\b|\bapt\b|-i\b|--in-place|\bgit (add|commit|push|pull|fetch|checkout|switch|reset|stash|merge|rebase|worktree|clean|tag)|\$\(|`|<<|\bwhile\b|\bfor\b|\bsudo\b|/dev/|/proc/|/sys/|/data/|/tmp/|~|\bexport\b|open\(.*[\'"]w)')
seen, out = set(), []
for f in glob.glob('/root/.claude/projects/*/*.jsonl'):
    if os.path.getmtime(f) < cut: continue
    for line in open(f, errors='ignore'):
        try: d = json.loads(line)
        except Exception: continue
        m = d.get('message')
        if not isinstance(m, dict) or not isinstance(m.get('content'), list): continue
        for b in m['content']:
            if not isinstance(b, dict) or b.get('type') != 'tool_use' or b.get('name') != 'Bash': continue
            c = (b.get('input') or {}).get('command', '').strip()
            if not c or '\n' in c or len(c) > 300: continue
            # allow an optional leading "cd <dir> && "
            mm = re.match(r'^cd (/root/projects/[^\s;&|]+) && (.*)$', c)
            cwd, body = (mm.group(1), mm.group(2)) if mm else (d.get('cwd') or '', c)
            if not cwd.startswith('/root/projects/'): continue
            if not RO_HEAD.match(body) or BAD.search(body): continue
            if not os.path.isdir(cwd): continue
            k = (cwd, body)
            if k in seen: continue
            seen.add(k); out.append({'cwd': cwd, 'cmd': body})
print(len(out), file=sys.stderr)
print(json.dumps(out, ensure_ascii=False, indent=0))
