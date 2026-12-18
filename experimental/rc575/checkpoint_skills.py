import argparse
import hashlib
import json
from pathlib import Path

from benchmark_contract_repair import ACCEPTANCE
from rc576_memory import SkillStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    parser.add_argument("candidate_report", type=Path)
    args = parser.parse_args()
    raw = args.candidate_report.read_bytes()
    drafts = json.loads(raw)
    root = Path(__file__).resolve().parent
    verifier = hashlib.sha256()
    for name in ("benchmark_contract_repair.py", "rc575_contracts.py", "rc575_sandbox.py"):
        verifier.update((root / name).read_bytes())
    store = SkillStore(args.database)
    rows = {}
    for entry, cases in ACCEPTANCE.items():
        attempt = drafts[entry]["attempts"][-1]
        source = attempt["source"]
        provenance = f"sha256:{hashlib.sha256(raw).hexdigest()}#{entry}"
        identifier = store.admit(source, entry, cases, provenance=provenance,
                                 verifier=verifier.hexdigest())
        retrieved = SkillStore(args.database).retrieve(identifier)
        if retrieved is None or retrieved.evidence["source"] != source:
            raise RuntimeError(f"Unable to recover admitted skill {entry}")
        rows[entry] = dict(id=identifier, cases=len(cases), recovered=True)
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
