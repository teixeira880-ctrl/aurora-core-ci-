"""POST /v1/aurora/code {code, timeout_s?, stdin?} (scope orchestrate) -> resultado da sandbox. Idempotente."""
import sys, pathlib
a = pathlib.Path(sys.argv[1]) / "app.py"; t = a.read_text(encoding="utf-8")
if "/v1/aurora/code" in t: print("app.py já tinha"); sys.exit(0)
m = '("POST", "/v1/aurora/run"): "orchestrate",'
if t.count(m) != 1: sys.exit("FALHA scopes")
t = t.replace(m, m + ' ("POST", "/v1/aurora/code"): "orchestrate",')
t = t.rstrip("\n") + '''


@app.post("/v1/aurora/code")
async def aurora_code(request: Request):
    """Corre Python 3 na sandbox (sem rede, sistema só de leitura, limites de tempo/memória). Devolve saída e ficheiros criados."""
    import asyncio, sandbox
    b = await _json(request)
    code = b.get("code")
    if not isinstance(code, str) or not code.strip(): raise ApiError(400, "invalid_request_error", "code is required")
    if len(code) > 200000: raise ApiError(413, "request_too_large", "code too large")
    if str(b.get("language") or "python").lower() not in ("python", "python3", "py"): raise ApiError(400, "unsupported_feature", "Only Python is supported")
    async with lane.worker.slot():
        r = await asyncio.to_thread(sandbox.correr, code, b.get("timeout_s") or 30, str(b.get("stdin") or "")[:100000])
    return {"object": "aurora.code", **r}
'''
a.write_text(t, encoding="utf-8"); print("app.py corrigido")
