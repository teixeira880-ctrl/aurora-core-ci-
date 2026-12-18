"""Corre o exame congelado num ou mais modelos (Ollama local, temperatura 0) e corrige por regra.
Uso: correr_exame.py <dev|reservado> <modelo1,modelo2,...> [--max N]
- dev: /var/lib/aurora/exame/dev_v1.jsonl (pode ser visto e usado para afinar).
- reservado: decifrado só em memória a partir de reservado_v1.jsonl.enc com a chave /root/.aurora_exame_chave; o SHA-256 tem de bater com o MANIFEST.
  Só se usa na decisão final de cada fase. Os resultados guardam apenas id, tipo, certo/errado e tempo — nunca o texto das perguntas.
- Chama o Ollama diretamente (não passa pela API), por isso as perguntas não entram nos registos usados na destilação.
- Retoma de onde parou; cede a GPU à conversa (pista de prioridade) e não corre durante o ciclo noturno.
Resultados: /var/lib/aurora/exame/resultados/<conjunto>/<modelo>.jsonl ; resumo com McNemar em resumo_<conjunto>.json"""
import hashlib, json, math, os, re, subprocess, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from corrigir import corrigir

BASE = "/var/lib/aurora/exame"; CHAVE = "/root/.aurora_exame_chave"; PRIO = "/dev/shm/aurora_prioridade.json"
VERSAO = json.load(open(BASE + "/MANIFEST.json"))["versao"] if os.path.exists(BASE + "/MANIFEST.json") else "v?"
SIS = {"pt": "És um engenheiro civil português rigoroso. Responde em português. Mostra o raciocínio de forma breve e termina SEMPRE com uma última linha "
             "no formato «RESPOSTA: <valor>» — só o número (sem unidades), a letra, ou o texto pedido. Se te pedirem JSON, devolve só o objeto JSON.",
       "fr": "Tu es un ingénieur structure français rigoureux. Réponds en français. Donne un raisonnement bref et termine TOUJOURS par une dernière ligne "
             "au format « RÉPONSE : <valeur> » — seulement le nombre (sans unité), la lettre, ou le texte demandé. Si on te demande du JSON, renvoie uniquement l'objet JSON."}


def carregar(conjunto):
    if conjunto == "dev":
        return [json.loads(l) for l in open(BASE + "/" + json.load(open(BASE + "/MANIFEST.json"))["dev"]["ficheiro"], encoding="utf-8")]
    man = json.load(open(BASE + "/MANIFEST.json"))
    plano = subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-in", BASE + "/" + man["reservado"]["ficheiro"], "-pass", "file:" + CHAVE],
                           capture_output=True, check=True).stdout
    if hashlib.sha256(plano).hexdigest() != man["reservado"]["sha256"]: sys.exit("SHA-256 do conjunto reservado não bate com o MANIFEST: exame alterado, resultados não comparáveis")
    return [json.loads(l) for l in plano.decode("utf-8").splitlines() if l.strip()]


def esperar_gpu():
    while subprocess.run(["systemctl", "is-active", "--quiet", "aurora-noturno.service"]).returncode == 0: time.sleep(60)
    fim = time.time() + 90
    while time.time() < fim:
        try:
            d = json.load(open(PRIO))
            if not (d.get("ativos", 0) > 0 and time.time() - d.get("ts", 0) < 120): return
        except Exception: return
        time.sleep(1)


def perguntar(modelo, q):
    d = {"model": modelo, "stream": False, "messages": [{"role": "system", "content": SIS[q["lingua"]]}, {"role": "user", "content": q["pergunta"]}],
         "options": {"temperature": 0, "num_ctx": 32768, "num_predict": 16384}, "keep_alive": "10m"}
    r = urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(d).encode(), {"Content-Type": "application/json"}), timeout=1800)
    return json.load(r)["message"]["content"]


def mcnemar(a, b):
    """Teste exato bilateral sobre os pares discordantes. a, b: dicts id->certo (mesmas perguntas)."""
    ids = sorted(set(a) & set(b)); n01 = sum(1 for i in ids if a[i] and not b[i]); n10 = sum(1 for i in ids if b[i] and not a[i]); n = n01 + n10
    if n == 0: return {"pares": len(ids), "so_a": 0, "so_b": 0, "p": 1.0}
    k = min(n01, n10); p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)
    return {"pares": len(ids), "so_a": n01, "so_b": n10, "p": round(p, 5)}


def resumo(conjunto, perguntas, modelos):
    tipo = {q["id"]: q["tipo"] for q in perguntas}; res = {}
    for m in modelos:
        f = f"{BASE}/resultados/{conjunto}_{VERSAO}/{m.replace(':', '_').replace('/', '_')}.jsonl"
        if os.path.exists(f): res[m] = {json.loads(l)["id"]: json.loads(l)["certo"] for l in open(f)}
    out = {"conjunto": conjunto, "n": len(perguntas), "modelos": {}, "comparacoes": []}
    for m, r in res.items():
        por = {}
        for i, c in r.items(): por.setdefault(tipo.get(i, "?"), []).append(c)
        out["modelos"][m] = {"respondidas": len(r), "certas": sum(r.values()), "taxa": round(sum(r.values()) / max(1, len(r)), 3),
                             "por_tipo": {t: f"{sum(v)}/{len(v)}" for t, v in sorted(por.items())}}
    ms = list(res)
    for i in range(len(ms)):
        for j in range(i + 1, len(ms)):
            c = mcnemar(res[ms[i]], res[ms[j]]); c.update(a=ms[i], b=ms[j]); out["comparacoes"].append(c)
    json.dump(out, open(f"{BASE}/resultados/resumo_{conjunto}_{VERSAO}.json", "w"), indent=1, ensure_ascii=False)
    return out


def main():
    conjunto, modelos = sys.argv[1], sys.argv[2].split(",")
    mx = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else None
    perguntas = carregar(conjunto)
    # alternar tipos para que um corte a meio da noite não deixe um tipo de fora
    porti = {}
    for q in perguntas: porti.setdefault(q["tipo"], []).append(q)
    ordem = [q for grupo in zip(*porti.values()) for q in grupo] + [q for g in porti.values() for q in g[min(map(len, porti.values())):]]
    if mx: ordem = ordem[:mx]
    os.makedirs(f"{BASE}/resultados/{conjunto}_{VERSAO}", exist_ok=True)
    for m in modelos:
        f = f"{BASE}/resultados/{conjunto}_{VERSAO}/{m.replace(':', '_').replace('/', '_')}.jsonl"
        feitas = {json.loads(l)["id"] for l in open(f)} if os.path.exists(f) else set()
        for q in ordem:
            if q["id"] in feitas: continue
            esperar_gpu(); t = time.time()
            try: txt = perguntar(m, q); erro = None
            except Exception as e: txt, erro = "", type(e).__name__
            certo, extraido = corrigir(q["resposta"], txt)
            reg = {"id": q["id"], "tipo": q["tipo"], "lingua": q["lingua"], "certo": bool(certo), "s": round(time.time() - t, 1), "erro": erro}
            if conjunto == "dev": reg.update(extraido=extraido, esperado=q["resposta"].get("valor", q["resposta"].get("campos")), fim=re.sub(r"<think>.*?</think>", "", txt, flags=re.S)[-300:])
            with open(f, "a", encoding="utf-8") as fo: fo.write(json.dumps(reg, ensure_ascii=False) + "\n")
        print("feito:", m, flush=True)
    print(json.dumps(resumo(conjunto, perguntas, modelos), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
