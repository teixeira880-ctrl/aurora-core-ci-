import argparse
import hashlib
import json
from pathlib import Path

from rc59_research import load_corpus

ROOT = Path(__file__).resolve().parent
ROADMAP = "aurora_master_roadmap.md"
BASELINE = "rc574e_1796228447562284300.json"
QUERIES = (
    ("Licenças comerciais Creative", ROADMAP, "Vídeo real de pelo menos cinco minutos"),
    ("correção neurossimbólica", ROADMAP, "casos reservados"),
    ("isolamento multiutilizador RGPD", ROADMAP, "restauro exercitado"),
    ("delegação auditoria", ROADMAP, "reinício testado"),
    ("benchmark independente", ROADMAP, "Casos e métrica externos ao gerador"),
    ("memória persistente transacionais", ROADMAP, "verificação de regressões"),
    ("replay passed", BASELINE, '"replay_passed": 12'),
    ("new model calls", BASELINE, '"new_model_calls": 28'),
    ("Lua previsão meteorológica", None, None),
    ("autenticação submarino", None, None),
    ("?", None, None),
)


def benchmark():
    paths = (ROOT / "AURORA_MASTER_ROADMAP.md", ROOT / "baseline/reports" / BASELINE)
    corpus = load_corpus(paths)
    documents = {p.name.casefold(): p.read_bytes().decode("utf-8-sig") for p in paths}

    def check_citation(citation):
        source = documents[citation["source"]]
        checksum = hashlib.sha256(source.encode()).hexdigest()
        start, end = citation["start"], citation["end"]
        return (0 <= start < end <= len(source)
                and checksum == citation["document_sha256"]
                and source[start:end] == citation["quote"])

    rows = []
    for query, source, expected in QUERIES:
        response = corpus.search(query, limit=1)
        evidence = response["evidence"]
        passed = (
            response["status"] == "abstained" and evidence == []
            if source is None else
            len(evidence) == 1 and evidence[0]["source"] == source
            and expected in evidence[0]["quote"] and check_citation(evidence[0])
        )
        rows.append(dict(query=query, expected_source=source, expected_fragment=expected,
                         response=response, passed=passed))
    return dict(passed=sum(row["passed"] for row in rows), total=len(rows), rows=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = benchmark()
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=True, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
