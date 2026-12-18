import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from rc59_research import Citation, Corpus
from rc_agent import PlanExecutor, Tool
from rc_agent_local import tool_registry
from rc_agent_planner import propose


def step(identifier, tool, **arguments):
    return {"id": identifier, "tool": tool, "arguments": arguments}


def plan(*steps):
    return {"goal": "Check a benign local calculation", "steps": list(steps)}


class AgentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "plans.sqlite"

    def test_resume_real_research_and_science_with_dependency(self):
        corpus = Corpus({"fixture.txt": "Auditoria técnica da integração racional."})
        tools = tool_registry(corpus)
        scopes = {"research", "science"}
        first = PlanExecutor(self.path, tools)
        identifier = first.submit("operator", plan(
            step("evidence", "research_search", query="auditoria integracao"),
            step("area", "science_exact", operation="integral", nodes=[0, 2],
                 values=[0, 2], bounds=[0, 2]),
            step("slope", "science_exact", operation="derivative", nodes=[0, 1, 2],
                 values=[0, 1, 4], order=1, point={"from_step": "area", "field": "value"}),
        ), scopes)
        partial = first.advance(identifier, "operator", scopes, max_steps=1)
        self.assertEqual([event["kind"] for event in partial["events"]], ["created", "result"])
        second = PlanExecutor(self.path, tools)
        complete = second.advance(identifier, "operator", scopes)
        events = complete["events"]
        self.assertEqual([event["kind"] for event in events],
                         ["created", "result", "result", "result", "completed"])
        citation = Citation(**events[1]["detail"]["evidence"][0])
        self.assertTrue(corpus.verify(citation))
        self.assertEqual(events[3]["detail"]["value"], "4")
        self.assertEqual(second.advance(identifier, "operator", scopes), complete)

    def test_scope_and_owner_checked_before_tools(self):
        executor = PlanExecutor(self.path, tool_registry())
        definition = plan(step("one", "science_exact"))
        with self.assertRaises(PermissionError):
            executor.submit("operator", definition, set())
        identifier = executor.submit("operator", definition, {"science"})
        with self.assertRaises(KeyError):
            executor.advance(identifier, "other", {"science"})
        with self.assertRaises(PermissionError):
            executor.advance(identifier, "operator", set())
        self.assertEqual(len(executor.inspect(identifier, "operator", {"science"})["events"]), 1)

    def test_rejects_forward_refs_unknown_tools_and_oversized_plans(self):
        executor = PlanExecutor(self.path, tool_registry())
        for definition in (
            plan(step("one", "shell")),
            plan(step("one", "science_exact", point={"from_step": "later", "field": "value"})),
            plan(step("one", "science_exact", huge="x" * 17_000)),
        ):
            with self.subTest(definition=definition["steps"][0]["tool"]), self.assertRaises(ValueError):
                executor.submit("operator", definition, {"science"})

    def test_retry_budget_persists_through_restart(self):
        def unavailable(_):
            raise OSError("transient backend failure")

        tools = {"fetch": Tool("read", unavailable)}
        executor = PlanExecutor(self.path, tools)
        identifier = executor.submit("operator", plan(step("one", "fetch")), {"read"})
        result = executor.advance(identifier, "operator", {"read"})
        self.assertEqual(result["events"][-1]["kind"], "retryable_error")
        result = PlanExecutor(self.path, tools).advance(identifier, "operator", {"read"})
        self.assertEqual(result["events"][-1]["detail"]["reason"], "retry_budget_exhausted")

    def test_interruption_rolls_back_step_and_resumes(self):
        def interrupted(_):
            raise KeyboardInterrupt

        first = PlanExecutor(self.path, {"fetch": Tool("read", interrupted)})
        identifier = first.submit("operator", plan(step("one", "fetch")), {"read"})
        with self.assertRaises(KeyboardInterrupt):
            first.advance(identifier, "operator", {"read"})
        second = PlanExecutor(self.path, {"fetch": Tool("read", lambda _: {"value": 2})})
        events = second.advance(identifier, "operator", {"read"})["events"]
        self.assertEqual([event["kind"] for event in events], ["created", "result", "completed"])

    def test_concurrent_recovery_does_not_duplicate_committed_read(self):
        calls = []
        tool = Tool("read", lambda _: {"counter": calls.append(1) or len(calls)})
        executor = PlanExecutor(self.path, {"fetch": tool})
        identifier = executor.submit("operator", plan(step("one", "fetch")), {"read"})
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: executor.advance(identifier, "operator", {"read"}),
                                     range(2)))
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(calls, [1])

    def test_abstention_stops_following_steps(self):
        executor = PlanExecutor(self.path, tool_registry(Corpus({"source.txt": "known terms"})))
        scopes = {"research", "science"}
        identifier = executor.submit("operator", plan(
            step("evidence", "research_search", query="missing claim"),
            step("later", "science_exact"),
        ), scopes)
        events = executor.advance(identifier, "operator", scopes)["events"]
        self.assertEqual([event["kind"] for event in events], ["created", "stopped"])
        self.assertEqual(events[-1]["detail"]["status"], "abstained")

    def test_planner_cannot_propose_tool_outside_authorized_catalog(self):
        tools = tool_registry(Corpus({"source.txt": "project documentation"}))
        response = {"steps": [step("one", "research_search", query="project")]}
        with patch("rc_agent_planner.request_json", return_value=response) as inference:
            with self.assertRaises(ValueError):
                propose("Calculate", tools, {"science"})
        schema = inference.call_args.args[0]["format"]
        variants = schema["properties"]["steps"]["items"]["anyOf"]
        available = [variant["properties"]["tool"]["enum"][0] for variant in variants]
        self.assertNotIn("research_search", available)

    def test_planner_abstains_without_execution(self):
        tools = tool_registry()
        with patch("rc_agent_planner.request_json", return_value={"steps": []}):
            self.assertIsNone(propose("Build a local schedule", tools, {"science"}))
