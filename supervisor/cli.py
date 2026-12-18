"""Small helper used by the installer (no secret is ever printed): init-secrets | purge-secrets | check-deps | status."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from supervisor import secrets_store as s

NAMES = ("core_key", "worker_token", "local_token")


def main(a):
    c = a[0] if a else ""
    if c == "init-secrets":
        made = []
        for n in NAMES:
            if not s.get(n): s.ensure(n, 32); made.append(n)
        print(json.dumps({"created": made, "present": [n for n in NAMES if s.get(n)]})); return 0
    if c == "purge-secrets":
        for n in (*NAMES, "cloudflare_tunnel_token"): s.delete(n)
        print(json.dumps({"purged": True})); return 0
    if c == "check-deps":
        miss = []
        for m in ("fastapi", "uvicorn", "httpx", "psutil"):
            try: __import__(m)
            except ImportError: miss.append(m)
        print(json.dumps({"missing": miss})); return 1 if miss else 0
    if c == "deps":
        from supervisor.manager import Manager
        r = Manager().deps_report(); print(json.dumps(r)); return 0 if all(x["ok"] for x in r) else 1
    if c == "status":
        print(json.dumps({"secrets": {n: bool(s.get(n)) for n in NAMES}})); return 0
    if c in ("legacy-report", "legacy-shutdown"):
        from supervisor.tray import Client
        r = Client().call("legacy.report") if c == "legacy-report" else Client().call("legacy.shutdown", confirm=True, ollama="--ollama" in a)
        print(json.dumps(r, indent=1, ensure_ascii=False, default=str)); return 1 if "error" in r else 0
    print("uso: cli.py init-secrets|purge-secrets|check-deps|deps|status|legacy-report|legacy-shutdown [--ollama]"); return 2


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
