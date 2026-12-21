"""Upper bound on what delegating code writing (M2/M3) or commits (M4) could remove from native Opus runs.

Usage, from bilancia/home: python3 ../permode/ceiling.py 'C/.claude/projects/*-runs-*-C-[123]-repo/*.jsonl' ...
Prices are fitted exactly from 85 recorded Opus 5.5 runs (1 h cache): $20/M output, $0.20/M cache read,
$8/M cache write. Code tokens are estimated at 3.5 characters each (Edit/Write inputs and heredocs over 400 chars).
"""
import json, glob, re, sys, statistics as st
P_OUT, P_CR, P_CW = 20e-6, 0.2e-6, 8e-6
def scan(path):
    msgs = {}; order = []; src_chars = test_chars = 0; commits = 0; commit_chars = 0
    for l in open(path):
        d = json.loads(l)
        if d.get('type') != 'assistant': continue
        m = d['message']; mid = m.get('id')
        if m.get('usage') and mid not in msgs: order.append(mid)
        if m.get('usage'): msgs[mid] = m['usage']
        for c in m.get('content') or []:
            if c.get('type') != 'tool_use': continue
            inp = c.get('input') or {}; name = c['name']
            if name in ('Edit', 'Write', 'MultiEdit'):
                fp = inp.get('file_path', ''); n = len(json.dumps(inp))
                if re.search(r'(^|/)tests?/|test_', fp): test_chars += n
                elif fp.endswith('.py'): src_chars += n
            if name == 'Bash' and '<<' in inp.get('command', '') and len(inp.get('command', '')) > 400:
                first = inp['command'].split('\n', 1)[0]
                if re.search(r'tests?/|test_', first): test_chars += len(inp['command'])
                else: src_chars += len(inp['command'])
            if name == 'Bash' and re.search(r'\bgit\b[^|;&]*\bcommit\b', inp.get('command', '')):
                commits += 1; commit_chars += len(inp['command'])
    u = list(msgs.values()); turns = len(u)
    out = sum(x.get('output_tokens', 0) for x in u); cr = sum(x.get('cache_read_input_tokens', 0) for x in u)
    cw = sum(x.get('cache_creation_input_tokens', 0) for x in u)
    cost = out * P_OUT + cr * P_CR + cw * P_CW
    src_tok = src_chars / 3.5  # rough chars per token for code
    # removing src tokens saves their output price, their cache write, and on average half the later reads
    save = src_tok * (P_OUT + P_CW + P_CR * turns / 2)
    return dict(cost=cost, turns=turns, out=out, src_tok=round(src_tok), test_tok=round(test_chars / 3.5),
                src_share_out=round(src_tok / max(out, 1), 2), m23_ceiling=round(save / cost, 2) if cost else 0,
                commits=commits, commit_tok=round(commit_chars / 3.5))
pats = sys.argv[1:]
rows = []
for p in pats:
    for f in sorted(glob.glob(p)):
        if '/subagents/' in f: continue
        r = scan(f)
        if not r["cost"]: continue
        r["f"] = f.split('projects/')[-1][:70]; rows.append(r)
for r in rows: print(r)
if rows:
    print('median m23_ceiling', st.median(r['m23_ceiling'] for r in rows), 'median cost', round(st.median(r['cost'] for r in rows), 2),
          'median src_share_out', st.median(r['src_share_out'] for r in rows), 'commits total', sum(r['commits'] for r in rows))
