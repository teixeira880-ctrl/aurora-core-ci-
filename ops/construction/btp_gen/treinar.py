"""Treina o classificador de intenção BTP (regressão logística, numpy) e grava aurora_unified/btp_classifier.json.
Treino: treino.jsonl (+ itens de exames passados como «exemplos extra», se --exames). Escolhas afinadas só na validação."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "aurora_unified")]
import btp_classifier as C   # noqa: E402


def carregar(f):
    rows = [json.loads(l) for l in open(HERE / f, encoding="utf-8")]
    return [r["turnos"][-1] for r in rows], [r["intencao"] for r in rows]


def treinar(textos, labels, l2=1e-4, epocas=60, lr=2.0, min_freq=2):
    feats = [C.features(t) for t in textos]
    freq = {}
    for f in feats:
        for k in f: freq[k] = freq.get(k, 0) + 1
    vocab = {k: i for i, k in enumerate(sorted(k for k, c in freq.items() if c >= min_freq))}
    L = sorted(set(labels)); li = {l: i for i, l in enumerate(L)}
    X = np.zeros((len(feats), len(vocab)), dtype=np.float32)
    for r, f in enumerate(feats):
        for k, v in f.items():
            if k in vocab: X[r, vocab[k]] = v
    Y = np.zeros((len(labels), len(L)), dtype=np.float32); Y[np.arange(len(labels)), [li[l] for l in labels]] = 1
    W = np.zeros((len(vocab), len(L)), dtype=np.float32); b = np.zeros(len(L), dtype=np.float32)
    for _ in range(epocas):   # descida de gradiente em lote (dados pequenos)
        S = X @ W + b; S -= S.max(1, keepdims=True); P = np.exp(S); P /= P.sum(1, keepdims=True)
        G = (P - Y) / len(X)
        W -= lr * (X.T @ G + l2 * W); b -= lr * G.sum(0)
    inv = {i: k for k, i in vocab.items()}
    Wd = {}
    for i in range(W.shape[0]):
        row = [[j, round(float(W[i, j]), 4)] for j in range(len(L)) if abs(W[i, j]) > 1e-3]
        if row: Wd[inv[i]] = row
    return {"labels": L, "W": Wd, "b": [round(float(x), 4) for x in b], "versao": 1}


if __name__ == "__main__":
    t, y = carregar("treino.jsonl")
    m = treinar(t, y, epocas=int(sys.argv[1]) if len(sys.argv) > 1 else 300)
    C.PESOS.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    C._model = None
    for f in ("treino.jsonl", "validacao.jsonl", "teste.jsonl"):
        tx, yy = carregar(f); ok = sum(C.predict(a)[0] == b for a, b in zip(tx, yy))
        print("%-16s intenção %.1f %%" % (f, 100 * ok / len(tx)))
    print("pesos:", C.PESOS.stat().st_size // 1024, "KB,", len(m["W"]), "traços")
