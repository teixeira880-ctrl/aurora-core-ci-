"""Automated validation battery. Run on the machine where Aurora is installed:  .venv\\Scripts\\python.exe -m supervisor.validate [--engines]
Each result is PASS / FAIL / SKIP and says WHERE it ran (windows / portable). Without --engines nothing is started. With --engines the Aurora engines are
started through the supervisor, exercised with TEMPORARY client keys (revoked afterwards), then stopped again: the initial OFF state is restored.
No tunnel is ever created here."""
import json, os, shutil, subprocess, sys, tempfile, time, urllib.request, urllib.error
from pathlib import Path
ROOT = Path(os.environ.get("AUA_ROOT") or Path(__file__).resolve().parent.parent); sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "aurora_unified"))
NT = os.name == "nt"; PORT = int(os.environ.get("AUA_SV_PORT", "8090")); B = "http://127.0.0.1:%d" % PORT
R = []


def rec(name, ok, detail="", where="portable", skip=False): R.append({"name": name, "result": "SKIP" if skip else ("PASS" if ok else "FAIL"), "where": where, "detail": str(detail)[:200]}); print(("SKIP " if skip else "PASS " if ok else "FAIL ") + "[%s] %s %s" % (where, name, str(detail)[:120]), flush=True)


def http(method, url, headers=None, body=None, timeout=10):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e: return e.code, e.read().decode("utf-8", "replace")
    except Exception as e: return 0, repr(e)


def ports_open(): 
    import socket
    out = {}
    for n, p in (("core", 8000), ("gateway", 8001), ("worker", 8002), ("ollama", 11434)):
        try: socket.create_connection(("127.0.0.1", p), 0.4).close(); out[n] = True
        except OSError: out[n] = False
    return out


def base():
    from supervisor import secrets_store as s, procs
    st, _ = http("GET", B + "/health"); rec("supervisor responde em %s" % B, st == 200, st)
    if st != 200: return False
    st, body = http("GET", B + "/"); rec("dashboard servida (com os motores no estado atual)", st == 200 and "Aurora" in body, st)
    st, _ = http("GET", B + "/admin/api/control/status"); rec("controlo exige sessão administrativa (401)", st == 401, st)
    st, _ = http("GET", B + "/admin/api/session", headers={"X-Forwarded-For": "1.2.3.4", "CF-Connecting-IP": "1.2.3.4"}); rec("pedido com cabeçalhos de proxy/Cloudflare à administração -> 403", st == 403, st)
    st, _ = http("POST", B + "/local/action", headers={"X-Aurora-Local": "errado"}, body={"action": "status"}); rec("canal local rejeita token errado (403)", st == 403, st)
    bad = [l for l in procs.listeners(PORT) if l["addr"] not in procs.LOOP]; rec("dashboard só escuta em localhost", not bad, bad)
    # Credential Manager / secret store roundtrip with a throw-away name
    n = "selftest_%d" % int(time.time()); 
    try: s.set(n, "valor-de-teste"); ok = s.get(n) == "valor-de-teste"; s.delete(n); ok = ok and s.get(n) in (None, "")
    except Exception as e: ok = False; rec("Credential Manager: escrever/ler/apagar", False, e, "windows" if NT else "portable"); ok = None
    if ok is not None: rec("Credential Manager: escrever/ler/apagar", ok, "", "windows" if NT else "portable (backend de teste)")
    rec("credenciais internas presentes (core, worker, bandeja)", all(s.get(k) for k in ("core_key", "worker_token", "local_token")), "", "windows" if NT else "portable")
    kf = ROOT / "aurora_unified" / "data" / "keys.json"
    if kf.exists():
        ks = json.loads(kf.read_text(encoding="utf-8")); es = ks.get("keys", ks); es = list(es.values()) if isinstance(es, dict) else es
        act = [e.get("label") for e in es if isinstance(e, dict) and e.get("status", "active") == "active" and not e.get("revoked_at")]
        rec("nenhuma chave de cliente ativa (informativo após a revogação)", not act, "ativas: %s" % act, "windows" if NT else "portable")
    from supervisor import backups
    if NT:
        try: d = os.urandom(24); ok = backups._dpapi(backups._dpapi(d), False) == d
        except Exception as e: ok = False
        rec("DPAPI: proteger/desproteger", ok, "", "windows")
        q = subprocess.run(["schtasks", "/Query", "/TN", "Aurora Supervisor", "/FO", "LIST"], capture_output=True, text=True, creationflags=0x08000000); rec("tarefa agendada 'Aurora Supervisor' existe", q.returncode == 0 and "Aurora Supervisor" in q.stdout, "", "windows")
        rec("atalho AURORA no ambiente de trabalho", (Path(os.path.expanduser("~")) / "Desktop" / "AURORA.lnk").exists() or any(Path(p).exists() for p in [os.path.join(os.environ.get("OneDrive", ""), "Desktop", "AURORA.lnk")]), "", "windows")
        import psutil
        cmd = [(" ".join(p.info["cmdline"] or []), p.info["name"]) for p in psutil.process_iter(["cmdline", "name"])]
        alive = any("supervisor.tray" in c for c, _ in cmd); pw = [c[:90] for c, n in cmd if n.lower().startswith("pythonw")]; tl = ROOT / "aurora_unified" / "logs" / "tray.out"
        tail = (tl.read_text(encoding="utf-8", errors="replace")[-300:].replace("\n", " | ") if tl.exists() else "sem tray.out (processo nunca chegou a registar)")
        rec("ícone da bandeja em execução (supervisor.tray)", alive, "" if alive else "pythonw ativos: %s; tray.out: %s" % (pw, tail), "windows")
        rec("supervisor corre sem janela (pythonw)", any("supervisor.service" in c and n.lower().startswith("pythonw") for c, n in cmd), "", "windows")
    else:
        for nm in ("DPAPI: proteger/desproteger", "tarefa agendada", "atalho AURORA", "ícone da bandeja", "supervisor sem janela (pythonw)"): rec(nm, True, "só no Windows", "windows", skip=True)
    from supervisor.tray import Client
    r = Client(port=PORT).status(); rec("bandeja→supervisor: estado dos serviços", "components" in r, list(r)[:3], "windows" if NT else "portable")
    from supervisor.manager import Manager
    d = Manager().deps_report(); rec("ambientes Python e dependências", all(x["ok"] for x in d), [(x["component"], x["missing"]) for x in d if not x["ok"]], "windows" if NT else "portable")
    # key store in an ISOLATED temp dir (prefix, entropy, revoke, rollback-proof tombstone)
    tmp = tempfile.mkdtemp(); code = ("import os,sys,shutil,json;os.environ['AUA_DATA']=sys.argv[1];sys.path.insert(0,sys.argv[2]);import keystore as k;t,i=k.create(label='x');t2,i2=k.create(label='y');"
        "shutil.copy(sys.argv[1]+'/keys.json',sys.argv[1]+'/old.json');k.revoke(i);shutil.copy(sys.argv[1]+'/old.json',sys.argv[1]+'/keys.json');"
        "print(json.dumps({'prefix':t.startswith('chavedatuaaurora_'),'bits':(len(t)-17)*6,'revoked':k.lookup(t)[1]=='revoked','other':k.lookup(t2)[1] is None}))")
    p = subprocess.run([sys.executable, "-B", "-c", code, tmp, str(ROOT / "aurora_unified")], capture_output=True, text=True); shutil.rmtree(tmp, ignore_errors=True)
    try: j = json.loads(p.stdout.strip().splitlines()[-1]); rec("chaves: prefixo chavedatuaaurora_, ≥256 bits, revogação sobrevive a rollback", j["prefix"] and j["bits"] >= 256 and j["revoked"] and j["other"], j)
    except Exception: rec("chaves: prefixo/entropia/revogação", False, p.stderr[-150:])
    return True


def engines():
    from supervisor.tray import Client
    import psutil
    cli = Client(port=PORT); po = ports_open()
    if any(po.values()): rec("teste de motores: exige tudo desligado no início", False, po); return
    import keystore
    mem0 = psutil.virtual_memory().used; ids = []
    try:
        r = cli.call("aurora.start"); rec("Iniciar Aurora (supervisor)", "error" not in r, r.get("error") or "", "windows" if NT else "portable")
        t0 = time.time()
        while time.time() - t0 < 120 and not all(ports_open().values()): time.sleep(2)
        po = ports_open(); rec("portas de core, gateway, worker e ollama abertas", all(po.values()), po, "windows" if NT else "portable")
        ta, ia = keystore.create(label="validate-selftest-a", scopes=["chat", "calc"], rate_chat=60); tb, ib = keystore.create(label="validate-selftest-b", scopes=["calc"], rate_chat=60); ids += [ia, ib]
        time.sleep(2); g = "http://127.0.0.1:8001"; H = lambda t: {"Authorization": "Bearer " + t}
        rec("gateway: sem chave -> 401", http("GET", g + "/v1/models")[0] == 401); rec("gateway: chave válida -> 200", http("GET", g + "/v1/models", H(ta))[0] == 200)
        st, _ = http("POST", g + "/v1/chat/completions", H(tb), {"model": "aurora-fast", "messages": [{"role": "user", "content": "ola"}]}); rec("permissões: chave só com 'calc' não acede a chat (403)", st == 403, st)
        st, _ = http("GET", g + "/admin/api/session", H(ta)); rec("chave de cliente não acede a endpoints administrativos", st in (401, 403, 404), st)
        keystore.revoke(ia); time.sleep(1.5); rec("chave revogada deixa de autenticar", http("GET", g + "/v1/models", H(ta))[0] == 401); rec("isolamento: outra chave continua válida", http("GET", g + "/v1/models", H(tb))[0] == 200)
    finally:
        for i in ids:
            try: keystore.revoke(i)
            except Exception: pass
        r = cli.call("aurora.stop", confirm=True); rec("Desligar Aurora (supervisor)", "error" not in r, r.get("error") or "", "windows" if NT else "portable")
        time.sleep(3); po = ports_open(); rec("portas libertadas e estado inicial OFF reposto", not any(po.values()), po, "windows" if NT else "portable")
        orph = [p.info["pid"] for p in psutil.process_iter(["pid", "cmdline"]) if any(m in " ".join(p.info["cmdline"] or []) for m in ("server.main:app", "run_gateway.py", "aurora_unified\\worker.py", "aurora_unified/worker.py"))]
        rec("sem processos órfãos da Aurora", not orph, orph, "windows" if NT else "portable")
        rec("RAM: diferença após desligar (informativo, MiB)", True, int((psutil.virtual_memory().used - mem0) / 1048576), "windows" if NT else "portable")
        if shutil.which("nvidia-smi"):
            v = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.strip(); rec("VRAM em uso após desligar (informativo, MiB)", True, v, "windows" if NT else "portable")


def main(a):
    ok = base()
    if ok and "--engines" in a: engines()
    pend = ["reinício do Windows (persistência do arranque)", "ecrã bloqueado / browser fechado", "suspensão (modo servidor)", "Cloudflare real (nunca criado aqui)", "drenagem com pedidos reais em curso", "falhas induzidas (matar processos) no Windows"]
    for p in pend: rec(p, True, "teste manual pendente (ver CONTROL_CENTER.md)", "windows", skip=True)
    out = ROOT / "reports"; out.mkdir(exist_ok=True); f = out / ("validate-%s.json" % time.strftime("%Y%m%d-%H%M%S")); f.write_text(json.dumps({"platform": sys.platform, "results": R}, indent=1, ensure_ascii=False), encoding="utf-8")
    n = {k: sum(1 for x in R if x["result"] == k) for k in ("PASS", "FAIL", "SKIP")}; print("\nPASS %d · FAIL %d · SKIP %d · relatório %s" % (n["PASS"], n["FAIL"], n["SKIP"], f)); return 1 if n["FAIL"] else 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
