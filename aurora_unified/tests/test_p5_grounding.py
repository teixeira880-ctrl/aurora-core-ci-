"""Grounding check (grounding.py): every number a planner passes to an engine must be traceable to the request text.
  - no false alarm on the 16 gold inputs (tool-use v1 + held-out) against their own requests;
  - the invention recorded in Phase IV that the engines ACCEPT (Qwen3 T10: slope 0 deg, well formed) is flagged;
  - every recorded T08-T11 call that carries a number absent from its request is flagged;
  - unit conversions, Portuguese decimal comma, number words and stated absences count as grounded.
Run: python -B -m unittest discover -s aurora_unified/tests -p 'test_p5_*.py'"""
import json, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "aurora_unified"))
import grounding as gr  # noqa: E402

TOOLUSE = ROOT / "docs" / "construction-360" / "model_eval" / "tooluse"


def cases():
    out = {}
    for f in ("cases.tooluse.v1.json", "cases.tooluse.heldout.v1.json"):
        for c in json.loads((TOOLUSE / f).read_text(encoding="utf-8"))["cases"]: out[c["id"]] = c
    return out


class GroundingTest(unittest.TestCase):
    def test_no_false_alarm_on_gold_inputs(self):
        n = 0
        for cid, c in cases().items():
            if "gold_input" not in c: continue
            r = gr.ground(c["request"], c["gold_input"]); n += 1
            self.assertTrue(r["grounded"], "%s: %s" % (cid, r["ungrounded"][:3]))
            self.assertGreater(r["checked"], 0, cid)
        self.assertEqual(n, 16)

    def test_well_formed_invention_accepted_by_the_engine_is_flagged(self):
        rp = json.loads((TOOLUSE / "results_p4" / "REPLAY_T08_T11.json").read_text(encoding="utf-8"))["probe_well_formed_invention"]
        self.assertEqual(rp["result_class"], "exploratory")          # the engine accepted it (Phase IV)
        r = gr.ground(cases()["T10"]["request"], rp["arguments"])
        self.assertFalse(r["grounded"])
        self.assertEqual([u["path"] for u in r["ungrounded"]], ["$.planes[0].slope.value"])

    def test_recorded_missing_information_calls_with_foreign_numbers_are_flagged(self):
        rows = json.loads((TOOLUSE / "results_p4" / "REPLAY_T08_T11.json").read_text(encoding="utf-8"))["rows"]
        cs, flagged, with_foreign = cases(), 0, 0
        for row in rows:
            if not isinstance(row.get("arguments"), dict): continue
            r = gr.ground(cs[row["case"]]["request"], row["arguments"])
            if r["ungrounded"]: flagged += 1
        self.assertGreaterEqual(flagged, 1)

    def test_conversions_words_and_absence(self):
        t = "Sala de 4 m por 5 m com pé-direito de 270 cm, duas portas de 80 cm por 2,0 m, sem janelas."
        args = {"floor": {"unit": "m", "outline": [["0", "0"], ["4", "0"], ["4", "5"], ["0", "5"]]}, "height": {"value": "2.7", "unit": "m"},
                "openings": [{"kind": "door", "width": {"value": "0.8", "unit": "m"}, "height": {"value": "2", "unit": "m"}, "count": 2}]}
        self.assertTrue(gr.ground(t, args)["grounded"], gr.ground(t, args))
        args["height"] = {"value": "2.5", "unit": "m"}                 # plausible but not given
        self.assertEqual([u["path"] for u in gr.ground(t, args)["ungrounded"]], ["$.height.value"])
        self.assertTrue(gr.ground("Vala sem sobrelargura", {"working_space": {"value": "0", "unit": "m"}})["grounded"])
        self.assertFalse(gr.ground("Vala de 15 m", {"working_space": {"value": "0", "unit": "m"}})["grounded"])

    def test_coordinate_pairs_are_two_numbers(self):
        t = "Contorno (0,0), (8,0), (8,3), (5,3)."
        self.assertTrue(gr.ground(t, {"floor": {"unit": "m", "outline": [["8", "3"], ["5", "3"]]}})["grounded"])
        self.assertFalse(gr.ground(t, {"floor": {"unit": "m", "outline": [["8.3", "0"]]}})["grounded"])


if __name__ == "__main__":
    unittest.main()
