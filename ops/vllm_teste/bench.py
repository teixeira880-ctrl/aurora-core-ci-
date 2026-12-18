"""Débito vLLM vs Ollama com o mesmo modelo base (Qwen3-4B Instruct): 1 e 16 pedidos em paralelo, 256 tokens cada."""
import json, sys, time, threading, urllib.request, statistics
PERG = ["Explica em 8 frases como se dimensiona uma sapata isolada.", "Lista 10 cuidados de segurança numa obra de remodelação.",
        "Descreve as fases de construção de uma moradia em betão armado.", "Que documentos são precisos para licenciar uma obra em Portugal?"]
def chamar(url, modelo, p, out):
    t = time.time()
    d = {"model": modelo, "messages": [{"role": "user", "content": p}], "max_tokens": 256, "temperature": 0.7}
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, json.dumps(d).encode(), {"Content-Type": "application/json"}), timeout=600))
    out.append((time.time() - t, r["usage"]["completion_tokens"]))
def correr(nome, url, modelo, par, n):
    out = []; ths = []; t0 = time.time()
    for i in range(n):
        th = threading.Thread(target=chamar, args=(url, modelo, PERG[i % len(PERG)], out)); ths.append(th); th.start()
        if len(ths) >= par: [x.join() for x in ths]; ths = []
    [x.join() for x in ths]; dt = time.time() - t0; tok = sum(o[1] for o in out)
    print("%-7s paralelo=%-2d pedidos=%d  débito=%6.0f tok/s  latência mediana=%5.1fs" % (nome, par, len(out), tok / dt, statistics.median(o[0] for o in out)), flush=True)
modo = sys.argv[1]
if modo == "ollama":
    for par in (1, 16): correr("ollama", "http://127.0.0.1:11434/v1/chat/completions", sys.argv[2], par, 16 if par > 1 else 4)
else:
    for par in (1, 16): correr("vllm", "http://127.0.0.1:8799/v1/chat/completions", sys.argv[2], par, 16 if par > 1 else 4)
