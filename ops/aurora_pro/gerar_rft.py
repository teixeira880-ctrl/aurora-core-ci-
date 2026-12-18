"""Aurora Pro · dados de treino por amostragem com rejeição (RFT / STaR), sem modelos comerciais.
Professor = o próprio modelo de origem (qwen4 = Qwen4-35B-A3B, Apache 2.0) a correr no Ollama local.
Para cada problema de treino (geradores v3 e v4 com sementes de TREINO, nunca as do exame): pede até K respostas;
o corretor por regra decide; só as respostas CERTAS entram (com o raciocínio). Problemas falhados K vezes ficam registados.
- O conjunto de desenvolvimento e o reservado nunca entram: as perguntas iguais ao dev são excluídas aqui e o teste de
  isolamento do exame (texto completo das perguntas reservadas) corre antes de qualquer treino.
- Cede a GPU à conversa (pista de prioridade) e não corre durante o ciclo noturno. Retoma onde parou.
Uso: gerar_rft.py <saida.jsonl> <n_por_tipo> <semente> [--k 4] [--modelo qwen4:latest]"""
import json, os, random, subprocess, sys, time, urllib.request
sys.path.insert(0, "/opt/aurora/exame")
import gerar_exame as G
from corrigir import corrigir

PRIO = "/dev/shm/aurora_prioridade.json"
SIS = {"pt": "És um engenheiro civil português rigoroso. Responde em português. Mostra o raciocínio de forma breve e termina SEMPRE com uma última linha "
             "no formato «RESPOSTA: <valor>» — só o número (sem unidades), a letra, ou o texto pedido. Se te pedirem JSON, devolve só o objeto JSON.",
       "fr": "Tu es un ingénieur structure français rigoureux. Réponds en français. Donne un raisonnement bref et termine TOUJOURS par une dernière ligne "
             "au format « RÉPONSE : <valeur> » — seulement le nombre (sans unité), la lettre, ou le texte demandé. Si on te demande du JSON, renvoie uniquement l'objet JSON."}


def esperar():
    while subprocess.run(["systemctl", "is-active", "--quiet", "aurora-noturno.service"]).returncode == 0: time.sleep(60)
    fim = time.time() + 90
    while time.time() < fim:
        try:
            d = json.load(open(PRIO))
            if not (d.get("ativos", 0) > 0 and time.time() - d.get("ts", 0) < 120): return
        except Exception: return
        time.sleep(1)


def pedir(modelo, q, temp):
    d = {"model": modelo, "stream": False, "messages": [{"role": "system", "content": SIS[q["lingua"]]}, {"role": "user", "content": q["pergunta"]}],
         "options": {"temperature": temp, "num_ctx": 32768, "num_predict": 8192}, "keep_alive": "10m"}
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(d).encode(), {"Content-Type": "application/json"}), timeout=1800))
    m = r["message"]; return m.get("content", ""), m.get("thinking", "")


def main():
    saida, n, sem = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    k = int(sys.argv[sys.argv.index("--k") + 1]) if "--k" in sys.argv else 2
    modelo = sys.argv[sys.argv.index("--modelo") + 1] if "--modelo" in sys.argv else "qwen4:latest"
    man = json.load(open("/var/lib/aurora/exame/MANIFEST.json"))
    dev = {json.loads(l)["pergunta"] for l in open("/var/lib/aurora/exame/" + man["dev"]["ficheiro"], encoding="utf-8")}
    probs = G.gerar(sem + "-v4", n, dev, G.TIPOS_V4) + G.gerar(sem + "-v3", max(1, n // 2), dev, G.TIPOS_V3)
    for i, p in enumerate(probs): p["id"] = f"rft-{sem}-{i:05d}"
    feitos = {json.loads(l)["id"] for l in open(saida)} if os.path.exists(saida) else set()
    falh = saida.replace(".jsonl", "_falhados.jsonl")
    feitos |= {json.loads(l)["id"] for l in open(falh)} if os.path.exists(falh) else set()
    st = {"certos_1a": 0, "certos_depois": 0, "falhados": 0}
    import threading
    from concurrent.futures import ThreadPoolExecutor
    trava = threading.Lock()

    def um(p):
        ok = None
        for t in range(k):
            esperar()
            try: c, th = pedir(modelo, p, 0.0 if t == 0 else 0.8)
            except Exception: continue
            if corrigir(p["resposta"], c)[0]: ok = (c, th, t); break
        reg = {"id": p["id"], "tipo": p["tipo"], "lingua": p["lingua"]}
        with trava:
            if ok:
                st["certos_1a" if ok[2] == 0 else "certos_depois"] += 1
                reg.update(tentativa=ok[2], messages=[{"role": "system", "content": SIS[p["lingua"]]}, {"role": "user", "content": p["pergunta"]},
                                                      {"role": "assistant", "content": ok[0], "reasoning_content": ok[1]}])
                with open(saida, "a", encoding="utf-8") as f: f.write(json.dumps(reg, ensure_ascii=False) + "\n")
            else:
                st["falhados"] += 1; reg["resposta"] = p["resposta"]
                with open(falh, "a", encoding="utf-8") as f: f.write(json.dumps(reg, ensure_ascii=False) + "\n")
            print(json.dumps(st), flush=True)

    fila = [p for p in probs if p["id"] not in feitos]
    random.Random(sem).shuffle(fila)          # mistura os tipos para que um corte a meio deixe exemplos de todos
    with ThreadPoolExecutor(max_workers=int(os.environ.get("RFT_PARALELO", "3"))) as ex: list(ex.map(um, fila))

if __name__ == "__main__":
    main()
