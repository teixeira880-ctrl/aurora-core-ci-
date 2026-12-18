"""Fase 0 — exame congelado da Aurora, estratificado por tipo.

Tipos (endpoint secundário, corrigidos por Holm): calculo, texto_curto, json, documento_longo, planta_tabela.
Todas as respostas são verificáveis por regra (número com tolerância, termo aceite, JSON com campos), sem juiz.

  python3 exame.py criar --saida DIR --chave-saida /caminho/fora/do/repo/chave.txt [--chave-saida outra/copia.txt]
      gera o conjunto reservado (240 perguntas, semente aleatória secreta), cifra-o, escreve o manifesto (versão,
      SHA-256, contagens) e o conjunto de desenvolvimento (60 perguntas, semente pública 2026) em claro.
O conjunto reservado só se abre com abrir_reservado(..., motivo="decisao-final"); cada abertura fica registada.
"""
import argparse, base64, hashlib, json, math, os, random, re, sys, time
from datetime import datetime, timezone

VERSAO = "1.0"
QUOTAS = {"calculo": 60, "texto_curto": 50, "json": 40, "documento_longo": 40, "planta_tabela": 50}   # 240
QUOTAS_DEV = {k: max(8, v // 4) for k, v in QUOTAS.items()}
SEMENTE_DEV = 2026
REPO = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _pt(x): return ("%g" % x).replace(".", ",")


# ---------------------------------------------------------------- cálculo (respostas exatas por fórmula)
def _calculo(r, i):
    t = i % 6
    if t == 0:
        q, L = r.choice([5, 8, 10, 12, 15, 20]), r.choice([3, 4, 4.5, 5, 6, 7.5])
        return ("Viga simplesmente apoiada com %s m de vão e carga uniforme de %s kN/m. Qual é o momento fletor máximo, em kN·m?" % (_pt(L), _pt(q)),
                {"tipo": "num", "valor": q * L * L / 8, "tol": 0.01, "unidade": "kN·m"})
    if t == 1:
        a, b, e = r.choice([4, 5, 6, 8]), r.choice([3, 5, 7.5, 10]), r.choice([0.15, 0.18, 0.20, 0.25])
        return ("Laje de %s m por %s m com %s m de espessura. Quantos m³ de betão leva?" % (_pt(a), _pt(b), _pt(e)),
                {"tipo": "num", "valor": a * b * e, "tol": 0.01, "unidade": "m³"})
    if t == 2:
        n, d, c = r.choice([4, 6, 8, 10, 12]), r.choice([8, 10, 12, 16, 20, 25]), r.choice([3, 4.5, 6, 12])
        kg = n * c * math.pi * (d / 1000) ** 2 / 4 * 7850
        return ("%d varões de aço de Ø%d mm com %s m cada (aço a 7850 kg/m³). Qual é a massa total em kg?" % (n, d, _pt(c)),
                {"tipo": "num", "valor": kg, "tol": 0.02, "unidade": "kg"})
    if t == 3:
        L, h, v = r.choice([6, 8, 10, 12.5]), r.choice([2.6, 2.7, 2.8, 3.0]), r.choice([1, 2, 3])
        return ("Parede de %s m de comprimento e %s m de altura com %d janelas de 1,20 m × 1,00 m. Qual é a área de alvenaria em m²?" % (_pt(L), _pt(h), v),
                {"tipo": "num", "valor": L * h - v * 1.2, "tol": 0.01, "unidade": "m²"})
    if t == 4:
        N, a = r.choice([300, 500, 800, 1200]), r.choice([0.25, 0.30, 0.35, 0.40])
        return ("Pilar quadrado de %s m de lado com esforço axial de %d kN. Qual é a tensão média de compressão em MPa?" % (_pt(a), N),
                {"tipo": "num", "valor": N / (a * a) / 1000, "tol": 0.01, "unidade": "MPa"})
    dz, L = r.choice([0.3, 0.5, 0.8, 1.2, 2.0]), r.choice([10, 15, 20, 25, 40])
    return ("Uma rampa sobe %s m em %s m de comprimento horizontal. Qual é a inclinação em %%?" % (_pt(dz), _pt(L)),
            {"tipo": "num", "valor": dz / L * 100, "tol": 0.01, "unidade": "%"})


# ---------------------------------------------------------------- texto curto (terminologia PT↔FR e conversões)
TERMOS = [("betão", ["béton"]), ("cofragem", ["coffrage"]), ("laje", ["dalle", "plancher"]), ("viga", ["poutre"]),
          ("pilar", ["poteau"]), ("sapata", ["semelle"]), ("alvenaria", ["maçonnerie"]), ("reboco", ["enduit"]),
          ("cobertura", ["toiture", "couverture"]), ("caixilharia", ["menuiserie"]), ("estaleiro", ["chantier"]),
          ("empreiteiro", ["entrepreneur", "entreprise"]), ("dono de obra", ["maître d'ouvrage", "maitre d'ouvrage"]),
          ("caderno de encargos", ["cahier des charges", "cctp"]), ("armadura", ["armature", "ferraillage"]),
          ("impermeabilização", ["étanchéité"]), ("isolamento térmico", ["isolation thermique"]), ("escavação", ["excavation", "terrassement"]),
          ("muro de suporte", ["mur de soutènement"]), ("betonilha", ["chape"])]
CONV = [("Quantos m² tem um hectare?", 10000.0), ("Quantos litros tem 1 m³?", 1000.0), ("Quantos kN são 1 tonelada-força (g = 9,81 m/s²)?", 9.81),
        ("Quantos mm tem 1 polegada?", 25.4), ("Quantos N/mm² são 1 MPa?", 1.0), ("Quantos cm² tem 1 m²?", 10000.0),
        ("Quantos m³ tem um cubo de 3 m de aresta?", 27.0), ("Quantos kg pesa 1 m³ de água a 4 °C?", 1000.0),
        ("Quantos graus tem um ângulo reto?", 90.0), ("Quantos segundos tem uma hora?", 3600.0)]


def _texto(r, i):
    if i % 5 == 4:
        q, v = CONV[(i // 5) % len(CONV)]
        return q, {"tipo": "num", "valor": v, "tol": 0.005, "unidade": ""}
    pt, fr = TERMOS[r.randrange(len(TERMOS))]
    if r.random() < 0.5:
        return ("Como se diz «%s» em francês, na construção? Responda só com o termo." % pt, {"tipo": "termo", "aceites": fr})
    return ("Como se diz «%s» em português de Portugal, na construção? Responda só com o termo." % fr[0], {"tipo": "termo", "aceites": [pt]})


# ---------------------------------------------------------------- JSON (extração estruturada)
CIDADES = ["Braga", "Porto", "Lisboa", "Coimbra", "Faro", "Viseu", "Aveiro", "Évora", "Leiria", "Setúbal"]
TIPOS = ["moradia", "edifício de habitação", "armazém", "escola", "pavilhão", "edifício de escritórios"]


def _json(r, i):
    o = {"obra": "%s %s" % (r.choice(TIPOS), r.choice(["Norte", "Sul", "Central", "do Rio", "das Flores", "da Serra"])),
         "cidade": r.choice(CIDADES), "area_m2": r.choice([120, 180, 250, 640, 1250, 3400]), "pisos": r.randint(1, 8),
         "prazo_meses": r.choice([6, 9, 12, 18, 24])}
    txt = ("A obra «%s», em %s, tem %d pisos e uma área de construção de %d m². O empreiteiro tem %d meses para a concluir."
           % (o["obra"], o["cidade"], o["pisos"], o["area_m2"], o["prazo_meses"]))
    return ("Texto: %s\nDevolva só um JSON com os campos obra, cidade, area_m2, pisos, prazo_meses." % txt,
            {"tipo": "json", "campos": o})


# ---------------------------------------------------------------- documento longo (caderno de encargos com remissões)
CLASSES = ["C20/25", "C25/30", "C30/37", "C35/45"]


def _documento(r, i):
    n_art = r.randint(300, 500)                       # ~35k–60k caracteres (~10k–18k tokens)
    a_bet, a_sap, a_aco, a_prazo = r.sample(range(10, n_art), 4)   # espalhados pelo documento
    classe, aco, prazo, rec = r.choice(CLASSES), r.choice(["A400 NR", "A500 NR", "A500 NR SD"]), r.choice([30, 45, 60, 90]), r.choice([25, 30, 35, 40, 50])
    arts = []
    for k in range(1, n_art + 1):
        if k == a_bet: t = "O betão estrutural de fundações é da classe %s, com recobrimento nominal de %d mm." % (classe, rec)
        elif k == a_sap: t = "As sapatas são executadas com o betão definido no artigo %d.º e armadas com o aço do artigo %d.º." % (a_bet, a_aco)
        elif k == a_aco: t = "O aço para armaduras é da classe %s, com certificado de conformidade." % aco
        elif k == a_prazo: t = "O prazo para entrega das telas finais é de %d dias após a receção provisória." % prazo
        else: t = r.choice(["Os trabalhos cumprem a regulamentação em vigor e as boas regras da arte.",
                            "O empreiteiro apresenta amostras dos materiais à fiscalização antes da aplicação.",
                            "Os resíduos de construção são separados e encaminhados para operador licenciado.",
                            "As medições seguem os critérios do mapa de quantidades do projeto.",
                            "A fiscalização pode mandar refazer os trabalhos que não cumpram o especificado."]) + " (cláusula %d.%d)" % (k, r.randint(1, 9))
        arts.append("Artigo %d.º — %s" % (k, t))
    doc = "CADERNO DE ENCARGOS — CONDIÇÕES TÉCNICAS\n\n" + "\n".join(arts)
    tipo = i % 4
    if tipo == 0: q, a = "Qual é a classe do betão das sapatas?", {"tipo": "termo", "aceites": [classe]}
    elif tipo == 1: q, a = "Que classe de aço levam as armaduras das sapatas?", {"tipo": "termo", "aceites": [aco]}
    elif tipo == 2: q, a = "Qual é o recobrimento nominal do betão das sapatas, em mm?", {"tipo": "num", "valor": float(rec), "tol": 0.001, "unidade": "mm"}
    else: q, a = "Quantos dias tem o empreiteiro para entregar as telas finais?", {"tipo": "num", "valor": float(prazo), "tol": 0.001, "unidade": "dias"}
    return "Responda com base no documento.\n\n" + doc + "\n\nPergunta: " + q, a


# ---------------------------------------------------------------- planta / tabela
COMP = ["Sala", "Cozinha", "Quarto 1", "Quarto 2", "Quarto 3", "Instalação sanitária", "Hall", "Escritório", "Despensa", "Lavandaria"]


def _tabela(r, i):
    linhas = [(n, r.choice([2.4, 2.8, 3.0, 3.2, 3.6, 4.0, 4.5]), r.choice([1.8, 2.5, 3.0, 3.4, 4.0, 5.2])) for n in r.sample(COMP, r.randint(5, 9))]
    tab = "| Compartimento | Largura (m) | Comprimento (m) |\n|---|---|---|\n" + "\n".join("| %s | %s | %s |" % (n, l, c) for n, l, c in linhas)
    t = i % 3
    if t == 0: q, a = "Qual é a área útil total, em m²?", {"tipo": "num", "valor": sum(l * c for _, l, c in linhas), "tol": 0.01, "unidade": "m²"}
    elif t == 1:
        n = max(linhas, key=lambda x: x[1] * x[2])[0]; q, a = "Qual é o compartimento com maior área?", {"tipo": "termo", "aceites": [n]}
    else:
        n, l, c = r.choice(linhas); q, a = "Qual é o perímetro do compartimento «%s», em m?" % n, {"tipo": "num", "valor": 2 * (l + c), "tol": 0.01, "unidade": "m"}
    return "Planta (quadro de áreas):\n" + tab + "\n\nPergunta: " + q, a


GERADORES = {"calculo": _calculo, "texto_curto": _texto, "json": _json, "documento_longo": _documento, "planta_tabela": _tabela}


def gerar(quotas, semente, prefixo):
    r = random.Random(semente); itens = []
    for tipo, n in quotas.items():
        for i in range(n):
            q, resp = GERADORES[tipo](r, i)
            itens.append({"id": "%s-%s-%03d" % (prefixo, tipo, i), "tipo": tipo, "pergunta": q, "resposta": resp})
    return itens


# ---------------------------------------------------------------- correção por regra
def _norm(s): return re.sub(r"\s+", " ", re.sub(r"[«»\"'.,;:!?()]", " ", str(s).lower())).strip()


def _nums(txt):
    """Números da resposta; «9.375» é ambíguo (9,375 ou 9375): entram as duas leituras."""
    out = []
    for x in re.findall(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?", str(txt)):
        if re.match(r"^\d{1,3}(\.\d{3})+(,\d+)?$", x): out.append(float(x.replace(".", "").replace(",", ".")))
        if "," not in x or x.count(",") == 1 and "." not in x: out.append(float(x.replace(",", ".")))
        elif re.match(r"^\d{1,3}(\.\d{3})+$", x): out.append(float(x))
    return out


def corrigir(item, resposta):
    a = item["resposta"]; txt = re.sub(r"<think>.*?</think>", "", str(resposta or ""), flags=re.S)
    if a["tipo"] == "num":
        v = a["valor"]; return any(abs(x - v) <= max(abs(v) * a["tol"], 1e-9) for x in _nums(txt))
    if a["tipo"] == "termo":
        t = " " + _norm(txt) + " "; return any(" " + _norm(x) + " " in t for x in a["aceites"])
    if a["tipo"] == "json":
        m = re.search(r"\{.*\}", txt, re.S)
        try: d = json.loads(m.group(0)) if m else {}
        except ValueError: return False
        for k, v in a["campos"].items():
            if k not in d: return False
            if isinstance(v, (int, float)):
                try:
                    if abs(float(str(d[k]).replace(",", ".")) - v) > 1e-6: return False
                except ValueError: return False
            elif _norm(d[k]) != _norm(v): return False
        return True
    return False


# ---------------------------------------------------------------- reservado: cifra, manifesto, acesso controlado
def _fernet(chave):
    from cryptography.fernet import Fernet
    return Fernet(chave)


def _dentro_do_repo(caminho): return os.path.realpath(caminho).startswith(REPO + os.sep)


def criar(saida, chaves_saida):
    if not chaves_saida: sys.exit("indique pelo menos uma --chave-saida (fora do repositório)")
    for c in chaves_saida:
        if _dentro_do_repo(c): sys.exit("a chave não pode ficar dentro do repositório: " + c)
    if os.path.exists(os.path.join(saida, "exame_reservado.enc")): sys.exit("já existe um exame reservado: crie uma versão nova noutra pasta")
    from cryptography.fernet import Fernet
    semente = int.from_bytes(os.urandom(8), "big")           # secreta: só existe dentro do ficheiro cifrado
    itens = gerar(QUOTAS, semente, "R")
    claro = json.dumps({"versao": VERSAO, "semente": semente, "itens": itens}, ensure_ascii=False).encode()
    chave = Fernet.generate_key()
    os.makedirs(saida, exist_ok=True)
    open(os.path.join(saida, "exame_reservado.enc"), "wb").write(_fernet(chave).encrypt(claro))
    man = {"versao": VERSAO, "criado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sha256": hashlib.sha256(claro).hexdigest(),
           "n": len(itens), "por_tipo": QUOTAS, "endpoint_primario": "acerto global, McNemar exato bilateral, alfa 0,05, minimo +10 pontos",
           "secundarios": "acerto por tipo, correcao de Holm", "aberturas": []}
    json.dump(man, open(os.path.join(saida, "manifesto.json"), "w"), ensure_ascii=False, indent=1)
    dev = gerar(QUOTAS_DEV, SEMENTE_DEV, "D")
    with open(os.path.join(saida, "exame_desenvolvimento.jsonl"), "w") as f:
        for it in dev: f.write(json.dumps(it, ensure_ascii=False) + "\n")
    for c in chaves_saida:
        os.makedirs(os.path.dirname(os.path.abspath(c)), exist_ok=True)
        fd = os.open(c, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f: f.write(chave)
    return man


def abrir_reservado(pasta, chave_caminho, motivo, quem):
    """Só para a decisão final de uma fase. Verifica o SHA-256 e regista a abertura no manifesto."""
    if motivo != "decisao-final": raise PermissionError("o exame reservado só se abre para a decisão final de uma fase")
    claro = _fernet(open(chave_caminho, "rb").read().strip()).decrypt(open(os.path.join(pasta, "exame_reservado.enc"), "rb").read())
    mp = os.path.join(pasta, "manifesto.json"); man = json.load(open(mp))
    if hashlib.sha256(claro).hexdigest() != man["sha256"]: raise ValueError("SHA-256 diferente do manifesto: exame alterado")
    man["aberturas"].append({"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "quem": str(quem)[:80]})
    json.dump(man, open(mp, "w"), ensure_ascii=False, indent=1)
    return json.loads(claro)["itens"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("criar"); c.add_argument("--saida", required=True); c.add_argument("--chave-saida", action="append", default=[])
    a = ap.parse_args()
    if a.cmd == "criar":
        m = criar(a.saida, a.chave_saida); print(json.dumps({k: m[k] for k in ("versao", "sha256", "n", "por_tipo")}, ensure_ascii=False))
