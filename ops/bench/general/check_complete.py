"""Completeness check for a benchmark results directory, run BEFORE report.py and build_route_table.py.

Reads only the stored records; it runs no model and no sandbox. Per arm it checks:
- every (suite, id) the sample asks for has exactly one record (missing and duplicate items are listed);
- every transport error in <arm>.errors.jsonl was later answered (unanswered ones are listed);
- code items whose grade says the sandbox timed out, failed with a resource error (process cap, memory, open files), or failed
  with no sign of a Python error in the stored stderr tail (a sandbox setup failure, e.g. from mount or unshare, looks like that;
  the tail is only the last 400 characters, so the word "Traceback" itself is often cut off and is not required) instead of a real test failure. Those are infrastructure
  results, not model answers, and must be retried once on an idle CPU before they may be counted as wrong.
Without --data the stored run-time grades are checked (reads only). With --data the grades report.py will use are checked: it
calls report.load, which RE-EXECUTES code items recorded under an older protocol (the pilot ones) in the sandbox. Run that only
with no model runtime and nothing else using the CPU or the sandbox uid.
Exit code 0 only when every check is clean.

Usage: check_complete.py --sample sample_calib.json --out DIR --suites mmlu,arc_challenge,gsm8k,gsm8k_exact,mbpp,humaneval ARM [ARM...]
"""
import argparse, json, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import protocol as P

CODE = {"mbpp", "humaneval"}
PY_ERROR_SIGNS = ('File "', "Error", "Exception", "Traceback")
RESOURCE_SIGNS = ("BlockingIOError", "Resource temporarily unavailable", "MemoryError", "Too many open files", "Cannot allocate memory")


def check(sample, out, suites, arm, graded=None):
    recs = [json.loads(l) for l in (out / (arm + ".jsonl")).read_text(encoding="utf-8").splitlines() if l.strip()] if (out / (arm + ".jsonl")).exists() else []
    errf = out / (arm + ".errors.jsonl")
    errs = [json.loads(l) for l in errf.read_text(encoding="utf-8").splitlines() if l.strip()] if errf.exists() else []
    seen = Counter((r["suite"], r["id"]) for r in recs)
    want = [(s, i) for s in suites for i in sample["suites"][P.DATA_OF.get(s, s)]]
    res = {"arm": arm, "expected": len(want), "records": len(recs),
           "missing": [k for k in want if k not in seen],
           "duplicates": sorted(k for k, n in seen.items() if n > 1),
           "unexpected": sorted(k for k in seen if k not in set(want)),
           "unanswered_errors": sorted({(e["suite"], e["id"]) for e in errs if (e["suite"], e["id"]) not in seen}),
           "code_timeouts": [], "code_resource_errors": []}
    for r in (recs if graded is None else [g for g in graded if g.get("arm") == arm]):
        if r["suite"] not in CODE or r.get("error") is not None: continue
        d = r.get("detail") or {}
        if d.get("status") == "timeout": res["code_timeouts"].append((r["suite"], r["id"]))
        elif d.get("status") == "error" and (any(s in (d.get("stderr_tail") or "") for s in RESOURCE_SIGNS)
                                              or not any(m in (d.get("stderr_tail") or "") for m in PY_ERROR_SIGNS)):
            res["code_resource_errors"].append((r["suite"], r["id"]))
    res["clean"] = not any(res[k] for k in ("missing", "duplicates", "unexpected", "unanswered_errors", "code_timeouts", "code_resource_errors"))
    return res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--sample", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--suites", required=True); ap.add_argument("--data"); ap.add_argument("arms", nargs="+")
    a = ap.parse_args()
    sample = json.loads(Path(a.sample).read_text()); suites = a.suites.split(",")
    graded = None
    if a.data:
        import report
        graded = report.load(a.out, a.data)
    results = [check(sample, Path(a.out), suites, arm, graded) for arm in a.arms]
    print(json.dumps(results, indent=1))
    sys.exit(0 if all(r["clean"] for r in results) else 1)


if __name__ == "__main__":
    main()
