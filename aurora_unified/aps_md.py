"""Autodesk APS Model Derivative for RVT / RFA / NWD / NWC / DGN: elements, categories and quantities from the native model.

Same APS app as ConstruPilot (engines/autodesk_md.py), but separate code and a separate bucket: ConstruPilot is not touched.
Rules:
- credentials are read only from a local file (default C:\\temp\\aurora-run\\secrets\\aps.env) or the environment; never logged or returned;
- one translation per file hash (translations use Autodesk cloud credits); a pending or uncertain job is never resubmitted;
- results are cached on disk by hash, so a second question about the same file costs nothing;
- quantities come from the element properties Autodesk returns (Dimensions: Length/Area/Volume); nothing is inferred.
"""
import asyncio
import base64
import hashlib
import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx

import config

KINDS = {"rvt": "Revit", "rfa": "Família Revit", "nwd": "Navisworks", "nwc": "Navisworks (cache)", "dgn": "MicroStation"}
TOKEN_URL = "https://developer.api.autodesk.com/authentication/v2/token"
OSS = "https://developer.api.autodesk.com/oss/v2"
MD = "https://developer.api.autodesk.com/modelderivative/v2"
SCOPES = "bucket:create bucket:read data:create data:read data:write"
POLL_SECONDS, POLL_BUDGET = 6, 150          # one run waits at most ~2.5 min; the next question resumes the same job
MAX_OBJECTS = 50000
CACHE = config.DATA / "aps_cache"
CRED_FILE = Path(os.environ.get("AUA_APS_FILE") or config.AURORA.parent / "aurora-run" / "secrets" / "aps.env")
_token, _lock = {}, asyncio.Lock()


class ApsError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message); self.code = code


def credentials():
    vals = {k: os.environ.get(k, "").strip() for k in ("APS_CLIENT_ID", "APS_CLIENT_SECRET")}
    if not all(vals.values()) and CRED_FILE.is_file():
        for line in CRED_FILE.read_text(encoding="utf-8-sig").splitlines():
            k, _, v = line.partition("=")
            if k.strip() in vals and not vals[k.strip()]: vals[k.strip()] = v.strip().strip('"')
    return vals if all(vals.values()) else None


def configured():
    return credentials() is not None


def bucket_key(client_id):
    return "aurora-md-" + hashlib.sha256(client_id.encode()).hexdigest()[:16]   # globally unique, lowercase, not the client id


def _client():
    return httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10), follow_redirects=False, trust_env=False)


async def token():
    cred = credentials()
    if not cred: raise ApsError("not_configured", "Autodesk APS não configurado neste PC.")
    fp = hashlib.sha256((cred["APS_CLIENT_ID"] + "|" + cred["APS_CLIENT_SECRET"]).encode()).hexdigest()
    async with _lock:
        if _token.get("fp") == fp and _token.get("exp", 0) > time.monotonic() + 60: return _token["v"]
        try:
            async with _client() as h:
                r = await h.post(TOKEN_URL, auth=(cred["APS_CLIENT_ID"], cred["APS_CLIENT_SECRET"]), data={"grant_type": "client_credentials", "scope": SCOPES})
            d = r.json() if r.is_success else {}
        except (httpx.HTTPError, ValueError):
            raise ApsError("auth_unavailable", "Autenticação Autodesk indisponível.") from None
        if not isinstance(d.get("access_token"), str): raise ApsError("auth_failed", "A Autodesk recusou as credenciais APS (HTTP %s)." % r.status_code)
        _token.update(v=d["access_token"], exp=time.monotonic() + int(d.get("expires_in", 3000)), fp=fp)
        return _token["v"]


async def req(method, url, accepted=(), **kw):
    t = await token()
    try:
        async with _client() as h:
            r = await h.request(method, url, headers={"Authorization": "Bearer " + t}, **kw)
    except httpx.HTTPError:
        raise ApsError("transport", "Ligação à Autodesk interrompida (nada é relançado automaticamente).") from None
    if r.is_success or r.status_code in accepted: return r
    raise ApsError("http_%d" % r.status_code, "A Autodesk recusou a operação (HTTP %d)." % r.status_code)


def _safe_s3(url):
    p = urlsplit(url); host = (p.hostname or "").lower()
    if p.scheme != "https" or p.username or not any(host == d or host.endswith("." + d) for d in ("amazonaws.com", "autodesk.com", "cloudfront.net")):
        raise ApsError("unsafe_url", "Endereço de armazenamento Autodesk recusado.")


async def upload(data, object_key):
    bk = bucket_key(credentials()["APS_CLIENT_ID"])
    r = await req("GET", "%s/buckets/%s/details" % (OSS, bk), accepted=(404, 403))
    if r.status_code != 200:
        r = await req("POST", OSS + "/buckets", json={"bucketKey": bk, "policyKey": "transient"}, accepted=(409,))
        if r.status_code == 409: raise ApsError("bucket_taken", "O nome do armazenamento Autodesk já pertence a outra aplicação.")
    obj = "%s/buckets/%s/objects/%s" % (OSS, bk, quote(object_key, safe=""))
    s = (await req("GET", obj + "/signeds3upload", params={"parts": 1, "minutesExpiration": 30})).json()
    if len(s.get("urls", [])) != 1 or not s.get("uploadKey"): raise ApsError("upload_contract", "Preparação do envio Autodesk impossível.")
    _safe_s3(s["urls"][0])
    try:
        async with _client() as h:
            p = await h.put(s["urls"][0], content=data, timeout=300)
    except httpx.HTTPError:
        raise ApsError("upload_failed", "Envio do ficheiro para a Autodesk interrompido.") from None
    if not p.is_success: raise ApsError("upload_failed", "Envio do ficheiro para a Autodesk recusado.")
    d = (await req("POST", obj + "/signeds3upload", json={"uploadKey": s["uploadKey"]})).json()
    return d.get("objectId") or "urn:adsk.objects:os.object:%s/%s" % (bk, object_key)


def urn_of(object_id):
    return base64.urlsafe_b64encode(object_id.encode()).decode().rstrip("=")


def _state_path(digest):
    CACHE.mkdir(parents=True, exist_ok=True); return CACHE / (digest + ".json")


def _load(digest):
    p = _state_path(digest)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def _save(digest, st):
    p = _state_path(digest); tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8"); tmp.replace(p)


# ------------------------------------------------------------------ quantities
UNIT = {"mm": 1e-3, "cm": 1e-2, "m": 1.0, "ft": 0.3048, "in": 0.0254, "'": 0.3048, '"': 0.0254}
NUM = re.compile(r"^\s*(-?[\d.,]+)\s*([a-zA-Z'\"]*)\s*(\^?\s*([23]))?\s*$")


def to_si(value, dim):
    """'5000.000 mm' → 5.0 (m); '13.5 m^2' → 13.5; '95.3 ft^3' → 2.70 (m3). Unknown unit → None (never guessed)."""
    if isinstance(value, (int, float)): return None          # bare number: unit unknown
    m = NUM.match(str(value).replace("²", "^2").replace("³", "^3"))
    if not m: return None
    txt, unit, power = m.group(1), m.group(2).lower(), int(m.group(4) or 1)
    if txt.count(",") == 1 and "." not in txt: txt = txt.replace(",", ".")
    try: n = float(txt.replace(",", ""))
    except ValueError: return None
    if unit in ("sqm",): unit, power = "m", 2
    if unit in ("sf", "sqft"): unit, power = "ft", 2
    if unit in ("cf",): unit, power = "ft", 3
    if unit not in UNIT or power != dim: return None
    return n * UNIT[unit] ** dim


RESUMO_VERSAO = 3
INST = re.compile(r"\[\d+\]\s*$")
PT = {"Walls": "Paredes", "Floors": "Pavimentos/lajes", "Doors": "Portas", "Windows": "Janelas", "Roofs": "Coberturas", "Ceilings": "Tetos",
      "Stairs": "Escadas", "Railings": "Guardas", "Columns": "Pilares", "Structural Columns": "Pilares estruturais",
      "Structural Framing": "Vigas", "Structural Foundations": "Fundações", "Curtain Panels": "Painéis de fachada-cortina",
      "Curtain Wall Mullions": "Montantes de fachada-cortina", "Furniture": "Mobiliário", "Plumbing Fixtures": "Aparelhos sanitários",
      "Rooms": "Compartimentos", "Generic Models": "Modelos genéricos", "Lighting Fixtures": "Iluminação", "Topography": "Topografia",
      "Ramps": "Rampas", "Casework": "Carpintaria", "Mechanical Equipment": "Equipamento mecânico", "Site": "Exterior",
      "Pipes": "Tubagens", "Pipe Fittings": "Acessórios de tubagem", "Pipe Accessories": "Válvulas e acessórios de tubagem",
      "Ducts": "Condutas", "Duct Fittings": "Acessórios de conduta", "Duct Accessories": "Registos e acessórios de conduta",
      "Flex Ducts": "Condutas flexíveis", "Flex Pipes": "Tubos flexíveis", "Air Terminals": "Difusores e grelhas",
      "Electrical Equipment": "Equipamento elétrico", "Electrical Fixtures": "Tomadas e aparelhagem", "Cable Trays": "Caminhos de cabos",
      "Conduits": "Tubos de cabos", "Sprinklers": "Sprinklers", "Spaces": "Espaços"}


def tree_index(tree):
    """objectid → (categoria, família, tipo) a partir da árvore de objetos (Model → categoria → família → tipo → instâncias).
    As propriedades da Autodesk não trazem a categoria Revit; a árvore traz."""
    idx = {}
    def walk(node, path):
        kids = node.get("objects") or []
        # o primeiro nó «Nome [id]» é o elemento; os filhos dele (painéis e montantes de fachada-cortina, lanços de escada, ...)
        # são subcomponentes e não contam como elementos da categoria
        if INST.search(node.get("name") or "") or not kids:
            if len(path) >= 1: idx[node.get("objectid")] = (path + [None, None, None])[:3]
            return
        for k in kids: walk(k, path + [k.get("name") or "?"])
    roots = tree if isinstance(tree, list) else [tree]
    for r in roots:
        for cat in r.get("objects") or []:   # filhos do nó "Model" = categorias
            walk(cat, [cat.get("name") or "?"])
    for oid, (c, f, t) in list(idx.items()):   # o próprio nó-folha entra no caminho: remove o nome da instância
        idx[oid] = (c, f if f and not f.endswith("]") else None, t if t and not t.endswith("]") else None)
    return idx


def category_of(obj):
    props = obj.get("properties") or {}
    for grp in ("__category__", "Item", "Identity Data", "Element", "Other"):
        g = props.get(grp)
        if isinstance(g, dict):
            for k in ("Category", "Catégorie", "Categoria", "Layer"):
                if isinstance(g.get(k), str) and g[k].strip(): return g[k].strip()
    return re.sub(r"\s*\[\d+\]$", "", obj.get("name") or "") or "(sem categoria)"


def summarize(collection, tree=None):
    idx = tree_index(tree) if tree else {}
    byid = {o.get("objectid"): o for o in collection[:MAX_OBJECTS]}
    ids = list(idx) if idx else list(byid)
    cats = defaultdict(lambda: {"n": 0, "comprimento_m": 0.0, "area_m2": 0.0, "volume_m3": 0.0, "com_medida": 0, "tipos": defaultdict(int)})
    for oid in ids:
        obj = byid.get(oid, {}); props = obj.get("properties") or {}
        if idx: cat, fam, typ = idx[oid]
        else:
            dims0 = props.get("Dimensions")
            if not isinstance(dims0, dict) or not dims0: continue   # sem árvore: só elementos com dimensões
            cat, fam, typ = category_of(obj), None, (props.get("Identity Data") or {}).get("Type Name")
        c = cats[cat]; c["n"] += 1
        dims = props.get("Dimensions") or props.get("Cotes") or props.get("Dimensões") or {}
        got = False
        if isinstance(dims, dict):
            for key, dim, field in (("Length", 1, "comprimento_m"), ("Area", 2, "area_m2"), ("Volume", 3, "volume_m3")):
                v = next((dims[k] for k in dims if k.lower() in (key.lower(), {"Length": "longueur", "Area": "surface", "Volume": "volume"}[key])), None)
                si = to_si(v, dim) if v is not None else None
                if si is not None: c[field] += si; got = True
        c["com_medida"] += got
        label = " / ".join(x for x in (fam, typ) if x) or re.sub(r"\s*\[\d+\]$", "", obj.get("name") or "")
        if label: c["tipos"][label] += 1
    out = []
    for name, c in sorted(cats.items(), key=lambda kv: -kv[1]["n"]):
        out.append({"categoria": name, "categoria_pt": PT.get(name), "elementos": c["n"], "com_medida": c["com_medida"],
                    "comprimento_m": round(c["comprimento_m"], 3), "area_m2": round(c["area_m2"], 3), "volume_m3": round(c["volume_m3"], 3),
                    "tipos": [list(t) for t in sorted(c["tipos"].items(), key=lambda kv: -kv[1])[:8]]})
    return out


def as_text(res):
    lines = ["MODELO TRADUZIDO PELA AUTODESK (Model Derivative), propriedades nativas dos elementos:"]
    for v in res.get("vistas", []):
        lines.append("Vista «%s» (%s): %d objetos com propriedades." % (v["nome"], v["papel"], v["objetos"]))
        for c in v["categorias"][:30]:
            q = ", ".join("%s %s" % (fmt(c[k]), u) for k, u in (("comprimento_m", "m"), ("area_m2", "m²"), ("volume_m3", "m³")) if c[k])
            nome = c["categoria"] + (" (%s)" % c["categoria_pt"] if c.get("categoria_pt") else "")
            lines.append("- %s: %d elementos%s%s" % (nome, c["elementos"], (" | total " + q) if q else "",
                         (" | tipos: " + "; ".join("%s ×%d" % (t[0][:45], t[1]) for t in c["tipos"][:2])) if c["tipos"] else ""))
    lines.append("Categorias = categorias Revit da árvore do modelo; contagens = instâncias. Sem total indicado = a Autodesk não deu essa medida.")
    lines.append("Totais = soma das propriedades Dimensions de cada elemento (valores do modelo, não medições sobre desenho).")
    return "\n".join(lines)


def fmt(x):
    return ("%.2f" % x).replace(".", ",")


# ------------------------------------------------------------------ main path
async def extract(data, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in KINDS: raise ApsError("unsupported", "Formato não enviado para a Autodesk: .%s" % ext)
    digest = hashlib.sha256(data).hexdigest()
    st = _load(digest) or {"sha256": digest, "ext": ext, "status": "new"}
    if st["status"] == "success" and st.get("resumo_versao") == RESUMO_VERSAO: return {**st, "cache": True}
    if st["status"] == "success": return await _finish(digest, st)   # resumo antigo: relê metadados e propriedades (sem nova tradução)
    if st["status"] in ("new", "failed_before_submit"):
        st["status"] = "uploading"; _save(digest, st)
        try:
            st["urn"] = urn_of(await upload(data, "aurora-%s.%s" % (digest[:24], ext)))
        except Exception as e:   # nothing was submitted: safe to try again later
            st["status"] = "failed_before_submit"; _save(digest, st)
            if isinstance(e, ApsError): raise
            raise ApsError("upload_failed", "Envio para a Autodesk falhou; nenhuma tradução foi lançada.") from None
        st["status"] = "uploaded"; _save(digest, st)
    if st["status"] == "uploading":   # interrupted mid-upload: object may be partial, no job exists → upload again
        st["status"] = "failed_before_submit"; _save(digest, st)
        raise ApsError("retry", "O envio anterior foi interrompido; volte a perguntar para reenviar (nenhuma tradução foi lançada).")
    if st["status"] in ("uploaded", "pending"):
        return await _finish(digest, st)
    if st["status"] == "failed":
        raise ApsError("translation_failed", "A Autodesk já recusou este ficheiro: " + "; ".join(st.get("messages", [])[:2]))
    raise ApsError("state", "Estado de tradução desconhecido: " + st["status"])


async def _submit_job(digest, st):
    """Only called when the manifest says no job exists (404): never a second paid translation."""
    await req("POST", MD + "/designdata/job", json={"input": {"urn": st["urn"]},
              "output": {"formats": [{"type": "svf2", "views": ["2d", "3d"]}]}}, accepted=(200, 201))
    st["status"] = "pending"; st["submitted"] = time.time(); _save(digest, st)


async def _finish(digest, st):
    t0 = time.monotonic()
    while True:
        r = await req("GET", "%s/designdata/%s/manifest" % (MD, st["urn"]), accepted=(202, 404))
        if r.status_code == 404:
            if st["status"] == "pending" and time.time() - st.get("submitted", 0) < 120:   # manifest can lag right after submit
                await asyncio.sleep(POLL_SECONDS); continue
            await _submit_job(digest, st); await asyncio.sleep(POLL_SECONDS); continue
        m = r.json()
        if m.get("status") == "success": break
        if m.get("status") in ("failed", "timeout"):
            msgs = [x.get("message") for d in m.get("derivatives", []) for x in d.get("messages", []) if x.get("message")]
            st.update(status="failed", messages=[re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(x))).strip()[:200] for x in msgs[:3]]); _save(digest, st)
            raise ApsError("translation_failed", "A Autodesk não conseguiu traduzir o ficheiro: " + "; ".join(st["messages"][:2]))
        if time.monotonic() - t0 > POLL_BUDGET:
            st["progresso"] = m.get("progress"); _save(digest, st)
            raise ApsError("pending", "Tradução Autodesk em curso (%s). Volte a perguntar daqui a pouco: não é lançada outra tradução." % (m.get("progress") or "a processar"))
        await asyncio.sleep(POLL_SECONDS)
    views = (await req("GET", "%s/designdata/%s/metadata" % (MD, st["urn"]))).json().get("data", {}).get("metadata", [])
    out = []
    for v in [v for v in views if v.get("role") == "3d"][:2] or views[:2]:
        coll = []
        for _ in range(15):
            r = await req("GET", "%s/designdata/%s/metadata/%s/properties" % (MD, st["urn"], v["guid"]), params={"forceget": "true"}, accepted=(202,))
            if r.status_code == 200: coll = r.json().get("data", {}).get("collection", []); break
            await asyncio.sleep(4)
        tree = None
        for _ in range(15):
            r = await req("GET", "%s/designdata/%s/metadata/%s" % (MD, st["urn"], v["guid"]), params={"forceget": "true"}, accepted=(202,))
            if r.status_code == 200: tree = (r.json().get("data") or {}).get("objects"); break
            await asyncio.sleep(4)
        out.append({"nome": v.get("name") or "?", "papel": v.get("role") or "?", "objetos": len(coll), "arvore": bool(tree),
                    "categorias": summarize(coll, tree)})
        try:   # propriedades em bruto, para auditar as somas sem nova tradução
            import gzip
            with gzip.open(CACHE / ("%s.%s.raw.json.gz" % (digest, v.get("guid", "v"))), "wt", encoding="utf-8") as fh: json.dump({"collection": coll, "tree": tree}, fh)
        except OSError: pass
    st.update(status="success", vistas=out, concluido=time.time(), resumo_versao=RESUMO_VERSAO); st.pop("progresso", None); _save(digest, st)
    return {**st, "cache": False}
