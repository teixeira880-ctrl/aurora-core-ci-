"""Settings. Secrets arrive via environment at start-up and are kept in memory only."""
import os
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
AURORA = ROOT.parent
DATA = Path(os.environ.get("AUA_DATA") or ROOT / "data")
LOGS = Path(os.environ.get("AUA_LOGS") or ROOT / "logs")


def _int(name, default):
    return int(os.environ.get("AUA_" + name, default))


def _loopback(url):
    if urlparse(url).hostname not in ("127.0.0.1", "localhost"):
        raise SystemExit("internal services must be loopback: " + url)
    return url.rstrip("/")


CORE_URL = _loopback(os.environ.get("AUA_CORE_URL", "http://127.0.0.1:8000"))
WORKER_URL = _loopback(os.environ.get("AUA_WORKER_URL", "http://127.0.0.1:8002"))
CORE_KEY = os.environ.pop("AUA_CORE_KEY", "")          # never written to disk or logs
WORKER_TOKEN = os.environ.pop("AUA_WORKER_TOKEN", "")

MAX_BODY = _int("MAX_BODY", 1_800_000)                 # below the core Guardian cap (2 MiB)
MAX_FILE = _int("MAX_FILE", 8 * 1024 * 1024)           # rc_pdf worker limit is 8 MiB
MAX_CONTEXT_CHARS = _int("MAX_CONTEXT_CHARS", 24_000)  # conservative; Ollama context is unverified
MAX_TOKENS_CAP = _int("MAX_TOKENS_CAP", 1024)
DEFAULT_MAX_TOKENS = 512
MAX_MESSAGES = 200
MAX_TOOLS = 160
QUEUE_WAIT = _int("QUEUE_WAIT", 20)                    # s; wait + generation stays under ~100 s
GEN_TIMEOUT = _int("GEN_TIMEOUT", 75)
MAX_QUEUE = _int("MAX_QUEUE", 2)
FAIR_GAP = float(os.environ.get("AUA_FAIR_GAP", "0"))     # no longer needed: the core now has a fair queue
FILE_TTL = _int("FILE_TTL", 3600)
TASK_TTL = _int("TASK_TTL", 3600)
RATE_LIGHT = _int("RATE_LIGHT", 60)
DEFAULT_RATE_CHAT = _int("RATE_CHAT", 10)
FAIL_LIMIT = 30                                         # legacy name; per-client limit now in authlimit (AUA_FAIL_PER_CLIENT)
CORE_ALIASES = {"aurora-fast": "granite3.3:2b", "aurora-pro": "qwen3:4b-instruct-2507-q4_K_M"}  # informational
from aua_defs import SCOPES, DEFAULT_SCOPES, CHANNEL   # files/documents/vision/plans/memory must be granted explicitly
MAX_FILE_BIM = _int("MAX_FILE_BIM", 100 * 1024 * 1024)  # RVT/NWD/DGN go to Autodesk APS, not to the local workers
BIM_EXT = (".rvt", ".rfa", ".nwd", ".nwc", ".dgn")
MAX_UPLOAD = _int("MAX_UPLOAD", MAX_FILE_BIM + 2 * 1024 * 1024)   # ONLY multipart POST /v1/files (raw bytes, BIM up to MAX_FILE_BIM)
MAX_UPLOAD_OTHER = _int("MAX_UPLOAD_OTHER", 12 * 1024 * 1024)       # every other upload body (JSON/base64, analyze, run, tasks): the pre-BIM cap
INFLIGHT = _int("INFLIGHT", 2)                   # gateway -> core in-flight; the core's fair queue orders them
# Stage B: deterministic calculations have their own lane (they never wait for inference). Keep CALC_INFLIGHT + CALC_QUEUE at or
# below the core's compute class (AURORA_GUARDIAN_COMPUTE_MAX_ACTIVE + _MAX_QUEUE, 8 + 64 by default) so the core never refuses first.
CALC_INFLIGHT = _int("CALC_INFLIGHT", 8)
CALC_QUEUE = _int("CALC_QUEUE", 56)
CALC_WAIT = _int("CALC_WAIT", 10)
DEFAULT_RATE_STEPS = _int("RATE_STEPS", 120)     # internal steps of a server-issued turn, per minute
DEFAULT_MAX_STEPS = _int("MAX_STEPS", 24)        # steps per turn / per orchestrated run
DEFAULT_MAX_CONC = _int("MAX_CONC", 2)           # concurrent requests per key
TURN_TTL = _int("TURN_TTL", 600)
FILE_QUOTA = _int("FILE_QUOTA", 20)
FILE_BYTES_QUOTA = _int("FILE_BYTES_QUOTA", 256 * 1024 * 1024)
WORKER_TIMEOUT = _int("WORKER_TIMEOUT", 120)

# development channel: yields to production traffic (see lane.py). Unset in STABLE.
YIELD_FILE = os.environ.get("AUA_YIELD_FILE", "") if CHANNEL == "development" else ""
YIELD_WAIT = _int("YIELD_WAIT", 20)

# Híbrido: os passos internos em JSON (intenção, parâmetros dos motores, pedido de vídeo) podem ir para o modelo rápido
# («aurora-fast», CORE_FAST_MODEL no Core); as respostas que o utilizador lê ficam sempre no «aurora-pro».
JSON_MODEL = "aurora-fast" if os.environ.get("AUA_JSON_RAPIDO", "").strip() in ("1", "true", "sim") else "aurora-pro"

# Híbrido (3.º modelo): perguntas que pedem raciocínio vão para «aurora-raciocinio» (CORE_THINK_MODEL no Core, ex.: deepseek-r1:32b).
RACIOCINIO = os.environ.get("AUA_RACIOCINIO", "").strip() in ("1", "true", "sim")
import re as _re
_DIFICIL = _re.compile(r"\b(calcul\w*|dimension\w*|verifi\w*|demonstr\w*|d[ée]montr\w*|justifi\w*|compar\w*|analis\w*|analy[sz]\w*|otimiz\w*|optimi[sz]\w*|"
                       r"passo a passo|[ée]tape par [ée]tape|paso a paso|step by step|porqu[eê]|pourquoi|por qu[eé]|why|raciocin\w*|prove|design)\b", _re.I)


# Contexto longo: documentos e textos grandes vão inteiros para «aurora-longa» (CORE_LONG_MODEL no Core, ex.: Qwen2.5-14B-Instruct-1M
# com num_ctx 131072) em vez de serem cortados ao cabeçalho e às linhas da pergunta.
LONGO = os.environ.get("AUA_LONGO", "").strip() in ("1", "true", "sim")
LONGO_LIMIAR = _int("AUA_LONGO_LIMIAR", 20_000)          # caracteres de mensagens a partir dos quais a resposta vai para o modelo longo
LONGO_FICHEIRO = _int("AUA_LONGO_FICHEIRO", 300_000)     # texto do ficheiro que o modelo longo recebe (~80k tokens)
LONGO_ENTRADA = _int("AUA_LONGO_ENTRADA", 300_000)       # texto colado na mensagem
LONGO_TIMEOUT = _int("AUA_LONGO_TIMEOUT", 600)           # segundos: o prefill de dezenas de milhares de tokens demora


def orcamento_ficheiro(normal):
    return LONGO_FICHEIRO if LONGO else normal


def entrada_max():
    return LONGO_ENTRADA if LONGO else MAX_CONTEXT_CHARS


def modelo_resposta(texto, msgs=None):
    """(max_tokens, modelo) da resposta final: contexto longo para mensagens grandes; raciocínio para pedidos com
    análise/cálculo/justificação (≥ 80 caracteres) ou muito longos."""
    t = str(texto or "")
    if LONGO and msgs and sum(len(str(m.get("content") or "")) for m in msgs) >= LONGO_LIMIAR: return 2048, "aurora-longa"
    if RACIOCINIO and ((len(t) >= 80 and _DIFICIL.search(t)) or len(t) >= 600): return 4096, "aurora-raciocinio"
    return _int("TOKENS_RESPOSTA", 4096), "aurora-pro"   # 512 cortava as respostas a meio com o Qwen4


_ACAO_TIPOS = ("email", "sms", "whatsapp", "telefonar", "abrir", "pesquisar", "mapa", "agenda", "ficheiro", "telemovel")
_ACAO_CAMPO = {"sms": "numero", "whatsapp": "numero", "telefonar": "numero", "abrir": "url", "pesquisar": "consulta", "mapa": "local",
               "telemovel": "objetivo", "email": "para"}


def normalizar_acao(txt):
    """A linha final «ACAO {...}» tem de trazer "tipo" (é o que a app lê). O modelo às vezes escreve {"sms":{...}},
    {"sms":"912…","texto":…} ou {"abrir":"https://…"}: converte para {"tipo":"sms","numero":…,"texto":…}."""
    import json, re
    t = str(txt or ""); m = re.search(r"(ACA[OÃ]O?:?\s*)(\{.*\})\s*$", t, re.S | re.I)
    if not m: return t
    try: a = json.loads(m.group(2))
    except ValueError: return t
    if not isinstance(a, dict) or a.get("tipo"): return t
    k = next((x for x in _ACAO_TIPOS if x in a), None)
    if not k: return t
    v = a.pop(k); n = {"tipo": k}
    if isinstance(v, dict): n.update(v)
    elif v not in (None, ""): n[_ACAO_CAMPO.get(k, "valor")] = v
    n.update(a)
    return t[:m.start(2)] + json.dumps(n, ensure_ascii=False)


_ACAO_TIPOS = ("email", "sms", "whatsapp", "telefonar", "abrir", "pesquisar", "mapa", "agenda", "ficheiro", "telemovel")
_ACAO_CAMPO = {"sms": "numero", "whatsapp": "numero", "telefonar": "numero", "abrir": "url", "pesquisar": "consulta", "mapa": "local",
               "telemovel": "objetivo", "email": "para"}


def normalizar_acao(txt):
    """A linha final «ACAO {...}» tem de trazer "tipo" (é o que a app lê). O modelo às vezes escreve {"sms":{...}},
    {"sms":"912…","texto":…} ou {"abrir":"https://…"}: converte para {"tipo":"sms","numero":…,"texto":…}."""
    import json, re
    t = str(txt or ""); m = re.search(r"(ACA[OÃ]O?:?\s*)(\{.*\})\s*$", t, re.S | re.I)
    if not m: return t
    try: a = json.loads(m.group(2))
    except ValueError: return t
    if not isinstance(a, dict) or a.get("tipo"): return t
    k = next((x for x in _ACAO_TIPOS if x in a), None)
    if not k: return t
    v = a.pop(k); n = {"tipo": k}
    if isinstance(v, dict): n.update(v)
    elif v not in (None, ""): n[_ACAO_CAMPO.get(k, "valor")] = v
    n.update(a)
    return t[:m.start(2)] + json.dumps(n, ensure_ascii=False)


def sem_raciocinio(txt):
    """Tira o bloco <think>…</think> que os modelos de raciocínio põem antes da resposta."""
    t = _re.sub(r"<think>[\s\S]*?</think>", "", str(txt or "")); t = _re.sub(r"^[\s\S]*?</think>", "", t)
    return t.strip()


# Destilação: as respostas dos modelos grandes (30B e raciocínio) ficam guardadas como exemplos para a aurora-4b aprender.
# Só a pergunta (com o contexto de sistema que o modelo recebeu) e a resposta final; nada da chave nem do utilizador.
DESTILACAO_DIR = os.environ.get("AUA_DESTILACAO_DIR", "/var/lib/aurora/data/destilacao")
DESTILACAO = os.environ.get("AUA_DESTILACAO", "").strip() in ("1", "true", "sim")


# Registo de cada pedido (fase 0): motor, tamanho, tempo, custo estimado da GPU, fim, verificação e recurso à cascata.
REGISTO = os.environ.get("AUA_REGISTO", "1").strip() not in ("0", "nao", "false")
REGISTO_DIR = os.environ.get("AUA_REGISTO_DIR", "/var/lib/aurora/data/registo")
GPU_EUR_H = float(os.environ.get("AUA_GPU_EUR_H") or 2.73)


def registar_pedido(modelo, max_tokens, msgs, resposta, fim, tempo_s, verificacao="nao_verificado", cascata=False, erro=None):
    """Uma linha JSON por pedido, sem o texto (só tamanhos): o registo serve para medir, não para guardar conversas."""
    if not REGISTO: return
    try:
        import json, time
        os.makedirs(REGISTO_DIR, exist_ok=True)
        ent = sum(len(str(m.get("content") or "")) for m in (msgs or []))
        lin = {"t": round(time.time(), 3), "motor": modelo, "max_tokens": max_tokens, "chars_entrada": ent,
               "tokens_entrada_est": ent // 4, "chars_saida": len(str(resposta or "")), "tempo_s": round(float(tempo_s), 3),
               "custo_eur_est": round(float(tempo_s) * GPU_EUR_H / 3600, 5), "fim": fim, "verificacao": verificacao,
               "cascata": bool(cascata), "erro": (str(erro)[:200] if erro else None)}
        with open(os.path.join(REGISTO_DIR, time.strftime("%Y-%m-%d") + ".jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(lin, ensure_ascii=False) + "\n")
    except Exception: pass   # medir nunca pode estragar a resposta


def guardar_destilacao(msgs, resposta, modelo, fim):
    if not DESTILACAO or modelo not in ("aurora-pro", "aurora-raciocinio") or fim != "stop" or len(str(resposta or "").strip()) < 2: return
    try:
        import json, time
        os.makedirs(DESTILACAO_DIR, exist_ok=True)
        with open(os.path.join(DESTILACAO_DIR, time.strftime("%Y-%m-%d") + ".jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "professor": modelo, "messages": list(msgs) + [{"role": "assistant", "content": str(resposta)}]}, ensure_ascii=False) + "\n")
    except Exception: pass   # guardar exemplos nunca pode estragar a resposta
# Camada profissional no chat sem ferramentas (profissional.py). Desligar: AUA_PROFISSIONAL=0
PROFISSIONAL = os.environ.get("AUA_PROFISSIONAL", "1") != "0"
