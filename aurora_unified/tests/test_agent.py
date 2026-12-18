"""Agent loop (agent.py): PLUMBING tests with a scripted fake model and fake tools. Authorisation uses the real authz.Policy.
These tests do not measure intelligence; no real model is called."""
import asyncio, json, sys, unittest
from pathlib import Path
import p2_env  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
from authz import Policy

FULL = Policy({"scopes": ["chat", "calc", "documents"]})


def script(*replies, tokens=10, delay=0):
    it = iter(replies); seen = []
    async def model_call(msgs, max_tokens):
        seen.append(msgs[:])
        if delay: await asyncio.sleep(delay)
        r = next(it)
        return (r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)), {"total_tokens": tokens}
    model_call.seen = seen
    return model_call


class Tools:
    def __init__(self, fail=False): self.calls, self.fail = [], fail
    async def __call__(self, op, params):
        self.calls.append((op, params))
        if self.fail: raise RuntimeError("engine failure")
        return {"op": op, "ok": True}


async def files_get(owner, file_id):
    return b"x,y\n1,2\n" if (owner, file_id) == ("ana", "f1") else None


def go(question, model, policy=FULL, owner="ana", tools=None, budget=None):
    tools = tools or Tools()
    r = asyncio.run(agent.run(question, policy=policy, owner=owner, model_call=model, tool_call=tools, files_get=files_get, budget=budget))
    return r, tools


class Loop(unittest.TestCase):
    def test_exact_tool_then_answer(self):
        m = script({"tool": "exact.eval", "args": {"program": "answer = 1/3 + 1/6"}}, {"answer": "É 0,5."})
        r, t = go("quanto é 1/3+1/6?", m)
        self.assertEqual(r["state"], "answered"); self.assertEqual(r["trace"][0]["status"], "ok")
        self.assertIn('"exact": "1/2"', m.seen[1][-1]["content"])        # the real result was fed back
        self.assertIn("exact.eval", agent.render(r)); self.assertEqual(t.calls, [])

    def test_excluded_and_unknown_tools_are_never_dispatched(self):
        for name in ("research.search", "code.run", "memory", "file.read", "status", "rm -rf"):
            r, t = go("x", script({"tool": name, "args": {}}, {"answer": "ok"}))
            self.assertEqual(r["trace"][0]["status"], "denied", name); self.assertEqual(t.calls, [], name)

    def test_dtu_engines_refused(self):
        r, t = go("x", script({"tool": "construction.calc", "args": {"engine": "canalizacao_dtu", "params": {}}}, {"answer": "ok"}))
        self.assertEqual(r["trace"][0]["status"], "error"); self.assertEqual(t.calls, [])
        r, t = go("x", script({"tool": "construction.calc", "args": {"engine": "pintura", "params": {"comprimento_m": 4}}}, {"answer": "ok"}))
        self.assertEqual(t.calls, [("construction.calc", {"engine": "pintura", "params": {"comprimento_m": 4}})])

    def test_parse_repair_then_fallback(self):
        r, _ = go("x", script("isto não é JSON", {"answer": "ok"}))
        self.assertEqual((r["state"], r["parse_failures"]), ("answered", 1))
        r, _ = go("x", script("nada", "outra vez nada"))
        self.assertEqual((r["state"], r["answer"]), ("fallback", None))

    def test_fenced_and_empty_think_accepted(self):
        self.assertEqual(agent.parse_action('<think>\n</think>\n```json\n{"answer": "a"}\n```'), {"answer": "a"})
        self.assertEqual(agent.parse_action('{"answer": 2.77}'), {"answer": "2.77"})
        self.assertEqual(agent.parse_action('{"answer": 3}'), {"answer": "3"})
        self.assertEqual(agent.parse_action('{"answer": 51/25}'), {"answer": "51/25"})
        self.assertEqual(agent.parse_action('754.851'), {"answer": "754.851"})
        self.assertEqual(agent.parse_action('{"tool": "exact.eval", "args": {"program": "1+1"}}}'), {"tool": "exact.eval", "args": {"program": "1+1"}})
        for bad in ('{"answer": ""}', '{"answer": true}', '{"answer": null}', '{"tool": "x"}', '[1]', '{"answer": "a", "tool": "x", "args": {}}', '{"answer": "a"} extra', '{"answer": "a"}} x', '12 horas'):
            self.assertIsNone(agent.parse_action(bad), bad)

    def test_repeated_call_stops(self):
        a = {"tool": "science.eval", "args": {"nodes": [0, 1], "values": [0, 1], "point": 0.5}}
        r, t = go("x", script(a, a))
        self.assertEqual(r["state"], "repeated_call"); self.assertEqual(len(t.calls), 1)

    def test_two_failures_stop(self):
        r, _ = go("x", script({"tool": "science.eval", "args": {"a": 1}}, {"tool": "science.eval", "args": {"a": 2}}), tools=Tools(fail=True))
        self.assertEqual(r["state"], "tool_failed"); self.assertIsNone(r["answer"])

    def test_budgets(self):
        steps = [{"tool": "exact.eval", "args": {"program": "answer = %d" % i}} for i in range(10)]
        r, _ = go("x", script(*steps), budget=agent.Budget(steps=3))
        self.assertEqual((r["state"], len(r["trace"])), ("budget_exhausted", 3))
        r, _ = go("x", script(*steps, tokens=400), budget=agent.Budget(tokens=1000))
        self.assertEqual(r["state"], "budget_exhausted"); self.assertLessEqual(len(r["trace"]), 3)
        r, _ = go("x", script({"answer": "tarde"}, delay=0.5), budget=agent.Budget(wall=0.1))
        self.assertEqual(r["state"], "budget_exhausted")


class Authorisation(unittest.TestCase):
    def test_no_scope_no_tools_no_model_call(self):
        m = script({"answer": "x"})
        r, _ = go("x", m, policy=Policy({"scopes": []}))
        self.assertEqual(r["state"], "denied"); self.assertEqual(m.seen, [])

    def test_chat_only_key_gets_only_exact(self):
        p = Policy({"scopes": ["chat"]})
        self.assertEqual(agent.allowed_tools(p), ["exact.eval"])
        r, t = go("x", script({"tool": "science.eval", "args": {"nodes": [1]}}, {"answer": "ok"}), policy=p)
        self.assertEqual(r["trace"][0]["status"], "denied"); self.assertEqual(t.calls, [])

    def test_engine_restricted_key(self):
        p = Policy({"scopes": ["chat", "calc", "documents"], "engines": ["calc"]})
        self.assertEqual(agent.allowed_tools(p), ["exact.eval", "construction.calc"])

    def test_other_account_file_is_not_found(self):
        r, t = go("x", script({"tool": "table.analyze", "args": {"file_id": "f1", "operation": "sum", "column": "y"}}, {"answer": "ok"}), owner="rui")
        self.assertEqual(r["trace"][0]["status"], "error"); self.assertEqual(t.calls, [])
        r, t = go("x", script({"tool": "table.analyze", "args": {"file_id": "f1", "operation": "sum", "column": "y"}}, {"answer": "ok"}), owner="ana")
        self.assertEqual(t.calls[0][0], "table.analyze"); self.assertEqual(t.calls[0][1]["data"], "eCx5CjEsMgo=")


class ExactTool(unittest.TestCase):
    def test_literal_backslash_n_is_a_line_break(self):
        import asyncio
        r = asyncio.run(agent._run_tool("exact.eval", {"program": "a = 2\\nanswer = a * 3"}, "o", None, None))
        self.assertEqual(r["value"], "6")


if __name__ == "__main__":
    unittest.main()
