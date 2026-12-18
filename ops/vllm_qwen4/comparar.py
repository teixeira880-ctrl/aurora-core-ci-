"""Compara o mesmo modelo (qwen4) em dois motores com pedidos iguais: Ollama (11434) vs vLLM pela ponte (11437).
Uso: comparar.py <base_url> <rótulo>. Bancos: 120 ferramentas (24), raciocínio (20), plantas (Conflans p17-19: PDF + imagens 110/150 dpi × 2)."""
import ast, collections, importlib.util, json, os, re, sys, time, urllib.request
import pymupdf
BASE, ROT = sys.argv[1].rstrip("/"), sys.argv[2]; M = "qwen4:latest"; OUT = {"rotulo": ROT}; SO_PLANTAS = "so_plantas" in sys.argv[3:]
def post(u, d, t=900):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, json.dumps(d).encode(), {"Content-Type": "application/json"}), timeout=t))
src = open("/opt/aurora/core/aurora_unified/app.py").read()
GUIA = next(ast.literal_eval(n.value) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "_GUIA_FERRAMENTAS" for t in n.targets))
ESTILO = ("Responde na língua da pergunta. Em português escreve sempre português de Portugal: trata por tu ou de forma impessoal, "
          "nunca «você»; usa «percentagem», «betão», «equipa», «facto», nunca as formas do Brasil. "
          "Sê direta e curta: primeiro o resultado, depois só os passos necessários. "
          "Não uses LaTeX nem fórmulas entre $; escreve as contas em texto simples (ex.: 80,90 × 12,5 = 1 011,25). "
          "Números à maneira portuguesa e francesa: vírgula decimal e espaço nos milhares (1 042, nunca 1.042).")
SIS = ("És o assistente do ConstruPilot, plataforma de construção. Regra: os cálculos, medições, quantidades e preços são feitos pelos MOTORES "
       "(ferramentas); tu lês o pedido, escolhes a ferramenta certa e explicas. Nunca calculas de cabeça nem inventas valores. "
       "Responde na língua do utilizador. Se faltar um dado obrigatório que não consegues obter com uma ferramenta, pergunta.")
# 1. ferramentas
if SO_PLANTAS: B = {"tools": [], "casos": []}
else: B = None
B = B or json.load(open("/root/banco_120.json")); tools = B["tools"]; req = {t["function"]["name"]: (t["function"]["parameters"] or {}).get("required", []) for t in tools}
c = collections.Counter(); ts = []
for pedido, certos in B["casos"]:
    t = time.time()
    try:
        r = post(BASE + "/v1/chat/completions", {"model": M, "messages": [{"role": "system", "content": GUIA}, {"role": "system", "content": SIS}, {"role": "user", "content": pedido}],
                                                 "tools": tools, "tool_choice": "auto", "max_tokens": 1200, "temperature": 0.1})
    except Exception as e: c["erros"] += 1; print("ERRO", str(e)[:100]); continue
    ts.append(time.time() - t); m = r["choices"][0]["message"]; ch = m.get("tool_calls") or []
    nome = ch[0]["function"]["name"] if ch else None
    try: a = json.loads(ch[0]["function"]["arguments"]) if ch else None
    except Exception: a = None
    ok = nome in certos; c["certos"] += ok; c["args"] += ok and isinstance(a, dict) and all(x in a for x in req.get(nome, []))
    print("F %s %5.1fs %-28s | %s" % ("OK " if ok else "ERR", ts[-1], nome, pedido[:50]))
ts.sort(); OUT["ferramentas"] = {"certos": c["certos"], "args": c["args"], "erros": c["erros"], "n": len(B["casos"]), "mediana_s": round(ts[len(ts)//2], 1) if ts else None}
print("RESUMO %s ferramentas: %s" % (ROT, OUT["ferramentas"]))
# 2. raciocínio
sp = importlib.util.spec_from_file_location("br", "/root/banco_raciocinio.py"); P = None
txt = open("/root/banco_raciocinio.py").read(); P = ast.literal_eval(txt[txt.index("P = [") + 4: txt.index("]\n", txt.index("P = [")) + 1])
def norm(s): return re.sub(r"\s+", " ", re.sub(r"<think>.*?</think>", "", s or "", flags=re.S)).strip().lower().rstrip(".")
ok = 0; t0 = time.time()
for q, a in ([] if SO_PLANTAS else P):
    try: resp = norm(post(BASE + "/v1/chat/completions", {"model": M, "messages": [{"role": "system", "content": ESTILO}, {"role": "user", "content": q}], "max_tokens": 2000})["choices"][0]["message"]["content"])
    except Exception as e: resp = "erro " + str(e)[:60]
    certo = norm(a) in resp and len(resp) < 200 or resp == norm(a); ok += certo
    print("R %s %-40s | %s" % ("OK " if certo else "ERR", resp[:40], q[:40]))
OUT["raciocinio"] = {"certos": ok, "n": len(P), "segundos": round(time.time() - t0)}
print("RESUMO %s raciocínio: %s" % (ROT, OUT["raciocinio"]))
# 3. plantas pelo leitor v6, com o modelo pedido a este motor
sp = importlib.util.spec_from_file_location("lp", "/opt/aurora-plantas/leitor.py"); L = importlib.util.module_from_spec(sp); sp.loader.exec_module(L)
L.OLLAMA_NATIVO = BASE + "/api/chat"
REF = {17: [280.3, 10.61, 14.4, 6.6, 3.43], 18: [15.1, 10.2, 4.47, 29.98, 12.23, 5.4, 31.49, 3.18, 1.22, 3.35, 31.49, 1.22, 15.1, 10.2, 4.47, 3.35, 47.61, 65.83, 65.83],
       19: [14.09, 9.89, 4.29, 29.1, 11.63, 5.4, 28.55, 3.18, 1.22, 3.25, 28.55, 1.22, 14.09, 9.89, 4.29, 3.25, 46.13, 59.52, 61.29]}
def vals(p): return [round(d["area_escrita_m2"], 2) for d in p["divisoes"] + p["totais"] if d.get("area_escrita_m2") is not None]
d = pymupdf.open("/scratch/banco_plantas/originais/Conflans_PC.pdf"); tot = collections.Counter(); os.makedirs("/scratch/banco_plantas/imagens", exist_ok=True)
for pg in (17, 18, 19):
    p = L.ler_pagina(d, pg - 1); v = vals(p); certo = sorted(v) == sorted(REF[pg]); tot["pdf_certas"] += certo
    print("P pdf p%d %s %.0fs" % (pg, "CERTO" if certo else "DIFERENTE %s" % sorted(v), p["_segundos"]))
    for dpi in (110, 150):
        f = "/scratch/banco_plantas/imagens/conflans_p%d_%d.png" % (pg, dpi)
        if not os.path.exists(f): d[pg - 1].get_pixmap(dpi=dpi).save(f)
        im = pymupdf.open(f); di = pymupdf.open("pdf", im.convert_to_pdf()); leit = []
        for vez in (1, 2):
            t = time.time(); p = L.ler_pagina(di, 0); v = vals(p); ref = collections.Counter(REF[pg])
            cer = sum((collections.Counter(v) & ref).values()); err = sorted((collections.Counter(v) - ref).elements())
            tot["certos"] += cer; tot["errados"] += len(err); tot["total"] += len(REF[pg]); tot["a_confirmar"] += len(p["ilegivel"]); leit.append(sorted(v))
            tot["segundos"] += time.time() - t
            print("P img p%d %ddpi vez %d: %d/%d certos, errados %s, a confirmar %d, %.0fs" % (pg, dpi, vez, cer, len(REF[pg]), err, len(p["ilegivel"]), time.time() - t))
        tot["repetivel"] += leit[0] == leit[1]
tot["segundos"] = round(tot["segundos"]); OUT["plantas"] = dict(tot)
print("RESUMO %s plantas: %s" % (ROT, OUT["plantas"]))
json.dump(OUT, open("/scratch/vllm_qwen4/comparar_%s.json" % ROT, "w"), ensure_ascii=False, indent=1)
