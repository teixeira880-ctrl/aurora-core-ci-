import ast, collections, hashlib, json
from pathlib import Path
src = Path("baseline/scripts")
scripts = sorted(src.glob("*.py"))
files = sorted(Path("baseline").rglob("*"))
digest = {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}
tests = {p.name: sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
                    for n in ast.walk(ast.parse(p.read_text(encoding="utf-8-sig"))))
         for p in scripts}
reports = Path("baseline/reports")
old = reports / "rc574e_1796228447562284300.json"
report = json.loads(old.read_bytes())
attempts = [item for row in report["new"] for item in row["attempts"]]
ftcs = next(row for row in report["replay"] if row["route"][0] == "ftcs")
result = dict(scripts_recovered=len(scripts), static_test_defs=sum(tests.values()),
              test_defs_by_script=tests, sha256=digest, previous_report=report["summary"],
              historical_attempt_outcomes=dict(collections.Counter(
                  "error" if a.get("error") else a.get("done_reason", "unknown") for a in attempts)),
              ftcs_lab_pass=ftcs["result"]["verification"]["passed"],
              predecessor_digest_matches=(digest[(reports / "rc574d_1796228129252262500.json").as_posix()]
                                          == report["predecessor_sha256"]))
Path("baseline/audit.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
print({k:v for k,v in result.items() if k not in ("sha256","test_defs_by_script")})
