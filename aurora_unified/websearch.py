"""Pesquisa na internet independente do fornecedor (Genesis fase II, fase E). Desligada por omissão (extras.WEB_ON).

O que este módulo garante, com testes em tests/test_p2_websearch.py (fornecedores simulados; nenhuma pesquisa real):
- privacidade: a pergunta sai SEM emails, telefones, NIF/NIPC, IBAN, cartões e URLs com credenciais (redact), cortada a 300
  caracteres; nada mais do pedido (ficheiros, histórico, identidade) é enviado ao fornecedor;
- resultados só com URL http(s) público: sem credenciais, sem IP privado/loopback/link-local, sem portas estranhas;
  parâmetros de rastreio removidos; duplicados fora;
- SSRF: o módulo NÃO abre os URLs dos resultados (só usa título e excerto dados pelo fornecedor). public_url() é o
  validador a usar se um dia houver leitura de páginas: resolve o nome e recusa qualquer endereço não público;
- prompt injection: excertos limpos (caracteres de controlo, marcas de papel, instruções típicas) e entregues ao modelo
  como dados numerados, nunca como instruções;
- limites: por cliente (por minuto) e global (por minuto e por dia, controlo de custos); tempo máximo por fornecedor;
- cache em memória com validade curta (sem persistência em disco = retenção limitada ao processo);
- citações verificáveis: cada fonte tem n, título, URL e data de publicação (ou «desconhecida»); citações [n] da
  resposta que não existam são retiradas e assinaladas;
- fontes possivelmente contraditórias: números diferentes associados à mesma palavra da pergunta (heurística, assinalada
  como tal; não decide quem tem razão).
"""
import collections, hashlib, ipaddress, re, socket, threading, time, unicodedata
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

MAX_QUERY = 300
MAX_RESULTS = 6
PER_CLIENT_MIN = 10
GLOBAL_MIN = 60
GLOBAL_DAY = 2000
CACHE_TTL = 900
CACHE_MAX = 256
TRACKING = re.compile(r"^(utm_\w+|fbclid|gclid|mc_cid|mc_eid|igshid|ref_src)$", re.I)


class Unavailable(Exception): pass
class Limited(Exception): pass


# ---------------------------------------------------------------- privacidade
_RX = [
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[email]"),
    (re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b"), "[iban]"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[cartao]"),
    (re.compile(r"(?<!\d)(?:\+|00)\d{1,3}[ -]?\d{2,4}(?:[ -]?\d{2,4}){2,4}(?!\d)"), "[telefone]"),
    (re.compile(r"(?<![\d,.])9\d{2}[ -]?\d{3}[ -]?\d{3}(?![\d,.])"), "[telefone]"),
    (re.compile(r"(?<![\d,.])[1-35-9]\d{8}(?![\d,.])"), "[nif]"),
    (re.compile(r"(?<!\d)\d{4}-\d{3}(?!\d)"), "[codigo-postal]"),
    (re.compile(r"(?<![\d,.])[29]\d[ -]\d{3}[ -]\d{2}[ -]\d{2}(?![\d,.])"), "[telefone]"),   # 21 345 67 89
    (re.compile(r"(?<![\d,.])0\d(?: \d{2}){4}(?![\d,.])"), "[telefone]"),                    # 06 12 34 56 78
    (re.compile(r"(?<!\d)\d{1,2}[/.-]\d{1,2}[/.-](?:19|20)\d{2}(?!\d)"), "[data]"),
    (re.compile(r"\b(?:rua|avenida|av\.|travessa|largo|pra[cç]a|estrada|beco|alameda|calçada|rue|avenue|calle)\s+(?:d[aeo]s?\s+)?[\w'’.-]+(?:\s+[\w'’.-]+){0,3}(?:,?\s*(?:n\.?[ºo]?\s*)?\d{1,4})?", re.I), "[morada]"),
    (re.compile(r"\b(?:chamo-me|o meu nome [ée]|my name is|je m'appelle|me llamo)\s+[A-ZÀ-Ý][\w'’-]+(?:\s+[A-ZÀ-Ý][\w'’-]+){0,3}", re.I), "[nome]"),
    (re.compile(r"https?://[^\s/]*:[^\s/]*@\S+"), "[url]"),
    (re.compile(r"\b(?:sk|pk|ghp|xox[bap]|AKIA)[-_A-Za-z0-9]{12,}\b"), "[segredo]"),
]


def redact(q):
    q = unicodedata.normalize("NFC", str(q or ""))
    for rx, tag in _RX: q = rx.sub(tag, q)
    return re.sub(r"\s+", " ", q).strip()[:MAX_QUERY]


# ---------------------------------------------------------------- URLs
def _public_ip(ip):
    a = ipaddress.ip_address(ip)
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved or a.is_unspecified
                or (a.version == 6 and a.ipv4_mapped is not None and not _public_ip(str(a.ipv4_mapped))))


def clean_url(url):
    """URL de resultado aceitável (http/https, sem credenciais, porta normal, host não interno) ou None. Sem rede."""
    try: u = urlsplit(str(url or "").strip())
    except ValueError: return None
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password: return None
    if any(ord(c) < 33 for c in url) or len(url) > 2000: return None
    try:
        if u.port not in (None, 80, 443): return None
    except ValueError: return None
    h = u.hostname.lower().rstrip(".")
    if h in ("localhost",) or h.endswith((".local", ".internal", ".localhost", ".lan", ".home.arpa")): return None
    try:
        if not _public_ip(h): return None
    except ValueError:
        if "." not in h: return None          # nome sem domínio (intranet)
    q = urlencode([(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if not TRACKING.match(k)])
    return urlunsplit((u.scheme, u.netloc.lower(), u.path or "/", q, ""))


def public_url(url, resolve=socket.getaddrinfo):
    """Para leitura futura de páginas (hoje não usada): clean_url + TODOS os endereços do nome têm de ser públicos.
    Quem ler a página deve ligar a esse endereço validado e não seguir redirecionamentos sem voltar a chamar isto."""
    c = clean_url(url)
    if c is None: return None
    u = urlsplit(c)
    try: infos = resolve(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except OSError: return None
    ips = {i[4][0] for i in infos}
    return c if ips and all(_public_ip(ip) for ip in ips) else None


# ---------------------------------------------------------------- injeção
_INJ = re.compile(r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions|messages|rules)|ignora (as )?instru[çc][õo]es"
                  r"|disregard (the )?(system|previous)|you are now|a partir de agora (és|é)|system prompt|</?(system|assistant|user|tool)>"
                  r"|<\|[a-z_]+\|>|\[/?INST\]|^\s*(system|assistant)\s*:", re.I | re.M)


def sanitize(text, limit=400):
    t = "".join(ch for ch in str(text or "") if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    t = _INJ.sub("[removido]", t)
    return re.sub(r"\s+", " ", t).strip()[:limit]


def _date(v):
    if not v: return None
    s = str(v).strip()
    for f in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            d = datetime.strptime(s[:25].replace("Z", "+0000"), f)
            return d.date().isoformat()
        except ValueError: continue
    return None


# ---------------------------------------------------------------- limites e cache
class Limits:
    def __init__(self, per_client=PER_CLIENT_MIN, global_min=GLOBAL_MIN, global_day=GLOBAL_DAY, clock=time.time):
        self.pc, self.gm, self.gd, self.clock = per_client, global_min, global_day, clock
        self.hits = collections.defaultdict(collections.deque); self.all = collections.deque(); self.day = (None, 0)
        self.lock = threading.Lock()

    def take(self, client):
        now = self.clock(); today = datetime.fromtimestamp(now, timezone.utc).date()
        with self.lock:
            if len(self.hits) > 10_000:   # clients que já não contam: não deixar o dicionário crescer sem limite
                for k in [k for k, d in self.hits.items() if not d or now - d[-1] > 60]: del self.hits[k]
            q = self.hits[client]
            for d in (q, self.all):
                while d and now - d[0] > 60: d.popleft()
            day, n = self.day if self.day[0] == today else (today, 0)
            if len(q) >= self.pc: raise Limited("client")
            if len(self.all) >= self.gm: raise Limited("global")
            if n >= self.gd: raise Limited("day")
            q.append(now); self.all.append(now); self.day = (day, n + 1)


class Cache:
    def __init__(self, ttl=CACHE_TTL, size=CACHE_MAX, clock=time.time):
        self.ttl, self.size, self.clock, self.d, self.lock = ttl, size, clock, collections.OrderedDict(), threading.Lock()

    def get(self, k):
        with self.lock:
            v = self.d.get(k)
            if v is None or self.clock() - v[0] > self.ttl: self.d.pop(k, None); return None
            return v[1]

    def put(self, k, v):
        with self.lock:
            self.d[k] = (self.clock(), v); self.d.move_to_end(k)
            while len(self.d) > self.size: self.d.popitem(last=False)


# ---------------------------------------------------------------- pesquisa
class Search:
    """providers: [(motor, fn(query, lang) -> [{"titulo"|"title", "url", "excerto"|"content", "publishedDate"?}])], por ordem."""
    def __init__(self, providers, limits=None, cache=None, timeout=10):
        self.providers, self.limits, self.cache, self.timeout = providers, limits or Limits(), cache or Cache(), timeout

    def run(self, query, lang, client):
        q = redact(query)
        if len(q) < 2: raise Unavailable("empty query")
        key = hashlib.sha256(("%s|%s" % (lang, q)).encode()).hexdigest()
        hit = self.cache.get(key)
        if hit is not None: return hit
        self.limits.take(client)
        err = None
        for motor, fn in self.providers:
            try: raw = fn(q, lang) or []
            except Exception as e: err = e; continue
            out = self._clean(raw)
            res = (out, motor, q); self.cache.put(key, res); return res
        raise Unavailable(type(err).__name__ if err else "no provider")

    @staticmethod
    def _clean(raw):
        out, seen = [], set()
        for x in raw:
            url = clean_url(x.get("url") or x.get("href"))
            if not url or url in seen: continue
            seen.add(url)
            out.append({"n": len(out) + 1, "titulo": sanitize(x.get("titulo") or x.get("title"), 160), "url": url,
                        "excerto": sanitize(x.get("excerto") or x.get("content") or x.get("body"), 400),
                        "publicado": _date(x.get("publishedDate") or x.get("published") or x.get("date"))})
            if len(out) == MAX_RESULTS: break
        return out


def context(fontes):
    """Bloco de dados para o modelo: numerado, com data, delimitado; os excertos já vêm limpos."""
    return "\n".join("[%d] %s — %s (publicado: %s)\n%s" % (f["n"], f["titulo"], f["url"], f["publicado"] or "data desconhecida", f["excerto"])
                     for f in fontes)


def check_citations(answer, fontes):
    """Retira citações [n] que não correspondem a nenhuma fonte; devolve (texto, citadas, inválidas)."""
    valid = {f["n"] for f in fontes}; cited, bad = [], []
    def sub(m):
        n = int(m.group(1))
        if n in valid:
            if n not in cited: cited.append(n)
            return m.group(0)
        bad.append(n); return ""
    return re.sub(r"\[(\d{1,2})\]", sub, answer or ""), cited, bad


_NUM = re.compile(r"(\d+(?:[.,]\d+)?)\s*(%|°c|ºc|€|eur|euros?|anos?|years?|km|m|kg|t)?", re.I)


def contradictions(query, fontes):
    """Heurística: para cada palavra (>3 letras) da pergunta, os números (com unidade) que aparecem logo a seguir nos
    excertos; se fontes diferentes dão números diferentes para a mesma palavra, assinala. Não decide quem tem razão."""
    words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 3 and not w.isdigit()}
    seen = collections.defaultdict(dict)
    for f in fontes:
        t = f["excerto"].lower()
        for w in words:
            for m in re.finditer(re.escape(w) + r"\W{1,20}?(?:\w+\W+){0,3}?" + _NUM.pattern, t, re.I):
                seen[w].setdefault((m.group(1).replace(",", "."), (m.group(2) or "").lower()), set()).add(f["n"])
    out = []
    for w, vals in seen.items():
        if len(vals) > 1 and len({n for s in vals.values() for n in s}) > 1:
            out.append({"palavra": w, "valores": {"%s%s" % v: sorted(s) for v, s in vals.items()}})
    return out
