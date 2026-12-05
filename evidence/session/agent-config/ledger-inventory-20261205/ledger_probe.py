# probe: what a task ledger can be built from Claude Code transcripts (read-only)
import os,glob,json,collections,sys
root='/root/.claude/projects'
files=glob.glob(root+'/**/*.jsonl',recursive=True)
tok=collections.defaultdict(lambda:[0,0,0,0,0]) # (scope,model,effort)-> in, cc, cr, out, msgs
first=[]; seen=set(); S=collections.Counter(); sess=set(); agents=collections.Counter()
human=0; perm=collections.Counter(); toolerr=[0,0]; tools=collections.Counter(); compact=0
for f in files:
    sub='/subagents/' in f; got_first=False
    for l in open(f,errors='replace'):
        if '"type":"assistant"' not in l and '"type":"user"' not in l and 'compact_boundary' not in l: continue
        try:o=json.loads(l)
        except:S['bad']+=1;continue
        t=o.get('type')
        if t=='assistant':
            m=o.get('message') or {}; mid=m.get('id'); u=m.get('usage')
            for c in m.get('content') or []:
                if isinstance(c,dict) and c.get('type')=='tool_use': tools[c.get('name','?').split('__')[0] if not c.get('name','').startswith('mcp__') else 'mcp:'+c['name'].split('__')[1]]+=1
            if not u or not mid or m.get('model')=='<synthetic>': continue
            if mid in seen: S['dup_usage_rows']+=1; continue
            seen.add(mid); sess.add(o.get('sessionId'))
            k=('sub' if sub else 'main',m.get('model'),str(o.get('effort')))
            a=tok[k]; a[0]+=u.get('input_tokens',0);a[1]+=u.get('cache_creation_input_tokens',0);a[2]+=u.get('cache_read_input_tokens',0);a[3]+=u.get('output_tokens',0);a[4]+=1
            if not got_first:
                got_first=True; first.append((sub,u.get('cache_creation_input_tokens',0)+u.get('cache_read_input_tokens',0)+u.get('input_tokens',0)))
            if sub: agents[o.get('attributionAgent') or '?']+=0
        elif t=='user':
            if o.get('turnOrigin')=='human': human+=1
            pd=o.get('permissionDecision')
            if isinstance(pd,dict): perm[(pd.get('decision'),pd.get('source'))]+=1
            mc=(o.get('message') or {}).get('content')
            if isinstance(mc,list):
                for c in mc:
                    if isinstance(c,dict) and c.get('type')=='tool_result':
                        toolerr[1]+=1; toolerr[0]+= 1 if c.get('is_error') else 0
        else: compact+=1
def fmt(n): return f'{n/1e6:,.1f}M'
print('sessions',len(sess),'files',len(files),'unique API messages',len(seen),'duplicate usage rows skipped',S['dup_usage_rows'],'bad',S['bad'])
T=[0,0,0,0]
print('\nscope model effort | msgs | input | cache_write | cache_read | output')
for k,a in sorted(tok.items(),key=lambda x:-x[1][2]-x[1][1]):
    print(' ',*k,'|',a[4],'|',fmt(a[0]),'|',fmt(a[1]),'|',fmt(a[2]),'|',fmt(a[3]))
    for i in range(4):T[i]+=a[i]
print('TOTAL in/cw/cr/out',[fmt(x) for x in T])
for sc in('main','sub'):
    s=[sum(a[i] for k,a in tok.items() if k[0]==sc) for i in range(5)]
    print(sc,'msgs',s[4],'cw',fmt(s[1]),'cr',fmt(s[2]),'out',fmt(s[3]))
import statistics as st
for sub in(False,True):
    v=sorted(x for s,x in first if s==sub and x>0)
    if v: print('first-request context tokens','sub' if sub else 'main','n',len(v),'p50',int(st.median(v)),'p10',v[len(v)//10],'p90',v[len(v)*9//10])
print('human turns',human,'compactions',compact)
print('tool results',toolerr[1],'is_error',toolerr[0],f'{100*toolerr[0]/max(1,toolerr[1]):.1f}%')
print('permission',dict(perm))
print('tool calls top',tools.most_common(18))
