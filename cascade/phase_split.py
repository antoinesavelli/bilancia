"""Split an Opus transcript's cost by what each turn did: explore, delegate, verify, own edits, other.

Turn k pays its input + cache reads + output for the action it issues; the cache write at turn k is the
previous turn's tool result being ingested, so it is charged to turn k-1's action. Relative prices
(input = 1): 1h cache write 2, cache read 0.1, output 5; each run is scaled to its result.json total.
"""
import json, re, sys
from collections import defaultdict

W = {"in": 1.0, "cw": 2.0, "cr": 0.1, "out": 5.0}
CHECK = re.compile(r"\b(pytest|ruff|mypy|git diff|sha256sum|defensive_coding|rc=|agent2?\.json|oc\.json|tasks/\w+\.output)\b")
TESTRUN = re.compile(r"\b(pytest|ruff|mypy)\b")
EDIT = re.compile(r"(cat > /tmp/\w+\.py|python3? /tmp/\w+\.py|sed -i|\bsub\(|>\s*[\w/.-]+\.(py|md|toml)\b)")
OC = re.compile(r"\bopencode run\b")

def turns(path):
    order, msgs = [], {}
    for line in open(path):
        try: d = json.loads(line)
        except ValueError: continue
        m = d.get("message") or {}
        if m.get("role") != "assistant" or not m.get("id"): continue
        if m["id"] not in msgs: order.append(m["id"]); msgs[m["id"]] = {"usage": None, "cmds": []}
        msgs[m["id"]]["usage"] = m.get("usage") or msgs[m["id"]]["usage"]
        for c in m.get("content", []):
            if c.get("type") == "tool_use":
                i = c["input"]
                msgs[m["id"]]["cmds"].append(i.get("command") or json.dumps(i))
    return [msgs[k] for k in order]

def label(cmds, delegated):
    s = "\n".join(cmds)
    if not cmds: return "final reply"
    if OC.search(s): return "delegate (brief + wait)"
    if not delegated:
        return "own checks" if TESTRUN.search(s) and not EDIT.search(s) else "explore + own work"
    if EDIT.search(s) and not CHECK.search(s): return "own edits after"
    if CHECK.search(s): return "verify"
    return "other after"

def split(path, total):
    ts = turns(path); acts = []; delegated = False; w = defaultdict(float)
    for t in ts:
        a = label(t["cmds"], delegated); acts.append(a)
        if a.startswith("delegate"): delegated = True
    for k, t in enumerate(ts):
        u = t["usage"] or {}
        w[acts[k]] += W["in"] * u.get("input_tokens", 0) + W["cr"] * u.get("cache_read_input_tokens", 0) + W["out"] * u.get("output_tokens", 0)
        w[acts[k - 1] if k else acts[0]] += W["cw"] * u.get("cache_creation_input_tokens", 0)
    s = sum(w.values())
    return {a: total * v / s for a, v in w.items()}, len(ts)

if __name__ == "__main__":
    for path, total, name in json.loads(sys.argv[1]):
        parts, n = split(path, total)
        print(f"{name}  total ${total:.2f}  turns {n}")
        for a, v in sorted(parts.items(), key=lambda x: -x[1]):
            print(f"   {a:26s} ${v:5.2f}  {100*v/total:4.0f}%")
