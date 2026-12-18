"""Gate B closure: deterministic science inputs (science_inputs.py). Pure; no network, no model."""
import unittest
from decimal import Decimal as D
import p2_env  # noqa: F401
import science_inputs as si


class Resolve(unittest.TestCase):
    def ok(self, text):
        r = si.resolve(text); self.assertTrue(r["ok"], (text, r)); return r

    def no(self, text, reason):
        r = si.resolve(text); self.assertFalse(r["ok"], text); self.assertEqual(r["reason"], reason, (text, r))

    def test_roles_bound_by_keywords_in_any_order(self):
        for t in ("Calcula a derivada em x=1 com nós 0,1,2 e valores 0,1,4", "derivada em 1 com valores 0,1,4 e nós 0,1,2",
                  "derivative at x = 1 with nodes 0 1 2 and values 0 1 4"):
            r = self.ok(t)
            self.assertEqual((r["nodes"], r["values"], r["point"], r["order"]), ([D(0), D(1), D(2)], [D(0), D(1), D(4)], D(1), 1))

    def test_integral_bounds_and_decimal_comma_with_semicolons(self):
        r = self.ok("integral de 0 a 2 com nós 0;0,5;2 e valores 1;2;3")
        self.assertEqual((r["operation"], r["nodes"], r["bounds"]), ("integral", [D(0), D("0.5"), D(2)], [D(0), D(2)]))

    def test_second_derivative(self):
        self.assertEqual(self.ok("segunda derivada em x = 1 com nós 0 1 2 e valores 0 1 4")["order"], 2)

    def test_abstentions(self):
        self.no("derivada em x=0,5 com nós 0,5 e valores 1,2", "ambiguous_nodes")      # 0.5 or [0, 5]? never guessed
        self.no("derivada com nós 0,1,2 e valores 0,1,4", "point")
        self.no("integral com nós 0,1,2 e valores 0,1,4", "bounds")
        self.no("derivada em 1 nós 0 1 2 valores 0 1 4 9", "length")
        self.no("derivada em 1 nós 0,1,1 valores 0,1,4", "duplicate_nodes")
        self.no("derivada e integral em 1 nós 0,1,2 valores 0,1,4", "ambiguous_operation")
        self.no("derivada em 1 dos pontos (0,0), (1,1), (2,4)", "missing_nodes")
        self.no("derivada em 1 nós 0,1,2 valores 0,1,4 e nós 3,4,5", "repeated_nodes")

    def test_llm_must_agree_exactly(self):
        det = self.ok("derivada em 1 com nós 0, 1, 2 e valores 0, 1, 4")
        good = {"operation": "derivative", "nodes": [0, 1, 2], "values": ["0", "1", "4"], "point": 1, "order": 1}
        self.assertEqual(si.llm_agrees(good, det), (True, []))
        for bad in (dict(good, nodes=[0, 1, 4], values=[0, 1, 2]), dict(good, point=2), dict(good, order=2),
                    dict(good, operation="integral"), dict(good, values=[0, 1]), "x", dict(good, nodes=[2, 1, 0])):
            self.assertFalse(si.llm_agrees(bad, det)[0], bad)


    def test_order_forms_read(self):
        for t in ("derivada de ordem 2 em 1 nós 0 1 2 valores 0 1 4", "derivada segunda em 1 nós 0 1 2 valores 0 1 4",
                  "2a derivada em 1 nós 0 1 2 valores 0 1 4", "second derivative at 1 nodes 0 1 2 values 0 1 4"):
            self.assertEqual(self.ok(t)["order"], 2, t)
        self.assertEqual(self.ok("derivada em 1 nós 0 1 2 valores 0 1 4")["order"], 1)

    def test_order_cue_not_read_abstains(self):
        # before the fix these silently became order 1 and could complete as exact for the WRONG derivative
        self.no("quarta derivada em 1 nós 0 1 2 3 4 valores 0 1 4 9 16", "order")
        self.no("derivada de ordem 7 em 1 nós 0 1 2 valores 0 1 4", "order")
        self.no("segunda derivada de ordem 3 em 1 nós 0 1 2 3 valores 0 1 4 9", "order")

    def test_comma_lists_ambiguous(self):
        self.no("integral de 1 a 3 nós 1,2, 3,4 valores 5,6, 7,8", "ambiguous_nodes")   # mixed spacing: 2 or 4 points?
        self.no("integral de 1 a 3 nós 1,5,2,5 valores 1,2,3,4", "ambiguous_nodes")     # even, tight: 1.5 and 2.5?
        self.assertEqual(len(self.ok("integral de 0 a 2 nós 0,1,2 valores 0,1,4")["nodes"]), 3)

    def test_llm_order_non_numeric_is_disagreement_not_crash(self):
        det = self.ok("derivada em 1 nós 0 1 2 valores 0 1 4")
        good = {"operation": "derivative", "nodes": [0, 1, 2], "values": [0, 1, 4], "point": 1}
        self.assertTrue(si.llm_agrees(good, det)[0])                 # order omitted -> 1
        for o in ("second", 1.5, [1], True):
            self.assertFalse(si.llm_agrees(dict(good, order=o), det)[0], o)

    def test_abstain_reasons_cover_named_but_unusable_roles(self):
        for t, why in (("derivada em 1 nós 0,5 valores 1,2", "ambiguous_nodes"), ("quarta derivada em 1 nós 0 1 2 valores 0 1 4", "order"),
                       ("derivada em 1 nós 0 1 2 valores 0 1", "length"), ("derivada em 1 nós 0 1 1 valores 0 1 4", "duplicate_nodes")):
            r = si.resolve(t); self.assertEqual(r["reason"], why); self.assertIn(why, si.ABSTAIN_REASONS)
        self.assertNotIn("missing_nodes", si.ABSTAIN_REASONS)          # no role keywords: presence-only path, 'unverified'

    def test_more_than_one_point_bounds_or_operation_abstains(self):
        """Independent review of PR #1: these fell back to the LLM-chosen value on the presence-only path."""
        for t, why in (("derivada; nós 0 1 2; valores 0 1 4; em x = 1 ou em x = 2", "ambiguous_point"),
                       ("integral; nós 0 1 2; valores 0 1 4; de 0 a 1 ou de 0 a 2", "ambiguous_bounds"),
                       ("derivada ou integral em x = 1; nós 0 1 2; valores 0 1 4", "ambiguous_operation")):
            with self.subTest(t=t):
                r = si.resolve(t); self.assertFalse(r["ok"]); self.assertEqual(r["reason"], why, r); self.assertIn(why, si.ABSTAIN_REASONS)
        for missing in ("point", "bounds", "operation"): self.assertNotIn(missing, si.ABSTAIN_REASONS)   # absent role: presence-only path

    def test_fold_preserves_length(self):
        import unicodedata, units
        for t in ("nós ﬁ m² ª º", unicodedata.normalize("NFD", "derivada nós 0 1 2 valores 0 1 4 em x = 1")):
            self.assertEqual(len(units.fold(t)), len(t))


class ReviewRobustness(unittest.TestCase):
    """Independent review of PR #1: client/env input that used to raise (500 or no start) instead of a clean refusal."""

    def test_extract_without_options_extract_is_400(self):
        import asyncio, orchestrator
        from errors import ApiError
        class Policy:
            def require_chain(self, chain): pass
        class Run:
            policy, limits, engines, steps, tin, tout = Policy(), [], [], [], 0, 0
        with self.assertRaises(ApiError) as cm:
            asyncio.run(orchestrator.execute(Run(), {"input": "texto", "options": {"engines": ["extract"]}}, []))
        self.assertEqual(cm.exception.status, 400)

    def test_malformed_fail_limits_fall_back_to_defaults(self):
        import os, authlimit
        old = {k: os.environ.get(k) for k in ("AUA_FAIL_PER_CLIENT", "AUA_FAIL_PER_KEY", "AUA_FAIL_GLOBAL")}
        try:
            os.environ.update(AUA_FAIL_PER_CLIENT="trinta", AUA_FAIL_PER_KEY="-5", AUA_FAIL_GLOBAL="")
            l = authlimit.FailureLimiter(ip_header="", trusted_proxies="127.0.0.1")
            self.assertEqual((l.per_client, l.per_key, l.global_limit), (30, 30, 600))
        finally:
            for k, v in old.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
