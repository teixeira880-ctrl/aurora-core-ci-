"""Gera pares pergunta/resposta factuais (4 línguas) e um exame «factos nus» a partir de knowledge_v9.jsonl, com o modelo
grande no Ollama. 20 % das entradas com números ficam FORA do treino (controlo: não devem melhorar).
Uso: python gerar_pares.py knowledge.jsonl SAIDA_DIR [modelo]"""
import json, random, sys, concurrent.futures as cf, urllib.request
from pathlib import Path
from factos import numeros, texto_entrada, resposta_fiel

KB, OUT = Path(sys.argv[1]), Path(sys.argv[2]); MOD = sys.argv[3] if len(sys.argv) > 3 else "qwen3:30b-a3b-instruct-2507-q4_K_M"
SITUACIONAL = "--situacional" in sys.argv          # ronda 3: só pares novos, perguntas de obra, resposta começa pelo valor
CONTROLO_FIXO = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--controlo=")), None)
LING = {"pt": "português de Portugal", "fr": "français", "es": "español", "en": "English"}
N_PARES = 8


def llm(prompt):
    corpo = {"model": MOD, "messages": [{"role": "user", "content": prompt}], "stream": False, "format": "json",
             "options": {"temperature": 0.8, "num_ctx": 8192}, "keep_alive": "30m"}
    r = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(corpo).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=600) as f: return json.loads(json.loads(f.read())["message"]["content"])


def pares(e, lg):
    if SITUACIONAL:
        p = (f"Ficha técnica (fonte oficial):\n{texto_entrada(e)}\n\nEscreve {N_PARES} pares pergunta/resposta em {LING[lg]} sobre ESTA ficha. "
             "As perguntas são de pessoas reais numa obra ou num projeto: descrevem a situação concreta (tipo de edifício, local, medidas que já têm, "
             "dúvida), com 2 a 4 frases, cada uma diferente das outras, e NUNCA dizem o valor da resposta. "
             "Cada resposta COMEÇA pelo valor exato com a unidade (ex.: «0,77 m.»), depois diz em 1 ou 2 frases se a situação cumpre ou o que fazer, "
             "e cita a fonte (diploma e artigo/secção) tal como está na ficha. NÃO acrescentes números que não estejam na ficha. "
             "Responde só em JSON: {\"pares\": [{\"pergunta\": \"...\", \"resposta\": \"...\"}]}")
        return _filtrar(e, lg, p)
    p = (f"Ficha técnica (fonte oficial):\n{texto_entrada(e)}\n\nEscreve {N_PARES} pares pergunta/resposta em {LING[lg]} sobre ESTA ficha, "
         "como perguntas reais de engenheiros, arquitetos, empreiteiros ou clientes (variadas: diretas, com um caso concreto, curtas, longas). "
         "Cada resposta: 1 a 4 frases, dá o valor exato com a unidade e cita a fonte (diploma e artigo/secção) tal como está na ficha. "
         "NÃO acrescentes números que não estejam na ficha. Responde só em JSON: {\"pares\": [{\"pergunta\": \"...\", \"resposta\": \"...\"}]}")
    return _filtrar(e, lg, p)


def _filtrar(e, lg, p):
    try: d = llm(p)
    except Exception as x: print("erro", e["id"], lg, x, flush=True); return []
    out = []
    for q in (d.get("pares") or [])[:N_PARES]:
        q_, a_ = str(q.get("pergunta") or "").strip(), str(q.get("resposta") or "").strip()
        if len(q_) > 8 and len(a_) > 8 and resposta_fiel(a_, e):
            out.append({"kb_id": e["id"], "lang": lg, "pergunta": q_, "resposta": a_})
    return out


def exame(e, lg):
    p = (f"Ficha técnica:\n{texto_entrada(e)}\n\nEscreve UMA pergunta em {LING[lg]} cuja resposta certa seja um único valor numérico desta ficha. "
         "A pergunta deve ser como a de um utilizador real numa obra (situação concreta, palavras tuas, sem copiar frases da ficha) e NÃO deve "
         "conter o valor. Responde só em JSON: {\"pergunta\": \"...\", \"valor\": \"número tal como está na definição\", \"unidade\": \"m|cm|mm|dB|%|...\"}")
    try: d = llm(p)
    except Exception as x: print("erro exame", e["id"], lg, x, flush=True); return None
    q, v = str(d.get("pergunta") or "").strip(), str(d.get("valor") or "").strip()
    try: vn = round(float(v.replace(",", ".")), 6)
    except ValueError: return None
    if not q or vn not in numeros(e.get("definicao")) or vn in numeros(q): return None
    if vn >= 100 and vn in numeros(e.get("fonte")): return None     # n.º de diploma ou ano, não um valor técnico
    return {"kb_id": e["id"], "lang": lg, "pergunta": q, "valor": v, "unidade": str(d.get("unidade") or "")}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    kb = [json.loads(l) for l in KB.read_text(encoding="utf-8").splitlines() if l.strip()]
    com_num = [e for e in kb if numeros(e.get("definicao"))]
    rnd = random.Random(7); ids = [e["id"] for e in com_num]; rnd.shuffle(ids)
    controlo = set(json.loads(Path(CONTROLO_FIXO).read_text())) if CONTROLO_FIXO else set(ids[: max(1, len(ids) // 5)])
    treino_kb = [e for e in kb if e["id"] not in controlo]
    print(f"entradas: {len(kb)}, com números: {len(com_num)}, controlo (fora do treino): {len(controlo)}", flush=True)
    with cf.ThreadPoolExecutor(4) as ex:
        tr = [x for lst in ex.map(lambda a: pares(*a), [(e, lg) for e in treino_kb for lg in LING]) for x in lst]
        ez = [] if SITUACIONAL else [x for x in ex.map(lambda a: exame(*a), [(e, lg) for e in com_num for lg in LING]) if x]
    vistas = {x["pergunta"].lower() for x in tr}
    ez = [x for x in ez if x["pergunta"].lower() not in vistas]
    for x in ez: x["grupo"] = "controlo" if x["kb_id"] in controlo else "treinado"
    if SITUACIONAL:
        (OUT / "pares_situacionais.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in tr), encoding="utf-8")
        print(f"PARES_SITUACIONAIS={len(tr)}", flush=True); return
    (OUT / "pares.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in tr), encoding="utf-8")
    (OUT / "exame.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ez), encoding="utf-8")
    (OUT / "controlo.json").write_text(json.dumps(sorted(controlo)), encoding="utf-8")
    print(f"PARES={len(tr)} EXAME={len(ez)} (treinado {sum(x['grupo']=='treinado' for x in ez)}, controlo {sum(x['grupo']=='controlo' for x in ez)})", flush=True)


if __name__ == "__main__":
    main()
