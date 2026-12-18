"""Classificador da intenção do Assistente BTP (qual ferramenta, ou conversa), aprendido a partir de exemplos.

Regressão logística multinomial sobre n-gramas de caracteres (2–5) e palavras do texto canónico
(sem acentos, ES/EN → PT, números → «0», identificadores → «orcid»/«plnid»). Robusto a erros de escrita e a
formulações novas. Inferência em Python puro (sem numpy no PC); o treino (treinar.py) usa numpy.
Pesos em btp_classifier.json (gerado por ops/construction/btp_gen/treinar.py).
"""
import json
import math
import re
from pathlib import Path

PESOS = Path(__file__).resolve().parent / "btp_classifier.json"
_model = None


def prep(text):
    import btp_mode as B
    n = B.canon(B.norm(text))
    n = re.sub(r"\borc_[0-9a-z]+", " orcid ", n); n = re.sub(r"\bpln_[0-9a-z_]+", " plnid ", n)
    n = re.sub(r"\d+(?:[.,]\d+)?", "0", n)
    return re.sub(r"\s+", " ", n).strip()


def features(text):
    t = " " + prep(text) + " "; f = {}
    for k in range(2, 6):
        for i in range(len(t) - k + 1): g = "c" + t[i:i + k]; f[g] = f.get(g, 0) + 1
    for w in t.split(): f["w" + w] = f.get("w" + w, 0) + 1
    norm = math.sqrt(sum(v * v for v in f.values())) or 1.0
    return {k: v / norm for k, v in f.items()}


def load():
    global _model
    if _model is None and PESOS.is_file():
        _model = json.loads(PESOS.read_text(encoding="utf-8"))
    return _model


def predict(text):
    """→ (intenção, probabilidade) ou (None, 0) se não houver modelo treinado."""
    m = load()
    if not m: return None, 0.0
    labels, W, b = m["labels"], m["W"], m["b"]
    s = list(b)
    for k, v in features(text).items():
        row = W.get(k)
        if row:
            for j, w in row: s[j] += w * v
    mx = max(s); e = [math.exp(x - mx) for x in s]; z = sum(e)
    j = max(range(len(s)), key=lambda i: s[i])
    return labels[j], e[j] / z
