import argparse
import json
import math
from fractions import Fraction
from pathlib import Path

from rc577_science import evaluate_bounded


def run():
    nodes = [Fraction(n, 10) for n in (0, 1, 3, 4, 5, 6, 8, 9, 10)]
    rows = []
    for name, function, derivative, primitive, curvature in [
        ("sin", math.sin, math.cos, lambda x: -math.cos(x), 1),
        ("exp", math.exp, math.exp, math.exp, 3),
        ("log1p", math.log1p, lambda x: 1 / (1 + x),
         lambda x: (1 + x) * math.log1p(x) - x, 1),
    ]:
        samples = [Fraction(round(function(float(x)) * 10**9), 10**9) for x in nodes]
        for point in (Fraction(0), Fraction(2, 10), Fraction(95, 100), Fraction(1)):
            cases = [("derivative", {"point": point}, derivative(float(point)))]
            bounds = (1 - point / 2, point / 2)
            cases.append(("integral", {"bounds": bounds},
                          primitive(float(bounds[1])) - primitive(float(bounds[0]))))
            for operation, parameters, expected in cases:
                actual = evaluate_bounded(operation, nodes, samples, curvature=curvature,
                                          tolerance=Fraction(1, 5),
                                          sample_error=Fraction(1, 10**9), **parameters)
                error = (abs(float(Fraction(actual["value"])) - expected)
                         if actual["status"] == "bounded_estimate" else None)
                passed = error is not None and error <= float(Fraction(actual["absolute_error_bound"]))
                rows.append(dict(function=name, operation=operation, measured_error=error,
                                 response=actual, passed=passed))
        rejection = evaluate_bounded("derivative", nodes, samples, curvature=curvature,
                                     tolerance=0, point=Fraction(2, 10))
        rows.append(dict(function=name, operation="strict_tolerance", response=rejection,
                         passed=rejection.get("reason") == "error bound exceeds tolerance"))
    rejection = evaluate_bounded("integral", nodes, nodes, curvature=0,
                                 tolerance=1, bounds=(0, 2))
    rows.append(dict(operation="extrapolation", response=rejection,
                     passed=rejection["status"] == "abstained"))
    return dict(passed=sum(row["passed"] for row in rows), total=len(rows), rows=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = run()
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
