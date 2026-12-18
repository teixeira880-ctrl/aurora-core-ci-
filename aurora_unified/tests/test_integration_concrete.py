"""Integration of PR #1 (F02 input validation) with PR #3 (written-dimensions reader) in orchestrator.s_concrete.
F02's adversarial inputs, rewritten as "a x b x c", must abstain where PR #1's reader would; plain inputs still compute.
SIMULATED core (core_client.call patched with the real formula); no model is called on the dimensions path."""
import asyncio, os, sys, tempfile, unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
_tmp = tempfile.TemporaryDirectory(); os.environ.setdefault("AUA_DATA", _tmp.name)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core_client, orchestrator as O  # noqa: E402


class FakeRun:
    def __init__(self): self.limits, self.principal, self.llm_calls = [], "t", 0
    async def step(self, name, engine, coro): return await coro
    async def llm_json(self, *a, **k): self.llm_calls += 1; return {}


async def fake_call(method, path, payload=None, principal="gw", timeout=None):
    a, t, e = (Decimal(payload[k]) for k in ("area_m2", "thickness_cm", "extra_percent"))
    base = a * t / 100
    return core_client.CoreResult(200, {"base_volume_m3": str(base), "total_volume_m3": str(base * (1 + e / 100)), "extra_percent": str(e)}, {})


def run(text, confirm=False):
    out, r = {}, FakeRun()
    with patch.object(core_client, "call", fake_call): asyncio.run(O.s_concrete(r, text, out, confirm))
    return out, r


class T(unittest.TestCase):
    def test_plain_dimensions_compute_without_the_model(self):
        out, r = run("Volume de betão de uma laje de 6 m x 4 m x 0,18 m")
        self.assertEqual(out["status"], "completed", out); self.assertEqual(Decimal(out["result"]["total_volume_m3"]), Decimal("4.32"))
        self.assertEqual(r.llm_calls, 0)
        out, _ = run("Calcula o volume de betão de uma sapata isolada de 1,80 m x 1,80 m x 0,50 m.")
        self.assertEqual(Decimal(out["result"]["total_volume_m3"]), Decimal("1.62"))

    def test_f02_cases_abstain_on_the_dimensions_path(self):
        for text, reason in (("Volume de betão de uma laje 1.240 m x 4 m x 0,18 m", "ambiguous_number"),
                             ("Volume de betão da laje e da sapata de 6 m x 4 m x 0,18 m", "ambiguous_element"),
                             ("Volume de betão de uma laje de 6 m x 4 m x 18 mm", "out_of_range")):
            out, _ = run(text)
            self.assertEqual(out["status"], "abstained", (text, out)); self.assertEqual(out["validation"]["reason"], reason, (text, out))
            self.assertNotIn("result", out)

    def test_out_of_range_can_be_confirmed(self):
        out, _ = run("Volume de betão de uma laje de 6 m x 4 m x 18 mm", confirm=True)
        self.assertEqual(out["status"], "completed", out); self.assertEqual(Decimal(out["result"]["total_volume_m3"]), Decimal("0.432"))

    def test_range_or_negative_never_computes(self):
        for text in ("Volume de betão de uma laje de 6 a 7 m x 4 m x 0,18 m", "Volume de betão de uma laje de -6 m x 4 m x 0,18 m"):
            out, _ = run(text); self.assertNotEqual(out.get("status"), "completed", (text, out))


if __name__ == "__main__": unittest.main()


class ReadfileScope(unittest.TestCase):
    """PR #1's rule (orchestrate grants no step scope) applied to PR #3's readfile step."""
    def test_readfile_needs_the_file_kinds_scope(self):
        import authz
        from errors import ApiError
        r = FakeRun(); r.policy = authz.Policy({"scopes": ["chat", "orchestrate"]})
        authz.Policy({"scopes": ["chat", "orchestrate"]}).require_step("readfile")        # the step itself is allowed ...
        for name in ("a.docx", "m.rvt"):
            with self.assertRaises(ApiError) as e: asyncio.run(O.s_readfile(r, name, b"PK\x03\x04" + b"0" * 40, "?", {}))
            self.assertEqual(e.exception.status, 403, name)                               # ... but not the file without its scope
