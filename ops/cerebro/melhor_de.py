"""Destilação «melhor de»: para cada pergunta pede resposta aos professores, um juiz escolhe a melhor e só a guarda se for boa.
Uso: python melhor_de.py perguntas.jsonl SAIDA.jsonl professor1 [professor2 ...]
perguntas.jsonl: {"messages":[...sem a resposta...], "kb_valores": ["0,77"]?}  (kb_valores: números que a resposta tem de conter)"""
import json, re, sys, concurrent.futures as cf, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from factos import numeros
JUIZ = "qwen3:30b-a3b-instruct-2507-q4_K_M"
PENSA = re.compile(r"<think>([\s\S]*?)</think>")


def chat(model, msgs, n, temp=0.3, fmt=None):
    c = {"model": model, "messages": msgs, "stream": False, "options": {"temperature": temp, "num_predict": n}, "keep_alive": "30m"}
    if fmt: c["format"] = fmt
    r = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(c).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=900) as f:
        m = json.loads(f.read())["message"]; return m.get("content") or "", m.get("thinking") or ""


def candidata(model, msgs):
    try: txt, pensou = chat(model, msgs, 6000 if "deepseek" in model or "think" in model else 1500)
    except Exception as e: return None
    m = PENSA.search(txt); pensou = pensou or (m.group(1).strip() if m else "")
    final = PENSA.sub("", txt); final = re.sub(r"^[\s\S]*?</think>", "", final).strip()
    return {"modelo": model, "resposta": final, "raciocinio": pensou[:12000]} if 2 <= len(final) <= 12000 else None


def julgar(pergunta, cands):
    lista = "\n\n".join("Resposta %d:\n%s" % (i + 1, c["resposta"][:3500]) for i, c in enumerate(cands))
    p = ("Pergunta:\n" + pergunta[:3000] + "\n\n" + lista + "\n\nCompara as respostas pela correção técnica e científica, completude, utilidade e "
         "língua certa (a da pergunta). Ignora o estilo. Responde só em JSON: {\"melhor\": número da melhor resposta, \"nota\": 1 a 5 da melhor}")
    try: d = json.loads(chat(JUIZ, [{"role": "user", "content": p}], 60, 0, "json")[0]); return int(d.get("melhor", 0)) - 1, int(d.get("nota", 0))
    except Exception: return -1, 0


def tratar(item, profs):
    msgs = item["messages"]; q = next((m["content"] for m in reversed(msgs) if m["role"] == "user"), "")
    cands = [c for c in (candidata(p, msgs) for p in profs) if c]
    alvo = {round(float(str(v).replace(",", ".")), 6) for v in item.get("kb_valores") or []}
    if alvo: cands = [c for c in cands if numeros(c["resposta"]) & alvo]   # factos da KB: verificação por regra, sem juiz
    if not cands: return None
    i, nota = (0, 5) if len(cands) == 1 and alvo else julgar(q, cands)
    if not (0 <= i < len(cands)) or nota < 4: return None
    c = cands[i]
    conteudo = ("<think>\n%s\n</think>\n\n%s" % (c["raciocinio"], c["resposta"])) if c["raciocinio"] else c["resposta"]
    return {"vencedor": c["modelo"], "nota": nota, "candidatos": [x["modelo"] for x in cands], "pensa": bool(c["raciocinio"]),
            "messages": msgs + [{"role": "assistant", "content": conteudo}]}


def main():
    itens = [json.loads(l) for l in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if l.strip()]
    profs = sys.argv[3:]; n = 0; vit = {}
    with Path(sys.argv[2]).open("a", encoding="utf-8") as f, cf.ThreadPoolExecutor(2) as ex:
        for r in ex.map(lambda it: tratar(it, profs), itens):
            if r: f.write(json.dumps(r, ensure_ascii=False) + "\n"); n += 1; vit[r["vencedor"]] = vit.get(r["vencedor"], 0) + 1
    print("MELHOR_DE=%d de %d perguntas | vencedores %s" % (n, len(itens), json.dumps(vit)), flush=True)


if __name__ == "__main__":
    main()
