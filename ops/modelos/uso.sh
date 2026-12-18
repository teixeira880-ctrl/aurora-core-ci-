#!/bin/bash
cd /var/lib/aurora/data/usage 2>/dev/null || cd $(dirname $(find / -name "usage-2026-12-11.jsonl" -path "*usage*" 2>/dev/null | head -1))
ls -1 | tail -2
python3 - <<'PY'
import json, glob, collections
fs = sorted(glob.glob("usage-2*.jsonl"))[-2:]
l0 = open(fs[-1]).readline(); print("campos:", list(json.loads(l0).keys()))
c = collections.Counter()
for f in fs:
    for l in open(f):
        try: r = json.loads(l)
        except ValueError: continue
        k = r.get("k") or "?"
        c[(k, r.get("s"), r.get("m"))] += 1
for (k, s, m), n in sorted(c.items(), key=lambda x: -x[1])[:25]: print(k, s, m, n)
PY
