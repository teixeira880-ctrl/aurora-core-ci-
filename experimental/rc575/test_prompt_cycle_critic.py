"""Controlled inference: checks the Critic's own logic, not the model."""
import copy
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import prompt_cycle_critic as critic
from rc59_research import Corpus

CASES, CORPUS, HASHES = critic.load_cases(critic.CASES, None)
BY_GOAL = {case["goal"]: case for case in CASES}


def oracle(mutate=None):
    """Fake model that answers each case as expected (optionally mutated)."""
    def respond(payload, _timeout):
        if "assignments" in payload["format"]["properties"]:
            case = BY_GOAL[payload["prompt"]]
            if case["expect"]["decision"] == "abstain":
                return json.dumps({"assignments": []})
            return json.dumps({"assignments": [{"role": "researcher", "goal": "search"},
                                               {"role": "scientist", "goal": "calculate"}]})
        data = json.loads(payload["prompt"])
        expect = copy.deepcopy(BY_GOAL[data["original_goal"]]["expect"])
        if mutate:
            mutate(expect)
        if data["assignment"] == "search":
            step = {"id": "find", "tool": "research_search", "arguments": {"query": expect["query"]}}
        else:
            step = {"id": "calc", "tool": "science_exact", "arguments": expect["args"]}
        return json.dumps({"steps": [step]})
    return respond


class CriticTests(unittest.TestCase):
    def test_cases_are_balanced_and_split(self):
        types = {(c["split"], c["type"]) for c in CASES}
        for split in ("train", "validation"):
            for kind in critic.TYPES:
                self.assertIn((split, kind), types)
        team = sum(c["expect"]["decision"] == "team" for c in CASES)
        self.assertLess(team / len(CASES), 0.5)  # abstaining everywhere cannot pass most cases

    def test_every_team_query_has_evidence(self):
        corpus = Corpus(CORPUS)
        for case in CASES:
            if case["type"] == "team":
                with self.subTest(case=case["id"]):
                    self.assertEqual(corpus.search(case["expect"]["query"])["status"], "evidence")

    def test_perfect_answers_pass_every_case(self):
        with patch("rc_multiagent.request_text", side_effect=oracle()):
            results = critic.run(CASES, CORPUS, critic.PROMPTS, {"train", "validation"})
        self.assertEqual([r["id"] for r in results if not r["passed"]], [])

    def test_always_abstain_fails_team_cases_only(self):
        with patch("rc_multiagent.request_text", return_value='{"assignments": []}'):
            results = critic.run(CASES, CORPUS, critic.PROMPTS, {"train"})
        summary = critic.summarize(results)["train"]
        self.assertEqual(summary["team"][0], 0)
        self.assertEqual(summary["single"][0], summary["single"][1])
        self.assertTrue(all(r["diagnostics"]["abstention"]["stage"] == "coordinator"
                            for r in results))

    def test_changed_parameter_fails_args_and_value(self):
        def mutate(expect):
            expect["args"]["nodes"] = [n + 1 if type(n) is int else n for n in expect["args"]["nodes"]]
        with patch("rc_multiagent.request_text", side_effect=oracle(mutate)):
            results = critic.run([c for c in CASES if c["id"] == "team_pt_integral_1"],
                                 CORPUS, critic.PROMPTS, {"train"})
        # Shifted nodes are not in the goal, so the grounding guard abstains.
        self.assertFalse(results[0]["passed"])
        self.assertEqual(results[0]["diagnostics"]["abstention"]["stage"], "grounding")

    def report(self, passed, prompts=None, reserved=True):
        results = [{"id": "a", "split": "train", "type": "team", "passed": passed[0]},
                   {"id": "b", "split": "train", "type": "single", "passed": passed[1]}]
        if reserved:
            results.append({"id": "r", "split": "reserved", "type": "team", "passed": passed[2]})
        return {"results": results, "case_hashes": HASHES,
                "prompts": prompts or dict(critic.PROMPTS)}

    def test_promotion_rule(self):
        base = self.report([False, True, True])
        self.assertTrue(critic.compare(self.report([True, True, True]), base)["eligible_for_owner_approval"])
        worse = critic.compare(self.report([True, False, True]), base)
        self.assertEqual((worse["eligible_for_owner_approval"], worse["worse"]), (False, ["single"]))
        lost = critic.compare(self.report([True, True, False]), base)
        self.assertEqual(lost["lost_reserved"], ["r"])
        self.assertFalse(critic.compare(base, base)["eligible_for_owner_approval"])
        grown = dict(critic.PROMPTS, coordinator=critic.PROMPTS["coordinator"] * 2)
        self.assertEqual(critic.compare(self.report([True, True, True], grown), base)["too_long"],
                         ["coordinator"])
        trimmed = dict(critic.PROMPTS, coordinator=critic.PROMPTS["coordinator"][:-20])
        self.assertTrue(critic.compare(self.report([False, True, True], trimmed), base)
                        ["eligible_for_owner_approval"])

    def test_architect_feed_hides_validation_and_reserved(self):
        with patch("rc_multiagent.request_text", return_value='{"assignments": []}'):
            results = critic.run(CASES, CORPUS, critic.PROMPTS, {"train", "validation"})
        report = {"prompts": dict(critic.PROMPTS), "summary": critic.summarize(results), "results": results}
        feed = critic.architect_feed(report)
        self.assertTrue(feed["train_failures"])
        self.assertTrue(all(f["id"] in {c["id"] for c in CASES if c["split"] == "train"}
                            for f in feed["train_failures"]))
        self.assertNotIn("validation", json.dumps(feed["train_failures"]))
        self.assertNotIn("results", feed)


    def test_vllm_adapter_sends_schema_and_returns_text(self):
        seen = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                seen["path"] = self.path
                seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                reply = {"choices": [{"finish_reason": seen.get("finish", "stop"),
                                      "message": {"content": '{"assignments": []}'}}]}
                data = json.dumps(reply).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), thread.join(), server.server_close()))
        endpoint = f"http://127.0.0.1:{server.server_port}/v1"
        send = critic.vllm_request_text(endpoint, "aurora-model")
        schema = {"type": "object"}
        text = send({"model": "ignored", "system": "S", "prompt": "P", "format": schema,
                     "options": {"temperature": 0, "num_predict": 64}}, 5)
        self.assertEqual(text, '{"assignments": []}')
        self.assertEqual(seen["path"], "/v1/chat/completions")
        body = seen["body"]
        self.assertEqual((body["model"], body["temperature"], body["max_tokens"]), ("aurora-model", 0, 64))
        self.assertEqual(body["messages"], [{"role": "system", "content": "S"}, {"role": "user", "content": "P"}])
        self.assertEqual(body["response_format"]["json_schema"]["schema"], schema)
        seen["finish"] = "length"
        with self.assertRaises(ValueError):
            send({"system": "S", "prompt": "P"}, 5)


if __name__ == "__main__":
    unittest.main()
