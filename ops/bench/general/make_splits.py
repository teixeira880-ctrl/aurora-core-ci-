"""Disjoint calibration and held-out samples. Calibration = the pilot items + new items; held-out = other new items,
never used to build the route table. Usage: make_splits.py --data DIR --pilot sample_n20.json --calib 60 --heldout 60"""
import argparse, json, random
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--pilot", required=True)
    ap.add_argument("--calib", type=int, default=60); ap.add_argument("--heldout", type=int, default=60); ap.add_argument("--seed", type=int, default=20261210)
    a = ap.parse_args(); pilot = json.loads((HERE / a.pilot).read_text()); cal, held = {}, {}
    for suite, used in pilot["suites"].items():
        with open(Path(a.data) / (suite + ".jsonl"), encoding="utf-8") as f: ids = sorted(json.loads(l)["id"] for l in f)
        rest = sorted(set(ids) - set(used)); rnd = random.Random("%d:%s" % (a.seed, suite))
        new = rnd.sample(rest, min(len(rest), a.calib - len(used) + a.heldout))
        cal[suite] = list(used) + new[:a.calib - len(used)]; held[suite] = new[a.calib - len(used):]
        assert not set(cal[suite]) & set(held[suite])
        print(suite, len(cal[suite]), len(held[suite]))
    for name, s in (("sample_calib.json", cal), ("sample_heldout.json", held)):
        (HERE / name).write_text(json.dumps({"seed": a.seed, "pilot": a.pilot, "suites": s}, indent=1) + "\n")


if __name__ == "__main__":
    main()
