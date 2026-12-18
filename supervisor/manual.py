"""Guided checks for the six tests that need a person at the machine.  python -m supervisor.manual <test> <pre|post> [--yes] [--key-env VAR]
Tests: reboot | lock | sleep | cloudflare | drain | failures.  Results go to reports\\manual-<test>.json.  Nothing here creates a key or a tunnel; `drain`, `failures` stop/kill Aurora processes (they need --yes) and use a key YOU created in the dashboard, read from an environment variable (never stored)."""
import json, os, socket, subprocess, sys, threading, time, urllib.request, urllib.error
from pathlib import Path
ROOT = Path(os.environ.get("AUA_ROOT") or Path(__file__).resolve().parent.parent); sys.path.insert(0, str(ROOT))
import psutil
from supervisor.tray import Client
PORT = int(os.environ.get("AUA_SV_PORT", "8090")); DATA = Path(os.environ.get("AUA_DATA") or ROOT / "aurora_unified" / "data")
OUT = ROOT / "reports"; OUT.mkdir(exist_ok=True); R = []; NT = os.name == "nt"


def rec(n, ok, d=""): R.append({"name": n, "ok": bool(ok), "detail": str(d)[:240]}); print(("PASS " if ok else "FAIL ") + n, str(d)[:160], flush=True)
def snap_file(t): return OUT / ("manual-%s.state.json" % t)
def listener(port):
    for c in psutil.net_connections("tcp"):
        if c.status == "LISTEN" and c.laddr.port == port and c.pid: 
            try: p = psutil.Process(c.pid); return {"pid": p.pid, "created": p.create_time()}
            except psutil.Error: pass
    return None
def states(): r = Client(port=PORT).status(); return {x["id"]: x["state"] for x in r.get("components", [])}, r
def health():
    try: return urllib.request.urlopen("http://127.0.0.1:%d/health" % PORT, timeout=3).status == 200
    except Exception: return False
def cfg():
    try: return json.loads((DATA / "supervisor.json").read_text(encoding="utf-8-sig"))
    except Exception: return {}
_P = {"ollama": 11434, "worker": 8002, "core": 8000, "gateway": 8001, **{k: v for k, v in (cfg().get("ports") or {}).items() if k != "dashboard"}}
PORTS = _P
def wait(f, s=90):
    t = time.time()
    while time.time() - t < s:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(2)
    return False
def http(method, url, key=None, body=None, timeout=30):
    h = {"Content-Type": "application/json"}; 
    if key: h["Authorization"] = "Bearer " + key
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode() if body else None, method=method, headers=h), timeout=timeout) as r: return r.status, r.read()[:200]
    except urllib.error.HTTPError as e: return e.code, e.read()[:200]
    except Exception as e: return 0, repr(e).encode()


def reboot(ph, a):
    f = snap_file("reboot")
    if ph == "pre":
        sv = listener(PORT); f.write_text(json.dumps({"boot": psutil.boot_time(), "sv": sv, "mode": cfg().get("startup_mode", "manual")})); rec("estado antes do reinício gravado", bool(sv), sv)
        print("\nAgora: reinicie o Windows, inicie sessão, aguarde ~2 min e execute:  python -m supervisor.manual reboot post"); return
    s = json.loads(f.read_text()); rec("o Windows foi reiniciado", psutil.boot_time() > s["boot"] + 30, "boot %s" % time.ctime(psutil.boot_time()))
    rec("supervisor voltou a arrancar sozinho (processo novo, iniciado depois do arranque)", (listener(PORT) or {}).get("created", 0) > psutil.boot_time(), listener(PORT)); rec("dashboard responde", health())
    st, _ = states(); m = cfg().get("startup_mode", "manual"); want = "OFFLINE" if m == "manual" else "ONLINE"
    rec("motores no estado do modo de arranque (%s)" % m, all(st.get(k) == want for k in ("core", "gateway", "worker")), st)
    rec("ícone da bandeja a correr", any("supervisor.tray" in " ".join(p.info["cmdline"] or []) for p in psutil.process_iter(["cmdline"])))


def lock(ph, a):
    f = snap_file("lock")
    if ph == "pre":
        st, _ = states()
        if not all(st.get(k) == "ONLINE" for k in ("core", "gateway", "worker")): rec("pré-requisito: Aurora iniciada pela dashboard", False, st); return
        f.write_text(json.dumps({"t": time.time(), "p": {k: listener(v) for k, v in PORTS.items() if k != "ollama"}, "sv": listener(PORT)})); rec("estado gravado", True)
        print("\nAgora: feche o browser, bloqueie a sessão (Win+L), espere 2-3 min, desbloqueie e execute:  python -m supervisor.manual lock post"); return
    s = json.loads(f.read_text()); rec("passou tempo suficiente (>=90 s)", time.time() - s["t"] >= 90, int(time.time() - s["t"]))
    for k, v in s["p"].items(): rec("%s manteve o mesmo processo (sem reinício)" % k, listener(PORTS[k]) == v, listener(PORTS[k]))
    rec("supervisor manteve o mesmo processo", listener(PORT) == s["sv"]); rec("dashboard responde", health())


def sleep(ph, a):
    c = cfg(); p = subprocess.run(["powercfg", "/requests"], capture_output=True, text=True).stdout if NT else ""; denied = "administrador" in p.lower() or "administrator" in p.lower() or not p
    srv = c.get("runtime_mode") == "server"
    if denied: rec("powercfg /requests (precisa de PowerShell como administrador)", False, "execute esta verificação numa janela elevada"); return
    held = any(("python" in l.lower()) for l in p.split("EXECUTION")[1].split("AWAYMODE")[0].splitlines()) if "EXECUTION" in p else False
    rec("modo %s: pedido de 'manter acordado' %s" % ("servidor" if srv else "local", "presente" if srv else "ausente"), held == srv, "EXECUTION held=%s" % held)
    print("\nPara o teste real de suspensão: no modo servidor, defina a suspensão do Windows para 1 min, espere 3 min e confirme que a Aurora respondeu sempre (execute `supervisor.manual lock post` com um `lock pre` anterior).")


def cloudflare(ph, a):
    r = Client(port=PORT).call("tunnel.info")
    if "error" in r: rec("supervisor acessível", False, r); return
    r = r.get("result", r); fi = r.get("find") or []; inf = r.get("info") or {}; url = (inf or {}).get("external_url")
    rec("existe um túnel ativo, iniciado por si na dashboard", bool(fi), fi); rec("o túnel aponta apenas para o gateway (127.0.0.1:8001)", bool(fi) and all(str(x["target"]).rstrip("/").endswith(":8001") for x in fi), [x["target"] for x in fi])
    if not url: rec("endereço externo conhecido", False, "ainda sem URL"); return
    rec("gateway acessível do exterior sem chave -> 401 (protegido)", http("GET", url + "/v1/models")[0] == 401)
    for pth in ("/admin/api/session", "/admin/api/control/status", "/admin/api/setup", "/", "/health", "/docs", "/openapi.json", "/local/action"):
        st, _ = http("GET", url.rstrip("/") + pth); rec("exterior bloqueado: %s" % pth, st in (401, 403, 404), st)
    k = os.environ.get(a.get("key_env", "AURORA_TEST_KEY"))
    if k: rec("chave criada por si autentica no exterior", http("GET", url + "/v1/models", k)[0] == 200)


def drain(ph, a):
    k = os.environ.get(a.get("key_env", "AURORA_TEST_KEY")); 
    if not a.get("yes") or not k: rec("pré-requisitos: --yes e a chave de teste (criada por si na dashboard) numa variável de ambiente", False, "ver --key-env"); return
    st, _ = states()
    if st.get("gateway") != "ONLINE": rec("Aurora iniciada", False, st); return
    g = "http://127.0.0.1:%d" % PORTS["gateway"]; res = {}
    def long():
        res["r"] = http("POST", g + "/v1/chat/completions", k, {"model": "aurora-fast", "messages": [{"role": "user", "content": "Escreve um texto de 400 palavras sobre pontes."}], "max_tokens": 600}, timeout=240)
    th = threading.Thread(target=long); th.start(); time.sleep(3)
    stop = threading.Thread(target=lambda: res.__setitem__("stop", Client(port=PORT).call("aurora.stop", confirm=True))); stop.start(); time.sleep(3)
    nr = http("POST", g + "/v1/chat/completions", k, {"model": "aurora-fast", "messages": [{"role": "user", "content": "ola"}], "max_tokens": 5}, timeout=15)
    rec("durante a drenagem os pedidos novos são recusados (503)", nr[0] == 503, nr[0]); th.join(260); stop.join(200)
    rec("o pedido que estava em curso terminou com resposta completa (200)", res.get("r", (0,))[0] == 200, res.get("r", (0,))[0]); st, _ = states(); rec("depois da drenagem os motores estão desligados", all(st.get(x) == "OFFLINE" for x in ("core", "gateway", "worker")), st)


def failures(ph, a):
    if not a.get("yes"): rec("exige --yes (mata processos da Aurora geridos pelo supervisor)", False); return
    st, _ = states()
    if not all(st.get(k) == "ONLINE" for k in ("core", "gateway", "worker")): rec("Aurora iniciada pela dashboard", False, st); return
    for cid in ("worker", "core", "gateway"):
        l = listener(PORTS[cid]); 
        try: psutil.Process(l["pid"]).kill()
        except Exception as e: rec("matar %s" % cid, False, e); continue
        ok = wait(lambda: (listener(PORTS[cid]) or {}).get("pid") not in (None, l["pid"]), 120); rec("%s recuperado automaticamente (novo processo)" % cid, ok, listener(PORTS[cid]))
        wait(lambda: states()[0].get(cid) == "ONLINE", 60); rec("%s volta a ONLINE" % cid, states()[0].get(cid) == "ONLINE", states()[0].get(cid))
    dup = [c.laddr.port for c in psutil.net_connections("tcp") if c.status == "LISTEN" and c.laddr.port in (PORTS["core"], PORTS["gateway"], PORTS["worker"]) and c.laddr.ip not in ("127.0.0.1", "::1")]; rec("continua só em localhost", not dup, dup)


TESTS = {"reboot": reboot, "lock": lock, "sleep": sleep, "cloudflare": cloudflare, "drain": drain, "failures": failures}


def main(argv):
    if not argv or argv[0] not in TESTS: print("uso: python -m supervisor.manual %s [pre|post] [--yes] [--key-env VAR]" % "|".join(TESTS)); return 2
    a = {"yes": "--yes" in argv}; 
    if "--key-env" in argv: a["key_env"] = argv[argv.index("--key-env") + 1]
    ph = "post" if "post" in argv else "pre"; TESTS[argv[0]](ph, a)
    (OUT / ("manual-%s.json" % argv[0])).write_text(json.dumps({"test": argv[0], "phase": ph, "at": time.ctime(), "results": R}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 1 if any(not r["ok"] for r in R) else 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
