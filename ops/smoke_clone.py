"""Verify four local services in disposable state without loading a model."""

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="aurora-smoke-") as work:
        root = Path(work)
        sockets = [socket.socket() for _ in range(5)]
        try:
            for listener in sockets:
                listener.bind(("127.0.0.1", 0))
            ports = dict(zip(("core", "gateway", "worker", "dashboard", "ollama"),
                             (listener.getsockname()[1] for listener in sockets)))
        finally:
            for listener in sockets:
                listener.close()

        data = root / "data"
        data.mkdir()
        (data / "supervisor.json").write_text(json.dumps({
            "ports": ports, "startup_mode": "manual", "runtime_mode": "local",
            "restart": {"auto_recover": False}, "ollama": {"start_if_missing": False},
            "tunnel": {"with_aurora": False, "auto_reconnect": False},
        }), encoding="utf-8")
        core_key, worker_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("AUA_", "AURORA_", "PYTHON"))}
        env.update(AUA_ROOT=str(ROOT), AUA_DATA=str(data), AUA_LOGS=str(root / "logs"),
                   AUA_SECRET_DIR=str(root / "secrets"), AUA_SECRET_BACKEND="testfile", AURORA_API_KEY=core_key,
                   AUA_CORE_KEY=core_key, AUA_WORKER_TOKEN=worker_token,
                   AUA_CORE_URL=f"http://127.0.0.1:{ports['core']}",
                   AUA_WORKER_URL=f"http://127.0.0.1:{ports['worker']}",
                   AUA_GATEWAY_PORT=str(ports["gateway"]), AUA_WORKER_PORT=str(ports["worker"]))
        scripts = {
            "core": ["-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(ports["core"])],
            "gateway": ["aurora_unified/run_gateway.py"],
            "worker": ["aurora_unified/worker.py"],
            # Use this process's temporary credential backend even on Windows.
            "dashboard": ["-c", "from supervisor import secrets_store; secrets_store.NT=False; "
                          "import uvicorn; uvicorn.run('supervisor.service:app', host='127.0.0.1', "
                          f"port={ports['dashboard']})"],
        }
        live = {"core": "/live", "gateway": "/health", "worker": "/health", "dashboard": "/health"}
        def authorization(scope):
            key = subprocess.check_output(
                [sys.executable, "-B", "-c",
                 "import sys; sys.path.insert(0,'aurora_unified'); import keystore; "
                 "print(keystore.create('smoke',scopes=sys.argv[1:])[0])", scope],
                env=env, cwd=ROOT, text=True, timeout=12).strip()
            return {"Authorization": f"Bearer {key}"}

        headers = authorization("calc")
        restricted = authorization("chat")
        processes = {}
        try:
            for name, command in scripts.items():
                with (root / f"{name}.log").open("wb") as stream:
                    processes[name] = subprocess.Popen([sys.executable, "-B", *command], cwd=ROOT, env=env,
                                                       stdin=subprocess.DEVNULL, stdout=stream, stderr=stream)
            with httpx.Client(timeout=3, trust_env=False) as client:
                def request(name, method, path, **kwargs):
                    return client.request(method, f"http://127.0.0.1:{ports[name]}{path}", **kwargs)

                deadline = time.monotonic() + 35
                ready = {}
                while len(ready) < len(live) and time.monotonic() < deadline:
                    for name, path in live.items():
                        if name in ready:
                            continue
                        if processes[name].poll() is not None:
                            raise RuntimeError(f"{name} exited with {processes[name].returncode}")
                        try:
                            if request(name, "GET", path, headers=headers if name == "gateway" else {}).status_code == 200:
                                ready[name] = 200
                        except httpx.RequestError:
                            pass
                    if len(ready) < len(live):
                        time.sleep(.2)
                if len(ready) != len(live):
                    raise RuntimeError(f"services timed out. Ready: {sorted(ready)}")
                probes = {
                    "dashboard_html": request("dashboard", "GET", "/").status_code,
                    "gateway_models_without_key": request("gateway", "GET", "/v1/models").status_code,
                    "gateway_models_with_ephemeral_key": request("gateway", "GET", "/v1/models", headers=headers).status_code,
                    "gateway_admin_route": request("gateway", "GET", "/admin/api/session", headers=headers).status_code,
                    "worker_run_without_token": request("worker", "POST", "/run", json={"op": "status"}).status_code,
                }
                # Exercise a published deterministic API contract with synthetic input.
                body = {"operation": "concrete_volume",
                        "inputs": {"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}}
                computed = request("gateway", "POST", "/v1/calculations", headers=headers, json=body)
                denied = request("gateway", "POST", "/v1/calculations", headers=restricted, json=body)
                volume = computed.json().get("result", {}).get("total_volume_m3")
                probes.update(calculation_with_scope=computed.status_code, calculation_without_scope=denied.status_code)
                expected = (200, 401, 200, 404, 401, 200, 403)
                print(json.dumps({"services": ready, "probes": probes, "concrete_volume_m3": volume,
                                  "model_inference": False}, indent=2))
                if tuple(probes.values()) != expected or volume != "46.224":
                    raise RuntimeError("unexpected HTTP status")
        finally:
            for process in processes.values():
                if process.poll() is None:
                    process.terminate()
            for process in processes.values():
                try:
                    process.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)


if __name__ == "__main__":
    main()
