"""Controlled inference, actual scientific tools, HTTP, identity and recovery."""
import copy
import http.client
import json
import secrets
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from rc_agent import PlanExecutor, Tool, validate
from rc_agent_local import tool_registry
from rc_identity import IdentityStore
from rc_multiagent import PROMPTS, propose_team
from rc59_research import Citation, Corpus
from rc_studio import WorkspaceStudioServer
from rc_workspace_backup import restore, snapshot

GOAL = "Search local documents for quantum fixture; calculate exact integral of x squared from 0 to 2 with nodes [0,1,2], values [0,1,4]."
SCOPES = {"agents", "research", "science"}
ASSIGN = {"assignments": [{"role": "researcher", "goal": "Find quantum fixture"},
                           {"role": "scientist", "goal": "Integrate samples from 0 to 2"}]}
RESEARCH = {"steps": [{"id": "task", "tool": "research_search", "arguments": {"query": "quantum fixture"}}]}
SCIENCE = {"steps": [{"id": "task", "tool": "science_exact", "arguments": {
    "operation": "integral", "nodes": [0, 1, 2], "values": [0, 1, 4], "bounds": [0, 2]}}]}


def encoded(*responses):
    return [json.dumps(item) for item in responses]


@contextmanager
def server(registry, root, corpus):
    with WorkspaceStudioServer(0, registry, root, corpus) as instance:
        worker = threading.Thread(target=instance.serve_forever)
        worker.start()
        try:
            yield instance.server_port
        finally:
            instance.shutdown()
            worker.join()


def call(port, method, path, token, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    try:
        connection.request(method, path, body=None if body is None else json.dumps(body), headers=headers)
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


class MultiagentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.corpus = Corpus({"fixture.txt": "A quantum fixture with verifiable evidence."})
        self.tools = tool_registry(self.corpus)

    def proposal(self):
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, SCIENCE)):
            return propose_team(GOAL, self.tools, SCOPES)

    def test_proposal_separate_calls_and_no_tool_execution(self):
        def forbidden(_):
            self.fail("tool executed before approval")
        tools = {key: Tool(tool.scope, forbidden) for key, tool in self.tools.items()}
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, SCIENCE)) as inference:
            plan = propose_team(GOAL, tools, SCOPES)
        self.assertEqual(inference.call_count, 3)
        for call_args in inference.call_args_list:
            self.assertLessEqual(call_args.args[1], 60)
        self.assertEqual([s["id"] for s in plan["steps"]], ["team_1_1", "team_2_1"])
        self.assertEqual([g["role"] for g in plan["delegations"]], ["researcher", "scientist"])
        self.assertEqual(plan["goal"], GOAL)
        self.assertEqual(plan["steps"][0]["arguments"], RESEARCH["steps"][0]["arguments"])

    def test_separate_capability_schemas(self):
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, SCIENCE)) as inference:
            propose_team(GOAL, self.tools, SCOPES)
        for index, permitted in [(1, {"research_search"}), (2, {"science_exact", "science_bounded"})]:
            schema = inference.call_args_list[index].args[0]["format"]
            variants = schema["properties"]["steps"]["items"]["anyOf"]
            self.assertEqual({v["properties"]["tool"]["enum"][0] for v in variants}, permitted)

    def test_scope_abstains_without_inference(self):
        with patch("rc_multiagent.request_text") as inference:
            self.assertIsNone(propose_team(GOAL, self.tools, {"agents", "science"}))
            inference.assert_not_called()

    def test_unavailable_or_duplicate_role_rejected(self):
        for roles in [("researcher", "librarian"), ("researcher", "researcher")]:
            response = {"assignments": [{"role": role, "goal": "test"} for role in roles]}
            with self.subTest(roles=roles), patch("rc_multiagent.request_text", side_effect=encoded(response)) as inference:
                with self.assertRaises(ValueError):
                    propose_team(GOAL, self.tools, SCOPES)
                self.assertEqual(inference.call_count, 1)

    def test_specialist_cannot_use_another_roles_tool(self):
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, SCIENCE)) as inference:
            with self.assertRaises(ValueError):
                propose_team(GOAL, self.tools, SCOPES)
            self.assertEqual(inference.call_count, 2)

    def test_abstention_does_not_save_partial_plan(self):
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, {"steps": []})):
            self.assertIsNone(propose_team(GOAL, self.tools, SCOPES))

    def test_diagnostics_name_abstaining_stage(self):
        single = {"assignments": [{"role": "scientist", "goal": "Integrate"}]}
        cases = [
            (encoded(single), SCOPES, {"stage": "coordinator", "assigned_roles": 1}),
            (encoded(ASSIGN, RESEARCH, {"steps": []}), SCOPES, {"stage": "specialist", "role": "scientist"}),
            ([], {"agents", "science"}, {"stage": "scope", "available_roles": ["scientist"]}),
        ]
        for responses, scopes, expected in cases:
            diagnostics = {}
            with self.subTest(expected=expected["stage"]), patch("rc_multiagent.request_text", side_effect=responses):
                self.assertIsNone(propose_team(GOAL, self.tools, scopes, diagnostics=diagnostics))
                self.assertEqual(diagnostics["abstention"], expected)

    def test_diagnostics_record_assignments_on_success(self):
        diagnostics = {}
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, SCIENCE)):
            self.assertIsNotNone(propose_team(GOAL, self.tools, SCOPES, diagnostics=diagnostics))
        self.assertEqual(diagnostics, {"assignments": ASSIGN["assignments"]})

    def test_candidate_prompts_replace_defaults(self):
        candidate = {"coordinator": "CANDIDATE COORDINATOR ", "specialist": "CANDIDATE SPECIALIST "}
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, SCIENCE)) as inference:
            propose_team(GOAL, self.tools, SCOPES, prompts=candidate)
        systems = [c.args[0]["system"] for c in inference.call_args_list]
        self.assertTrue(systems[0].startswith(candidate["coordinator"]))
        self.assertTrue(all(text.startswith(candidate["specialist"]) for text in systems[1:]))
        for invalid in [{"coordinator": "x"}, dict(candidate, specialist=""), dict(candidate, extra="x")]:
            with self.subTest(invalid=invalid), patch("rc_multiagent.request_text") as inference:
                with self.assertRaises(ValueError):
                    propose_team(GOAL, self.tools, SCOPES, prompts=invalid)
                inference.assert_not_called()

    def test_default_prompts_unchanged(self):
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, SCIENCE)) as inference:
            propose_team(GOAL, self.tools, SCOPES)
        self.assertTrue(inference.call_args_list[0].args[0]["system"].startswith(
            "You are a coordinator, not an executor."))
        self.assertTrue(PROMPTS["specialist"].startswith("You are a specialist."))

    def test_grounding_rejects_values_not_in_goal(self):
        invented = copy.deepcopy(SCIENCE)
        invented["steps"][0]["arguments"]["bounds"] = [0, 3]
        words = copy.deepcopy(RESEARCH)
        words["steps"][0]["arguments"]["query"] = "quantum fixture lagrange"
        text = copy.deepcopy(SCIENCE)
        text["steps"][0]["arguments"]["nodes"] = ["samples"]
        for research, science, detail in [(RESEARCH, invented, "bounds not stated in goal"),
                                          (words, SCIENCE, "search words not in goal"),
                                          (RESEARCH, text, "is not a number")]:
            diagnostics = {}
            with self.subTest(detail=detail), patch("rc_multiagent.request_text",
                                                    side_effect=encoded(ASSIGN, research, science)):
                self.assertIsNone(propose_team(GOAL, self.tools, SCOPES, diagnostics=diagnostics))
                self.assertEqual(diagnostics["abstention"]["stage"], "grounding")
                self.assertIn(detail, diagnostics["abstention"]["detail"])

    def test_grounding_accepts_equivalent_numbers(self):
        science = copy.deepcopy(SCIENCE)
        science["steps"][0]["arguments"].update(nodes=["0", "1.0", 2], bounds=[0, "4/2"])
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, science)):
            self.assertIsNotNone(propose_team(GOAL, self.tools, SCOPES))

    def test_duplicate_json_rejected(self):
        with patch("rc_multiagent.request_text", return_value='{"assignments":[],"assignments":[]}'):
            with self.assertRaises(ValueError):
                propose_team(GOAL, self.tools, SCOPES)

    def test_credential_revoked_during_inference(self):
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN)) as inference:
            with self.assertRaises(PermissionError):
                propose_team(GOAL, self.tools, SCOPES, permitted=iter([True, False]).__next__)
            self.assertEqual(inference.call_count, 1)

    def test_internal_dependency_renamed(self):
        science = copy.deepcopy(SCIENCE)
        science["steps"].append({"id": "second", "tool": "science_exact", "arguments": {
            "operation": "derivative", "nodes": [0,1,2], "values": [0,1,4], "order": 1,
            "point": {"from_step": "task", "field": "value"}}})
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, science)):
            plan = propose_team(GOAL, self.tools, SCOPES)
        self.assertEqual(plan["steps"][2]["arguments"]["point"], {"from_step": "team_2_1", "field": "value"})

    def test_budget_rejects_excess_steps(self):
        research = {"steps": [dict(RESEARCH["steps"][0], id=f"task_{i}") for i in range(8)]}
        with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, research, SCIENCE)):
            with self.assertRaises(ValueError):
                propose_team(GOAL, self.tools, SCOPES)

    def test_reject_invalid_delegation_metadata(self):
        original = self.proposal()
        for edit in (lambda p: p["delegations"][0].update(role="scientist"),
                     lambda p: p["delegations"][0]["steps"].append("team_2_1"),
                     lambda p: p["delegations"].reverse(),
                     lambda p: p["delegations"][0].update(role="shell")):
            plan = copy.deepcopy(original)
            edit(plan)
            with self.assertRaises(ValueError):
                validate(plan, self.tools)

    def test_real_tools_one_step_and_recovery(self):
        plan = self.proposal()
        executor = PlanExecutor(self.root / "plans.sqlite", self.tools)
        identifier = executor.submit("operator", plan, SCOPES)
        self.assertEqual(len(executor.inspect(identifier, "operator", SCOPES)["events"]), 1)
        first = executor.advance(identifier, "operator", SCOPES, max_steps=1)
        self.assertEqual([e["kind"] for e in first["events"]], ["created", "result"])
        self.assertTrue(self.corpus.verify(Citation(**first["events"][1]["detail"]["evidence"][0])))
        reopened = PlanExecutor(self.root / "plans.sqlite", self.tools)
        with self.assertRaises(PermissionError):
            reopened.advance(identifier, "operator", {"agents", "science"})
        completed = reopened.advance(identifier, "operator", SCOPES, max_steps=1)
        self.assertEqual(completed["events"][-1]["kind"], "completed")
        self.assertEqual(completed["events"][-2]["detail"]["value"], "8/3")
        self.assertEqual(completed["plan"], plan)
        self.assertEqual(reopened.advance(identifier, "operator", SCOPES), completed)

    def test_librarian_missing_skill_stops_team(self):
        from rc576_memory import SkillStore
        tools = tool_registry(self.corpus, SkillStore(self.root / "skills.sqlite"))
        scopes = SCOPES | {"memory"}
        assignments = {"assignments": [{"role": "librarian", "goal": "Find specified skill"},
                                        {"role": "researcher", "goal": "Find fixture"}]}
        memory = {"steps": [{"id": "task", "tool": "skill_read", "arguments": {"id": "a" * 64}}]}
        with patch("rc_multiagent.request_text", side_effect=encoded(assignments, memory, RESEARCH)):
            plan = propose_team("Find skill " + "a" * 64 + " and quantum fixture", tools, scopes)
        executor = PlanExecutor(self.root / "plans.sqlite", tools)
        identifier = executor.submit("operator", plan, scopes)
        result = executor.advance(identifier, "operator", scopes)
        self.assertEqual([e["kind"] for e in result["events"]], ["created", "stopped"])
        self.assertEqual(result["events"][-1]["detail"]["status"], "not_found")

    def test_http_revocation_during_team_proposal(self):
        registry = IdentityStore(self.root / "identities.sqlite")
        token = secrets.token_urlsafe(32)
        identity = registry.add("operator", SCOPES, token)
        workspace = self.root / "workspace"

        def revoke(*_):
            registry.revoke("operator")
            return json.dumps(ASSIGN)

        with server(registry, workspace, self.corpus) as port:
            with patch("rc_multiagent.request_text", side_effect=revoke) as inference:
                self.assertEqual(call(port, "POST", "/v1/agent/team-proposals", token, {"goal": GOAL})[0], 401)
                self.assertEqual(inference.call_count, 1)
            self.assertFalse((workspace / identity.id / "plans.sqlite").exists())

    def test_http_isolation_backup_and_resume(self):
        registry = IdentityStore(self.root / "identities.sqlite")
        token, other, restricted = (secrets.token_urlsafe(32) for _ in range(3))
        identity = registry.add("operator", SCOPES, token)
        registry.add("other", SCOPES, other)
        registry.add("restricted", {"science"}, restricted)
        workspace = self.root / "original"
        with server(registry, workspace, self.corpus) as port:
            with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, SCIENCE)) as inference:
                self.assertEqual(call(port, "POST", "/v1/agent/team-proposals", restricted, {"goal": GOAL})[0], 403)
                inference.assert_not_called()
                status, proposal = call(port, "POST", "/v1/agent/team-proposals", token, {"goal": GOAL})
                self.assertEqual(status, 200)
                self.assertEqual(inference.call_count, 3)
            self.assertFalse((workspace / identity.id / "plans.sqlite").exists())
            status, saved = call(port, "POST", "/v1/agent/plans", token, {"plan": proposal["plan"]})
            self.assertEqual(status, 200)
            identifier = saved["id"]
            self.assertEqual(call(port, "GET", "/v1/agent/plans/" + identifier, other)[0], 404)
            status, partial = call(port, "POST", "/v1/agent/advance", token, {"id": identifier})
            self.assertEqual((status, len(partial["events"])), (200, 2))
        backup = self.root / "backup"
        snapshot(workspace, identity.id, backup)
        recovered = self.root / "recovered"
        recovered.mkdir()
        restore(backup, recovered, identity.id)
        with server(registry, recovered, self.corpus) as port:
            status, completed = call(port, "POST", "/v1/agent/advance", token, {"id": identifier})
            self.assertEqual(status, 200)
            self.assertEqual(completed["plan"], proposal["plan"])
            self.assertEqual(completed["events"][-1]["kind"], "completed")
            self.assertEqual(completed["events"][-2]["detail"]["value"], "8/3")
            registry.revoke("operator")
            self.assertEqual(call(port, "GET", "/v1/agent/plans/" + identifier, token)[0], 401)


class StatedBounds(unittest.TestCase):
    def _plan(self, bounds):
        return {"steps": [{"id": "s", "tool": "science_exact", "arguments": {"operation": "integral",
                "nodes": [0, 1, 2], "values": [0, 1, 4], "bounds": bounds}}]}

    def test_bounds_must_be_stated_as_bounds(self):
        import rc_multiagent as m
        goal = "integrate exactly the interpolant with nodes [0,1,2] and values [0,1,4]."
        self.assertIn("bounds not stated", m.ungrounded(self._plan([0, 1]), goal))

    def test_stated_bounds_in_several_languages(self):
        import rc_multiagent as m
        for goal, bounds in (("integral entre 0 e 2 com nós [0,1,2] e valores [0,1,4]", [0, 2]),
                             ("integrate from 0 to 2 nodes [0,1,2] values [0,1,4]", [0, 2]),
                             ("l'intégrale de 0 à 2, nœuds [0,1,2], valeurs [0,1,4]", [0, 2]),
                             ("integral de 0 a 1/2, nós [0,1,2], valores [0,1,4]", ["0", "1/2"])):
            self.assertIsNone(m.ungrounded(self._plan(bounds), goal), goal)


if __name__ == "__main__":
    unittest.main()
