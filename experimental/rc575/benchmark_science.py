import argparse
import json
import random
from fractions import Fraction
from pathlib import Path

from rc577_science import evaluate


def horner(coefficients, point):
    value = Fraction(0)
    for coefficient in reversed(coefficients):
        value = value * point + coefficient
    return value


def reference_derivative(coefficients, point, order):
    for _ in range(order):
        coefficients = [index * value for index, value in enumerate(coefficients) if index]
    return horner(coefficients, point)


def reference_integral(coefficients, low, high):
    primitive = [Fraction(0), *(Fraction(value, i) for i, value in enumerate(coefficients, 1))]
    return horner(primitive, high) - horner(primitive, low)


def benchmark(seed):
    rng = random.Random(seed)
    rows = []
    for count in range(2, 13):
        for trial in range(5):
            coefficients = [rng.randint(-5, 5) for _ in range(count)]
            nodes = [Fraction(value, 3) for value in rng.sample(range(-24, 25), count)]
            samples = [horner(coefficients, node) for node in nodes]
            point = Fraction(rng.randint(-12, 12), 7)
            order = rng.randrange(1, count)
            bounds = [Fraction(value, 5) for value in rng.sample(range(-10, 11), 2)]
            for operation, parameters, expected in (
                ("derivative", {"point": point, "order": order},
                 reference_derivative(coefficients, point, order)),
                ("integral", {"bounds": bounds}, reference_integral(coefficients, *bounds)),
            ):
                result = evaluate(operation, nodes, samples, **parameters)
                rows.append(dict(operation=operation, sample_count=count, trial=trial,
                                 expected=str(expected), observed=result,
                                 passed=result == {"status": "exact_interpolant", "value": str(expected)}))
    for label, args, kwargs in (
        ("duplicate nodes", ("derivative", [2, 2], [1, 3]), dict(point=0, order=1)),
        ("unsupported operation", ("root", [1, 3], [2, 4]), {}),
        ("float samples", ("integral", [0, 1], [1.0, 2]), dict(bounds=[0, 1])),
        ("too many nodes", ("integral", list(range(13)), list(range(13))), dict(bounds=[0, 1])),
        ("incomplete request", ("derivative", [1, 3], [2, 4]), dict(order=1)),
    ):
        result = evaluate(*args, **kwargs)
        rows.append(dict(operation="abstention", case=label, observed=result,
                         passed=result["status"] == "abstained"))
    return dict(seed=seed, passed=sum(row["passed"] for row in rows), total=len(rows), rows=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--seed", type=int, default=5772026)
    args = parser.parse_args()
    report = benchmark(args.seed)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
