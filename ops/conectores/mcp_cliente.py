"""Cliente MCP (Streamable HTTP) da Aurora — conectores personalizados.
Segurança: só https, nunca endereços internos (resolve o DNS e exige IP público), tempo limite curto, respostas cortadas,
resultados das ferramentas tratados como DADOS (nunca instruções). Ferramentas marcadas como destrutivas só correm se o
pedido do utilizador nomear a ferramenta; com autorização «perguntar», só ferramentas de leitura (readOnlyHint)."""
import ipaddress, json, socket, urllib.parse
import httpx

PROTO = "2025-06-18"
MAX_TOOLS, MAX_RES = 40, 8000


class ErroMCP(Exception): pass


def validar_url(url):
    u = urllib.parse.urlparse(str(url or "").strip())
    if u.scheme != "https" or not u.hostname: raise ErroMCP("o endereço tem de começar por https://")
    try: ips = {ai[4][0] for ai in socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)}
    except OSError: raise ErroMCP("não encontrei o servidor %s" % u.hostname)
    for ip in ips:
        if not ipaddress.ip_address(ip.split("%")[0]).is_global: raise ErroMCP("endereço interno recusado")
    return u.geturl()


def _ler(r):
    """Resposta JSON-RPC em JSON simples ou em SSE (event-stream)."""
    ct = r.headers.get("content-type", "")
    if "text/event-stream" in ct:
        for linha in r.text.splitlines():
            if linha.startswith("data:"):
                try:
                    d = json.loads(linha[5:].strip())
                    if isinstance(d, dict) and ("result" in d or "error" in d): return d
                except ValueError: continue
        return {}
    try: return r.json()
    except ValueError: return {}


class Sessao:
    def __init__(self, url, token=None, timeout=20):
        self.url, self.token, self.sid, self.n = validar_url(url), (token or "").strip(), None, 0
        self.cli = httpx.AsyncClient(timeout=timeout, follow_redirects=False)

    async def _post(self, metodo, params=None, notificacao=False):
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.token: h["Authorization"] = "Bearer " + self.token
        if self.sid: h["Mcp-Session-Id"] = self.sid
        if self.n: h["MCP-Protocol-Version"] = PROTO
        corpo = {"jsonrpc": "2.0", "method": metodo, **({"params": params} if params is not None else {})}
        if not notificacao: self.n += 1; corpo["id"] = self.n
        r = await self.cli.post(self.url, json=corpo, headers=h)
        if r.status_code in (401, 403): raise ErroMCP("o servidor recusou o acesso (token?)")
        if r.status_code >= 400: raise ErroMCP("o servidor respondeu %d" % r.status_code)
        self.sid = r.headers.get("mcp-session-id") or self.sid
        if notificacao: return None
        d = _ler(r)
        if "error" in d: raise ErroMCP("erro do servidor: %s" % str(d["error"].get("message", d["error"]))[:160])
        return d.get("result") or {}

    async def abrir(self):
        info = await self._post("initialize", {"protocolVersion": PROTO, "capabilities": {}, "clientInfo": {"name": "aurora", "version": "1.21"}})
        await self._post("notifications/initialized", notificacao=True)
        return (info.get("serverInfo") or {}).get("name") or "servidor MCP"

    async def ferramentas(self):
        r = await self._post("tools/list", {})
        return [t for t in (r.get("tools") or []) if isinstance(t, dict) and t.get("name")][:MAX_TOOLS]

    async def chamar(self, nome, args):
        r = await self._post("tools/call", {"name": nome, "arguments": args or {}})
        partes = []
        for c in r.get("content") or []:
            if c.get("type") == "text": partes.append(str(c.get("text", "")))
            elif c.get("type") == "resource": partes.append(str((c.get("resource") or {}).get("text", ""))[:2000])
        if not partes and r.get("structuredContent") is not None: partes.append(json.dumps(r["structuredContent"], ensure_ascii=False))
        return "\n".join(partes)[:MAX_RES], bool(r.get("isError"))

    async def fechar(self):
        await self.cli.aclose()


def resumo_ferramentas(tools):
    out = []
    for t in tools:
        props = ((t.get("inputSchema") or {}).get("properties") or {})
        args = ", ".join("%s:%s" % (k, (v or {}).get("type", "?")) for k, v in list(props.items())[:8])
        out.append("- %s(%s): %s" % (t["name"], args, str(t.get("description") or "")[:200].replace("\n", " ")))
    return "\n".join(out)


def permitida(t, texto, autorizacao):
    a = t.get("annotations") or {}
    if autorizacao == "perguntar" and not a.get("readOnlyHint"): return False
    if a.get("destructiveHint") and t["name"].lower() not in (texto or "").lower(): return False
    return True
