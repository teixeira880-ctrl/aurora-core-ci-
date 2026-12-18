"""READ-ONLY migration report for Phase 2 permission changes (Gate A, finding F03). Stdlib + authz only.

What changed: `orchestrate` no longer grants the scopes of the steps it runs, and image analysis needs the model alias
`aurora-vision` when a key has an explicit model list. This tool tells, per key, which grants its OBSERVED usage would
now need. It never writes, never prints tokens or hashes, and never suggests a grant that usage does not show:
a key without usage is reported as "unknown", not given anything.

Usage (always on a COPY of the live files):
  python -B aurora_unified/tools/key_migration_report.py --keys /path/copy/keys.json --usage /path/copy/usage [--json]
"""
import argparse, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import authz  # noqa: E402

ROUTE_SCOPE = {"/v1/chat/completions": "chat", "/v1/responses": "chat", "/v1/messages": "chat", "/v1/embeddings": "embeddings",
               "/v1/calculations": "calc", "/v1/documents/analyze": "documents", "/v1/images/analyze": "vision",
               "/v1/aurora/run": "orchestrate", "/v1/aurora/memory": "memory", "/v1/files": "files"}


def read_usage(usage_dir):
    """{key_id: {"paths": {path: n}, "steps": {step: n}, "denied": {code: n}}} from usage-*.jsonl (metadata only)."""
    out = {}
    if not usage_dir or not os.path.isdir(usage_dir): return out
    for name in sorted(os.listdir(usage_dir)):
        if not (name.startswith("usage-") and name.endswith(".jsonl")): continue
        with open(os.path.join(usage_dir, name), encoding="utf-8") as f:
            for line in f:
                try: e = json.loads(line)
                except ValueError: continue
                k = e.get("k")
                if not k: continue
                u = out.setdefault(k, {"paths": {}, "steps": {}, "denied": {}})
                p = str(e.get("p") or "")
                u["paths"][p] = u["paths"].get(p, 0) + 1
                if 200 <= int(e.get("s") or 0) < 300:
                    for st in e.get("en") or (): u["steps"][st] = u["steps"].get(st, 0) + 1
                if e.get("rj"): u["denied"][e["rj"]] = u["denied"].get(e["rj"], 0) + 1
    return out


def analyse(entry, usage):
    scopes, models = set(entry.get("scopes") or []), list(entry.get("models") or [])
    rep = {"id": entry.get("id"), "label": entry.get("label"), "status": entry.get("status"), "scopes": sorted(scopes),
           "models": models or "all", "engines": entry.get("engines") or "all"}
    if not usage:
        rep.update(verdict="unknown", reason="no usage recorded for this key: nothing is suggested"); return rep
    need_scopes, need_models, evidence = set(), set(), []
    for step, n in usage["steps"].items():
        rule = authz.STEP_RULES.get(step)
        if not rule: continue
        scope, _engine = rule
        if scope not in scopes: need_scopes.add(scope); evidence.append("%s step used %d× (needs scope %s)" % (step, n, scope))
        if step == "image" and models and "aurora-vision" not in models:
            need_models.add("aurora-vision"); evidence.append("image step used %d× with an explicit model list" % n)
    for path, n in usage["paths"].items():
        sc = ROUTE_SCOPE.get(path)
        if sc and sc not in scopes and sc not in need_scopes:
            evidence.append("%s called %d× without scope %s (already denied before Phase 2)" % (path, n, sc))
    rep["observed"] = {"paths": usage["paths"], "steps": usage["steps"], "denied": usage["denied"]}
    if need_scopes or need_models:
        rep.update(verdict="needs_review", missing_scopes=sorted(need_scopes), missing_models=sorted(need_models), evidence=evidence,
                   suggested_patch={k: v for k, v in (("scopes", sorted(scopes | need_scopes)) if need_scopes else (None, None),
                                                        ("models", models + sorted(need_models)) if need_models else (None, None)) if k},
                   note="Grant only after confirming with the key owner that this use is intended.")
    else:
        rep.update(verdict="unaffected", evidence=evidence)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--keys", required=True, help="COPY of aurora_unified/data/keys.json")
    ap.add_argument("--usage", help="COPY of aurora_unified/data/usage (directory)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.keys, encoding="utf-8") as f: store = json.load(f)
    usage = read_usage(a.usage)
    reports = [analyse(e, usage.get(e.get("id"))) for e in store.get("keys", [])]
    if a.json: print(json.dumps(reports, indent=1, ensure_ascii=False)); return reports
    for r in reports:
        print("%-14s %-24s %-13s scopes=%s models=%s" % (r["id"], str(r["label"])[:24], r["verdict"], ",".join(r["scopes"]), r["models"]))
        for line in r.get("evidence", []): print("    - " + line)
        if r.get("suggested_patch"): print("    suggested PATCH (after owner confirmation): " + json.dumps(r["suggested_patch"]))
    return reports


if __name__ == "__main__":
    main()
