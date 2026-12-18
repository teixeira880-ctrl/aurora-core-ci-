"""Aprendizagem com os pedidos reais que chegam pela API (ConstruPilot e outras chaves).

Guarda pergunta + resposta do professor (aurora-pro / aurora-raciocinio) para o ciclo noturno.
- 1 em cada 10 perguntas (escolhida por hash do texto, sempre a mesma) vai para o EXAME REAL e nunca entra no treino.
- Dados pessoais óbvios (emails, telefones, NIF, IBAN) são substituídos antes de gravar.
- Pedidos com imagens/ficheiros, respostas cortadas e respostas do modelo rápido não são guardados.
- Nunca interrompe a resposta ao cliente: qualquer erro aqui é ignorado.
"""
import hashlib, json, os, re, time
import config

DIR = config.DESTILACAO_DIR                                     # entra no treino noturno
EXAME = os.environ.get("AUA_EXAME_REAL_DIR", "/var/lib/aurora/data/exame_real")   # nunca entra no treino
PROFESSORES = ("aurora-pro", "aurora-raciocinio")
PII = [(re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
       (re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{1,4}){4,8}\b"), "[iban]"),
       (re.compile(r"(?<![\d,.])(?:\+\d{2,3}[\s.-]?)?9\d{2}[\s.-]?\d{3}[\s.-]?\d{3}(?![\d,.])"), "[telefone]"),
       (re.compile(r"(?<![\d,.])0[1-9](?:[\s.-]?\d{2}){4}(?![\d,.])"), "[telefone]"),
       (re.compile(r"\b(?:NIF|NIPC|contribuinte|SIRET|SIREN)\s*:?\s*[\d\s]{9,17}", re.I), "[nif]")]


def limpo(t):
    for rx, s in PII: t = rx.sub(s, t)
    return t


def guardar(c, p, body):
    try:
        if not config.DESTILACAO or p.get("model") not in PROFESSORES: return
        ch = (body or {}).get("choices") or []
        if not ch or ch[0].get("finish_reason") != "stop": return
        ans = config.sem_raciocinio((ch[0].get("message") or {}).get("content") or "")
        if len(ans.strip()) < 2: return
        msgs = []
        for x in p.get("messages") or []:
            if not isinstance(x.get("content"), str): return          # multimodal: fora
            msgs.append({"role": x["role"], "content": limpo(x["content"])})
        perg = next((x["content"] for x in reversed(msgs) if x["role"] == "user"), "")
        if len(perg.strip()) < 3: return
        reg = {"t": str(int(time.time())), "professor": p["model"], "origem": "api:" + str(c["key"]["id"]),
               "messages": msgs + [{"role": "assistant", "content": limpo(ans)}]}
        exame = int(hashlib.sha1(perg[:500].encode("utf-8")).hexdigest(), 16) % 10 == 0
        d = EXAME if exame else DIR; os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "api-" + time.strftime("%Y-%m-%d") + ".jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")
    except Exception:
        pass
