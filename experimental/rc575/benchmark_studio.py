import argparse
import json
import secrets
import subprocess
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from rc575_contracts import Case
from rc576_memory import SkillStore
from rc59_research import load_corpus
from rc_lending_lab import open_store
from rc_identity import IdentityStore
from rc_studio import ROOT, StudioServer, WorkspaceStudioServer


def benchmark(playwright, browser, images, *, identity=False, operators=False):
    images.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as working:
        folder = Path(working)
        tokens = {mode: secrets.token_urlsafe(32)
                  for mode in ("project", "memory", "science", "research")}
        corpus = load_corpus([ROOT / "AURORA_MASTER_ROADMAP.md"])
        profiles = None
        if identity:
            identities = IdentityStore(folder / "identities.sqlite")
            profiles = {name: secrets.token_urlsafe(32) for name in ("alice", "bob")}
            alice = identities.add("alice", {"project", "memory", "science", "research", "chat", "agents", "code"}, profiles["alice"])
            identities.add("bob", {"project", "memory"}, profiles["bob"])
            studio = WorkspaceStudioServer(0, identities, folder / "workspaces", corpus)
            memory = SkillStore(studio.workspace_file(alice.id, "skills.sqlite"))
        else:
            memory = SkillStore(folder / "skills.sqlite")
            lending = open_store(ROOT / "learning/evaluations/lending_reviewed", folder / "lending.sqlite")
            studio = StudioServer(0, tokens, memory, corpus, lending)
        with studio as server:
            identifier = memory.admit(
                "def total(values): return sum(values)", "total", [Case("total", [7, 3], 10)],
                verifier="studio browser integration", provenance="browser benchmark fixture",
            )
            serving = threading.Thread(target=server.serve_forever)
            serving.start()
            try:
                payload = {"tokens": tokens, "profiles": profiles, "operators": operators, "skill": identifier, "playwright": str(playwright.resolve()),
                           "browser": str(browser.resolve()), "images": str(images.resolve()),
                           "url": f"http://127.0.0.1:{server.server_port}"}
                result = subprocess.run(
                    ["node", str(ROOT / "studio/browser_check.cjs")],
                    input=json.dumps(payload).encode(), capture_output=True, timeout=70,
                )
                if result.returncode:
                    raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
                return json.loads(result.stdout)
            finally:
                server.shutdown()
                serving.join()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("playwright", type=Path)
    parser.add_argument("browser", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--identity", action="store_true")
    parser.add_argument("--operators", action="store_true")
    args = parser.parse_args()
    if args.operators:
        plan = {"goal": "Calculate slope", "steps": [
            {"id": "step_one", "tool": "science_exact", "arguments": {
                "operation": "derivative", "nodes": [0, 1], "values": [0, 2], "point": 0, "order": 1,
            }}
        ]}
        with (patch("rc_studio_tools.local_answer", return_value="Resposta de ensaio"),
              patch("rc_studio_tools.propose", return_value=plan),
              patch("rc_code_lab.generate", side_effect=[
                  "def total(values): return 0", "def total(values): return sum(values)",
              ])):
            report = benchmark(args.playwright, args.browser, args.images, identity=True, operators=True)
        report["inference"] = "mocked local answer and plan; real HTTP, tool execution, storage and browser"
    else:
        report = benchmark(args.playwright, args.browser, args.images, identity=args.identity)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{len(report['checks'])} browser checks passed")


if __name__ == "__main__":
    main()
