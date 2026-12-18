import ast
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rc_lending_lab import CATALOG, validate_state, validate_transition
from rc_project import GuestProject, ProjectRejected, ProjectStore
from repair_lending_project import StandardErrorEnvelope


def validate(state):
    if set(state) != {"count"} or type(state["count"]) is not int or not 0 <= state["count"] <= 8:
        raise ValueError("invalid inventory counter")


class ProjectTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "project.sqlite"

    def test_guest_imports_sibling_and_commit_survives_reopen(self):
        project = GuestProject({
            "policy": "def increment(count): return count + 1",
            "app": """from policy import increment
def handle(state, action):
    return {"status": 201, "state": {"count": increment(state['count'])}, "data": {}}
""",
        })
        store = ProjectStore(self.database, project, {"count": 0}, validate)
        self.assertEqual(store.apply(0, {}), (201, {"revision": 1, "data": {}}))
        reopened = ProjectStore(self.database, project, {"count": 0}, validate)
        self.assertEqual(reopened.snapshot(), {"revision": 1, "state": {"count": 1}})
        self.assertEqual(reopened.apply(0, {})[0], 409)

    def test_invalid_result_and_mutating_error_roll_back(self):
        for status, value in ((201, 9), (404, 1)):
            with self.subTest(status=status):
                source = f"def handle(state, action): return {{'status': {status}, 'state': {{'count': {value}}}, 'data': {{}}}}"
                db = self.database.with_name(f"state-{status}.sqlite")
                store = ProjectStore(db, GuestProject({"app": source}), {"count": 0}, validate)
                with self.assertRaises(ProjectRejected):
                    store.apply(0, {})
                self.assertEqual(store.snapshot(), {"revision": 0, "state": {"count": 0}})

    def test_project_identity_is_pinned_and_invalid_json_remains_uncommitted(self):
        project = GuestProject({"app": "def handle(state, action): print('unexpected stdout')"})
        store = ProjectStore(self.database, project, {"count": 0}, validate)
        with self.assertRaises(ProjectRejected):
            store.apply(0, {})
        self.assertEqual(store.snapshot()["revision"], 0)
        changed = GuestProject({"app": "def handle(state, action): return None"})
        with self.assertRaises(ValueError):
            ProjectStore(self.database, changed, {"count": 0}, validate)

    def test_application_cannot_write_unrelated_loan(self):
        source = """
def handle(state, action):
    state["loans"]["other"] = {"sku": "camera", "borrower": "test"}
    return {"status": 201, "state": state, "data": {}}
"""
        store = ProjectStore(self.database, GuestProject({"app": source}),
                             {"items": CATALOG, "loans": {}}, validate_state,
                             validate_transition=validate_transition)
        with self.assertRaises(ProjectRejected):
            store.apply(0, {"op": "checkout", "id": "requested", "sku": "camera", "borrower": "test"})
        self.assertEqual(store.snapshot()["state"]["loans"], {})

    def test_competing_database_connections_only_commit_once(self):
        source = "def handle(state, action): return {'status': 201, 'state': {'count': 1}, 'data': {}}"
        store = ProjectStore(self.database, GuestProject({"app": source}), {"count": 0}, validate)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: store.apply(0, {}), range(2)))
        self.assertEqual(sorted(status for status, _ in outcomes), [201, 409])
        self.assertEqual(store.snapshot()["revision"], 1)

    def test_error_envelope_adapter_preserves_valid_results(self):
        tree = ast.parse("""
def handle(state, action):
    if action.get("fail"):
        return {"status": 400, "state": state, "data": "invalid action"}
    return {"status": 200, "state": state, "data": {"ok": True}}
""")
        project = GuestProject({"app": ast.unparse(StandardErrorEnvelope().visit(tree))})
        error = project.run({"count": 0}, {"fail": True})
        self.assertEqual(error["data"], {"error": "invalid action"})
        success = project.run({"count": 0}, {"fail": False})
        self.assertEqual(success["data"], {"ok": True})
