"""Regenerates FLOW_V2_EXAMPLE.md from the SYNTHETIC fixture used by aurora_unified/tests/test_omega_flow_v2.py.
Run from aurora_unified/: python -B ../docs/construction-360/plans/make_flow_v2_example.py"""
import sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "aurora_unified" / "tests"))
import test_omega_flow_v2 as t  # noqa: E402

case = t.FlowV2("test_full_flow_measurements_quantities_and_additional_engine")
case.setUp()
trace = t.fl.run(case.f, case.led, t.KEY, t.ORG, case.ok)
assert trace["status"] == "completed_exploratory", trace.get("clarification")
head = "<!-- gerado por docs/construction-360/plans/make_flow_v2_example.py a partir da fixture sintética de tests/test_omega_flow_v2.py; os execution ids mudam em cada execução -->\n"
(Path(__file__).resolve().parent / "FLOW_V2_EXAMPLE.md").write_text(head + t.fl.report_md(trace), encoding="utf-8")
import plan_provenance as pp  # noqa: E402  (aurora_unified is on sys.path via the test module)
(Path(__file__).resolve().parent / "FLOW_V2_PROVENANCE.svg").write_text(pp.svg(trace), encoding="utf-8")
print("ok", trace["status"])
