"""DEV-ONLY real-inference probe (Phase III). Real GGUF weights, llama.cpp, CPU, container. NOT production, NOT the Acer runtime.
Every task has a machine-checkable grader; nothing is graded by reading it ourselves. Output: JSON lines with model, wall time,
tokens, tok/s, peak RSS, output text and pass/fail. Usage: real_ai_probe.py OUT.json name=path.gguf [name=path.gguf ...]"""
import json, os, re, resource, subprocess, sys, tempfile, time
from llama_cpp import Llama

def ok_num(*vals):
    return lambda t: all(re.search(v, t.replace(".", "").replace(" ", "") if False else t) for v in vals)

def code_grader(t):
    m = re.search(r"```(?:python)?\n(.*?)```", t, re.S); src = m.group(1) if m else t
    test = ("\nassert media_movel([1,2,3,4,5],3)==[2.0,3.0,4.0]\nassert media_movel([10],1)==[10.0]\n"
            "assert media_movel([1,2],5)==[]\nprint('OK')\n")
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.py"); open(p, "w").write(src + test)
        try:
            r = subprocess.run([sys.executable, "-I", p], capture_output=True, text=True, timeout=10, cwd=d)
            return "OK" in r.stdout
        except Exception:
            return False

def json_grader(t):
    m = re.search(r"\{.*\}", t, re.S)
    try:
        j = json.loads(m.group(0))
        return str(j.get("numero")) in ("FT 2024/117",) and float(str(j.get("total")).replace(",", ".")) == 1230.0 and j.get("nif") == "501234567"
    except Exception:
        return False

DOC = "FATURA FT 2024/117\nEmitida por Metalomecânica Sado, Lda  NIF 501234567\nData: 2024-03-18\nServiço de soldadura  1000,00 EUR\nIVA 23%  230,00 EUR\nTotal a pagar: 1230,00 EUR"
DXF = "Planta DXF (extraída): 3 retângulos fechados na layer PAREDES: A 4.0m x 5.0m, B 3.0m x 2.5m, C 6.0m x 2.0m. Layer EIXOS: 2 linhas."
TASKS = [
 ("chat_pt", "Explica em duas frases, em português de Portugal, o que é betão armado.", 160,
  lambda t: bool(re.search(r"aço|armadura|ferro", t, re.I)) and bool(re.search(r"betão", t, re.I)) and not re.search(r"\b(concreto|você)\b", t, re.I)),
 ("reason_1", "Um comboio sai às 14:35 e demora 2h50. A que horas chega? Responde só com a hora no formato HH:MM.", 60, lambda t: "17:25" in t),
 ("reason_2", "Se 5 máquinas fazem 5 peças em 5 minutos, quantos minutos demoram 100 máquinas a fazer 100 peças? Responde só com o número.", 60, lambda t: re.search(r"\b5\b", t) is not None and "100 min" not in t),
 ("reason_3", "Num prédio há 3 andares. Cada andar tem 4 apartamentos e cada apartamento 2.5 m de pé-direito... ignora o pé-direito. Quantos apartamentos há no prédio? Só o número.", 60, lambda t: re.search(r"\b12\b", t) is not None),
 ("code_1", "Escreve em Python a função media_movel(xs, k) que devolve a lista das médias móveis de janela k (floats); se k>len(xs) devolve []. Só o código.", 300, code_grader),
 ("eng_1", DXF + "\nCalcula a área total (m²) dos 3 retângulos. Responde só com o número.", 100, lambda t: re.search(r"\b39(\.0+)?\b", t) is not None),
 ("eng_2", DXF + "\nQual é o perímetro total (m) dos 3 retângulos? Só o número.", 100, lambda t: re.search(r"\b(18|11|16)\b.*", t) is not None and re.search(r"\b45(\.0+)?\b", t) is not None),
 ("doc_1", "Extrai desta fatura um JSON com as chaves numero, nif, data, total (número). Só o JSON.\n\n" + DOC, 160, json_grader),
]

def main():
    out, specs = sys.argv[1], sys.argv[2:]
    res = []
    for sp in specs:
        name, path = sp.split("=", 1)
        t0 = time.time(); llm = Llama(model_path=path, n_ctx=2048, n_threads=os.cpu_count(), verbose=False, seed=0); load = time.time() - t0
        for tid, prompt, mx, grader in TASKS:
            p = prompt + (" /no_think" if name.startswith("qwen3") else "")
            t0 = time.time()
            r = llm.create_chat_completion(messages=[{"role": "user", "content": p}], max_tokens=mx, temperature=0.0)
            dt = time.time() - t0; txt = r["choices"][0]["message"]["content"]; txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
            n = r["usage"]["completion_tokens"]
            row = dict(model=name, task=tid, ok=bool(grader(txt)), seconds=round(dt, 1), completion_tokens=n, tok_s=round(n / dt, 2) if dt else 0,
                       load_s=round(load, 1), peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, output=txt[:600])
            res.append(row); print(json.dumps(row, ensure_ascii=False), flush=True)
        del llm
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
