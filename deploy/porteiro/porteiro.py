"""Porteiro da Aurora: endereço fixo e sempre ligado (máquina pequena, sem GPU).
- Envia os pedidos /v1/* e /health para a GPU que estiver ligada (Scaleway ou RunPod).
- «Ligar»: tenta a GPU da Scaleway; se estiver esgotada, cria uma GPU na RunPod (a primeira livre com ≥44 GB)
  a partir do volume global onde a Aurora está instalada.
- Desliga a GPU após N minutos sem pedidos reais (conta só os pedidos que passam por aqui).
- Só aceita chaves da Aurora válidas (lista de hashes copiada do keystore, nunca as chaves em claro).
Configuração em /etc/porteiro/config.json (600); estado em /var/lib/porteiro/estado.json."""
import asyncio, base64, hashlib, hmac, json, os, re, secrets, time, logging
from pathlib import Path
import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, StreamingResponse

CFG = Path(os.environ.get("PORTEIRO_CFG", "/etc/porteiro/config.json"))
EST = Path(os.environ.get("PORTEIRO_ESTADO", "/var/lib/porteiro/estado.json"))
KEYS = Path(os.environ.get("PORTEIRO_KEYS", "/var/lib/porteiro/keys.json"))
log = logging.getLogger("porteiro"); logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
http = httpx.AsyncClient(timeout=httpx.Timeout(900, connect=15))
SCW_API = "https://api.scaleway.com/instance/v1/zones/%s/servers/%s"
RP_API = "https://api.runpod.io/v2"


def ler(p, d):
    try: return json.loads(p.read_text())
    except (OSError, ValueError): return d


def guardar(p, d):
    p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_suffix(".tmp")
    old = os.umask(0o077)
    try: tmp.write_text(json.dumps(d, indent=1))
    finally: os.umask(old)
    os.replace(tmp, p)


def cfg(): return ler(CFG, {})
def estado(): return ler(EST, {"fornecedor": None, "estado": "desligada", "ultima": 0})
def mudar(**k): e = estado(); e.update(k); guardar(EST, e); return e


# ---------------------------------------------------------------- chaves da Aurora (só hashes)
def chave_ok(req: Request):
    a = req.headers.get("authorization", "")
    if not a.lower().startswith("bearer "): return False
    h = hashlib.sha256(a[7:].strip().encode()).hexdigest()
    for e in ler(KEYS, {}).get("keys", []):
        if e.get("status", "active") == "active" and hmac.compare_digest(h, e.get("hash", "")): return True
    return False


def erro(st, msg, code):
    return Response(json.dumps({"error": {"message": msg, "type": code, "code": code}}), st, media_type="application/json")


# ---------------------------------------------------------------- Scaleway
async def scw(metodo, sufixo="", corpo=None):
    c = cfg()
    if not c.get("scw_key"): raise RuntimeError("sem chave Scaleway")
    r = await http.request(metodo, SCW_API % (c.get("scw_zone", "fr-par-2"), c["scw_server"]) + sufixo,
                           headers={"X-Auth-Token": c["scw_key"]}, json=corpo, timeout=30)
    return r


async def scw_estado():
    r = await scw("GET")
    if r.status_code != 200: raise RuntimeError("Scaleway HTTP %d" % r.status_code)
    return r.json()["server"]["state"]          # running | stopped | starting | stopping | stopped in place


# ---------------------------------------------------------------- RunPod (REST v2)
def rp_h(): return {"Authorization": "Bearer " + cfg().get("rp_key", ""), "Content-Type": "application/json"}


async def rp_gpus():
    """GPUs com ≥44 GB, da mais barata para a mais cara (até ao preço máximo configurado)."""
    c = cfg(); pref = c.get("rp_gpus") or []
    try:
        r = await http.get(RP_API + "/catalog/gpus", headers=rp_h(), timeout=30)
        lst = r.json(); lst = lst.get("gpus", lst.get("data", lst)) if isinstance(lst, dict) else lst
        cand = []
        for g in lst or []:
            mem = next((g[k] for k in ("memoryInGb", "memory", "vram", "memoryGb") if isinstance(g.get(k), (int, float))), 0)
            preco = next((g[k] for k in ("securePrice", "price", "onDemandPrice", "lowestPrice") if isinstance(g.get(k), (int, float))), 99)
            gid = g.get("id") or g.get("gpuTypeId")
            if gid and mem >= 44 and preco <= c.get("rp_preco_max", 3.0): cand.append((preco, gid))
        ids = [g for _, g in sorted(cand)]
    except Exception as e:
        log.info("catálogo RunPod indisponível: %s", e); ids = []
    return [g for g in pref if g in ids or not ids] + [g for g in ids if g not in pref]


async def rp_criar():
    c = cfg(); ultimo = ""
    for gid in await rp_gpus():
        corpo = {"name": "aurora-gpu", "image": c.get("rp_image", "runpod/pytorch:3.0.0-cu1320-torch280-ubuntu2404"),
                 "gpu": {"id": gid, "count": 1}, "disk": 80, "ports": ["8080/http", "22/tcp"], "cloud": "SECURE",
                 "cmd": ["bash", "-c", "rm -f /workspace/aurora/autooff_pod.sh; (sleep 5; bash /workspace/aurora/pod_start.sh) >/dev/null 2>&1 & exec /start.sh"],
                 "env": {"PUBLIC_KEY": c.get("ssh_pub", "")}, "startSsh": True, "startJupyter": False,
                 "mounts": {"global": [{"volumeId": c["rp_volume"], "path": "/workspace"}]}}
        r = await http.post(RP_API + "/pods", headers=rp_h(), json=corpo, timeout=60)
        if r.status_code in (200, 201):
            p = r.json(); log.info("RunPod: pod %s criado (%s)", p.get("id"), gid); return p["id"], gid
        ultimo = "%s: HTTP %d %s" % (gid, r.status_code, r.text[:200]); log.info("RunPod sem %s", ultimo)
    raise RuntimeError("RunPod sem GPUs livres (%s)" % ultimo)


async def rp_estado(pid):
    r = await http.get(RP_API + "/pods/" + pid, headers=rp_h(), timeout=30)
    if r.status_code == 404: return "TERMINATED"
    return r.json().get("status", "?")


async def rp_apagar(pid):
    r = await http.delete(RP_API + "/pods/" + pid, headers=rp_h(), timeout=30)
    log.info("RunPod: apagar %s -> %d", pid, r.status_code)


# ---------------------------------------------------------------- GPU ativa
def base():
    e = estado(); c = cfg()
    if e.get("estado") != "ligada": return None
    if e.get("fornecedor") == "scw": return "https://" + c["scw_host"]
    if e.get("fornecedor") == "rp": return "https://%s-8080.proxy.runpod.net" % e["pod"]
    return None


async def responde(url):
    try: return (await http.get(url + "/health", timeout=10)).status_code in (200, 401)
    except Exception: return False


_ligar = None


async def ligar():
    """Scaleway primeiro; se esgotada, RunPod. Fica em «a ligar» até a Aurora responder."""
    global _ligar
    c = cfg(); mudar(estado="a_ligar", desde=time.time(), erro="", ultima=time.time())
    try:
        fornecedor = None
        if c.get("scw_key"):
            r = await scw("POST", "/action", {"action": "poweron"})
            if r.status_code in (200, 202): fornecedor = "scw"; mudar(fornecedor="scw", gpu="L40S (Scaleway)", preco_h=1.47)
            elif r.status_code == 400 and "running" in r.text: fornecedor = "scw"; mudar(fornecedor="scw", gpu="L40S (Scaleway)", preco_h=1.47)
            else: log.info("Scaleway não ligou: HTTP %d %s", r.status_code, r.text[:200])
        if not fornecedor:
            if not c.get("rp_key"): raise RuntimeError("Scaleway esgotada e sem chave RunPod")
            pid, gid = await rp_criar(); fornecedor = "rp"
            mudar(fornecedor="rp", pod=pid, gpu=gid + " (RunPod)", preco_h=1.0)
        for _ in range(180):                      # até 30 min (o 1.º arranque na RunPod instala e copia modelos)
            await asyncio.sleep(10)
            b = "https://" + c["scw_host"] if fornecedor == "scw" else "https://%s-8080.proxy.runpod.net" % estado()["pod"]
            if await responde(b): mudar(estado="ligada", desde=time.time(), ultima=time.time()); log.info("GPU ligada: %s", b); return
        raise RuntimeError("a GPU não respondeu em 30 min")
    except Exception as e:
        log.info("ligar falhou: %s", e); mudar(estado="desligada", erro=str(e)[:300])
        e2 = estado()
        if e2.get("fornecedor") == "rp" and e2.get("pod"): await rp_apagar(e2["pod"])
    finally:
        _ligar = None


async def desligar(motivo=""):
    e = estado(); log.info("desligar (%s): %s", motivo, e.get("fornecedor"))
    try:
        if e.get("fornecedor") == "scw": await scw("POST", "/action", {"action": "poweroff"})
        elif e.get("fornecedor") == "rp" and e.get("pod"): await rp_apagar(e["pod"])
    finally:
        mudar(estado="desligada", fornecedor=None, pod=None, desde=None)


_sinc = 0.0


async def sincronizar():
    """A Scaleway pode ter sido ligada fora do porteiro (consola, app antiga): se já responde, adotá-la."""
    global _sinc
    e = estado(); c = cfg()
    if e.get("estado") != "desligada" or _ligar is not None or not c.get("scw_key"): return False
    if time.time() - _sinc < 20: return False
    _sinc = time.time()
    try:
        if await scw_estado() == "running" and await responde("https://" + c["scw_host"]):
            mudar(estado="ligada", fornecedor="scw", gpu="L40S (Scaleway)", preco_h=1.47, desde=time.time(), ultima=time.time(), erro="")
            log.info("Scaleway já estava ligada: adotada"); return True
    except Exception as x:
        log.info("sincronizar: %s", x)
    return False


async def vigia():
    """Desliga após N min sem pedidos; e confirma que a GPU ligada ainda existe."""
    while True:
        await asyncio.sleep(60)
        try:
            await sincronizar()
            e = estado(); c = cfg()
            if e.get("estado") == "ligada":
                # Scaleway: quem desliga é a própria GPU (aurora-autooff), que vê também instalações e vídeos a ser feitos
                if e.get("fornecedor") != "scw" and time.time() - e.get("ultima", 0) > 60 * c.get("inativo_min", 30): await desligar("inativa"); continue
                if e.get("fornecedor") == "rp" and await rp_estado(e["pod"]) in ("EXITED", "TERMINATED", "ERROR"):
                    mudar(estado="desligada", fornecedor=None, pod=None); continue
                if e.get("fornecedor") == "scw" and await scw_estado() not in ("running",):
                    mudar(estado="desligada", fornecedor=None)
        except Exception as x:
            log.info("vigia: %s", x)


@app.on_event("startup")
async def _arranque(): asyncio.create_task(vigia())


# ---------------------------------------------------------------- API do porteiro
@app.get("/porteiro/estado")
async def p_estado(req: Request):
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    await sincronizar()
    e = estado(); c = cfg()
    return {"estado": e.get("estado"), "fornecedor": e.get("fornecedor"), "gpu": e.get("gpu"), "desde": e.get("desde"),
            "preco_h": e.get("preco_h"), "erro": e.get("erro", ""), "inativo_min": c.get("inativo_min", 30),
            "tem_scw": bool(c.get("scw_key")), "tem_rp": bool(c.get("rp_key"))}


@app.post("/porteiro/ligar")
async def p_ligar(req: Request):
    global _ligar
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    if estado().get("estado") == "desligada" and _ligar is None: _ligar = asyncio.create_task(ligar())
    return await p_estado(req)


@app.post("/porteiro/desligar")
async def p_desligar(req: Request):
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    await desligar("pedido"); return await p_estado(req)


@app.post("/porteiro/segredos")
async def p_segredos(req: Request):
    """A app envia uma vez as chaves da Scaleway/RunPod que o utilizador colou nas Definições (nunca passam por mais ninguém)."""
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    d = await req.json(); c = cfg(); mud = []
    for k, n in (("scw", "scw_key"), ("rp", "rp_key")):
        v = str(d.get(k) or "").strip()
        if 10 <= len(v) <= 300 and v != c.get(n): c[n] = v; mud.append(k)
    if mud: guardar(CFG, c)
    return {"guardado": mud}


# ---------------------------------------------------------------- conversa fixa «Sentinela» na app
# Caixa de correio entre os agentes Sentinela (ConstruPilot e Aurora, no servidor do ConstruPilot) e a app: os agentes
# publicam o que veem e decidem (em texto simples) e vão buscar as ordens; a app lê a conversa e escreve ordens.
# Nada disto acorda a GPU nem conta como uso (não mexe em «ultima»).
SENT = Path(os.environ.get("PORTEIRO_SENTINELA", "/var/lib/porteiro/sentinela.json"))
_SENT_MAX = 3000
_sent_lock = asyncio.Lock()


def _sent(): return ler(SENT, {"seq": 0, "msgs": []})


def _limpo(v, n): return re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(v or ""))[:n]


async def _sent_juntar(novas):
    async with _sent_lock:
        d = _sent()
        for m in novas:
            d["seq"] += 1; m["id"] = d["seq"]; d["msgs"].append(m)
        d["msgs"] = d["msgs"][-_SENT_MAX:]; guardar(SENT, d)
        return d["seq"]


@app.post("/porteiro/sentinela/publicar")
async def s_publicar(req: Request):
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    try: d = await req.json()
    except ValueError: return erro(400, "JSON inválido", "invalid_json")
    novas = []
    for m in (d.get("mensagens") or [])[:100]:
        autor = _limpo(m.get("autor"), 40)
        if autor not in ("ConstruPilot", "Aurora", "Aurora Dev", "Design", "Claude"): continue
        novas.append({"ts": float(m.get("ts") or time.time()), "autor": autor, "texto": _limpo(m.get("texto"), 2000),
                      "tipo": _limpo(m.get("tipo"), 20), "ref": _limpo(m.get("ref"), 12)})
    return {"ultimo": await _sent_juntar(novas) if novas else _sent()["seq"], "recebidas": len(novas)}


@app.get("/porteiro/sentinela/conversa")
async def s_conversa(req: Request, desde: int = 0):
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    d = _sent(); ms = [m for m in d["msgs"] if m["id"] > desde][-300:]
    return Response(json.dumps({"mensagens": ms, "ultimo": d["seq"]}), 200, media_type="application/json", headers={"Cache-Control": "no-store"})


@app.post("/porteiro/sentinela/dizer")
async def s_dizer(req: Request):
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    try: t = _limpo((await req.json()).get("texto"), 1000).strip()
    except ValueError: return erro(400, "JSON inválido", "invalid_json")
    if not t: return erro(400, "Mensagem vazia", "empty")
    n = await _sent_juntar([{"ts": time.time(), "autor": "Martinho", "texto": t, "tipo": "ordem", "ref": ""}])
    return {"id": n}


@app.get("/porteiro/sentinela/ordens")
async def s_ordens(req: Request, desde: int = 0):
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    return {"ordens": [{"id": m["id"], "texto": m["texto"], "ts": m["ts"]} for m in _sent()["msgs"]
                       if m["id"] > desde and m["autor"] == "Martinho"]}


# ---------------------------------------------------------------- passagem para a GPU
@app.api_route("/health", methods=["GET"])
@app.api_route("/v1/{resto:path}", methods=["GET", "POST"])
async def passar(req: Request, resto: str = ""):
    b = base()
    if b is None and chave_ok(req) and await sincronizar(): b = base()
    if b is None:
        e = estado()
        if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
        return erro(503, "A GPU está %s." % ("a ligar" if e.get("estado") == "a_ligar" else "desligada"),
                    "gpu_a_ligar" if e.get("estado") == "a_ligar" else "gpu_desligada")
    path = req.url.path; corpo = await req.body()
    if path.startswith("/v1/") and path != "/v1/models": mudar(ultima=time.time())
    h = {k: v for k, v in req.headers.items() if k.lower() in ("authorization", "content-type", "x-aurora-turn", "x-aurora-tenant", "accept")}
    try: r = await http.request(req.method, b + path, params=dict(req.query_params), content=corpo, headers=h)
    except httpx.HTTPError as x:
        return erro(502, "A GPU não respondeu (%s)." % type(x).__name__, "gpu_sem_resposta")
    if r.status_code in (502, 503, 504) and "proxy.runpod.net" in b and "application/json" not in r.headers.get("content-type", ""):
        return erro(503, "A GPU ainda está a arrancar.", "gpu_a_ligar")
    out = {k: v for k, v in r.headers.items() if k.lower() in ("content-type", "x-aurora-turn", "retry-after", "x-request-id", "cache-control", "content-disposition")}
    if req.method == "GET" and "/content" not in path: out["Cache-Control"] = "no-store"   # estados (ex.: progresso do vídeo) nunca vêm de cache
    return Response(r.content, r.status_code, headers=out)


# ---------------------------------------------------------------- transferências para o telemóvel
# A app Android (Capacitor) não descarrega ficheiros dentro dela; um endereço doutro anfitrião (dl_host, sem acesso ao
# resto do porteiro) abre no navegador do telemóvel, que guarda o ficheiro em Transferências.
DL = Path(os.environ.get("PORTEIRO_DL", "/var/lib/porteiro/dl"))
_TIPOS = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "glb": "model/gltf-binary",
          "mp4": "video/mp4", "txt": "text/plain", "pdf": "application/pdf"}
_TOK = re.compile(r"^[A-Za-z0-9_-]{24}$")
_VIDID = re.compile(r"^[0-9a-f]{32}$")
DL_MAX = 80 * 1024 * 1024


def _dl_base(req: Request):
    h = cfg().get("dl_host")
    return ("https://" + h) if h else str(req.base_url).rstrip("/")


def _dl_limpar():
    agora = time.time()
    for f in DL.glob("*"):
        try:
            if agora - f.stat().st_mtime > 86400: f.unlink()
        except OSError: pass


def _dl_nome(n):
    n = re.sub(r"[^A-Za-z0-9._-]", "_", str(n or "aurora"))[:60].strip("._") or "aurora"
    return n


@app.post("/dl")
async def dl_criar(req: Request):
    """Corpo JSON: {"video": id} (vídeo feito na GPU) ou {"nome": "x.jpg", "b64": "..."} (imagem/modelo que está no telemóvel)."""
    if not chave_ok(req): return erro(401, "Invalid API key", "invalid_api_key")
    try: d = await req.json()
    except ValueError: return erro(400, "JSON inválido", "invalid_request_error")
    if d.get("video"):
        v = str(d["video"])
        if not _VIDID.match(v): return erro(400, "id de vídeo inválido", "invalid_request_error")
        return {"url": _dl_base(req) + "/dl/video/" + v}
    nome = _dl_nome(d.get("nome")); ext = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
    if ext not in _TIPOS: return erro(400, "tipo de ficheiro não suportado", "invalid_request_error")
    b64 = str(d.get("b64") or "")
    if len(b64) > DL_MAX * 4 // 3 + 8: return erro(413, "ficheiro grande demais", "too_large")
    try: dados = base64.b64decode(b64, validate=True)
    except ValueError: return erro(400, "base64 inválido", "invalid_request_error")
    if not dados: return erro(400, "ficheiro vazio", "invalid_request_error")
    DL.mkdir(parents=True, exist_ok=True); os.chmod(DL, 0o700); _dl_limpar()
    tok = secrets.token_urlsafe(18)
    (DL / (tok + "--" + nome)).write_bytes(dados)
    return {"url": _dl_base(req) + "/dl/" + tok}


@app.get("/dl/{tok}")
async def dl_ficheiro(tok: str):
    if not _TOK.match(tok): return erro(404, "Não encontrado", "not_found")
    f = next(iter(DL.glob(tok + "--*")), None)
    if f is None or time.time() - f.stat().st_mtime > 86400: return erro(404, "O ficheiro expirou (fica 24 h).", "not_found")
    nome = f.name.split("--", 1)[1]
    return FileResponse(f, media_type=_TIPOS.get(nome.rsplit(".", 1)[-1].lower(), "application/octet-stream"), filename=nome)


@app.get("/dl/video/{vid}")
async def dl_video(vid: str):
    if not _VIDID.match(vid): return erro(404, "Não encontrado", "not_found")
    b = base()
    if b is None: return erro(503, "A GPU está desligada: liga a Aurora e tenta outra vez.", "gpu_desligada")
    cli = httpx.AsyncClient(timeout=httpx.Timeout(300, connect=15))
    try: r = await cli.send(cli.build_request("GET", b + "/v1/aurora/videos/%s/content" % vid), stream=True)
    except httpx.HTTPError:
        await cli.aclose(); return erro(502, "A GPU não respondeu.", "gpu_sem_resposta")
    if r.status_code != 200:
        await r.aclose(); await cli.aclose(); return erro(404, "O vídeo já não existe (fica 24 h).", "not_found")
    h = {"Content-Disposition": 'attachment; filename="aurora-video-%s.mp4"' % vid[:8]}
    if r.headers.get("content-length"): h["Content-Length"] = r.headers["content-length"]
    async def corpo():
        try:
            async for c in r.aiter_bytes(): yield c
        finally: await r.aclose(); await cli.aclose()
    return StreamingResponse(corpo(), media_type="video/mp4", headers=h)
