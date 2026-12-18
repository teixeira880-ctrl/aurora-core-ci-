"""F02 regression: units, number formats, roles and the 'deterministic' label.
Parameterised cases, seeded property tests and adversarial inputs, plus end-to-end runs through the real gateway with an
in-process fake core whose LLM answers are SCRIPTED (simulation) while the volume itself is computed by the REAL
server/compute.py. Run: python -B -m unittest discover -s aurora_unified/tests -p 'test_p2_*.py'"""
import asyncio, base64, importlib.util, json, random, unittest
from decimal import Decimal as D
import p2_env  # noqa: F401
import httpx
import calc_inputs, keystore, units

_spec = importlib.util.spec_from_file_location("core_compute", str(p2_env.UNIFIED.parent / "server" / "compute.py"))
core_compute = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(core_compute)
import sys as _sys; _sys.path.insert(0, str(p2_env.UNIFIED.parent))
from server.lab_v6 import Volume as CoreVolumeSchema      # the REAL Core request contract (bounds, decimal places)
import pydantic


class Numbers(unittest.TestCase):
    CASES = [("1.240,5", "1240.5"), ("1,240.5", "1240.5"), ("1 240,5", "1240.5"), ("1 240,5", "1240.5"), ("1 240", "1240"),
             ("0,18", "0.18"), ("0.18", "0.18"), ("0,180", "0.180"), ("12.5", "12.5"), ("1.234.567", "1234567"),
             ("1,234,567", "1234567"), ("1.234.567,89", "1234567.89"), ("-5", "-5"), ("−5,5", "-5.5"), ("240", "240")]
    AMBIGUOUS = ["1.240", "1,240", "12.500", "999,999"]
    INVALID = ["0,1,2", "1.24.5", "1,2.3,4", "12,34,56", "1.2345,6", ""]

    def test_valid(self):
        for tok, want in self.CASES:
            with self.subTest(tok=tok): self.assertEqual(units.parse_number(tok), (D(want), "ok"))

    def test_ambiguous_never_guessed(self):
        for tok in self.AMBIGUOUS:
            with self.subTest(tok=tok): self.assertEqual(units.parse_number(tok), (None, "ambiguous"))

    def test_invalid(self):
        for tok in self.INVALID:
            with self.subTest(tok=tok): self.assertEqual(units.parse_number(tok)[1], "invalid")

    def test_property_pt_and_en_round_trip(self):
        rnd = random.Random(20261204)
        for _ in range(3000):
            v = D(rnd.randint(1, 10**9)) / D(10) ** rnd.randint(0, 4)
            ip, _, fp = format(v, "f").partition(".")
            groups = []
            while ip: groups.insert(0, ip[-3:]); ip = ip[:-3]
            for thou, dec in ((".", ","), (",", "."), (" ", ",")):
                tok = thou.join(groups) + (dec + fp if fp else "")
                got, st = units.parse_number(tok)
                if len(groups) == 1 and fp and len(fp) == 3 and groups[0][0] != "0":
                    self.assertEqual(st, "ambiguous", tok)
                elif len(groups) == 2 and not fp and thou in ".,":
                    self.assertIn(st, ("ambiguous", "ok"), tok)   # "1.240" without decimals is ambiguous by design
                    if st == "ok": self.assertEqual(got, v, tok)
                else:
                    self.assertEqual((got, st), (v, "ok"), tok)


class Quantities(unittest.TestCase):
    def q(self, text): return [(x["text"], str(x["value"]), x["unit"], x["dimension"], x["role"], x["range"]) for x in units.quantities(text)]

    def test_adversarial(self):
        self.assertEqual(self.q("espessura 15-20 cm"), [("15", "15", None, None, "thickness", True), ("20 cm", "20", "cm", "L", None, True)])
        self.assertEqual(self.q("espessura entre 15 e 20 cm")[0][5], True)
        self.assertEqual(self.q("prazo de 18 meses"), [("18", "18", None, None, None, False)], "'m' of 'meses' is not metres")
        self.assertEqual(self.q("18m2"), [("18m2", "18", "m2", "L2", None, False)])
        self.assertEqual(self.q("área 1 240,5 m²")[0][1:4], ("1240.5", "m2", "L2"))
        self.assertEqual(self.q("18 cm de espessura e 240 m2 de área"), [("18 cm", "18", "cm", "L", "thickness", False), ("240 m2", "240", "m2", "L2", "area", False)])
        self.assertEqual(self.q("espessura de -18 cm")[0][1], "-18")
        self.assertEqual(self.q("v2 e m2 sozinhos"), [], "digits inside words are not numbers")
        self.assertEqual(self.q("10 quilómetros")[0][2], "km")
        self.assertEqual(self.q("5 metros quadrados")[0][2], "m2")


def ok(text, **kw):
    r = calc_inputs.resolve_concrete(text, **kw)
    assert r["ok"], r
    i = r["inputs"]; return i["area_m2"], i["thickness_cm"], i["extra_percent"]


class Resolve(unittest.TestCase):
    GOOD = [
        ("Volume de betão de uma laje com área 240 m2 e espessura 18 cm?", ("240", "18", "0")),
        ("laje: área 240 m² e espessura 180 mm, desperdício 7%", ("240", "18", "7")),
        ("laje com área de 240 m2 e espessura de 0,18 m", ("240", "18", "0")),
        ("laje com área de 240 m2 e espessura de 0.18 m", ("240", "18", "0")),
        ("área 1.240,5 m2, espessura 20 cm", ("1240.5", "20", "0")),
        ("área 1 240,5 m2, espessura 20 cm", ("1240.5", "20", "0")),
        ("18 cm de espessura e 240 m2 de área", ("240", "18", "0")),
        ("laje de 240 m2 com espessura 18 cm", ("240", "18", "0")),             # the only area-dimension quantity is the area
        ("laje com comprimento 20 m, largura 12 m e espessura 20 cm", ("240", "20", "0")),
        ("slab area 240 m2 thickness 18 cm waste 5 %", ("240", "18", "5")),
        ("ensoleiramento com área 100 m2 e espessura 1,2 m", ("100", "120", "0")),
        # integration finding (phase2_test): the asked-for "volume" is not the role of a distant quantity
        ("Preciso do volume de betão de uma laje de 240 m2 com espessura 18 cm e 7% de desperdício", ("240", "18", "7")),
        ("espessura: 18 cm, área = 240 m2", ("240", "18", "0")),
    ]
    ABSTAIN = [
        ("laje com área 240 m2 e espessura 18 mm", "out_of_range"),         # 1.8 cm slab: asks for confirmation
        ("laje com área 240 m2 e espessura 18 m", "out_of_range"),
        ("laje com área 240 m2 e espessura 18", "missing_unit"),
        ("laje com área 240 m2 e espessura 18 m2", "wrong_dimension"),
        ("laje com área 1.240 m2 e espessura 18 cm", "ambiguous_number"),
        ("laje com área 240 m2 e espessura 15-20 cm", "range_value"),
        ("laje com área 240 m2 e espessura -18 cm", "negative_value"),
        ("3 lajes com área 240 m2 e espessura 18 cm", "unexplained_quantity"),
        ("laje com área 240 m2, espessura 18 cm e espessura 20 cm", "ambiguous_role"),
        ("laje e viga com área 240 m2 e espessura 18 cm", "ambiguous_element"),
        ("viga com área 2 m2 e espessura 30 cm", "unsupported_element"),
        ("laje com área 240 m2, comprimento 20 m, largura 12 m e espessura 18 cm", "overspecified"),
        ("laje com área 240 m2 e espessura 18 cm, inclinação 2%", "unexplained_quantity"),
        ("laje com área 240 m2", "missing_inputs"),
        ("laje com espessura 18 cm", "missing_inputs"),
        ("laje com 240 m2 e 18 cm", "unexplained_quantity"),                 # 18 cm has no role: thickness? length? never guessed
        ("laje com área 240 m2, espessura 18 cm e volume 50 m3", "unexpected_quantity"),
        ("laje com área 240 m2 e espessura 18 cm, desperdício 40%", "out_of_range"),
        ("área 240 m2 e 18 cm de espessura e 30 cm de espessura", "ambiguous_role"),
        ("Qual o volume de betão de uma laje de 240 m2?", "missing_inputs"),
        ("laje com área 240 m2 e espessura 18 cm, volume 50 m3", "unexpected_quantity"),
    ]

    def test_good(self):
        for text, want in self.GOOD:
            with self.subTest(text=text): self.assertEqual(ok(text), tuple(D(x) for x in want))

    def test_abstain(self):
        for text, code in self.ABSTAIN:
            with self.subTest(text=text):
                r = calc_inputs.resolve_concrete(text); self.assertFalse(r["ok"]); self.assertEqual(r["reason"], code, r)

    def test_confirmation_never_lifts_a_non_range_abstention(self):
        """Every non-range abstention code keeps the same code with confirm_out_of_range=True (Gate A closure decision)."""
        for text, code in self.ABSTAIN:
            if code == "out_of_range": continue
            with self.subTest(text=text):
                r = calc_inputs.resolve_concrete(text, confirm_out_of_range=True); self.assertFalse(r["ok"]); self.assertEqual(r["reason"], code)

    def test_element_specific_bands(self):
        """A thin screed is normal; a 1 cm slab still asks; two elements never get the lenient band."""
        self.assertEqual(ok("betonilha com área 50 m2 e espessura 1 cm")[1], D("1"))
        self.assertEqual(ok("camada de regularização com área 50 m2 e espessura 8 mm")[1], D("0.8"))
        self.assertEqual(calc_inputs.resolve_concrete("laje com área 50 m2 e espessura 1 cm")["reason"], "out_of_range")
        self.assertEqual(calc_inputs.resolve_concrete("betonilha com área 50 m2 e espessura 15 cm")["reason"], "out_of_range")
        self.assertEqual(calc_inputs.resolve_concrete("laje e betonilha com área 50 m2 e espessura 1 cm")["reason"], "ambiguous_element")
        self.assertEqual(calc_inputs.resolve_concrete("laje e betonilha com área 50 m2 e espessura 1 cm", confirm_out_of_range=True)["reason"], "ambiguous_element")

    def test_confirmation_overrides_range_only(self):
        self.assertEqual(ok("laje com área 240 m2 e espessura 18 mm", confirm_out_of_range=True)[1], D("1.8"))
        self.assertEqual(calc_inputs.resolve_concrete("laje com área 240 m2 e espessura 18", confirm_out_of_range=True)["reason"], "missing_unit")

    def test_provenance(self):
        r = calc_inputs.resolve_concrete("laje: área 240 m² e espessura 180 mm")
        th = next(p for p in r["provenance"] if p["role"] == "thickness")
        self.assertEqual((th["text"], th["unit"], th["si_value"], th["si_unit"]), ("180 mm", "mm", "0.180", "m"))
        self.assertEqual("laje: área 240 m² e espessura 180 mm"[th["span"][0]:th["span"][1]], "180 mm")
        self.assertIn("×", th["conversion"])

    def test_property_unit_invariance(self):
        """Same physical slab written in mm, cm or m (PT or EN decimals) -> identical exact volume."""
        rnd = random.Random(42)
        for _ in range(1500):
            area = D(rnd.randint(1, 500000)) / 100                                   # 0.01 .. 5000 m2
            t_mm = D(rnd.randint(30, 3000))                                          # 3 cm .. 3 m
            want = area * t_mm / 1000
            for unit, val in (("mm", t_mm), ("cm", t_mm / 10), ("m", t_mm / 1000)):
                s = format(val.normalize(), "f")
                if rnd.random() < .5: s = s.replace(".", ",")
                a = format(area.normalize(), "f").replace(".", ",") if rnd.random() < .5 else format(area.normalize(), "f")
                text = "laje com área %s m2 e espessura %s %s" % (a, s, unit)
                r = calc_inputs.resolve_concrete(text)
                if not r["ok"]:
                    self.assertEqual(r["reason"], "ambiguous_number", text); continue  # e.g. "1,250 m": never guessed
                i = r["inputs"]
                self.assertEqual(i["area_m2"] * i["thickness_cm"] / 100, want, text)


class LlmAgreement(unittest.TestCase):
    TEXT = "laje com área 240 m2 e espessura 0,18 m"

    def test_agree_as_written(self):
        res = calc_inputs.resolve_concrete(self.TEXT)
        self.assertTrue(calc_inputs.llm_agrees({"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "0.18", "unit": "m"}, "waste": None}, res)[0])
        self.assertTrue(calc_inputs.llm_agrees({"area": {"value": 240, "unit": "m²"}, "thickness": {"value": "0,18", "unit": "metros"}}, res)[0])

    def test_disagreements(self):
        res = calc_inputs.resolve_concrete(self.TEXT)
        for obj in ({"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "18", "unit": "cm"}},      # converted, not as written
                    {"area_m2": 240, "thickness_cm": 18},                                                    # old unit-less schema
                    {"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "0.18", "unit": "m"}, "waste": {"value": "5", "unit": "%"}},
                    {"area": {"value": "18", "unit": "m2"}, "thickness": {"value": "240", "unit": "m"}},     # swapped
                    None, []):
            with self.subTest(obj=obj): self.assertFalse(calc_inputs.llm_agrees(obj, res)[0])


class LegacyNumbersUnchanged(unittest.TestCase):
    def test_tolerant_numbers_for_old_callers(self):
        import orchestrator
        self.assertTrue({D(0), D(1), D(2)} <= orchestrator.numbers("nós 0,1,2"))
        self.assertIn(D("12.5"), orchestrator.numbers("12,5"))


# ---------------------------------------------------------------- end to end through the gateway (simulated LLM, real compute)
class FakeCore:
    def __init__(self, llm): self.llm, self.calls = llm, []

    async def call(self, method, path, payload=None, principal="gw", timeout=None):
        import core_client
        self.calls.append(path)
        if path == "/v1/compute/concrete-volume":
            try: v = CoreVolumeSchema(**payload)
            except pydantic.ValidationError: return core_client.CoreResult(422, {}, {})
            try: return core_client.CoreResult(200, core_compute.concrete_volume(v.area_m2, v.thickness_cm, v.extra_percent), {})
            except ValueError: return core_client.CoreResult(422, {}, {})
        content = self.llm if isinstance(self.llm, str) else json.dumps(self.llm)
        return core_client.CoreResult(200, {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
                                            "usage": {"prompt_tokens": 1, "completion_tokens": 1}}, {})


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as appmod, core_client, worker_client
        cls.app, cls.cc, cls.wc = appmod, core_client, worker_client
        cls.key, _ = keystore.create("p2-calc", scopes=["orchestrate", "calc", "chat"], rate_chat=1000, max_conc=8)

    def run_text(self, text, llm, options=None):
        fake = FakeCore(llm); orig = (self.cc.call, self.wc.run)
        async def wrun(op, **p): return {"status": "exact_interpolant", "value": "2"}
        self.cc.call, self.wc.run = fake.call, wrun
        try:
            async def go():
                t = httpx.ASGITransport(app=self.app.app, client=("127.0.0.1", 1))
                async with httpx.AsyncClient(transport=t, base_url="http://gw", timeout=30) as c:
                    r = await c.post("/v1/aurora/run", headers={"Authorization": "Bearer " + self.key}, json={"input": text, "options": options or {}})
                    return r.status_code, r.json()
            st, j = asyncio.run(go())
        finally: self.cc.call, self.wc.run = orig
        return st, j, fake.calls

    def test_audit_probe_F_old_llm_output_now_abstains(self):
        """Audit probe F: text says 18 mm, LLM answered thickness_cm=18. Before: 43.2 m3 'deterministic'. Now: abstains."""
        st, j, calls = self.run_text("Qual o volume de betão de uma laje com área 240 m2 e espessura 18 mm?", {"area_m2": 240, "thickness_cm": 18, "extra_percent": 0})
        self.assertEqual(st, 200); self.assertEqual(j["status"], "abstained"); self.assertNotIn("deterministic", j)
        self.assertNotIn("/v1/compute/concrete-volume", calls)

    def test_correct_180mm(self):
        st, j, calls = self.run_text("Qual o volume de betão de uma laje com área 240 m2 e espessura 180 mm?",
                                     {"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "180", "unit": "mm"}, "waste": None})
        self.assertEqual(j["status"], "completed", j); self.assertTrue(j["deterministic"])
        self.assertEqual(D(j["result"]["total_volume_m3"]), D("43.2")); self.assertTrue(j["validation"]["inputs_validated"])

    def test_18mm_needs_confirmation_then_gives_4_32(self):
        text = "Qual o volume de betão de uma laje com área 240 m2 e espessura 18 mm?"
        llm = {"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "18", "unit": "mm"}}
        st, j, calls = self.run_text(text, llm)
        self.assertEqual(j["status"], "abstained"); self.assertEqual(j["validation"]["reason"], "out_of_range")
        st, j, calls = self.run_text(text, llm, {"confirm_out_of_range": True})
        self.assertEqual(j["status"], "completed"); self.assertEqual(D(j["result"]["total_volume_m3"]), D("4.32"))
        self.assertTrue(j["validation"]["out_of_range_confirmed"])

    def test_confirmation_is_not_a_bypass_for_the_old_llm_answer(self):
        """confirm_out_of_range lifts ONLY the range check: the audit's unit-less LLM answer (thickness_cm=18 for '18 mm')
        must still be rejected, never computed as 43.2."""
        st, j, calls = self.run_text("Qual o volume de betão de uma laje com área 240 m2 e espessura 18 mm?",
                                     {"area_m2": 240, "thickness_cm": 18, "extra_percent": 0}, {"confirm_out_of_range": True})
        self.assertEqual(j["status"], "abstained", j); self.assertEqual(j["validation"]["reason"], "llm_disagreement")
        self.assertNotIn("/v1/compute/concrete-volume", calls)

    def test_llm_wrong_unit_abstains_even_when_confirmed(self):
        st, j, calls = self.run_text("laje com área 240 m2 e espessura 180 mm, qual o volume de betão?",
                                     {"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "180", "unit": "cm"}}, {"confirm_out_of_range": True})
        self.assertEqual(j["status"], "abstained"); self.assertEqual(j["validation"]["reason"], "llm_disagreement")
        self.assertNotIn("/v1/compute/concrete-volume", calls)

    def test_thin_screed_end_to_end_without_confirmation(self):
        st, j, calls = self.run_text("Qual o volume de betão de uma betonilha com área 50 m2 e espessura 1 cm?",
                                     {"area": {"value": "50", "unit": "m2"}, "thickness": {"value": "1", "unit": "cm"}})
        self.assertEqual(j["status"], "completed", j); self.assertTrue(j["deterministic"]); self.assertEqual(D(j["result"]["total_volume_m3"]), D("0.5"))
        self.assertEqual(j["validation"]["element"], "screed")

    def test_llm_wrong_unit_abstains(self):
        st, j, calls = self.run_text("laje com área 240 m2 e espessura 180 mm, qual o volume de betão?",
                                     {"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "180", "unit": "cm"}})
        self.assertEqual(j["status"], "abstained"); self.assertEqual(j["validation"]["reason"], "llm_disagreement")
        self.assertNotIn("/v1/compute/concrete-volume", calls)

    def test_pt_format_end_to_end(self):
        st, j, _ = self.run_text("volume de betão: laje com área 1.240,5 m2 e espessura 0,20 m",
                                 {"area": {"value": "1240.5", "unit": "m2"}, "thickness": {"value": "0,20", "unit": "m"}})
        self.assertEqual(j["status"], "completed", j); self.assertEqual(D(j["result"]["total_volume_m3"]), D("248.1"))

    def test_routing_without_two_numbers_still_validates(self):
        st, j, calls = self.run_text("Volume de betão de uma laje de 240 m2?", {"area": {"value": "240", "unit": "m2"}})
        self.assertEqual(j["plan"], ["concrete"]); self.assertEqual(j["status"], "abstained"); self.assertNotIn("/v1/chat/completions", calls)

    SCI = {"operation": "derivative", "nodes": [0, 1, 2], "values": [0, 1, 4], "point": 1, "bounds": None, "order": 1}

    def test_science_role_bound_inputs_are_deterministic(self):
        # Gate B closure: nodes/values bound to their roles by keywords in the text; the LLM only confirms.
        st, j, _ = self.run_text("derivada em 1 com nós 0, 1, 2 e valores 0, 1, 4", self.SCI)
        self.assertEqual(j["plan"], ["science"]); self.assertTrue(j["deterministic"]); self.assertEqual(j["status"], "completed", j)
        self.assertTrue(j["validation"]["inputs_validated"]); self.assertIn("nodes", j["validation"]["provenance"]); self.assertTrue(j["limitations"])

    def test_science_llm_swapping_nodes_and_values_abstains(self):
        st, j, calls = self.run_text("derivada em 1 com nós 0, 1, 2 e valores 0, 1, 4", dict(self.SCI, nodes=[0, 1, 4], values=[0, 1, 2]))
        self.assertEqual(j["status"], "abstained"); self.assertEqual(j["validation"]["reason"], "llm_disagreement"); self.assertNotIn("result", j)

    def test_science_without_role_keywords_stays_unverified(self):
        # No "nós"/"valores" keywords: only the previous presence check is possible -> not deterministic, 'unverified'.
        st, j, _ = self.run_text("derivada em 1 dos pontos (0, 0), (1, 1), (2, 4)", dict(self.SCI, values=[0, 1, 4]))
        self.assertFalse(j["deterministic"]); self.assertEqual(j["status"], "unverified"); self.assertEqual(j["validation"]["input_check"], "presence_only")

    def test_science_ambiguous_decimal_comma_list_is_not_guessed(self):
        st, j, _ = self.run_text("derivada em 1 com nós 0,5 e valores 1,2", dict(self.SCI, nodes=[0, 5], values=[1, 2]))
        self.assertFalse(j.get("deterministic")); self.assertEqual(j["status"], "abstained", j)
        self.assertEqual(j["validation"]["reason"], "ambiguous_nodes"); self.assertNotIn("result", j)

    def test_science_unread_order_cue_abstains_not_unverified(self):
        st, j, _ = self.run_text("quarta derivada em 1 com nós 0 1 2 3 4 e valores 0 1 16 81 256", dict(self.SCI, nodes=[0, 1, 2, 3, 4], values=[0, 1, 16, 81, 256]))
        self.assertEqual(j["status"], "abstained", j); self.assertEqual(j["validation"]["reason"], "order"); self.assertNotIn("result", j)

    def test_result_class_separates_verified_unverified_abstained(self):
        st, j, _ = self.run_text("derivada em 1 com nós 0, 1, 2 e valores 0, 1, 4", self.SCI)
        self.assertEqual((j["result_class"], j["downstream_allowed"], j["inputs_verified"]), ("exploratory", False, True))   # not authorised: nothing is VALIDATED
        st, j, _ = self.run_text("derivada em 1 dos pontos (0, 0), (1, 1), (2, 4)", dict(self.SCI, values=[0, 1, 4]))
        self.assertEqual((j["result_class"], j["downstream_allowed"]), ("unverified", False)); self.assertIn("action", j["clarification"])
        st, j, _ = self.run_text("derivada; nós 0 1 2; valores 0 1 4; em x = 1 ou em x = 2", self.SCI)
        self.assertEqual((j["result_class"], j["downstream_allowed"]), ("abstained", False))
        self.assertEqual(j["clarification"]["reason"], "ambiguous_point"); self.assertTrue(j["clarification"]["message"])

    def test_science_two_points_never_reach_the_engine(self):
        # Independent review of PR #1: an LLM-chosen point used to be computed (as 'unverified') when the text gave two.
        st, j, _ = self.run_text("derivada; nós 0 1 2; valores 0 1 4; em x = 1 ou em x = 2", self.SCI)
        self.assertEqual(j["status"], "abstained", j); self.assertEqual(j["validation"]["reason"], "ambiguous_point"); self.assertNotIn("result", j)

    def test_science_presence_path_non_numeric_order_abstains_not_500(self):
        st, j, _ = self.run_text("derivada em 1 dos pontos (0, 0), (1, 1), (2, 4)", dict(self.SCI, order="two"))
        self.assertEqual(st, 200, j); self.assertEqual(j["status"], "abstained", j); self.assertNotIn("result", j)


class FileAndChainPaths(unittest.TestCase):
    """'deterministic' must hold on the file route (document -> extract:concrete -> concrete) and must never leak from one
    step of a chain into a later answer. Worker and LLM are fakes; compute is the real Core function."""
    OLD = {"area_m2": 240, "thickness_cm": 18, "extra_percent": 0}
    NEW = {"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "180", "unit": "mm"}}

    @classmethod
    def setUpClass(cls):
        import app as appmod, core_client, worker_client
        cls.app, cls.cc, cls.wc = appmod, core_client, worker_client
        cls.key, _ = keystore.create("p2-files", scopes=["orchestrate", "calc", "chat", "documents", "files"], rate_chat=1000, max_conc=8)

    def call_run(self, text, llm, files, pdf_text="", options=None):
        fake = FakeCore(llm); orig = (self.cc.call, self.wc.run)
        async def wrun(op, **p):
            if op == "pdf.read":
                return {"pages": [{"page": 1, "status": "ok", "native_text": pdf_text}], "source_sha256": "0" * 64, "page_count": 1, "complete_page_selection": True}
            if op == "table.analyze": return {"status": "exact", "value": "1", "matched_rows": [0]}
            return {}
        self.cc.call, self.wc.run = fake.call, wrun
        try:
            async def go():
                t = httpx.ASGITransport(app=self.app.app, client=("127.0.0.1", 1))
                async with httpx.AsyncClient(transport=t, base_url="http://gw", timeout=30) as c:
                    r = await c.post("/v1/aurora/run", headers={"Authorization": "Bearer " + self.key},
                                     json={"input": text, "files": files, "options": options or {}})
                    return r.status_code, r.json()
            return asyncio.run(go()) + (fake.calls,)
        finally: self.cc.call, self.wc.run = orig

    PDF = [{"filename": "laje.pdf", "data_base64": base64.b64encode(b"%PDF-1.4 fake").decode()}]
    CSV = [{"filename": "t.csv", "data_base64": base64.b64encode(b"a\n1\n").decode()}]

    def test_file_route_18mm_old_llm_answer_is_not_deterministic(self):
        for opts in ({}, {"confirm_out_of_range": True}):
            st, j, calls = self.call_run("Qual o volume de betão?", self.OLD, self.PDF, "Laje com área 240 m2 e espessura 18 mm.", opts)
            self.assertEqual(st, 200, j); self.assertEqual(j["plan"], ["document", "extract:concrete", "concrete"])
            self.assertEqual(j["status"], "abstained", (opts, j)); self.assertNotEqual(j.get("deterministic"), True)
            self.assertNotIn("/v1/compute/concrete-volume", calls)

    def test_file_route_correct_reading_is_deterministic(self):
        st, j, calls = self.call_run("Qual o volume de betão?", self.NEW, self.PDF, "Laje com área 240 m2 e espessura 180 mm.")
        self.assertEqual(j["status"], "completed", j); self.assertTrue(j["deterministic"]); self.assertEqual(D(j["result"]["total_volume_m3"]), D("43.2"))

    def test_deterministic_flag_does_not_leak_into_a_later_chat_answer(self):
        st, j, calls = self.call_run("laje com área 240 m2 e espessura 180 mm, qual o volume de betão?", self.NEW, [], options={"engines": ["concrete", "chat"]})
        self.assertEqual(st, 200, j); self.assertNotEqual(j.get("deterministic"), True, "the final answer comes from chat")

    def test_abstaining_step_clears_an_earlier_deterministic_result(self):
        st, j, calls = self.call_run("contar linhas; laje com área 240 m2 e espessura 18 mm", self.OLD, self.CSV, options={"engines": ["table", "concrete"]})
        self.assertEqual(st, 200, j); self.assertEqual(j["status"], "abstained", j)
        self.assertNotEqual(j.get("deterministic"), True); self.assertNotIn("result", j)


class DirectApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as appmod, core_client
        cls.app, cls.cc = appmod, core_client
        cls.key, _ = keystore.create("p2-direct", scopes=["calc"], rate_chat=1000, max_conc=8)

    def post(self, body):
        fake = FakeCore({}); orig = self.cc.call; self.cc.call = fake.call
        try:
            async def go():
                t = httpx.ASGITransport(app=self.app.app, client=("127.0.0.1", 1))
                async with httpx.AsyncClient(transport=t, base_url="http://gw") as c:
                    r = await c.post("/v1/calculations", headers={"Authorization": "Bearer " + self.key}, json=body)
                    return r.status_code, r.json()
            return asyncio.run(go())
        finally: self.cc.call = orig

    def test_plausibility_is_a_warning_not_an_error(self):
        """CHANGED ASSERTION (Gate A closure): 5000 cm used to be 400 input_out_of_range; it is mathematically valid, so it is
        now 200 with a structured technical_plausibility warning. confirm_out_of_range is still accepted (compatibility)."""
        st, j = self.post({"operation": "concrete_volume", "inputs": {"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}})
        self.assertEqual((st, j["result"]["total_volume_m3"]), (200, "46.224")); self.assertEqual(j["validation"]["warnings"], [])
        self.assertEqual(j["validation"]["levels"]["technical_plausibility"], "passed")
        self.assertEqual(j["validation"]["levels"]["regulatory_conformity"], "not_assessed")
        self.assertEqual(j["validation"]["levels"]["professional_approval"], "not_assessed")
        st, j = self.post({"operation": "concrete_volume", "inputs": {"area_m2": 10, "thickness_cm": 5000}})
        self.assertEqual((st, j["result"]["total_volume_m3"]), (200, "500"))
        self.assertEqual([w["rule_id"] for w in j["validation"]["warnings"]], ["concrete.layer.thickness"])
        self.assertIn("not a standard", j["validation"]["warnings"][0]["basis"])
        st, j = self.post({"operation": "concrete_volume", "inputs": {"area_m2": 10, "thickness_cm": 5000}, "confirm_out_of_range": True})
        self.assertEqual(st, 200); self.assertTrue(j["validation"]["out_of_range_confirmed"]); self.assertTrue(j["validation"]["warnings_acknowledged"])
        st, j = self.post({"operation": "concrete_volume", "inputs": {"area_m2": "1.240,5", "thickness_cm": 18}})
        self.assertEqual(st, 400)

    def test_legitimate_uncommon_applications(self):
        cases = [  # (inputs, context, expected total, expected rule ids)
            ({"area_m2": 50, "thickness_cm": 1}, None, "0.5", ["concrete.layer.thickness"]),             # thin layer, no context
            ({"area_m2": 50, "thickness_cm": 1}, {"element": "screed"}, "0.5", []),                        # 1 cm screed: normal
            ({"area_m2": 50, "thickness_cm": "0.4"}, {"element": "screed"}, "0.2", ["concrete.screed.thickness"]),
            ({"area_m2": 500000, "thickness_cm": 20}, None, "100000", ["concrete.area"]),                 # large surface
            ({"area_m2": 100, "thickness_cm": 20, "extra_percent": 30}, None, "26.0", ["concrete.waste"]),  # high waste
            ({"area_m2": "0.000001", "thickness_cm": "0.000001"}, None, "1E-14", ["concrete.area", "concrete.layer.thickness"]),
        ]
        for inputs, ctx, total, rules in cases:
            with self.subTest(inputs=inputs, ctx=ctx):
                body = {"operation": "concrete_volume", "inputs": inputs, **({"context": ctx} if ctx else {})}
                st, j = self.post(body)
                self.assertEqual(st, 200, j); self.assertEqual(D(j["result"]["total_volume_m3"]), D(total))
                self.assertEqual(sorted(w["rule_id"] for w in j["validation"]["warnings"]), sorted(rules))
                self.assertTrue(j["deterministic"])

    def test_unknown_context_element_is_reported_not_trusted(self):
        st, j = self.post({"operation": "concrete_volume", "inputs": {"area_m2": 50, "thickness_cm": 1}, "context": {"element": "scred"}})
        self.assertEqual(st, 200); codes = [w["code"] for w in j["validation"]["warnings"]]
        self.assertIn("unknown_context_element", codes); self.assertIn("unusual_value", codes)

    def test_non_string_context_element_is_a_warning_not_a_500(self):
        for el in (["slab"], {"x": 1}, 5):
            with self.subTest(el=el):
                st, j = self.post({"operation": "concrete_volume", "inputs": {"area_m2": 50, "thickness_cm": 20}, "context": {"element": el}})
                self.assertEqual(st, 200, j); self.assertIn("unknown_context_element", [w["code"] for w in j["validation"]["warnings"]])

    def test_engine_contract_bounds_unchanged(self):
        """Hard rejections are exactly the Core contract (server/lab_v6.py Volume), as before Phase 2."""
        for inputs in ({"area_m2": 1000000001, "thickness_cm": 10}, {"area_m2": 10, "thickness_cm": 100001},
                       {"area_m2": 10, "thickness_cm": 10, "extra_percent": 1001}, {"area_m2": "10.0000001", "thickness_cm": 10},
                       {"area_m2": 1e308, "thickness_cm": 1e308}, {"area_m2": 0, "thickness_cm": 10}, {"area_m2": -1, "thickness_cm": 10},
                       {"area_m2": "NaN", "thickness_cm": 10}, {"area_m2": True, "thickness_cm": 10}):
            with self.subTest(inputs=inputs):
                st, _ = self.post({"operation": "concrete_volume", "inputs": inputs}); self.assertEqual(st, 400)
        st, j = self.post({"operation": "concrete_volume", "inputs": {"area_m2": 1000000000, "thickness_cm": 100000, "extra_percent": 1000}})
        self.assertEqual(st, 200); self.assertEqual(D(j["result"]["total_volume_m3"]), D("11000000000000"))

    def test_rounding_is_reported(self):
        # inside the engine contract (<= 6 decimal places each) the product can exceed 28 significant digits
        st, j = self.post({"operation": "concrete_volume", "inputs": {"area_m2": "999999.123456", "thickness_cm": "99999.123456", "extra_percent": "999.123456"}})
        self.assertEqual(st, 200)
        self.assertEqual(j["validation"]["levels"]["numerical_exactness"], "rounded_28_significant_digits")


if __name__ == "__main__":
    unittest.main()
