"""Exemplos dos professores (30B e DeepSeek) para a aurora-4b aprender (destilação).
1) o 30B escreve perguntas realistas por tema e língua; 2) cada pergunta é respondida pelo professor que a Aurora usaria em produção
(DeepSeek para cálculo/análise/justificação, 30B para o resto); 3) guarda pergunta + resposta final (sem o raciocínio <think>).
Uso: python gerar_professor.py SAIDA.jsonl [perguntas_por_tema_e_lingua]"""
import json, random, re, sys, concurrent.futures as cf, urllib.request
from pathlib import Path
OUT = Path(sys.argv[1]); N = int(sys.argv[2]) if len(sys.argv) > 2 else 6
G, R = "qwen3:30b-a3b-instruct-2507-q4_K_M", "deepseek-r1:32b"
LING = {"pt": "português de Portugal", "fr": "français", "es": "español", "en": "English"}
TEMAS = ["conversa do dia a dia e saudações", "perguntas sobre a própria assistente e o que consegue fazer",
         "regulamentação de construção e licenciamento no país da língua", "cálculo de estruturas simples (vigas, lajes, pilares, sapatas)",
         "quantidades e orçamentos de obra (betão, aço, alvenaria, cofragem)", "acessibilidades, escadas, rampas e segurança contra incêndio",
         "térmica, acústica e humidade em edifícios", "gestão de obra, prazos, subempreiteiros e segurança no estaleiro",
         "escrever emails e mensagens profissionais", "explicações gerais de ciência, tecnologia e história",
         "matemática e raciocínio passo a passo", "conselhos práticos e organização pessoal"]
SYS = ("És a Aurora, uma assistente de IA generalista. Respondes com calma, cordialidade e precisão, de forma natural, na língua do utilizador. "
       "Vais direta ao assunto, adaptas o tamanho da resposta à pergunta e dizes com honestidade quando não sabes. Não inventes números, artigos nem diplomas.")
DIFICIL = re.compile(r"\b(calcul\w*|dimension\w*|verifi\w*|demonstr\w*|d[ée]montr\w*|justifi\w*|compar\w*|analis\w*|analy[sz]\w*|passo a passo|[ée]tape par [ée]tape|paso a paso|step by step|porqu[eê]|pourquoi|por qu[eé]|why)\b", re.I)


def chat(model, msgs, n=1500, temp=0.7, fmt=None):
    c = {"model": model, "messages": msgs, "stream": False, "options": {"temperature": temp, "num_predict": n}, "keep_alive": "30m"}
    if fmt: c["format"] = fmt
    r = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(c).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=900) as f: return json.loads(f.read())["message"]["content"]


def perguntas(tema, lg):
    p = (f"Escreve {N} perguntas diferentes que pessoas reais fariam a uma assistente de IA sobre: {tema}. Língua: {LING[lg]}. "
         "Variadas no tamanho e no tom (algumas curtas e informais, outras com contexto). Responde só em JSON: {\"perguntas\": [\"...\"]}")
    try: return [q for q in json.loads(chat(G, [{"role": "user", "content": p}], 1200, 0.9, "json")).get("perguntas", []) if isinstance(q, str) and len(q) > 3][:N]
    except Exception as e: print("erro perguntas", tema, lg, e, flush=True); return []


def responder(q):
    prof = R if (len(q) >= 80 and DIFICIL.search(q)) or len(q) >= 600 else G
    msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": q}]
    try: a = chat(prof, msgs, 4096 if prof == R else 1200, 0.3)
    except Exception as e: print("erro resposta", e, flush=True); return None
    a = re.sub(r"<think>[\s\S]*?</think>", "", a); a = re.sub(r"^[\s\S]*?</think>", "", a).strip()
    if len(a) < 2 or len(a) > 12000: return None
    return {"professor": "aurora-raciocinio" if prof == R else "aurora-pro", "messages": msgs + [{"role": "assistant", "content": a}]}


def main():
    with cf.ThreadPoolExecutor(4) as ex:
        qs = [q for lst in ex.map(lambda a: perguntas(*a), [(t, lg) for t in TEMAS for lg in LING]) for q in lst]
    qs = list(dict.fromkeys(qs)); random.Random(3).shuffle(qs); print("perguntas:", len(qs), flush=True)
    n = 0
    with OUT.open("a", encoding="utf-8") as f, cf.ThreadPoolExecutor(2) as ex:
        for r in ex.map(responder, qs):
            if r: f.write(json.dumps(r, ensure_ascii=False) + "\n"); n += 1
    print("EXEMPLOS_PROFESSOR=%d" % n, flush=True)


if __name__ == "__main__":
    main()
