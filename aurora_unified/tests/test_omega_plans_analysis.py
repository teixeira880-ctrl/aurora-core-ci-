"""DXF plan analysis (plans_dxf_analysis.py): facts vs heuristic candidates. SYNTHETIC fixture committed in the repo
(docs/construction-360/plans/make_fixtures_p3.py, written by ezdxf), so CI runs it without ezdxf.
Run: python -B -m unittest discover -s tests -p 'test_omega_plans_analysis.py'"""
import sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import plans_dxf_analysis as pa
import omega_pipeline as op
import capability_catalog as cc

FIX = HERE.parent.parent / "docs" / "construction-360" / "plans" / "fixtures"
T = (FIX / "plan_analysis_mm.dxf").read_text(encoding="utf-8")
ROLES = {"A-MURO": "wall", "A-AREA": "room", "A-TEXTO": "label", "A-PORTA": "door", "A-JANELA": "window", "A-COTA": "dimension"}
WT = {"min": {"value": "50", "unit": "mm"}, "max": {"value": "400", "unit": "mm"}}


def full(**kw): return pa.compute(dict({"dxf_text": T, "layer_roles": ROLES, "wall_thickness": WT, "snap_tolerance": {"value": "1", "unit": "mm"}}, **kw))


class Facts(unittest.TestCase):
    def test_facts_only_without_confirmed_roles(self):
        r = pa.compute({"dxf_text": T})
        self.assertTrue(r["ok"], r)
        self.assertNotIn("candidates", r); self.assertTrue(r["requires_confirmation"])
        self.assertEqual(r["suggested_layer_roles"], {"roles": ROLES, "status": "heuristic_unconfirmed"})
        d = {x["handle"]: x for x in r["facts"]["dimensions"]}
        meas = sorted(x["measured_m"] for x in d.values())
        self.assertEqual(meas, ["0.100000", "3.700000", "3.800000", "8.000000"])
        bad = [x for x in d.values() if x["text_status"] == "text_contradicts_geometry"]
        self.assertEqual((len(bad), bad[0]["text"], bad[0]["measured_m"]), (1, "3.90", "3.700000"))      # override 3.90 vs 3.70 m drawn
        self.assertEqual(r["unit_checks"]["dimension_text_contradictions"], [bad[0]["handle"]])
        # style EZDXF has DIMLFAC 100 (metre drawings shown in cm): in this mm drawing 100 mm displays as 10000 -> style error
        err = [x for x in d.values() if x.get("display_scale_status") == "display_inconsistent_with_units"]
        self.assertEqual((len(err), err[0]["style"], err[0]["displayed_value"], err[0]["measured_m"]), (1, "EZDXF", "10000.000000", "0.100000"))
        self.assertEqual(r["unit_checks"]["display_scale_errors"], [err[0]["handle"]])
        self.assertEqual(r["facts"]["header_dimlfac"], "100.0")          # header default for new dims: NOT applied
        self.assertFalse(r["measurement_authorized"])

    def test_override_matching_metres_is_accepted(self):
        r = pa.compute({"dxf_text": T.replace("\n3.90\n", "\n3.70\n")})
        st = sorted(x["text_status"] for x in r["facts"]["dimensions"])
        self.assertEqual(st, ["measured", "measured", "measured", "override_matches_m"])


class Candidates(unittest.TestCase):
    def test_rooms_walls_openings_links(self):
        r = full(); self.assertTrue(r["ok"], r)
        c = r["candidates"]
        rooms = {x["label"]: x for x in c["rooms"]}
        self.assertEqual((rooms["SALA"]["area_m2"], rooms["QUARTO"]["area_m2"]), ("21.280000", "20.720000"))   # 3.8 x 5.6; 3.7 x 5.6
        self.assertEqual(sorted((w["thickness_m"], w["length_m"]) for w in c["walls"]), [("0.100000", "5.600000"), ("0.200000", "8.000000")])
        o = {x["role"]: x for x in c["openings"]}
        self.assertEqual((o["door"]["width_m"], o["window"]["width_m"], o["door"]["height_m"]), ("0.800000", "1.200000", None))
        self.assertEqual(o["door"]["host_status"], "single")
        self.assertEqual(sorted(l["element"] for l in c["dimension_links"]), ["room", "room", "wall"])
        self.assertIn("rooms", r["requires_confirmation"]); self.assertTrue(r["validation"]["passed"])

    def test_no_default_tolerances_or_units(self):
        r = pa.compute({"dxf_text": T, "layer_roles": ROLES})
        self.assertEqual(r["reason"], "missing_wall_thickness")
        self.assertEqual(pa.compute({"dxf_text": T, "layer_roles": {"NOPE": "wall"}})["reason"], "invalid_layer_roles")
        nu = (FIX / "no_units.dxf").read_text(encoding="utf-8")
        self.assertEqual(pa.compute({"dxf_text": nu, "layer_roles": {"A-SALA": "room"}})["reason"], "missing_units")
        narrow = full(wall_thickness={"min": {"value": "150", "unit": "mm"}, "max": {"value": "250", "unit": "mm"}})
        self.assertEqual([w["thickness_m"] for w in narrow["candidates"]["walls"]], ["0.200000"])         # the 100 mm pair is outside the declared range

    def test_pipeline(self):
        c = cc.load()[pa.CONTRACT]
        self.assertEqual(cc.maturity(c, {}, {})["level"], "EXPERIMENTAL")
        led = op.Ledger(tempfile.mkdtemp(prefix="omega-pa-"))
        r = op.run({"capability": pa.CONTRACT, "input": {"dxf_text": T}}, {"id": "k", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}, "a1b2c3d4e5f6", led, licences={})
        self.assertEqual(r["result_class"], "exploratory"); self.assertFalse(r["downstream_allowed"])


class OpeningRoomProposal(unittest.TestCase):
    """Phase IV: automatic, verifiable opening-to-room proposal. Oracles from the fixture geometry (make_fixtures_p3.py):
    door 9C spans x 1.0..1.8 on wall line y=0.2 = SALA's south edge (0.2..4.0) -> SALA; window spans 5.5..6.7 -> QUARTO;
    in plan_openings_mm.dxf a door rotated 90 on the partition serves both rooms, a 45-degree window is not assessed and a
    door beyond QUARTO's edge (7.9..8.7 vs 4.1..7.8) serves none."""
    def test_single_room_proposals_with_edge_evidence(self):
        c = full()["candidates"]; rooms = {r["label"]: r["handle"] for r in c["rooms"]}; ops = {o["role"]: o for o in c["openings"]}
        self.assertEqual((ops["door"]["rooms_proposed"], ops["door"]["room_proposal_status"]), ([rooms["SALA"]], "single"))
        self.assertEqual((ops["window"]["rooms_proposed"], ops["window"]["room_proposal_status"]), ([rooms["QUARTO"]], "single"))
        self.assertEqual(ops["door"]["room_proposal_evidence"], [{"room": rooms["SALA"], "outline_edge": 0, "wall_line": ops["door"]["host_wall"][1]}])

    def test_shared_none_and_not_assessed(self):
        r = pa.compute({"dxf_text": (FIX / "plan_openings_mm.dxf").read_text(encoding="utf-8"),
                        "layer_roles": {k_: v for k_, v in ROLES.items() if k_ != "A-COTA"}, "wall_thickness": WT})   # no dimension layer in this fixture
        c = r["candidates"]; rooms = {x["label"]: x["handle"] for x in c["rooms"]}
        got = {o["insert_m"][0]: (sorted(o["rooms_proposed"]), o["room_proposal_status"]) for o in c["openings"]}
        self.assertEqual(got["4.000000"], (sorted([rooms["SALA"], rooms["QUARTO"]]), "shared"))
        self.assertEqual(got["2.000000"], ([], "not_assessed: non-orthogonal opening rotation"))
        self.assertEqual(got["7.900000"], ([], "none"))
        self.assertIs(r["measurement_authorized"], False)


if __name__ == "__main__":
    unittest.main()
