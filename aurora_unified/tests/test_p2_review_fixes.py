"""Genesis phase II: fixes for findings of the independent review of phase I (GEN-3 residual, D4).
Run: cd aurora_unified/tests && python -B -m unittest test_p2_review_fixes"""
import unittest
import p2_env  # noqa: F401
import keystore
from test_p2_f03_authz import Base


class CrashedRequestsCountAgainstTheQuota(Base):
    """Before: a request whose handler raised an unhandled exception skipped ledger.record, so it was free and unlogged."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.keys["rf_quota2"], _ = keystore.create("p2-rf-quota2", scopes=["chat"], rate_chat=1000, max_conc=8, daily_requests=2)

    def test_crashing_requests_are_counted(self):
        async def boom(*a, **k): raise RuntimeError("engine crashed")
        self.cc.call = boom
        body = {"model": "aurora-fast", "messages": [{"role": "user", "content": "olá"}]}
        sts = []
        for _ in range(3):
            try: st, _ = self.post("rf_quota2", "/v1/chat/completions", body)
            except RuntimeError: st = "raised"   # the test transport may re-raise the server error
            sts.append(st)
        self.assertEqual(sts[2], 429, sts)


class ExactLaneOverflow(unittest.TestCase):
    """Review D4: a program whose exact value overflows the decimal rendering (OverflowError) fell outside the caught
    exceptions -> 500 after the user message was stored. Now it falls back to the plain reply like any other bad program."""
    def test_overflow_falls_back_to_the_plain_reply(self):
        import asyncio, core_client, conversations, exactlane, exactmath
        with self.assertRaises(ArithmeticError): exactmath.to_text(exactmath.Fraction(2 ** 1080, 3))   # 2**1080 is within MAX_BITS
        class R:
            def __init__(self, txt): self.body = {"id": "x", "object": "chat.completion", "model": "m", "created": 0,
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": txt}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}; self.request_id = "r"
        replies = [R("```python\na = 2**60\nb = a*a*a*a*a*a*a*a*a*a*a*a*a*a*a*a*a*a\nanswer = b / 3\n```"), R("resposta normal")]
        async def core_chat(payload, principal, c): return replies.pop(0)
        hooks = {"core_chat": core_chat, "principal": lambda c: "gw:x"}
        c = {"rid": "rid", "key": {"id": "x", "scopes": ["chat"]}}
        conv = {"mode": "auto", "memory": False, "id": "conv_" + "0" * 20}
        path = [{"role": "user", "content": "quanto é 2 elevado a 4032 a dividir por 3?"}]
        model = "exact:aurora-pro"
        orig = conversations._context; conversations._context = lambda conv, path, x: ([{"role": "user", "content": path[-1]["content"]}], 0)
        try: content, meta, usage = asyncio.run(conversations._exact(c, conv, path, model, None, hooks))
        finally: conversations._context = orig
        self.assertEqual(content, "resposta normal"); self.assertIn("fallback", meta["exact"])
