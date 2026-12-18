"""Teste automático: a parte reservada do exame nunca chega ao treino nem ao router.
1) nenhum código de treino/router refere a pasta reservada ou a chave;
2) nenhuma pergunta reservada aparece (texto inteiro) nos ficheiros de treino.
Sai com código 1 se falhar. Corre no início do ciclo noturno, antes do treino, e pode correr à mão.
Uso: teste_isolamento.py [pasta_ou_ficheiro_de_treino_extra ...]
     teste_isolamento.py --filtrar entrada.jsonl saida.jsonl   (copia sem as linhas que contêm uma pergunta reservada; diz só quantas tirou.
     É o próprio componente do exame que filtra: o código de treino nunca lê a parte reservada nem a chave.)"""
import glob, hashlib, json, os, re, subprocess, sys

BASE = "/var/lib/aurora/exame"; CHAVE = "/root/.aurora_exame_chave"
CODIGO = ["/opt/aurora/core", "/opt/aurora-pro", "/root/noturno_src", "/root/treino_factual", "/root/destilacao_src", "/opt/aurora-vllm", "/opt/aurora-ltx/servico_l2r.py"]
FILTRAR = sys.argv[2:4] if len(sys.argv) >= 4 and sys.argv[1] == "--filtrar" else None
TREINO = ["/root/destilacao", "/var/lib/aurora/data/destilacao", "/root/aurora_sft", "/root/aurora_f2", "/scratch/noturno", "/scratch/aurora_pro"] + ([] if FILTRAR else sys.argv[1:])
PROIBIDO = re.compile(r"exame/reservado|aurora_exame_chave|reservado_v\d")


def ficheiros(raizes, ext):
    for r in raizes:
        if os.path.isfile(r): yield r
        elif os.path.isdir(r):
            for p in glob.glob(r + "/**/*", recursive=True):
                if os.path.isfile(p) and p.endswith(ext) and os.path.getsize(p) < 2e9: yield p


def textos(o):
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from textos(v)
    elif isinstance(o, list):
        for v in o: yield from textos(v)


falhas = []
for p in ficheiros(CODIGO, (".py", ".sh", ".env", ".service")):
    try:
        if PROIBIDO.search(open(p, encoding="utf-8", errors="ignore").read()): falhas.append("código refere o exame reservado: " + p)
    except OSError: pass

man = json.load(open(BASE + "/MANIFEST.json"))
plano = subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-in", BASE + "/" + man["reservado"]["ficheiro"], "-pass", "file:" + CHAVE],
                       capture_output=True, check=True).stdout
if hashlib.sha256(plano).hexdigest() != man["reservado"]["sha256"]: falhas.append("SHA-256 do conjunto reservado não bate com o MANIFEST")
perguntas = [json.loads(l)["pergunta"] for l in plano.decode("utf-8").splitlines() if l.strip()]
# impressão digital: a pergunta inteira (as do conjunto de desenvolvimento usam os mesmos moldes, por isso só o texto inteiro conta)
alvo = {hashlib.sha1(q.encode()).hexdigest(): q for q in perguntas}
curtas = sorted(perguntas, key=len)


def tem_reservada(blocos):
    for b in blocos:
        if len(b) < 60: continue
        if hashlib.sha1(b.strip().encode()).hexdigest() in alvo or any(q in b for q in curtas if len(q) <= len(b) and q[:40] in b): return True
    return False


if FILTRAR:
    tiradas = mantidas = 0
    with open(FILTRAR[1], "w", encoding="utf-8") as fo:
        for l in open(FILTRAR[0], encoding="utf-8"):
            try: blocos = list(textos(json.loads(l)))
            except ValueError: blocos = [l]
            if tem_reservada(blocos): tiradas += 1
            else: fo.write(l); mantidas += 1
    print("filtro do exame: %d linhas mantidas, %d tiradas por coincidirem com perguntas reservadas" % (mantidas, tiradas))
    sys.exit(0)

n_linhas = 0
for p in ficheiros(TREINO, (".jsonl", ".json", ".txt")):
    try:
        for l in open(p, encoding="utf-8", errors="ignore"):
            n_linhas += 1
            try: blocos = list(textos(json.loads(l)))
            except ValueError: blocos = [l]
            if tem_reservada(blocos):
                falhas.append("pergunta reservada encontrada em " + p); raise StopIteration
    except StopIteration: continue
    except OSError: pass

print("isolamento do exame: %d linhas de treino verificadas, %d perguntas reservadas, %d falhas" % (n_linhas, len(perguntas), len(falhas)))
for f in falhas[:20]: print("FALHA:", f)
sys.exit(1 if falhas else 0)
