"""One-command diagnostic.  C:\\AuroraAPI\\.venv\\Scripts\\python.exe -m supervisor.diagnose
Collects processes, ports, REAL HTTP answers (with latency), health contracts, log tails, dependencies, non-secret configuration and the supervisor's internal state into
reports\\diagnostic-<time>.txt. Never includes credentials: command lines, logs and environment values are redacted; the gateway is never probed over HTTP (its failure throttle);
no engine is started, stopped or touched. Read-only."""
import json, os, re, shutil, socket, subprocess, sys, time
from pathlib import Path
ROOT = Path(os.environ.get("AUA_ROOT") or Path(__file__).resolve().parent.parent); sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "aurora_unified"))
import psutil, httpx
DATA = Path(os.environ.get("AUA_DATA") or ROOT / "aurora_unified" / "data"); LOGS = Path(os.environ.get("AUA_LOGS") or ROOT / "aurora_unified" / "logs"); NT = os.name == "nt"
OUT = []; FIND = []
RED = [(re.compile(r"(chavedatuaaurora_|cpk_|sk-|ghp_)[A-Za-z0-9_\-]{6,}"), r"\1***"), (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"), r"\1***"),
       (re.compile(r"(?i)(--token[= ]|token=|password=|passwd=|secret=|api[_-]?key=|authorization:\s*)\S+"), r"\1***"), (re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}"), "***jwt***")]


def red(s):
    for rx, rp in RED: s = rx.sub(rp, str(s))
    return s


def sec(t): OUT.append("\n===== %s =====" % t)
def w(*a): OUT.append(red(" ".join(str(x) for x in a)))
def finding(s): FIND.append(s); w("  >>> ACHADO:", s)
def tail(p, n=50):
    try: return Path(p).read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
    except OSError: return None


def get(url, timeout=15, proxy=False, headers=None):
    t = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout, trust_env=proxy) as c: r = c.get(url, headers=headers)
        return r.status_code, int((time.perf_counter() - t) * 1000), r.text[:600], None
    except Exception as e: return None, int((time.perf_counter() - t) * 1000), "", type(e).__name__ + (" (timeout)" if isinstance(e, httpx.TimeoutException) else "")


def main():
    cfg = {}
    try: cfg = json.loads((DATA / "supervisor.json").read_text(encoding="utf-8-sig"))
    except Exception: pass
    P = {"dashboard": 8090, "core": 8000, "gateway": 8001, "worker": 8002, "ollama": 11434, **(cfg.get("ports") or {})}
    sec("Contexto"); w(time.strftime("%Y-%m-%d %H:%M:%S"), sys.platform, "python", sys.version.split()[0], "raiz", ROOT); w("versão registada:", (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "?")
    vm = psutil.virtual_memory(); w("RAM: %d/%d MiB em uso (%d%%)" % (vm.used >> 20, vm.total >> 20, vm.percent), "· swap %d%%" % psutil.swap_memory().percent, "· CPU %d%%" % psutil.cpu_percent(1))
    try: du = shutil.disk_usage(str(ROOT)); w("disco da Aurora: %d GiB livres" % (du.free >> 30))
    except OSError: pass
    if shutil.which("nvidia-smi"): w("GPU:", subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu", "--format=csv,noheader"], capture_output=True, text=True, timeout=20).stdout.strip())

    sec("Custo das consultas ao sistema (se for alto, o ciclo de saúde do supervisor atrasa)")
    t = time.perf_counter(); cons = psutil.net_connections(kind="tcp"); ms = int((time.perf_counter() - t) * 1000); w("psutil.net_connections: %d ms, %d ligações" % (ms, len(cons)))
    if ms > 1500: finding("net_connections demora %d ms: sondagens de portas lentas" % ms)
    t = time.perf_counter(); allp = list(psutil.process_iter(["pid", "ppid", "name", "cmdline", "create_time", "memory_info", "username"])); w("psutil.process_iter: %d ms, %d processos" % (int((time.perf_counter() - t) * 1000), len(allp)))

    sec("Processos relevantes")
    rx = re.compile(r"aurora|ollama|cloudflared|uvicorn|run_gateway|worker\.py|supervisor|server\.main", re.I); rel = []
    for p in allp:
        c = " ".join(p.info["cmdline"] or []); n = p.info["name"] or ""
        if rx.search(n) or rx.search(c):
            rel.append(p); w("pid %-6s ppid %-6s %-18s %5d MiB  iniciado %s  | %s" % (p.pid, p.info["ppid"], n[:18], (p.info["memory_info"].rss >> 20) if p.info["memory_info"] else 0, time.strftime("%H:%M:%S", time.localtime(p.info["create_time"])), c[:200]))
    names = {p.pid: p for p in allp}
    serve = [p for p in rel if (p.info["name"] or "").lower().startswith("ollama") and "serve" in " ".join(p.info["cmdline"] or []).lower()]
    apps = [p for p in rel if (p.info["name"] or "").lower().replace("-", " ").replace("_", " ").startswith("ollama app")]
    sec("Ollama: identidade, duplicados, quem o reinicia")
    w("processos `ollama serve`:", [p.pid for p in serve], "· apps da bandeja:", [p.pid for p in apps])
    if len(serve) > 1: finding("há %d processos `ollama serve` em simultâneo (duplicados)" % len(serve))
    for p in serve:
        ch = []; q = p
        while q is not None and len(ch) < 5:
            ch.append("%s(%d)" % (q.info["name"], q.pid)); q = names.get(q.info["ppid"])
        w("cadeia de pais de serve %d: %s" % (p.pid, " <- ".join(ch)))
        if any(a.pid in [x.pid for x in [names.get(p.info["ppid"])] if x] for a in apps): finding("o `ollama serve` é filho da app Ollama da bandeja: ela reinicia-o sempre que o supervisor o desliga")
    if apps and not serve: w("há app da bandeja mas nenhum serve: ela volta a lançá-lo")
    own = [c for c in cons if c.status == "LISTEN" and c.laddr and c.laddr.port == P["ollama"]]
    for c in own:
        pr = names.get(c.pid); w("a porta %d (%s) pertence ao pid %s (%s) · %s" % (P["ollama"], c.laddr.ip, c.pid, pr.info["name"] if pr else "?", red(" ".join(pr.info["cmdline"] or [])[:150]) if pr else ""))
        if c.laddr.ip not in ("127.0.0.1", "::1"): finding("Ollama escuta em %s (não só localhost)" % c.laddr.ip)
    if not own: w("nenhum processo escuta na porta %d" % P["ollama"])
    if NT:
        try:
            import winreg
            for hive, nm in ((winreg.HKEY_CURRENT_USER, "HKCU"), (winreg.HKEY_LOCAL_MACHINE, "HKLM")):
                try:
                    k = winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\Run")
                    i = 0
                    while True:
                        n, v, _ = winreg.EnumValue(k, i); i += 1
                        if "ollama" in (n + str(v)).lower(): w("arranque automático (%s\\Run): %s = %s" % (nm, n, v)); finding("o Ollama tem entrada de arranque automático do Windows (%s\\Run)" % nm)
                except OSError: pass
        except ImportError: pass
        sf = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        if sf.exists():
            for f in sf.iterdir():
                if "ollama" in f.name.lower(): w("pasta Startup:", f.name); finding("o Ollama tem atalho na pasta Startup: %s" % f.name)
        q = subprocess.run(["schtasks", "/Query", "/FO", "CSV", "/NH"], capture_output=True, text=True, creationflags=0x08000000).stdout
        for l in q.splitlines():
            if "ollama" in l.lower(): w("tarefa agendada:", l[:160])
    for k in sorted(os.environ):
        if k.upper().startswith("OLLAMA_") or k.upper() in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"): 
            v = os.environ[k]; w("env %s=%s" % (k, re.sub(r"//[^/@]*@", "//***@", v)))
            if k.upper().endswith("PROXY") and k.upper() != "NO_PROXY" and v: finding("há variável de proxy (%s) no ambiente: tráfego para 127.0.0.1 pode ser desviado se o cliente não a ignorar" % k)
    lf = Path(os.environ.get("LOCALAPPDATA", "")) / "Ollama" / "server.log"
    if lf.exists():
        w("--- %s (últimas 40 linhas)" % lf); [w("   ", l[:220]) for l in (tail(lf, 40) or [])]

    sec("Portas à escuta (Aurora)")
    interesting = set(P.values()) | {8100, 8101, 8102, 20241}
    for c in sorted([c for c in cons if c.status == "LISTEN" and c.laddr and c.laddr.port in interesting], key=lambda c: c.laddr.port):
        pr = names.get(c.pid); w("%5d %-12s pid %-6s %s" % (c.laddr.port, c.laddr.ip, c.pid, pr.info["name"] if pr else "?"))
        if c.laddr.ip not in ("127.0.0.1", "::1"): finding("porta %d exposta em %s" % (c.laddr.port, c.laddr.ip))

    sec("Respostas HTTP reais (com latência)")
    ob = "http://127.0.0.1:%d" % P["ollama"]
    for path in ("/api/version", "/api/tags", "/api/ps"):
        for i in range(3 if path == "/api/tags" else 1):
            s, ms, body, err = get(ob + path); w("ollama GET %s -> %s %d ms %s %s" % (path, s, ms, err or "", body[:140].replace("\n", " ")))
            if path == "/api/tags" and (s != 200 or ms > 2500): finding("Ollama /api/tags: %s em %d ms %s" % (s, ms, err or ""))
    s1, m1, _, e1 = get(ob + "/api/tags", 15, proxy=False); s2, m2, _, e2 = get(ob + "/api/tags", 15, proxy=True)
    w("comparação sem/com variáveis de proxy: %s/%d ms  vs  %s/%d ms" % (s1, m1, s2, m2))
    if s1 == 200 and s2 != 200: finding("com as variáveis de proxy do ambiente o pedido a Ollama FALHA (%s): clientes que as usem não conseguem falar com ele" % e2)
    for i in range(3):
        s, ms, body, err = get("http://127.0.0.1:%d/health" % P["core"], 20); w("core GET /health -> %s %d ms %s %s" % (s, ms, err or "", body[:220].replace("\n", " ")))
        if s == 503: finding("Core /health devolve 503: o Core não consegue falar com o Ollama")
        if s == 200 and ms > 3000: finding("Core /health demora %d ms (um limite de 3 s teria falhado)" % ms)
        if s is None: finding("Core /health sem resposta (%s)" % err)
    s, ms, body, err = get("http://127.0.0.1:%d/health" % P["worker"], 15); w("worker GET /health -> %s %d ms %s %s" % (s, ms, err or "", body[:160]))
    s, ms, body, err = get("http://127.0.0.1:%d/health" % P["dashboard"], 10); w("supervisor GET /health -> %s %d ms %s" % (s, ms, body[:120]))
    hb = {}
    try: hb = json.loads((DATA / "gateway.json").read_text(encoding="utf-8-sig"))
    except Exception: pass
    w("gateway (nunca sondado por HTTP): TCP", bool([c for c in cons if c.status == "LISTEN" and c.laddr.port == P["gateway"]]), "· sinal de vida há %s s" % (int(time.time() - hb["ts"]) if hb.get("ts") else "?"))
    try:
        from supervisor import secrets_store as ss
        ck = ss.get("core_key")
        if ck:
            s, ms, body, err = get("http://127.0.0.1:%d/v1/guardian/status" % P["core"], 15, headers={"Authorization": "Bearer " + ck})
            try: keys = list(json.loads(body).keys())[:12]
            except Exception: keys = "(resposta truncada/não JSON)"
            w("guardian GET /v1/guardian/status -> %s %d ms chaves: %s %s" % (s, ms, keys, err or ""))
            if s == 401: finding("Guardian responde 401: o Core em execução foi arrancado com uma chave interna diferente da do supervisor (Core antigo/adotado)")
    except Exception as e: w("guardian: não consultado (%s)" % type(e).__name__)

    sec("Dependências por componente"); 
    try:
        from supervisor.manager import Manager
        for r in Manager().deps_report(): w(r["component"], "->", r["python"], "ok" if r["ok"] else "FALTAM %s" % r["missing"])
            
    except Exception as e: w("não foi possível verificar (%s)" % repr(e)[:150])

    sec("Configuração do supervisor (sem segredos)"); w(json.dumps(cfg, ensure_ascii=False, indent=1)[:1500] or "{}")
    sec("Estado interno do supervisor")
    try:
        stt = json.loads((DATA / "supervisor_state.json").read_text(encoding="utf-8-sig"))
        for k, v in stt.items():
            rec = v.get("rec") or {}; w("%-8s desejado=%s pid=%s adotado=%s" % (k, v.get("desired"), rec.get("pid"), rec.get("adopted")))
    except Exception as e: w("sem estado:", type(e).__name__)
    w("--- histórico (últimas 40 entradas)")
    for l in (tail(DATA / "supervisor_history.jsonl", 40) or []):
        try: d = json.loads(l); w("  %s %-18s %-8s %s %s" % (d["when"], d["action"], d["component"], "ok" if d["ok"] else "FALHA", d["detail"][:170]))
        except ValueError: pass
        if '"process_exited"' in l: finding("um processo da Aurora terminou sozinho: " + red(l[:200]))
        if '"start_unresponsive"' in l or '"stuck_adopted"' in l: finding("arranque com processo ativo sem HTTP: " + red(l[:200]))
    sec("Desempenho: recursos do computador e latência real dos endpoints (mede antes de mexer em timeouts)")
    try:
        cpu = psutil.cpu_percent(interval=1.0); vm = psutil.virtual_memory(); du = shutil.disk_usage(str(ROOT)); w("CPU total %.0f %% (%d núcleos) · RAM %.1f/%.1f GiB (%d %%) · disco livre %.1f GiB" % (cpu, psutil.cpu_count(), vm.used / 2**30, vm.total / 2**30, vm.percent, du.free / 2**30))
        if cpu > 85: finding("CPU do computador a %.0f %%: tudo (incluindo a dashboard) fica lento enquanto isto durar" % cpu)
        if vm.percent > 90: finding("RAM a %d %%: o Windows está a paginar para disco; os modelos e a dashboard ficam lentos" % vm.percent)
        top = sorted((p for p in psutil.process_iter(["name", "cpu_percent", "memory_info"])), key=lambda p: -(p.info["memory_info"].rss if p.info["memory_info"] else 0))[:6]
        for p in top: w("   maior RAM: %-24s %6d MiB" % (p.info["name"], (p.info["memory_info"].rss if p.info["memory_info"] else 0) // 2**20))
    except Exception as e: w("recursos: erro", type(e).__name__)
    sup = int(cfg.get("ports", {}).get("dashboard", 8090)) if isinstance(cfg, dict) else 8090
    for label, url in (("supervisor /health", "http://127.0.0.1:%d/health" % sup), ("dashboard (HTML)", "http://127.0.0.1:%d/" % sup)):
        v = [get(url, 10)[1] for _ in range(5)]; v.sort(); w("%-22s 5 pedidos: mediana %d ms, máx %d ms" % (label, v[2], v[-1]))
        if v[2] > 300: finding("%s demora %d ms (mediana): o próprio supervisor está lento (CPU/disco/antivírus)" % (label, v[2]))
    for lab, url in (("Ollama /api/version", "http://127.0.0.1:11434/api/version"), ("Ollama /api/tags", "http://127.0.0.1:11434/api/tags")):
        a = get(url, 25, proxy=False); b = get(url, 25, proxy=True)
        w("%-22s sem proxy: %s em %d ms · com proxy do sistema: %s em %d ms" % (lab, a[0] or a[3], a[1], b[0] or b[3], b[1]))
        if b[1] > a[1] * 3 and b[1] > 1000: finding("%s é muito mais lento com o proxy do sistema (%d ms vs %d ms): o proxy está a intermediar tráfego local" % (lab, b[1], a[1]))
        if a[0] and a[1] > 3000: finding("%s demora %d ms mesmo sem proxy: o Ollama está ocupado (a carregar modelo?) ou o disco/CPU está saturado" % (lab, a[1]))
    c1 = get("http://127.0.0.1:8000/live", 10); c2 = get("http://127.0.0.1:8000/health", 25)
    w("Core /live: %s em %d ms · Core /health: %s em %d ms" % (c1[0] or c1[3], c1[1], c2[0] or c2[3], c2[1]))
    if c2[0] and c2[1] > 3000 and (c1[0] == 200 and c1[1] < 500): finding("Core /health demora %d ms mas /live responde em %d ms: o Core está bem; a espera vem do Ollama (dependência)" % (c2[1], c1[1]))
    for k, v in sorted(os.environ.items()):
        if k.lower() in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"): w("variável de proxy definida: %s (valor omitido)" % k)

    sec("Cloudflare: instalação, rede e causa provável de falha de ligação")
    try:
        from supervisor.tunnel import Tunnel, explain_log
        class _M:
            pass
        m = _M(); m.cfg = cfg if isinstance(cfg, dict) else {"tunnel": {}}; m.cfg.setdefault("tunnel", {}); m.ROOT = ROOT; m.LOGS = LOGS; m.ports = {"gateway": 8001}
        tn = Tunnel(m); cands = tn.exe_candidates(); found = [c for c in cands if Path(c).exists()]
        w("cloudflared encontrado: %s" % (found[0] if found else "NÃO (procurado em %d locais)" % len(cands))); w("PATH visto por este processo contém cloudflared: %s" % ("sim" if shutil.which("cloudflared") else "não"))
        if not found: finding("cloudflared.exe não foi encontrado: instalar com «winget install Cloudflare.cloudflared» ou indicar o caminho em Configurações")
    except Exception as e: w("pesquisa do cloudflared: erro", type(e).__name__, e)
    for host, port in (("api.trycloudflare.com", 443), ("region1.v2.argotunnel.com", 7844)):
        try:
            t = time.perf_counter(); ip = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)[0][4][0]; dns = int((time.perf_counter() - t) * 1000)
            try: t = time.perf_counter(); socket.create_connection((host, port), 5).close(); w("%s:%d  DNS %d ms (%s) · ligação TCP %d ms" % (host, port, dns, ip, int((time.perf_counter() - t) * 1000)))
            except OSError as e: w("%s:%d  DNS ok (%s) · ligação TCP FALHOU: %s" % (host, port, ip, type(e).__name__)); finding("sem ligação TCP a %s:%d (firewall/antivírus/rede): o túnel não consegue ligar" % (host, port))
        except OSError as e: w("%s: DNS FALHOU (%s)" % (host, type(e).__name__)); finding("o Windows não resolve %s: sem Internet/DNS" % host)
    try:
        cl = "\n".join(tail(LOGS / "cloudflared.log", 120) or []); cause, fix = explain_log(cl)
        w("causa provável segundo o registo do cloudflared: %s" % (cause or "(sem erro reconhecido)"));
        if cause: finding("cloudflared: %s Solução: %s" % (cause, fix))
        urls = re.findall(r"https://[a-z0-9\-]+\.trycloudflare\.com", cl); w("último endereço no registo: %s" % (urls[-1] if urls else "—"))
    except Exception as e: w("registo do cloudflared: erro", type(e).__name__)

    sec("Logs (últimas 40 linhas, redigidos)")
    for n in ("core.out", "worker.out", "ollama.out", "gateway.out", "supervisor.out", "tray.out", "tunnel.out"):
        ls = tail(LOGS / n, 40); w("--- %s: %s" % (n, "não existe" if ls is None else "%d linhas" % len(ls))); [w("   ", l[:220]) for l in (ls or [])]

    sec("Resumo dos achados automáticos"); [w(" •", f) for f in FIND] if FIND else w(" nenhum achado automático (ver as secções acima)")
    out = ROOT / "reports"; out.mkdir(exist_ok=True); f = out / ("diagnostic-%s.txt" % time.strftime("%Y%m%d-%H%M%S")); f.write_text("\n".join(OUT), encoding="utf-8")
    print("\n".join(("ACHADOS:", *[" • " + red(x) for x in FIND])) if FIND else "sem achados automáticos"); print("\nRelatório completo (sem credenciais):", f); return 0


if __name__ == "__main__": sys.exit(main())
