import http.client
import json
import secrets
import tempfile
import threading
import unittest
from pathlib import Path

from rc575_contracts import Case
from rc576_memory import SkillStore
from rc58_api import LabServer, MAX_BODY
from rc59_research import Citation, Corpus


class LabAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.store = SkillStore(Path(directory.name) / "skills.sqlite")
        cls.identifier = cls.store.admit(
            "def total(values): return sum(values)", "total",
            [Case("sum", [2, 1], 3)], provenance="integration", verifier="api test",
        )
        cls.tokens = {scope: secrets.token_urlsafe(32) for scope in ("science", "memory", "research")}
        cls.corpus = Corpus({"fixture.txt": "Auditoria do catálogo com referências verificáveis."})
        cls.server = LabServer(0, cls.tokens, cls.store, cls.corpus)
        cls.addClassCleanup(cls.server.server_close)
        worker = threading.Thread(target=cls.server.serve_forever)
        worker.start()
        cls.addClassCleanup(worker.join)
        cls.addClassCleanup(cls.server.shutdown)

    def call(self, method, path, *, scope=None, body=None, headers=None):
        headers = {} if headers is None else dict(headers)
        if scope:
            headers["Authorization"] = f"Bearer {self.tokens[scope]}"
        if body is not None:
            headers["Content-Type"] = "application/json"
            if isinstance(body, dict):
                body = json.dumps(body)
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def test_exact_science_request(self):
        status, response = self.call(
            "POST", "/v1/science/interpolant", scope="science",
            body=dict(operation="derivative", nodes=[0, "1/2", 1],
                      values=[0, "1/4", 1], point="1/2", order=1),
        )
        self.assertEqual((status, response), (200, {"status": "exact_interpolant", "value": "1"}))

    def test_bounded_science_request_and_abstention(self):
        data = dict(operation="integral", nodes=[0, 1], values=[0, 1],
                    bounds=[0, 1], curvature=2, tolerance="1/4")
        status, response = self.call("POST", "/v1/science/bounded", scope="science", body=data)
        self.assertEqual((status, response["value"], response["absolute_error_bound"]), (200, "1/2", "1/6"))
        data["tolerance"] = "1/8"
        status, response = self.call("POST", "/v1/science/bounded", scope="science", body=data)
        self.assertEqual((status, response["status"]), (200, "abstained"))

    def test_memory_permissions_and_read_only_retrieval(self):
        path = f"/v1/skills/{self.identifier}"
        self.assertEqual(self.call("GET", path, scope="science")[0], 401)
        self.assertEqual(self.call("GET", path)[0], 401)
        status, response = self.call("GET", path, scope="memory")
        self.assertEqual((status, response["identifier"]), (200, self.identifier))
        self.assertEqual(self.call("POST", path, scope="memory", body={})[0], 404)

    def test_rejects_invalid_host_and_oversized_bodies(self):
        self.assertEqual(self.call("GET", "/v1/health", headers={"Host": "invalid.local"})[0], 400)
        status, _ = self.call("POST", "/v1/science/bounded", body=" " * (MAX_BODY + 1), scope="science")
        self.assertEqual(status, 413)

    def test_rejects_duplicate_fields(self):
        status, _ = self.call("POST", "/v1/science/bounded", scope="science",
                              body='{"operation":"integral","operation":"derivative"}')
        self.assertEqual(status, 400)

    def test_health(self):
        status, response = self.call("GET", "/v1/health")
        self.assertEqual((status, response["api_version"]), (200, "v1"))

    def test_scoped_research_with_verifiable_citation(self):
        path = "/v1/research/search"
        request = {"query": "catalogo verificaveis"}
        self.assertEqual(self.call("POST", path, scope="science", body=request)[0], 401)
        status, response = self.call("POST", path, scope="research", body=request)
        self.assertEqual((status, response["status"]), (200, "evidence"))
        self.assertTrue(self.corpus.verify(Citation(**response["evidence"][0])))

    def test_research_rejects_client_supplied_sources(self):
        status, _ = self.call("POST", "/v1/research/search", scope="research",
                              body={"query": "catálogo", "sources": ["another.txt"]})
        self.assertEqual(status, 400)
