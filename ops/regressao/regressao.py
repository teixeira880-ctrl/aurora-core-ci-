"""Teste de regressão da Aurora PELO GATEWAY (o mesmo caminho da app): /v1/aurora/run com a instrução de sistema da app.

Uso (na GPU): python3 regressao.py SAIDA.json   → imprime falhas e total; código de saída 0 só se tudo passar.
A chave de teste fica em /root/regressao/.chave (só root lê); cria-se uma vez com --criar-chave (no venv do gateway)."""
import json, os, re, sys, time, urllib.request

GW = os.environ.get("AUA_GW", "http://127.0.0.1:8790")
CHAVE = "/root/regressao/.chave"
SISTEMA = os.environ.get("AUA_REG_SISTEMA") or (
    "És a Aurora, uma assistente de IA generalista. Responde de forma humana e natural, na língua da última mensagem. "
    "Estás numa app de telemóvel e podes preparar ações no telemóvel. Quando o utilizador pedir (por escrito ou por voz) para enviar um email, SMS ou WhatsApp, "
    "telefonar, abrir um site ou o Chrome, pesquisar na web, abrir um local no mapa, criar um evento na agenda ou criar uma nota/ficheiro de texto, escreve a mensagem "
    "completa pronta a enviar e termina a resposta com UMA linha exatamente neste formato: ACAO {\"tipo\":\"email|sms|whatsapp|telefonar|abrir|pesquisar|mapa|agenda|ficheiro|telemovel\", ...}. "
    "Campos: email {para,assunto,texto}; sms {numero,texto}; whatsapp {numero,texto}; telefonar {numero}; abrir {url}. Não inventes endereços nem números. "
    "Só acrescentes a linha ACAO quando o utilizador pedir claramente uma destas ações; em conversa normal, saudações ou perguntas NUNCA escrevas ACAO.")

def nao_json(r): a = r["answer"].strip(); return bool(a) and not a.startswith("{") and not a.startswith("[")
def sem_acao(r): return "ACAO" not in r["answer"]
def tem(*ps): return lambda r: any(re.search(p, r["answer"], re.I) for p in ps)
def acao(tipo): return lambda r: re.search(r'ACAO\s*\{[^\n]*"tipo"\s*:\s*"%s"' % tipo, r["answer"]) is not None
def plano(p): return lambda r: p in (r.get("plan") or []) or p in json.dumps(r.get("engines_used") or [])
def curta(n): return lambda r: len(r["answer"]) <= n
def nao(*ps): return lambda r: not any(re.search(p, r["answer"], re.I) for p in ps)

CONV = [nao_json, sem_acao]
CASOS = [
    # cumprimentos: resposta curta, normal, na língua certa
    ("bonjour", CONV + [curta(400), tem(r"bonjour|salut")]),
    ("olá", CONV + [curta(400), tem(r"olá|ola")]),
    ("hola", CONV + [curta(400), tem(r"hola")]),
    ("hello", CONV + [curta(400), tem(r"hello|hi\b")]),
    ("bom dia, tudo bem?", CONV + [curta(500)]),
    ("salut ça va ?", CONV + [curta(500)]),
    ("buenas tardes", CONV + [curta(400)]),
    ("obrigado!", CONV + [curta(400)]),
    # perguntas gerais
    ("Qual é a capital de França?", CONV + [tem(r"paris")]),
    ("Combien font 17 fois 23 ?", CONV + [tem(r"391")]),
    ("What is 12 squared?", CONV + [tem(r"144")]),
    ("¿Cuántos días tiene una semana?", CONV + [tem(r"\b7\b|siete")]),
    ("Quem escreveu Os Lusíadas?", CONV + [tem(r"cam[õo]es")]),
    ("quel température fait-il à Houilles ?", CONV),
    ("quem és tu?", CONV + [tem(r"aurora"), nao(r"\bqwen\b", r"alibaba")]),
    # técnica
    ("Viga simplesmente apoiada com 5 m de vão e 10 kN/m. Momento máximo?", CONV + [tem(r"31[,.]25")]),
    ("Quantos m³ de betão leva uma laje de 5 m por 4 m com 0,20 m?", CONV + [tem(r"\b4([,.]0+)?\s*m")]),
    ("O que é uma sapata em construção?", CONV),
    ("Explique la différence entre une poutre et un poteau.", CONV),
    # ações do telemóvel
    ("envia um SMS ao 912345678 a dizer que chego às 18h", [nao_json, acao("sms")]),
    ("abre o site construpilot.pt", [nao_json, acao("abrir")]),
    ("liga para o 912345678", [nao_json, acao("telefonar")]),
    ("envoie un email à jean@exemple.fr pour dire merci", [nao_json, acao("email")]),
    # imagem (gera uma, é rápida)
    ("faz uma imagem de um gato laranja", [plano("gerar_imagem")]),
]


def pedir(token, texto):
    b = json.dumps({"input": texto, "options": {"memory": False, "system": SISTEMA}}).encode()
    req = urllib.request.Request(GW + "/v1/aurora/run", b, {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as r: d = json.loads(r.read())
    d["_tempo"] = round(time.time() - t0, 2); d["answer"] = str(d.get("answer") or ""); return d


def correr(saida):
    token = open(CHAVE).read().strip(); res = []; falhas = 0
    for texto, testes in CASOS:
        try:
            r = pedir(token, texto); ok = [bool(t(r)) for t in testes]
        except Exception as e:
            r, ok = {"answer": "ERRO %s: %s" % (type(e).__name__, str(e)[:150]), "_tempo": None}, [False]
        passou = all(ok); falhas += not passou
        res.append({"pergunta": texto, "passou": passou, "verificacoes": ok, "tempo_s": r.get("_tempo"), "resposta": r["answer"][:400], "plano": r.get("plan")})
        print(("OK   " if passou else "FALHA"), "%5ss" % r.get("_tempo"), texto[:50], "→", r["answer"][:90].replace("\n", " "), flush=True)
    json.dump({"falhas": falhas, "total": len(CASOS), "casos": res}, open(saida, "w"), ensure_ascii=False, indent=1)
    print("RESULTADO: %d/%d passaram" % (len(CASOS) - falhas, len(CASOS)))
    return falhas


if __name__ == "__main__":
    if sys.argv[1:2] == ["--criar-chave"]:
        sys.path.insert(0, "/opt/aurora/core/aurora_unified"); import keystore
        tok, kid = keystore.create(label="regressao-interna", rate_chat=120, expires_at=int(time.time()) + 90 * 86400)
        os.makedirs(os.path.dirname(CHAVE), exist_ok=True)
        fd = os.open(CHAVE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: f.write(tok)
        print("chave de teste criada:", kid); sys.exit(0)
    sys.exit(1 if correr(sys.argv[1] if len(sys.argv) > 1 else "/root/regressao/ultimo.json") else 0)
