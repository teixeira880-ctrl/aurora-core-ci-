"""Espaço Tigris da Aurora (compatível com S3), só para a base de conhecimento e evidências da Aurora.

Credenciais: C:\\temp\\aurora-run\\secrets\\tigris.env (ou variáveis de ambiente), nunca no repositório nem nos registos.
A chave deve estar limitada ao espaço da Aurora (papel Editor); este módulo recusa nomes de espaço que não comecem por «aurora».
Assinatura AWS SigV4 implementada com a biblioteca padrão (sem boto3).
"""
import datetime
import hashlib
import hmac
import os
import urllib.parse
import urllib.request
from pathlib import Path

CRED_FILE = Path(os.environ.get("AUA_TIGRIS_ENV") or r"C:\temp\aurora-run\secrets\tigris.env")
ENDPOINT_HOST = "t3.storage.dev"
REGION = "auto"


class TigrisError(Exception):
    pass


def credenciais():
    v = {k: os.environ.get(k, "") for k in ("TIGRIS_ACCESS_KEY_ID", "TIGRIS_SECRET_ACCESS_KEY", "TIGRIS_BUCKET")}
    if CRED_FILE.is_file():
        for line in CRED_FILE.read_text(encoding="utf-8-sig").splitlines():
            k, _, val = line.partition("=")
            if k.strip() in v and not v[k.strip()]:
                v[k.strip()] = val.strip().strip('"')
    if not (v["TIGRIS_ACCESS_KEY_ID"] and v["TIGRIS_SECRET_ACCESS_KEY"] and v["TIGRIS_BUCKET"]):
        raise TigrisError("Tigris não configurado (falta %s)" % CRED_FILE)
    if not v["TIGRIS_BUCKET"].lower().startswith("aurora"):
        raise TigrisError("espaço recusado: a Aurora só usa espaços cujo nome começa por «aurora» (nunca os da ConstruPilot)")
    return v


def _h(key, msg):
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def assinar(method, host, path, query, headers, payload_sha, access, secret, when, region=REGION, service="s3"):
    """Devolve o cabeçalho Authorization SigV4. `headers` já inclui host e x-amz-*; `when` é datetime UTC."""
    amz = when.strftime("%Y%m%dT%H%M%SZ"); day = when.strftime("%Y%m%d")
    hs = {k.lower().strip(): " ".join(str(v).split()) for k, v in headers.items()}
    names = sorted(hs)
    canon_headers = "".join("%s:%s\n" % (n, hs[n]) for n in names)
    signed = ";".join(names)
    q = "&".join("%s=%s" % (urllib.parse.quote(k, safe="-_.~"), urllib.parse.quote(str(v), safe="-_.~")) for k, v in sorted(query.items()))
    canon = "\n".join([method, urllib.parse.quote(path, safe="/-_.~"), q, canon_headers, signed, payload_sha])
    scope = "%s/%s/%s/aws4_request" % (day, region, service)
    sts = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canon.encode("utf-8")).hexdigest()])
    k = _h(_h(_h(_h(("AWS4" + secret).encode("utf-8"), day), region), service), "aws4_request")
    sig = hmac.new(k, sts.encode("utf-8"), hashlib.sha256).hexdigest()
    return "AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s" % (access, scope, signed, sig)


def _pedido(method, key="", body=b"", query=None, timeout=60):
    c = credenciais()
    host = "%s.%s" % (c["TIGRIS_BUCKET"], ENDPOINT_HOST)
    path = "/" + key.lstrip("/")
    query = query or {}
    when = datetime.datetime.now(datetime.timezone.utc)
    sha = hashlib.sha256(body).hexdigest()
    headers = {"host": host, "x-amz-date": when.strftime("%Y%m%dT%H%M%SZ"), "x-amz-content-sha256": sha}
    headers["Authorization"] = assinar(method, host, path, query, {k: v for k, v in headers.items()}, sha,
                                       c["TIGRIS_ACCESS_KEY_ID"], c["TIGRIS_SECRET_ACCESS_KEY"], when)
    url = "https://%s%s%s" % (host, urllib.parse.quote(path, safe="/-_.~"), ("?" + urllib.parse.urlencode(sorted(query.items()))) if query else "")
    req = urllib.request.Request(url, data=body if method == "PUT" else None, method=method,
                                 headers={k: v for k, v in headers.items() if k != "host"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        raise TigrisError("HTTP %d em %s %s: %s" % (e.code, method, key or "/", e.read()[:300].decode("utf-8", "replace")))


def put(key, data):
    return _pedido("PUT", key, data if isinstance(data, bytes) else data.encode("utf-8"))[0]


def get(key):
    return _pedido("GET", key)[1]


def listar(prefixo=""):
    import re
    _, xml = _pedido("GET", "", query={"list-type": "2", "prefix": prefixo})
    return re.findall(r"<Key>([^<]+)</Key>", xml.decode("utf-8", "replace"))
