import argparse
import json
import secrets
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from benchmark_lending import request
from rc575_contracts import Case
from rc576_memory import SkillStore
from rc59_research import Corpus
from rc_identity import IdentityStore
from rc_code_lab import CodeLab
from rc_conversation import Conversation
from rc_studio import WorkspaceStudioServer
from rc_workspace_backup import restore, snapshot


@contextmanager
def serve(identities, root):
    with WorkspaceStudioServer(0, identities, root, Corpus({"fixture.txt": "Workspace backup"})) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server, server.server_port
        finally:
            server.shutdown()
            worker.join()


def benchmark():
    token = secrets.token_urlsafe(32)
    checks = {}
    with tempfile.TemporaryDirectory() as working:
        folder = Path(working)
        original = folder / "original"
        restored = folder / "restored"
        restored.mkdir()
        identities = IdentityStore(folder / "identities.sqlite")
        identity = identities.add("operator", ["project", "memory", "chat", "agents", "science", "code"], token)
        with serve(identities, original) as (server, port):
            skills = SkillStore(server.workspace_file(identity.id, "skills.sqlite"))
            skill = skills.admit("def total(values): return sum(values)", "total",
                                 [Case("total", [2, 4], 6)], verifier="backup benchmark",
                                 provenance="generated verification fixture")
            status, state = request(port, "POST", "/v1/actions", token, dict(revision=0, action={
                "op": "checkout", "id": "test", "sku": "camera", "borrower": "operator",
            }))
            checks["original_committed"] = status == 201 and state["revision"] == 1
            conversation = Conversation(server.workspace_file(identity.id, "conversation.sqlite"))
            conversation.send("Recovery fixture", 0, lambda *_: "Saved turn", lambda: True)
            plan_status, planned = request(port, "POST", "/v1/agent/plans", token, {"plan": {
                "goal": "Calculate slope after recovery",
                "steps": [{"id": "test", "tool": "science_exact", "arguments": {
                    "operation": "derivative", "nodes": [0, 1], "values": [0, 3], "point": 0, "order": 1,
                }}],
            }})
            checks["original_plan_saved"] = plan_status == 200 and bool(planned.get("id"))
            code = CodeLab(server.workspace_file(identity.id, "code.sqlite"))
            with patch("rc_code_lab.generate", return_value="def total(values): return sum(values)"):
                draft = code.create("Sum the input.", "total",
                                    [{"label": "example", "input": [2, 4], "expected": 6}],
                                    lambda: True)
            backup = folder / "backup"
            manifest = snapshot(original, identity.id, backup)
        databases = {"lending.sqlite", "skills.sqlite", "conversation.sqlite", "plans.sqlite", "code.sqlite"}
        checks["scoped_manifest"] = set(manifest["databases"]) == databases
        checks["excludes_identity_credentials"] = {p.name for p in backup.iterdir()} == databases | {"workspace-backup.json"}
        restore(backup, restored, identity.id)
        with serve(identities, restored) as (_, port):
            status, state = request(port, "GET", "/v1/state", token)
            checks["restored_inventory"] = status == 200 and state["revision"] == 1 and (
                state["state"]["loans"] == {"test": {"sku": "camera", "borrower": "operator"}}
            )
            status, record = request(port, "GET", f"/v1/skills/{skill}", token)
            checks["restored_skill"] = status == 200 and record["identifier"] == skill
            status, history = request(port, "GET", "/v1/chat", token)
            checks["restored_conversation"] = status == 200 and history["revision"] == 1 and (
                history["turns"][0]["assistant"] == "Saved turn"
            )
            if checks["original_plan_saved"]:
                status, evidence = request(port, "POST", "/v1/agent/advance", token, {"id": planned["id"]})
                checks["restored_plan_executes"] = status == 200 and (
                    evidence["events"][-1]["kind"] == "completed"
                    and evidence["events"][-2]["detail"].get("value") == "3"
                )
            else:
                checks["restored_plan_executes"] = False
            code_status, recovered = request(port, "GET", "/v1/code/drafts/" + draft["id"], token)
            checks["restored_code_draft"] = code_status == 200 and (
                recovered["evidence"] == draft["evidence"] and recovered["source"] == draft["source"]
            )
            identities.revoke("operator")
            checks["revocation_survives_workspace_recovery"] = request(
                port, "GET", "/v1/state", token
            )[0] == 401
        try:
            restore(backup, restored, identity.id)
        except FileExistsError:
            checks["restore_does_not_replace_workspace"] = True
        else:
            checks["restore_does_not_replace_workspace"] = False
        corrupted = backup / "skills.sqlite"
        with corrupted.open("ab") as file:
            file.write(b"altered backup bytes")
        rejected = folder / "rejected"
        rejected.mkdir()
        try:
            restore(backup, rejected, identity.id)
        except ValueError:
            checks["corruption_rejected_before_publication"] = not (rejected / identity.id).exists()
        else:
            checks["corruption_rejected_before_publication"] = False
    return dict(passed=sum(checks.values()), total=len(checks), checks=checks)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    evidence = benchmark()
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(evidence, file, indent=2)
        file.write("\n")
    print(f"{evidence['passed']}/{evidence['total']}")
    return int(evidence["passed"] != evidence["total"])


if __name__ == "__main__":
    raise SystemExit(main())
